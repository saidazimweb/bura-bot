"""Telegram bot (aiogram 3) + Web App serveri. Ishga tushirish:  python -m bura.bot
Sozlamalar muhit o'zgaruvchilaridan yoki loyiha papkasidagi .env faylidan olinadi:
  BOT_TOKEN   - @BotFather bergan token (majburiy)
  PUBLIC_URL  - botning ommaviy HTTPS manzili. Berilsa, bot webhook rejimida ishlaydi (Telegram xabarlarni
                shu manzilga yuboradi) va Web App shu manzilda ochiladi. Render'da RENDER_EXTERNAL_URL
                avtomatik olinadi. Berilmasa - polling rejimi (kompyuterda ishga tushirish uchun).
  WEBAPP_URL  - Web App manzili, agar PUBLIC_URL dan boshqa bo'lsa
  PORT, HOST  - veb-server tinglaydigan port va manzil (standart: 8080, 0.0.0.0; HOST o'rniga IP ham bo'ladi)"""
from __future__ import annotations

import asyncio
import hashlib
import html
import logging
import os
import time

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp,
                           Message, User, WebAppInfo)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from .engine import GameError
from .room import Room, RoomManager
from .rules import PRESETS, SETTINGS_BY_KEY
from .session import HELP, Session, Store
from .webapp import create_app

store = Store(os.environ.get("BURA_DATA", os.path.join(os.path.dirname(__file__), "..", "data", "settings.json")))
rooms = RoomManager()
dp = Dispatcher()
log = logging.getLogger("bura")
e = html.escape          # foydalanuvchi matnini HTML xabarga xavfsiz qo'yish
WEBAPP_URL = ""          # main() da .env dan o'qiladi
BOT_USERNAME = ""
PLAY = "🃏 O'ynash"


def markup(kb) -> InlineKeyboardMarkup:
    def btn(t, d):
        if d.startswith("url:"):
            return InlineKeyboardButton(text=t, url=d[4:])
        if d.startswith("web:"):
            return InlineKeyboardButton(text=t, web_app=WebAppInfo(url=d[4:]))
        return InlineKeyboardButton(text=t, callback_data=d)
    return InlineKeyboardMarkup(inline_keyboard=[[btn(t, d) for t, d in row] for row in kb])


async def show(target: Message | CallbackQuery, screen) -> Message | None:
    text, kb = screen
    if isinstance(target, CallbackQuery):
        try:
            res = await target.message.edit_text(text, reply_markup=markup(kb))
            return res if isinstance(res, Message) else target.message
        except TelegramBadRequest as err:
            if "not modified" in str(err):
                return target.message
            return await target.message.answer(text, reply_markup=markup(kb))
    return await target.answer(text, reply_markup=markup(kb))


def play_button(text: str = PLAY) -> list[list[tuple[str, str]]]:
    """Web App'ni ochadigan tugma (WEBAPP_URL berilgan bo'lsa)."""
    return [[(text, "web:" + WEBAPP_URL)]] if WEBAPP_URL else []


def main_screen(s: Session):
    text, kb = s.render_main()
    if WEBAPP_URL:
        text = text.replace("o'yini boti\n", "o'yini boti\n\n👇 <b>O'ynash</b> tugmasini bosing — o'yin stoli ochiladi.\n", 1)
        kb = play_button("🃏 O'ynash (o'yin stoli)") + [[(t.replace("🤖 Botga qarshi", "🤖 Chatda botga qarshi")
                                                         .replace("👥 Do'st bilan", "👥 Chatda do'st bilan"), d)
                                                        for t, d in row] for row in kb]
    return text, kb


def invite_link(code: str) -> str:
    return f"https://t.me/{BOT_USERNAME}?start=join_{code}" if BOT_USERNAME else ""


def player_name(user: User | None) -> str:
    name = (user.first_name if user else None) or "O'yinchi"
    return name[:20]


async def private_only(chat_type: str, reply) -> bool:
    if chat_type != "private":
        await reply("👥 Do'st bilan o'ynash faqat bot bilan shaxsiy chatda ishlaydi — kartalar yashirin bo'lishi kerak.")
        return False
    return True


# ---------- ikki odam rejimi: ikkala ekranni yangilash ----------
async def send_fresh(bot: Bot, room: Room, seat: int):
    """Eski xabarni o'chirib, yangisini yuboradi (o'yinchi bildirishnoma oladi)."""
    chat = room.chats[seat]
    text, kb = room.render(seat)
    if room.msg_ids[seat]:
        try:
            await bot.delete_message(chat, room.msg_ids[seat])
        except TelegramAPIError:
            pass
    msg = await bot.send_message(chat, text, reply_markup=markup(kb))
    room.msg_ids[seat] = msg.message_id


async def edit_seat(bot: Bot, room: Room, seat: int):
    text, kb = room.render(seat)
    if not room.msg_ids[seat]:
        return await send_fresh(bot, room, seat)
    try:
        await bot.edit_message_text(text, chat_id=room.chats[seat], message_id=room.msg_ids[seat],
                                    reply_markup=markup(kb))
    except TelegramBadRequest as err:
        if "not modified" not in str(err):
            await send_fresh(bot, room, seat)


async def sync(bot: Bot, room: Room, actor: int | None, cb: CallbackQuery | None = None):
    """Harakatdan keyin: harakat qilgan o'yinchining xabarini tahrirlaydi,
    raqibga esa navbati kelgan bo'lsa yangi xabar yuboradi."""
    for seat in (0, 1):
        try:
            if seat == actor and cb is not None:
                msg = await show(cb, room.render(seat))
                if msg:
                    room.msg_ids[seat] = msg.message_id
            elif room.needs_attention(seat):
                await send_fresh(bot, room, seat)
            else:
                await edit_seat(bot, room, seat)
        except TelegramAPIError as err:
            log.warning("xabar yuborilmadi (o'rin %s): %s", seat, err)


async def close_room(bot: Bot, room: Room | None, leaver_chat: int):
    """Xona yopildi — qolgan o'yinchiga xabar beradi."""
    if room is None:
        return
    for chat in room.chats:
        if chat is not None and chat != leaver_chat:
            try:
                await bot.send_message(chat, f"🚪 {e(room.names[room.seat_of(leaver_chat)])} o'yindan chiqdi. "
                                             "Xona yopildi. Yangi o'yin: /start")
            except TelegramAPIError:
                pass


async def create_room(bot: Bot, chat_id: int, user: User | None, target: Message | CallbackQuery):
    s = store.get(chat_id)
    room, old = rooms.create(chat_id, player_name(user), s.rules)
    await close_room(bot, old, chat_id)
    me = await bot.me()
    link = f"https://t.me/{me.username}?start=join_{room.code}"
    msg = await show(target, room.render_waiting(link))
    if msg:
        room.msg_ids[0] = msg.message_id


async def join_room(bot: Bot, code: str, chat_id: int, user: User | None, msg: Message):
    try:
        room, old = rooms.join(code, chat_id, player_name(user))
    except GameError as err:
        await msg.answer(f"⚠️ {e(str(err))}")
        return
    await close_room(bot, old, chat_id)
    if room.web:                                  # Web App xonasi: o'yin stolini ochish tugmasi
        await msg.answer(f"✅ Xonaga kirdingiz. Raqib: {e(room.names[0])}\nVariant: {e(room.rules.name)}",
                         reply_markup=markup(play_button("🃏 O'yin stolini ochish")))
        await notify_web(bot, room, 0, f"✅ {e(room.names[1])} xonaga kirdi — o'yin boshlandi!", force=True)
        return
    await msg.answer(f"✅ Xonaga kirdingiz. Raqib: {e(room.names[0])}\n"
                     f"Variant: {e(room.rules.name)}")
    try:
        await bot.send_message(room.chats[0], f"✅ {e(room.names[1])} xonaga kirdi — o'yin boshlandi!")
    except TelegramAPIError:
        pass
    for seat in (0, 1):
        await send_fresh(bot, room, seat)


# ---------- Web App xonalari: bildirishnomalar ----------
async def notify_web(bot: Bot, room: Room, seat: int, text: str, force: bool = False):
    """Web App'ni yopib qo'ygan o'yinchiga chatda xabar (eskisini o'chirib) yuboradi."""
    if not force and time.time() - room.last_seen[seat] < 20:
        return                                     # sahifa ochiq - o'zi yangilanadi
    chat = room.chats[seat]
    if room.notify_ids[seat]:
        try:
            await bot.delete_message(chat, room.notify_ids[seat])
        except TelegramAPIError:
            pass
    msg = await bot.send_message(chat, text, reply_markup=markup(play_button("🃏 O'yin stolini ochish")))
    room.notify_ids[seat] = msg.message_id


def room_event_handler(bot: Bot):
    async def handle(kind: str, room: Room, who: int):
        if kind == "closed":
            await close_room(bot, room, who)
        elif kind == "joined":
            if room.web:
                await notify_web(bot, room, 0, f"✅ {e(room.names[1])} xonaga kirdi — o'yin boshlandi!")
            else:
                for seat in (0, 1):
                    await send_fresh(bot, room, seat)
        elif kind == "changed":
            if not room.web:
                await sync(bot, room, None)
                return
            other = 1 - who
            g = room.game
            if g and g.phase == "over":
                await notify_web(bot, room, other, "🏁 Raund tugadi — natijani ko'ring")
            elif room.needs_attention(other):
                await notify_web(bot, room, other, f"🔔 Navbat sizda! ({e(room.names[who])} yurdi)")
    return handle


# ---------- buyruqlar ----------
@dp.message(CommandStart())
async def cmd_start(msg: Message, command: CommandObject, bot: Bot):
    if command.args and command.args.startswith("join_"):
        if await private_only(msg.chat.type, msg.answer):
            await join_room(bot, command.args[5:], msg.chat.id, msg.from_user, msg)
        return
    await show(msg, main_screen(store.get(msg.chat.id)))


@dp.message(Command("yangi"))
async def cmd_new(msg: Message):
    s = store.get(msg.chat.id)
    s.new_match()
    await show(msg, s.render_game())


@dp.message(Command("dost"))
async def cmd_friend(msg: Message, bot: Bot):
    if await private_only(msg.chat.type, msg.answer):
        await create_room(bot, msg.chat.id, msg.from_user, msg)


@dp.message(Command("kirish"))
async def cmd_join(msg: Message, command: CommandObject, bot: Bot):
    if not command.args:
        await msg.answer("Kodni yozing: /kirish ABC123")
        return
    if await private_only(msg.chat.type, msg.answer):
        await join_room(bot, command.args, msg.chat.id, msg.from_user, msg)


@dp.message(Command("sozlamalar"))
async def cmd_settings(msg: Message):
    await show(msg, store.get(msg.chat.id).render_settings())


@dp.message(Command("variantlar"))
async def cmd_presets(msg: Message):
    await show(msg, store.get(msg.chat.id).render_presets())


@dp.message(Command("qoidalar"))
async def cmd_help(msg: Message):
    await msg.answer(HELP, reply_markup=markup([[("◀️ Menyu", "m:main")]]))


@dp.message(Command("saqlash"))
async def cmd_save(msg: Message, command: CommandObject):
    s = store.get(msg.chat.id)
    try:
        s.save_custom(command.args or "")
    except GameError as err:
        await msg.answer(e(str(err)))
        return
    store.save(msg.chat.id)
    await msg.answer(f"⭐ Saqlandi: {e(s.rules.name)}. Endi uni 🎴 Variantlar ro'yxatidan tanlash mumkin.")


# ---------- tugmalar ----------
async def on_room_button(cb: CallbackQuery, bot: Bot, kind: str, arg: str):
    chat_id = cb.message.chat.id
    if kind == "r" and arg == "new":
        if await private_only(cb.message.chat.type, cb.message.answer):
            await create_room(bot, chat_id, cb.from_user, cb)
        return
    room = rooms.of(chat_id)
    if room is None:
        raise GameError("Xona topilmadi — u yopilgan. /start")
    if kind == "r" and arg == "leave":
        rooms.leave(chat_id)
        await close_room(bot, room, chat_id)
        await show(cb, main_screen(store.get(chat_id)))
        return
    if not room.full:
        raise GameError("Do'stingiz hali kirmadi")
    seat = room.seat_of(chat_id)
    if kind == "rc":
        room.toggle(seat, int(arg))
        msg = await show(cb, room.render(seat))
        if msg:
            room.msg_ids[seat] = msg.message_id
        return
    if kind == "ra":
        room.act(seat, arg)
    elif kind == "rg" and arg == "next":
        room.new_round()
    elif kind == "r" and arg == "again":
        if room.match and not room.match.over:
            raise GameError("O'yin hali tugamagan")
        room.start_match()
    else:
        return
    await sync(bot, room, seat, cb)


@dp.callback_query(F.data)
async def on_button(cb: CallbackQuery, bot: Bot):
    s = store.get(cb.message.chat.id)
    kind, _, arg = cb.data.partition(":")
    try:
        if kind in ("r", "rc", "ra", "rg"):
            await on_room_button(cb, bot, kind, arg)
        elif kind == "c":
            if not s.game:
                raise GameError("O'yin boshlanmagan")
            s.toggle(int(arg))
            await show(cb, s.render_game())
        elif kind == "a":
            if not s.game or s.game.phase == "over":
                raise GameError("Faol raund yo'q")
            {"go": s.act_go, "ann": s.act_announce, "swap": s.act_swap}[arg]()
            await show(cb, s.render_game())
        elif kind == "g":
            if arg == "new" or not s.match:
                s.new_match()
            elif arg == "next":
                if s.match.over:
                    s.new_match()
                elif s.game.phase == "over":
                    s.new_round()
            await show(cb, s.render_game())
        elif kind == "s" and arg in SETTINGS_BY_KEY:
            s.set_cycle(arg)
            store.save(cb.message.chat.id)
            await show(cb, s.render_settings())
        elif kind == "p" and arg in PRESETS:
            s.set_preset(arg)
            store.save(cb.message.chat.id)
            await cb.answer(f"Tanlandi: {s.rules.name}")
            await show(cb, main_screen(s))
            return
        elif kind == "u":
            s.set_custom(int(arg))
            store.save(cb.message.chat.id)
            await cb.answer(f"Tanlandi: {s.rules.name}")
            await show(cb, main_screen(s))
            return
        elif kind == "m":
            screen = {"main": lambda: main_screen(s), "set": s.render_settings, "pre": s.render_presets}.get(arg)
            if arg == "help":
                await cb.message.answer(HELP, reply_markup=markup([[("◀️ Menyu", "m:main")]]))
            elif screen:
                await show(cb, screen())
        await cb.answer()
    except GameError as err:
        await cb.answer(str(err), show_alert=True)


def load_env(path: str = os.path.join(os.path.dirname(__file__), "..", ".env")):
    """.env faylidagi KALIT=qiymat qatorlarini o'qiydi (muhitda bori ustun turadi)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def webhook_secret(token: str) -> tuple[str, str]:
    """Webhook yo'li va maxfiy kaliti tokendan hosil qilinadi (qayta ishga tushganda ham bir xil)."""
    digest = hashlib.sha256(("bura-webhook:" + token).encode()).hexdigest()
    return "/tg/" + digest[:20], digest[20:52]


def build_web_app(bot: Bot, token: str, webhook: bool = False) -> web.Application:
    """Web App serveri; webhook=True bo'lsa Telegram yangilanishlari ham shu serverga keladi."""
    app = create_app(store, rooms, token, bot_link=invite_link, on_room_event=room_event_handler(bot))
    if webhook:
        path, secret = webhook_secret(token)
        SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=secret).register(app, path=path)
        setup_application(app, dp, bot=bot)
    return app


async def main():
    logging.basicConfig(level=logging.INFO)
    load_env()
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("Token topilmadi: .env fayliga BOT_TOKEN=... yozing (namuna: .env.example)")
    global WEBAPP_URL, BOT_USERNAME
    public = (os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    use_webhook = public.startswith("https://") and os.environ.get("POLLING", "") != "1"
    WEBAPP_URL = os.environ.get("WEBAPP_URL", "").strip() or (public + "/" if public else "")
    if WEBAPP_URL and not WEBAPP_URL.startswith("https://"):
        log.warning("WEBAPP_URL https:// bilan boshlanishi kerak (Telegram talabi) — Web App tugmalari o'chirildi")
        WEBAPP_URL = ""
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    BOT_USERNAME = (await bot.me()).username

    # Web App serveri (bot bilan bitta jarayonda)
    app = build_web_app(bot, token, webhook=use_webhook)
    runner = web.AppRunner(app)
    await runner.setup()
    # HOST/IP: alwaysdata kabi hostinglar tinglash manzilini IP o'zgaruvchisida beradi
    host = os.environ.get("HOST") or os.environ.get("IP") or "0.0.0.0"
    port = int(os.environ.get("PORT", "8080"))
    await web.TCPSite(runner, host, port).start()
    log.info("Web App serveri: http://%s:%s  (ommaviy manzil: %s)", host, port, WEBAPP_URL or "berilmagan")
    if WEBAPP_URL:
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="🃏 O'ynash", web_app=WebAppInfo(url=WEBAPP_URL)))

    await bot.set_my_commands([
        BotCommand(command="start", description="Bosh menyu"),
        BotCommand(command="yangi", description="Botga qarshi yangi o'yin"),
        BotCommand(command="dost", description="Do'st bilan o'ynash (havola olish)"),
        BotCommand(command="kirish", description="Do'stning xonasiga kod bilan kirish"),
        BotCommand(command="variantlar", description="Hududiy variantlar"),
        BotCommand(command="sozlamalar", description="Qoidalarni sozlash"),
        BotCommand(command="saqlash", description="Joriy qoidalarni nom bilan saqlash"),
        BotCommand(command="qoidalar", description="O'yin qoidalari"),
    ])
    try:
        if use_webhook:
            path, secret = webhook_secret(token)
            await bot.set_webhook(public + path, secret_token=secret,
                                  allowed_updates=dp.resolve_used_update_types())
            log.info("Webhook rejimi: Telegram xabarlarni %s ga yuboradi", public + "/tg/...")
            await asyncio.Event().wait()
        else:
            await bot.delete_webhook()          # avval webhook qo'yilgan bo'lsa, polling ishlashi uchun
            log.info("Polling rejimi")
            await dp.start_polling(bot)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())

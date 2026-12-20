"""Telegram handlerlarini soxta Telegram serveri bilan tekshirish (internet kerak emas)."""
import asyncio
import datetime
import random
import re
from itertools import combinations

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (AnswerCallbackQuery, DeleteMessage, EditMessageText, GetMe, SendMessage,
                             SetMyCommands)
from aiogram.types import CallbackQuery, Chat, Message, Update, User

NOW = datetime.datetime(2026, 1, 1)
ALLOWED_TAGS = {"b", "i", "u", "s", "code", "pre", "a", "strong", "em", "blockquote"}


def check_telegram_html(method, text):
    """Telegram HTML rejimidagi kabi tekshiradi: ruxsatsiz teg yoki yolg'iz < > & bo'lsa - xato."""
    from html.parser import HTMLParser
    from aiogram.exceptions import TelegramBadRequest

    if re.search(r"&(?![a-zA-Z]+;|#\d+;|#x[0-9a-fA-F]+;)", text):
        raise TelegramBadRequest(method, "Bad Request: can't parse entities: unescaped &")
    stray = []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag not in ALLOWED_TAGS:
                stray.append(tag)

    P().feed(text)
    if stray or re.search(r"<(?!/?[a-z]+[ >])", text):
        raise TelegramBadRequest(method, f"Bad Request: can't parse entities: unsupported tag {stray}")


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.n = 1000
        self.messages = {}            # chat_id -> oxirgi yuborilgan/tahrirlangan Message

    def _msg(self, chat_id, text, markup, message_id=None):
        if message_id is None:
            self.n += 1
            message_id = self.n
        m = Message(message_id=message_id, date=NOW, chat=Chat(id=chat_id, type="private"),
                    text=text, reply_markup=markup)
        self.messages[chat_id] = m
        return m

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="Bura", username="bura_test_bot")
        if isinstance(method, SendMessage):
            check_telegram_html(method, method.text)
            return self._msg(method.chat_id, method.text, method.reply_markup)
        if isinstance(method, EditMessageText):
            check_telegram_html(method, method.text)
            return self._msg(method.chat_id, method.text, method.reply_markup, method.message_id)
        if isinstance(method, (DeleteMessage, AnswerCallbackQuery, SetMyCommands)):
            return True
        raise AssertionError(f"kutilmagan so'rov: {type(method).__name__}")

    async def stream_content(self, *a, **k):
        raise NotImplementedError

    async def close(self):
        pass


def test_two_players_over_telegram(tmp_path, monkeypatch):
    monkeypatch.setenv("BURA_DATA", str(tmp_path / "s.json"))
    import importlib
    import bura.bot as botmod
    botmod = importlib.reload(botmod)
    fake = FakeSession()
    bot = Bot("123456:TEST-token", session=fake)
    users = {10: User(id=10, is_bot=False, first_name="Ali"), 20: User(id=20, is_bot=False, first_name="Vali")}
    uid = [0]

    async def text(chat, t):
        uid[0] += 1
        m = Message(message_id=uid[0], date=NOW, chat=Chat(id=chat, type="private"), from_user=users[chat], text=t)
        await botmod.dp.feed_update(bot, Update(update_id=uid[0], message=m))

    async def press(chat, data):
        uid[0] += 1
        cb = CallbackQuery(id=str(uid[0]), from_user=users[chat], chat_instance="x",
                           message=fake.messages[chat], data=data)
        await botmod.dp.feed_update(bot, Update(update_id=uid[0], callback_query=cb))

    async def scenario():
        await text(10, "/start")
        await press(10, "r:new")                              # Ali xona ochadi
        wait = fake.messages[10].text
        assert "t.me/bura_test_bot?start=join_" in wait
        code = wait.split("join_")[1][:6]
        await text(20, f"/start join_{code}")                 # Vali havola orqali kiradi
        room = botmod.rooms.of(10)
        assert room is botmod.rooms.of(20) and room.full
        rng = random.Random(1)
        rounds = 0
        for _ in range(3000):
            g = room.game
            if g.phase == "over":
                if room.match.over:
                    break
                rounds += 1
                await press(rng.choice([10, 20]), "rg:next")
                continue
            seat = g.turn
            chat = room.chats[seat]
            other = room.chats[1 - seat]
            # navbatdagi o'yinchining ekranida harakat tugmasi bor, raqibnikida yo'q
            kb = lambda c: [b.callback_data for row in fake.messages[c].reply_markup.inline_keyboard for b in row]
            assert "ra:go" in kb(chat) and "ra:go" not in kb(other)
            if g.phase == "lead":
                opts = g.legal_leads(seat)
            else:
                opts = [list(c) for c in combinations(g.hands[seat], len(g.table))]
            if g.r.forced_beat and g.phase == "cover":
                opts = [o for o in opts if g.covers(o, g.table)] or opts
            cards = rng.choice(opts)
            for c in cards:
                await press(chat, f"rc:{g.hands[seat].index(c)}")
            sends_before = sum(1 for m in fake.calls if isinstance(m, SendMessage) and m.chat_id == other)
            await press(chat, "ra:go")
            if room.game.phase != "over" and room.game.turn == 1 - seat:
                sends_after = sum(1 for m in fake.calls if isinstance(m, SendMessage) and m.chat_id == other)
                assert sends_after == sends_before + 1, "raqib navbati kelganda yangi xabar olishi kerak"
        assert room.match.over
        final = fake.messages[10].text + fake.messages[20].text
        assert "o'yinni yutdi" in final or "Siz o'yinni yutdingiz" in final
        await press(20, "r:again")                            # qayta o'ynash
        assert room.match.round_no == 1 and not room.match.over
        await press(20, "r:leave")                            # Vali chiqadi
        assert botmod.rooms.of(10) is None
        assert any(isinstance(m, SendMessage) and m.chat_id == 10 and "o'yindan chiqdi" in m.text
                   for m in fake.calls)
        return rounds

    rounds = asyncio.run(scenario())
    assert rounds >= 1


def test_bot_mode_over_telegram(tmp_path, monkeypatch):
    monkeypatch.setenv("BURA_DATA", str(tmp_path / "s.json"))
    import importlib
    import bura.bot as botmod
    botmod = importlib.reload(botmod)
    fake = FakeSession()
    bot = Bot("123456:TEST-token", session=fake)
    user = User(id=10, is_bot=False, first_name="Ali")

    async def press(data):
        cb = CallbackQuery(id="1", from_user=user, chat_instance="x", message=fake.messages[10], data=data)
        await botmod.dp.feed_update(bot, Update(update_id=1, callback_query=cb))

    async def scenario():
        m = Message(message_id=1, date=NOW, chat=Chat(id=10, type="private"), from_user=user, text="/start")
        await botmod.dp.feed_update(bot, Update(update_id=1, message=m))
        await press("p:qatiy")
        await press("g:new")
        s = botmod.store.get(10)
        rng = random.Random(4)
        for _ in range(2000):
            g = s.game
            if g.phase == "over":
                if s.match.over:
                    return
                await press("g:next")
                continue
            opts = g.legal_leads(0) if g.phase == "lead" else [
                list(c) for c in combinations(g.hands[0], len(g.table)) if not g.r.forced_beat
                or g.covers(list(c), g.table) or not g.can_beat(0)]
            for c in rng.choice(opts):
                await press(f"c:{g.hands[0].index(c)}")
            await press("a:go")
        raise AssertionError("tugamadi")

    asyncio.run(scenario())


def test_special_names_and_variant_names(tmp_path, monkeypatch):
    """Ismida yoki variant nomida <, >, & bo'lsa ham o'yin buzilmasligi kerak."""
    monkeypatch.setenv("BURA_DATA", str(tmp_path / "s.json"))
    import importlib
    import bura.bot as botmod
    botmod = importlib.reload(botmod)
    fake = FakeSession()
    bot = Bot("123456:TEST-token", session=fake)
    users = {10: User(id=10, is_bot=False, first_name="<Ali> & Co"),
             20: User(id=20, is_bot=False, first_name="Vali <3")}
    uid = [0]

    async def text(chat, t):
        uid[0] += 1
        m = Message(message_id=uid[0], date=NOW, chat=Chat(id=chat, type="private"), from_user=users[chat], text=t)
        await botmod.dp.feed_update(bot, Update(update_id=uid[0], message=m))

    async def press(chat, data):
        uid[0] += 1
        cb = CallbackQuery(id=str(uid[0]), from_user=users[chat], chat_instance="x",
                           message=fake.messages[chat], data=data)
        await botmod.dp.feed_update(bot, Update(update_id=uid[0], callback_query=cb))

    async def scenario():
        await text(10, "/saqlash Toshkent <eski> & yangi")
        await text(10, "/start")
        await press(10, "r:new")
        code = fake.messages[10].text.split("join_")[1][:6]
        await text(20, f"/start join_{code}")
        room = botmod.rooms.of(10)
        assert room is not None and room.full
        assert fake.messages[20].reply_markup is not None      # o'yin ekrani yetib keldi
        await press(20, "r:leave")
        assert any(isinstance(m, SendMessage) and m.chat_id == 10 and "chiqdi" in m.text for m in fake.calls)

    asyncio.run(scenario())


def test_webhook_mode(tmp_path, monkeypatch):
    """Render kabi hostingda: Telegram xabarni webhook orqali yuboradi, bot javob beradi."""
    monkeypatch.setenv("BURA_DATA", str(tmp_path / "s.json"))
    import importlib
    from aiohttp.test_utils import TestClient, TestServer
    import bura.bot as botmod
    botmod = importlib.reload(botmod)
    fake = FakeSession()
    token = "123456:TEST-token"
    bot = Bot(token, session=fake)
    path, secret = botmod.webhook_secret(token)
    update = {"update_id": 1, "message": {"message_id": 1, "date": 1767225600, "text": "/start",
              "chat": {"id": 10, "type": "private"}, "from": {"id": 10, "is_bot": False, "first_name": "Ali"},
              "entities": [{"type": "bot_command", "offset": 0, "length": 6}]}}

    async def scenario():
        client = TestClient(TestServer(botmod.build_web_app(bot, token, webhook=True)))
        async with client:
            bad = await client.post(path, json=update, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})
            assert bad.status == 401                                  # begona so'rov rad etiladi
            ok = await client.post(path, json=update, headers={"X-Telegram-Bot-Api-Secret-Token": secret})
            assert ok.status == 200
            for _ in range(50):                                       # xabar fonda qayta ishlanadi
                if any(isinstance(m, SendMessage) and m.chat_id == 10 for m in fake.calls):
                    break
                await asyncio.sleep(0.05)
            assert any(isinstance(m, SendMessage) and m.chat_id == 10 and "Bura" in m.text for m in fake.calls)
            page = await client.get("/")                              # Web App sahifasi ham shu serverda
            assert page.status == 200

    asyncio.run(scenario())

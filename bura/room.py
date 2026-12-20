"""Ikki odam rejimi: xona, taklif kodi, navbat. Telegramga bog'liq emas."""
from __future__ import annotations

import html
import random
import string
from dataclasses import dataclass, field

from .engine import GameError
from .match import Match
from .rules import Rules, describe
from .view import Button, do_action, parse_cards, render_table, result_line, table_state

STOP: Button = ("🚪 O'yindan chiqish", "r:leave")
# Xona kodi: bir-biriga o'xshash belgilarsiz (O/0, I/1/L), qo'lda yozganda adashmaslik uchun
CODE_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1L")


@dataclass
class Room:
    code: str
    rules: Rules
    chats: list[int | None]                      # [xona egasi, mehmon]
    names: list[str]
    match: Match | None = None
    selected: list[set[int]] = field(default_factory=lambda: [set(), set()])
    log: list[list[str]] = field(default_factory=list)   # har yozuv: [0-o'rin matni, 1-o'rin matni]
    msg_ids: list[int | None] = field(default_factory=lambda: [None, None])
    rng: random.Random = field(default_factory=random.Random)
    web: bool = False                            # Web App'da ochilgan xona
    version: int = 0                             # har o'zgarishda oshadi (sahifa yangilanishi uchun)
    last_seen: list[float] = field(default_factory=lambda: [0.0, 0.0])
    notify_ids: list[int | None] = field(default_factory=lambda: [None, None])

    @property
    def full(self) -> bool:
        return self.chats[1] is not None

    @property
    def game(self):
        return self.match.game if self.match else None

    def seat_of(self, chat_id: int) -> int:
        return self.chats.index(chat_id)

    def other_chat(self, chat_id: int) -> int | None:
        return self.chats[1 - self.seat_of(chat_id)]

    # ---------- o'yin ----------
    def start_match(self):
        self.match = Match(self.rules.copy())
        self.match.next_leader = self.rng.randint(0, 1)
        self.log = []
        self.new_round()

    def new_round(self):
        if self.match.over:
            raise GameError("O'yin tugagan — \"Qayta o'ynash\" ni bosing")
        if self.game and self.game.phase != "over":
            return                                    # ikkinchi o'yinchi ham bosgan bo'lsa
        self.selected = [set(), set()]
        g = self.match.new_round(self.rng)
        head = f"— {self.match.round_no}-raund. Kozir: {g.trump}"
        self._push([f"{head} (siz boshlaysiz)" if g.turn == s else f"{head} ({self.names[g.turn]} boshlaydi)"
                    for s in (0, 1)])
        self._after()

    def toggle(self, seat: int, i: int):
        g = self.game
        if g and g.phase != "over" and 0 <= i < len(g.hands[seat]):
            self.selected[seat] ^= {i}

    def act(self, seat: int, kind: str, ids=None):
        """ids berilsa (Web App) - shu kartalar, aks holda chatda tanlanganlari."""
        g = self.game
        if not g or g.phase == "over":
            raise GameError("Faol raund yo'q")
        h = g.hands[seat]
        if ids is not None:
            cards = parse_cards(g, seat, ids)
        else:
            cards = [h[i] for i in sorted(self.selected[seat]) if i < len(h)]
        mine, theirs = do_action(g, seat, kind, cards)
        theirs = theirs.replace("{who}", self.names[seat])
        self._push([mine, theirs] if seat == 0 else [theirs, mine])
        self.selected[seat].clear()
        self._after()

    def _after(self):
        g = self.game
        if g.phase == "over" and not getattr(g, "_applied", False):
            g._applied = True
            pen = self.match.apply(g.result)
            self._push([result_line(self.match, s, pen, self.names[1 - s]) for s in (0, 1)])

    def _push(self, entry: list[str]):
        self.version += 1
        self.log.append(entry)
        self.log = self.log[-7:]

    def needs_attention(self, seat: int) -> bool:
        """Bu o'yinchiga yangi xabar (bildirishnoma) yuborish kerakmi."""
        g = self.game
        return g is not None and (g.phase == "over" or g.turn == seat)

    def web_state(self, seat: int) -> dict | None:
        if not self.match:
            return None
        return table_state(self.match, seat, [e[seat] for e in self.log], self.names[1 - seat])

    # ---------- ekranlar ----------
    def render(self, seat: int) -> tuple[str, list[list[Button]]]:
        return render_table(self.match, seat, self.selected[seat], [e[seat] for e in self.log],
                            self.names[1 - seat], prefix="r", stop=STOP,
                            over_buttons=[[("🔁 Qayta o'ynash", "r:again"), ("◀️ Menyu", "m:main")]])

    def render_waiting(self, link: str) -> tuple[str, list[list[Button]]]:
        text = ("👥 <b>Xona ochildi</b>\n\n"
                f"Do'stingizga shu havolani yuboring:\n{html.escape(link)}\n\n"
                f"yoki u botga <code>/kirish {self.code}</code> deb yozsin.\n"
                "U kirishi bilan o'yin boshlanadi.\n\n" + html.escape(describe(self.rules)))
        share = "https://t.me/share/url?url=" + link + "&text=Bura%20o%27ynaymizmi%3F"
        return text, [[("📨 Do'stga yuborish", "url:" + share)], [("❌ Bekor qilish", "r:leave")]]


class RoomManager:
    def __init__(self, rng: random.Random | None = None):
        self.rooms: dict[str, Room] = {}
        self.by_chat: dict[int, str] = {}
        self.rng = rng or random.Random()

    def of(self, chat_id: int) -> Room | None:
        code = self.by_chat.get(chat_id)
        return self.rooms.get(code) if code else None

    def create(self, chat_id: int, name: str, rules: Rules, web: bool = False) -> tuple[Room, Room | None]:
        """Yangi xona. Ikkinchi qiymat — shu o'yinchi tashlab chiqqan eski xona (raqibga xabar berish uchun)."""
        old = self.leave(chat_id)
        while True:
            code = "".join(self.rng.choices(CODE_ALPHABET, k=6))
            if code not in self.rooms:
                break
        room = Room(code, rules.copy(), [chat_id, None], [name, "?"], rng=random.Random(self.rng.random()), web=web)
        self.rooms[code] = room
        self.by_chat[chat_id] = code
        return room, old

    def join(self, code: str, chat_id: int, name: str) -> tuple[Room, Room | None]:
        code = "".join(c for c in code.upper() if c.isalnum())
        room = self.rooms.get(code)
        if room is None:
            raise GameError("Bunday xona topilmadi (yoki yopilgan)")
        if room.chats[0] == chat_id:
            raise GameError("Bu o'zingiz ochgan xona — havolani do'stingizga yuboring")
        if room.full:
            raise GameError("Bu xonada allaqachon ikki o'yinchi bor")
        old = self.leave(chat_id)
        room.chats[1] = chat_id
        room.names[1] = name
        self.by_chat[chat_id] = code
        room.start_match()
        return room, old

    def leave(self, chat_id: int) -> Room | None:
        """O'yinchi xonadan chiqadi, xona yopiladi. Yopilgan xonani qaytaradi."""
        code = self.by_chat.pop(chat_id, None)
        room = self.rooms.pop(code, None) if code else None
        if room:
            for c in room.chats:
                self.by_chat.pop(c, None)
        return room

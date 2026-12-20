"""Chat sessiyasi va ekran (matn + tugmalar). Telegramga bog'liq emas - test qilish oson."""
from __future__ import annotations

import html
import json
import os
import random
from dataclasses import dataclass, field

from .ai import bot_step
from .engine import GameError
from .match import Match
from .rules import PRESETS, SETTINGS, Rules, cycle_setting, describe, preset

from .view import Button, do_action, parse_cards, render_table, result_line, table_state

HUMAN, BOT = 0, 1


@dataclass
class Session:
    rules: Rules = field(default_factory=Rules)
    custom: dict[str, dict] = field(default_factory=dict)
    match: Match | None = None
    selected: set[int] = field(default_factory=set)
    log: list[str] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)

    # ---------- o'yin boshqaruvi ----------
    def new_match(self):
        self.match = Match(self.rules.copy())
        self.match.next_leader = self.rng.randint(0, 1)
        self.log = []
        self.new_round()

    def new_round(self):
        self.selected.clear()
        g = self.match.new_round(self.rng)
        who = "siz boshlaysiz" if g.turn == HUMAN else "bot boshlaydi"
        self.log.append(f"— {self.match.round_no}-raund. Kozir: {g.trump} ({who})")
        self.advance()

    @property
    def game(self):
        return self.match.game if self.match else None

    def toggle(self, i: int):
        g = self.game
        if g and g.phase != "over" and 0 <= i < len(g.hands[HUMAN]):
            self.selected ^= {i}

    def _picked(self):
        h = self.game.hands[HUMAN]
        return [h[i] for i in sorted(self.selected) if i < len(h)]

    def _act(self, kind: str, cards=()):
        mine, _ = do_action(self.game, HUMAN, kind, cards)
        self.selected.clear()
        self._push(mine)
        self.advance()

    def act_go(self):
        self._act("go", self._picked())

    def play(self, ids):
        """Web App: karta nomlari bilan yurish yoki javob berish."""
        g = self.game
        if not g or g.phase == "over":
            raise GameError("Faol raund yo'q")
        self._act("go", parse_cards(g, HUMAN, ids))

    def web_state(self) -> dict | None:
        if not self.match:
            return None
        return table_state(self.match, HUMAN, self.log, "Bot")

    def act_announce(self):
        self._act("ann")

    def act_swap(self):
        self._act("swap")

    def advance(self):
        g = self.game
        while g.phase != "over" and g.turn == BOT:
            self._push("🤖 Bot " + bot_step(g, BOT, self.rng))
        if g.phase == "over" and not getattr(g, "_applied", False):
            g._applied = True
            pen = self.match.apply(g.result)
            self._push(result_line(self.match, HUMAN, pen, "bot"))

    def _push(self, line: str):
        self.log.append(line)
        self.log = self.log[-7:]

    # ---------- sozlamalar ----------
    def set_cycle(self, key: str):
        self.rules = cycle_setting(self.rules, key)

    def set_preset(self, key: str):
        self.rules = preset(key)

    def save_custom(self, name: str):
        name = name.strip()[:30]
        if not name:
            raise GameError("Nom yozing: /saqlash Mening variantim")
        self.custom[name] = self.rules.copy(name="⭐ " + name).to_dict()
        self.rules = Rules.from_dict(self.custom[name])

    def custom_names(self):
        return sorted(self.custom)

    def set_custom(self, idx: int):
        names = self.custom_names()
        if 0 <= idx < len(names):
            self.rules = Rules.from_dict(self.custom[names[idx]])

    def to_json(self) -> dict:
        return {"rules": self.rules.to_dict(), "custom": self.custom}

    @classmethod
    def from_json(cls, d: dict) -> "Session":
        s = cls()
        try:
            s.rules = Rules.from_dict(d.get("rules", {}))
        except (TypeError, ValueError):
            s.rules = Rules()
        s.custom = d.get("custom", {})
        return s

    # ---------- ekranlar ----------
    def render_game(self) -> tuple[str, list[list[Button]]]:
        return render_table(self.match, HUMAN, self.selected, self.log, "🤖 Bot",
                            over_buttons=[[("🔄 Yangi o'yin", "g:new"), ("⚙️ Sozlamalar", "m:set")]])

    def render_settings(self) -> tuple[str, list[list[Button]]]:
        text = ("⚙️ <b>Sozlamalar</b>\nTugmani bosib qiymatni almashtiring. "
                "O'zgarishlar keyingi o'yindan kuchga kiradi.\n"
                "Variantni saqlash: <code>/saqlash Nom</code>\n\n" + html.escape(describe(self.rules)))
        kb = [[(f"{label}: {fmt(getattr(self.rules, key))}", f"s:{key}")] for key, label, _, fmt in SETTINGS]
        kb.append([("🎴 Tayyor variantlar", "m:pre"), ("◀️ Menyu", "m:main")])
        return text, kb

    def render_presets(self) -> tuple[str, list[list[Button]]]:
        text = "🎴 <b>Tayyor variantlar</b>\n\n" + "\n".join(
            f"• <b>{html.escape(v[1]['name'])}</b> — {html.escape(v[0])}" for v in PRESETS.values())
        kb = [[(v[1]["name"], f"p:{k}")] for k, v in PRESETS.items()]
        kb += [[(f"⭐ {n}", f"u:{i}")] for i, n in enumerate(self.custom_names())]
        kb.append([("⚙️ Sozlamalar", "m:set"), ("◀️ Menyu", "m:main")])
        return text, kb

    def render_main(self) -> tuple[str, list[list[Button]]]:
        text = ("🃏 <b>Bura</b> o'yini boti\n\n"
                "Bura turli hududlarda turlicha o'ynaladi — shuning uchun hamma qoidalar sozlanadi: "
                "koloda, qo'ldagi kartalar soni, yurish usuli, bura/molodka/moskva, \"Yetdi!\" e'loni, "
                "jarimalar...\n\n" + html.escape(describe(self.rules)))
        kb = [[("🤖 Botga qarshi", "g:new"), ("👥 Do'st bilan", "r:new")]]
        if self.game and self.game.phase != "over":
            kb.insert(0, [("↩️ O'yinni davom ettirish", "g:cont")])
        kb.append([("🎴 Variantlar", "m:pre"), ("⚙️ Sozlamalar", "m:set")])
        kb.append([("📖 Qoidalar", "m:help")])
        return text, kb


HELP = """📖 <b>Bura qoidalari (umumiy)</b>

• Har bir o'yinchiga 3 (yoki 4) ta karta beriladi, keyingi karta ochilib kozirni ko'rsatadi va kolodaning tagiga qo'yiladi.
• Kuch tartibi: 6 7 8 9 V D K 10 T (sozlamada 10 ni 9 dan keyin qo'yish mumkin).
• Ochkolar: T=11, 10=10, K=4, D=3, V=2, qolganlari 0. Jami 120.
• Yuruvchi 1 yoki bir necha karta tashlaydi. Raqib shuncha karta bilan javob beradi: har bir karta bir mastdagi kattaroq yoki kozir bilan urilishi kerak. Hammasini ura olmasa — kartalar yuruvchiga ketadi.
• Olgan o'yinchi birinchi bo'lib kolodadan to'ldiradi va keyingi yurishni qiladi.
• <b>Bura</b> — qo'ldagi hamma karta kozir. <b>Molodka</b> — hammasi bir mastdan. <b>Moskva</b> — hammasi tuz (yoki 10).
• G'alaba: oxirida ko'p ochko olgan yutadi, yoki "31" variantida kerakli ochkoni to'plab "Yetdi!" deb e'lon qiladi (xato e'lon - yutqazish).
• Yutqazgan jarima oladi; chegaraga yetgan o'yinni yutqazadi.

Bularning hammasini ⚙️ Sozlamalar'da o'zingizning hududingizdagidek qilib o'zgartiring.
👥 <b>Do'st bilan o'ynash</b>: bosh menyuda "👥 Do'st bilan" ni bosing — bot havola beradi. Do'stingiz havolani ochsa (yoki <code>/kirish KOD</code> yozsa), o'yin boshlanadi. Har kim o'z kartalarini faqat o'zi bilan botning shaxsiy chatida ko'radi. Qoidalar xona ochgan o'yinchining sozlamalaridan olinadi.

Buyruqlar: /yangi /dost /kirish KOD /sozlamalar /variantlar /saqlash Nom /qoidalar"""


class Store:
    """Chat sozlamalarini JSON faylda saqlaydi."""

    def __init__(self, path: str):
        self.path = path
        self.sessions: dict[int, Session] = {}
        self._raw: dict[str, dict] = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self._raw = json.load(f)

    def get(self, chat_id: int) -> Session:
        if chat_id not in self.sessions:
            self.sessions[chat_id] = Session.from_json(self._raw.get(str(chat_id), {}))
        return self.sessions[chat_id]

    def save(self, chat_id: int):
        self._raw[str(chat_id)] = self.get(chat_id).to_json()
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._raw, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

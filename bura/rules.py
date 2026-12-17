"""O'yin qoidalari: har bir hududdagi farqlar shu yerda sozlanadi.

Bura turli joylarda turlicha o'ynaladi: karta soni, qo'lga nechta karta berilishi,
nechta karta bilan yurish mumkinligi, "bura", "molodka", "moskva" kombinatsiyalari,
g'alaba sharti (sanash yoki "yetdi!" deb e'lon qilish), jarima ochkolari va hokazo.
Har bir farq alohida parametr - istalgan variantni yig'ib olish mumkin.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

from .cards import DEFAULT_VALUES


@dataclass
class Rules:
    name: str = "Klassik"
    deck_size: int = 36            # 36 yoki 32 (oltiliklarsiz)
    hand_size: int = 3             # qo'ldagi karta: 3 yoki 4
    ten_high: bool = True          # 10 korol va tuz orasida (True) yoki 9 dan keyin (False)
    win_mode: str = "count"        # count - oxirida sanash; announce - "yetdi!" deb e'lon qilish
    target: int = 31               # announce rejimida g'alaba uchun kerakli ochko
    lead_mode: str = "same_suit"   # same_suit | any | single_or_combo
    bura: str = "instant"          # instant - darhol yutish; lead - oddiy kuchli yurish; off
    molodka: bool = True           # bir mastdagi to'liq qo'l bilan yurish (single_or_combo rejimida)
    moskva: str = "off"            # off | T | 10 - qo'ldagi hamma karta tuz (yoki 10) bo'lsa, aralash mast bilan yurish
    forced_beat: bool = False      # ura olsa, urishga majbur
    trump_swap: bool = False       # eng kichik kozir bilan ochiq kozirni almashtirish
    show_points: bool = True       # ochkolarni ekranda ko'rsatish
    match_mode: str = "penalty"    # penalty - jarima ochkolari; wins - raund g'alabalari
    penalty_limit: int = 12        # shuncha jarima yig'gan yutqazadi
    wins_to: int = 3               # shuncha raund yutgan g'olib
    low_threshold: int = 31        # yutqazuvchi shundan kam olsa - katta jarima
    pen_normal: int = 2
    pen_low: int = 4
    pen_zero: int = 6              # birorta ham olmagan bo'lsa
    pen_bura: int = 6              # bura bilan yutqazganda
    pen_wrong: int = 6             # noto'g'ri "yetdi!" uchun
    card_values: dict = field(default_factory=lambda: dict(DEFAULT_VALUES))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Rules":
        names = {f.name for f in fields(cls)}
        r = cls(**{k: v for k, v in data.items() if k in names})
        r.validate()
        return r

    def copy(self, **changes) -> "Rules":
        d = self.to_dict()
        d.update(changes)
        return Rules.from_dict(d)

    def validate(self) -> None:
        if self.deck_size not in (32, 36):
            raise ValueError("deck_size 32 yoki 36 bo'lishi kerak")
        if self.hand_size not in (3, 4):
            raise ValueError("hand_size 3 yoki 4 bo'lishi kerak")
        if self.win_mode not in ("count", "announce"):
            raise ValueError("win_mode: count | announce")
        if self.lead_mode not in ("same_suit", "any", "single_or_combo"):
            raise ValueError("lead_mode: same_suit | any | single_or_combo")
        if self.bura not in ("instant", "lead", "off"):
            raise ValueError("bura: instant | lead | off")
        if self.moskva not in ("off", "T", "10"):
            raise ValueError("moskva: off | T | 10")
        if self.match_mode not in ("penalty", "wins"):
            raise ValueError("match_mode: penalty | wins")


# --- Sozlamalar menyusi uchun tavsif: (kalit, nomi, tanlovlar, ko'rinishi) ---
def _yn(v):
    return "ha" if v else "yo'q"


SETTINGS = [
    ("deck_size", "Koloda", [36, 32], lambda v: f"{v} karta"),
    ("hand_size", "Qo'lda", [3, 4], lambda v: f"{v} karta"),
    ("ten_high", "10 ning o'rni", [True, False], lambda v: "K va T orasida" if v else "9 dan keyin"),
    ("win_mode", "G'alaba", ["count", "announce"],
     lambda v: "oxirida sanash" if v == "count" else "\"Yetdi!\" e'loni"),
    ("target", "E'lon uchun ochko", [31, 61, 71], str),
    ("lead_mode", "Yurish", ["same_suit", "any", "single_or_combo"],
     lambda v: {"same_suit": "bir mastdan 1-N ta", "any": "istalgan N ta",
                "single_or_combo": "1 ta yoki kombinatsiya"}[v]),
    ("bura", "Bura (hammasi kozir)", ["instant", "lead", "off"],
     lambda v: {"instant": "darhol yutadi", "lead": "oddiy yurish", "off": "yo'q"}[v]),
    ("molodka", "Molodka", [True, False], _yn),
    ("moskva", "Moskva", ["off", "T", "10"],
     lambda v: {"off": "yo'q", "T": "hammasi tuz", "10": "hammasi o'nlik"}[v]),
    ("forced_beat", "Urishga majbur", [False, True], _yn),
    ("trump_swap", "Kozir almashtirish", [False, True], _yn),
    ("show_points", "Ochkoni ko'rsatish", [True, False], _yn),
    ("match_mode", "O'yin hisobi", ["penalty", "wins"],
     lambda v: "jarima ochkolari" if v == "penalty" else "raund g'alabalari"),
    ("penalty_limit", "Jarima chegarasi", [6, 12, 21, 31], str),
    ("wins_to", "G'alabalar soni", [1, 3, 5, 7], str),
    ("pen_normal", "Jarima: oddiy", [1, 2, 3], str),
    ("pen_low", "Jarima: 31 dan kam", [2, 3, 4, 6], str),
    ("pen_zero", "Jarima: quruq", [3, 4, 6, 12], str),
    ("pen_bura", "Jarima: bura", [3, 4, 6, 12], str),
    ("pen_wrong", "Jarima: xato e'lon", [3, 4, 6, 12], str),
]
SETTINGS_BY_KEY = {s[0]: s for s in SETTINGS}


def cycle_setting(rules: Rules, key: str) -> Rules:
    _, _, choices, _ = SETTINGS_BY_KEY[key]
    cur = getattr(rules, key)
    nxt = choices[(choices.index(cur) + 1) % len(choices)] if cur in choices else choices[0]
    return rules.copy(**{key: nxt, "name": "Maxsus" if not rules.name.startswith("⭐") else rules.name})


def describe(rules: Rules) -> str:
    lines = [f"Variant: {rules.name}"]
    for key, label, _, fmt in SETTINGS:
        if key == "target" and rules.win_mode != "announce":
            continue
        if key == "penalty_limit" and rules.match_mode != "penalty":
            continue
        if key == "wins_to" and rules.match_mode != "wins":
            continue
        if key.startswith("pen_") and rules.match_mode != "penalty":
            continue
        if key == "molodka" and rules.lead_mode != "single_or_combo":
            continue
        lines.append(f"• {label}: {fmt(getattr(rules, key))}")
    return "\n".join(lines)


# --- Tayyor variantlar ---
PRESETS: dict[str, tuple[str, dict]] = {
    "klassik": ("Klassik: 36 karta, 3 tadan, bir mastdan yurish, oxirida sanash, bura darhol yutadi",
                {"name": "Klassik"}),
    "elon31": ("\"31\": ochkolar ko'rinmaydi, 31 to'plagan \"Yetdi!\" deb e'lon qiladi, xato e'lon - jarima",
               {"name": "31 (e'lon)", "win_mode": "announce", "target": 31, "show_points": False}),
    "tort": ("To'rt kartali: qo'lda 4 karta, bura = 4 kozir",
             {"name": "To'rt kartali", "hand_size": 4}),
    "k32": ("32 kartali (oltiliklarsiz)",
            {"name": "32 kartali", "deck_size": 32}),
    "qatiy": ("Qat'iy: 1 tadan yurish yoki kombinatsiya (bura/molodka/moskva), ura olsa urishga majbur",
              {"name": "Qat'iy", "lead_mode": "single_or_combo", "moskva": "T", "forced_beat": True,
               "trump_swap": True}),
    "erkin": ("Erkin: istalgan kartalar bilan yurish, bura oddiy yurish",
              {"name": "Erkin", "lead_mode": "any", "bura": "lead"}),
    "tez": ("Tez o'yin: bitta raund", {"name": "Tez", "match_mode": "wins", "wins_to": 1}),
}


def preset(key: str) -> Rules:
    return Rules().copy(**PRESETS[key][1])

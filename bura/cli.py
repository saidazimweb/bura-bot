"""Terminalda botga qarshi o'ynash (Telegramsiz sinash uchun).

    python -m bura.cli            # klassik
    python -m bura.cli elon31     # tayyor variant nomi
"""
from __future__ import annotations

import re
import sys

from .engine import GameError
from .rules import PRESETS, preset
from .session import HUMAN, Session


def strip(html_text: str) -> str:
    return re.sub(r"<[^>]+>", "", html_text).replace("&quot;", '"').replace("&#x27;", "'").replace("&amp;", "&")


def main():
    key = sys.argv[1] if len(sys.argv) > 1 else "klassik"
    if key not in PRESETS:
        sys.exit("Variantlar: " + ", ".join(PRESETS))
    s = Session(rules=preset(key))
    s.new_match()
    while True:
        text, _ = s.render_game()
        print("\n" + strip(text))
        g = s.game
        if g.phase == "over":
            if s.match.over:
                return
            input("Enter - keyingi raund ")
            s.new_round()
            continue
        print("Qo'lingiz:", "  ".join(f"[{i + 1}] {c}" for i, c in enumerate(g.hands[HUMAN])))
        extra = []
        if g.phase == "lead" and g.r.win_mode == "announce":
            extra.append("e = \"Yetdi!\"")
        if g.phase == "lead" and g.swap_card(HUMAN):
            extra.append("s = kozir almashtirish")
        cmd = input("Karta raqamlari (masalan: 1 3)" + (", " + ", ".join(extra) if extra else "") + ", q = chiqish: ").strip()
        try:
            if cmd == "q":
                return
            if cmd == "e":
                s.act_announce()
            elif cmd == "s":
                s.act_swap()
            else:
                s.selected = {int(x) - 1 for x in cmd.split()}
                s.act_go()
        except (GameError, ValueError) as e:
            s.selected.clear()
            print("⚠️", e)


if __name__ == "__main__":
    main()

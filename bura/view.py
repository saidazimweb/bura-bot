"""Stol ekrani va harakatlar — botga qarshi va ikki odam rejimi uchun umumiy."""
from __future__ import annotations

import html

from .cards import SUIT_NAMES
from .engine import GameError
from .match import REASONS, Match

Button = tuple[str, str]          # (yozuv, callback_data)


def cards_str(cards) -> str:
    return " ".join(map(str, cards))


def do_action(g, seat: int, kind: str, cards=()) -> tuple[str, str]:
    """Harakatni bajaradi. Qaytaradi: (o'yinchining o'ziga matn, raqibga matn).
    Raqib matnidagi {who} o'rniga harakat qilganning nomi qo'yiladi."""
    if kind == "go":
        cards = list(cards)
        if g.phase == "lead" and g.turn == seat:
            g.lead(seat, cards)
            combo = g.combo(cards)
            tag = f" ({combo})" if combo else ""
            return f"👤 Siz yurdingiz: {cards_str(cards)}{tag}", f"🧑 {{who}} yurdi: {cards_str(cards)}{tag}"
        if g.phase == "cover" and g.turn == seat:
            lead = list(g.table)
            t = g.cover(seat, cards)
            if t.beaten:
                return (f"👤 Siz {cards_str(lead)} ni {cards_str(cards)} bilan urdingiz ✅",
                        f"🧑 {{who}} {cards_str(lead)} ni {cards_str(cards)} bilan urdi")
            return (f"👤 Ura olmadingiz — {cards_str(lead + cards)} raqibga ketdi",
                    f"🧑 {{who}} ura olmadi — {cards_str(lead)} va {len(cards)} ta karta sizga ✅")
        raise GameError("Hozir navbat sizda emas")
    if kind == "ann":
        g.announce(seat)
        return "👤 Siz: \"Yetdi!\"", "🧑 {who}: \"Yetdi!\""
    if kind == "swap":
        up = g.swap_trump(seat)
        return f"👤 Kozirni almashtirdingiz, {up} oldingiz", f"🧑 {{who}} kozirni almashtirib {up} ni oldi"
    raise GameError("Noma'lum harakat")


def result_line(m: Match, seat: int, pen: int, opp: str) -> str:
    """Raund natijasi `seat` o'yinchi nuqtai nazaridan."""
    res = m.game.result
    if res.winner is None:
        who = "Durang"
    elif res.winner == seat:
        who = "Siz yutdingiz 🎉"
    else:
        who = f"{opp} yutdi"
    tail = f". Jarima: +{pen}" if pen and m.rules.match_mode == "penalty" else ""
    return (f"🏁 {who} — {REASONS[res.reason]}. Ochkolar: siz {res.points[seat]}, "
            f"{opp} {res.points[1 - seat]}{tail}")


def render_table(m: Match, seat: int, selected: set[int], log: list[str], opp: str,
                 prefix: str = "", stop: Button = ("⏹ To'xtatish", "m:main"),
                 over_buttons: list[list[Button]] | None = None) -> tuple[str, list[list[Button]]]:
    """`seat` o'yinchi ko'radigan ekran. prefix: tugma kodlari oldidan qo'shimcha (xona uchun 'r')."""
    g, r, e = m.game, m.rules, html.escape
    other = 1 - seat
    lines = [f"🃏 <b>Bura</b> — {m.round_no}-raund · <i>{e(r.name)}</i>"]
    fu = f" (ochiq: {g.face_up})" if g.face_up else ""
    lines.append(f"Kozir: <b>{g.trump}</b> {SUIT_NAMES[g.trump]}{fu} · Kolodada: {len(g.deck)}")
    if r.match_mode == "penalty":
        lines.append(f"Jarima: siz {m.penalties[seat]} — {e(opp)} {m.penalties[other]} (chegara {r.penalty_limit})")
    else:
        lines.append(f"G'alabalar: siz {m.wins[seat]} — {e(opp)} {m.wins[other]} ({r.wins_to} gacha)")
    if r.show_points or g.phase == "over":
        lines.append(f"Ochko: siz <b>{g.points(seat)}</b> — {e(opp)} {g.points(other)}")
    else:
        lines.append(f"Olgan kartalaringiz: {len(g.taken[seat])} ta (ochkoni o'zingiz sanang 😉)")
    lines.append(f"{e(opp)} qo'lida: {len(g.hands[other])} ta karta")
    lines.append("")
    lines += [e(x) for x in log]
    lines.append("")
    kb: list[list[Button]] = []
    if g.phase == "over":
        if m.over:
            lines.append("🏆 <b>" + ("Siz o'yinni yutdingiz!" if m.winner == seat else f"{e(opp)} o'yinni yutdi.") + "</b>")
            kb += over_buttons or []
        else:
            kb.append([("▶️ Keyingi raund", f"{prefix}g:next")])
            kb.append([stop])
        return "\n".join(lines), kb
    my_turn = g.turn == seat
    if g.phase == "cover":
        lines.append(f"Stolda: <b>{cards_str(g.table)}</b>")
        if my_turn:
            lines.append(f"👉 {len(g.table)} ta karta tanlab javob bering (urolmasangiz — tashlab berasiz)")
    elif my_turn:
        hint = {"same_suit": "bir mastdan 1 yoki bir necha karta",
                "any": "istalgan 1 yoki bir necha karta",
                "single_or_combo": "1 ta karta yoki kombinatsiya"}[r.lead_mode]
        lines.append(f"👉 Sizning yurishingiz: {hint} tanlang")
    if not my_turn:
        lines.append(f"⏳ {e(opp)} navbati — kuting...")
    row = [(("✅" if i in selected else "") + str(c), f"{prefix}c:{i}") for i, c in enumerate(g.hands[seat])]
    if row:
        kb.append(row)
    if my_turn:
        actions = [("🛡 Javob berish" if g.phase == "cover" else "🎯 Yurish", f"{prefix}a:go")]
        if g.phase == "lead" and r.win_mode == "announce":
            actions.append(("📢 Yetdi!", f"{prefix}a:ann"))
        if g.phase == "lead" and g.swap_card(seat):
            actions.append(("🔁 Kozir almashtir", f"{prefix}a:swap"))
        kb.append(actions)
    kb.append([stop])
    return "\n".join(lines), kb


# ---------- Web App uchun: o'yin holati JSON ko'rinishida ----------
def card_json(g, c) -> dict:
    return {"id": str(c), "r": c.rank, "s": c.suit, "red": c.suit in ("♥", "♦"), "trump": c.suit == g.trump}


def parse_cards(g, seat: int, ids) -> list:
    """Sahifadan kelgan karta nomlari ("10♥") -> o'yinchi qo'lidagi kartalar."""
    if not isinstance(ids, list) or len(ids) > 8:
        raise GameError("Kartalar noto'g'ri yuborildi")
    by_id = {str(c): c for c in g.hands[seat]}
    try:
        return [by_id[i] for i in ids]
    except (KeyError, TypeError):
        raise GameError("Bu kartalar qo'lingizda yo'q") from None


LEAD_HINTS = {"same_suit": "bir mastdan 1 yoki bir necha karta",
              "any": "istalgan 1 yoki bir necha karta",
              "single_or_combo": "1 ta karta yoki kombinatsiya"}


def table_state(m: Match, seat: int, log: list[str], opp: str) -> dict:
    """`seat` o'yinchi ko'radigan hamma narsa (raqib kartalari va kolodaning ichi yo'q)."""
    g, r = m.game, m.rules
    other = 1 - seat
    cj = lambda c: card_json(g, c)  # noqa: E731
    st = {
        "round": m.round_no, "variant": r.name, "opp": {"name": opp, "cards": len(g.hands[other])},
        "trump": {"suit": g.trump, "name": SUIT_NAMES[g.trump], "red": g.trump in ("♥", "♦")},
        "face_up": cj(g.face_up) if g.face_up else None, "deck": len(g.deck),
        "score": {"mode": r.match_mode, "me": (m.penalties if r.match_mode == "penalty" else m.wins)[seat],
                  "opp": (m.penalties if r.match_mode == "penalty" else m.wins)[other],
                  "limit": r.penalty_limit if r.match_mode == "penalty" else r.wins_to},
        "points": {"me": g.points(seat), "opp": g.points(other)} if (r.show_points or g.phase == "over") else None,
        "taken": len(g.taken[seat]),
        "hand": [cj(c) for c in g.hands[seat]],
        "table": [cj(c) for c in g.table],
        "last_trick": None, "phase": g.phase, "my_turn": g.phase != "over" and g.turn == seat,
        "need": len(g.table) if g.phase == "cover" else None,
        "hint": LEAD_HINTS[r.lead_mode], "can_announce": False, "can_swap": None,
        "log": log, "result": None, "match_over": m.over,
        "match_won": m.over and m.winner == seat,
    }
    if g.tricks:
        t = g.tricks[-1]
        st["last_trick"] = {"lead": [cj(c) for c in t.lead], "cover": [cj(c) for c in t.cover],
                            "beaten": t.beaten, "mine": t.winner == seat, "i_led": t.leader == seat}
    if st["my_turn"] and g.phase == "lead":
        st["can_announce"] = r.win_mode == "announce"
        sw = g.swap_card(seat)
        st["can_swap"] = cj(sw) if sw else None
    if g.phase == "over" and g.result:
        res = g.result
        st["result"] = {"winner": "draw" if res.winner is None else ("me" if res.winner == seat else "opp"),
                        "reason": REASONS[res.reason], "points": {"me": res.points[seat], "opp": res.points[other]}}
    return st

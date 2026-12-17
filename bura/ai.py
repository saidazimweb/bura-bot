"""Bot o'yinchi: Monte-Karlo baholash + evristika. Raqib kartalarini ko'rmaydi."""
from __future__ import annotations

import random
from itertools import combinations

from .cards import Card, make_deck
from .engine import Game


def unknown_cards(g: Game, p: int) -> list[Card]:
    """p o'yinchi uchun noma'lum kartalar: raqib qo'li + kolodaning yopiq qismi."""
    known = set(g.hands[p]) | set(g.taken[0]) | set(g.taken[1]) | set(g.table)
    if g.face_up:
        known.add(g.face_up)
    return [c for c in make_deck(g.r.deck_size) if c not in known]


def keep_value(g: Game, c: Card) -> float:
    """Kartani qo'lda saqlab qolishning taxminiy qiymati."""
    s = g.strength[c.rank]
    v = g.value(c)
    w = 1.0 if g.deck else 0.5
    if g.is_trump(c):
        return w * (3 + s * 0.6 + v * 0.3)
    return w * (v * 0.3 + s * 0.15)


def best_cover(g: Game, hand: list[Card], lead: list[Card], my_points: int = 0) -> tuple[list[Card], float]:
    """Berilgan qo'l uchun eng yaxshi javob va uning bahosi (javob beruvchi nuqtai nazaridan)."""
    k = len(lead)
    lead_pts = sum(g.value(c) for c in lead)
    options = []
    for cs in combinations(hand, k):
        cs = list(cs)
        pts = lead_pts + sum(g.value(c) for c in cs)
        keep = sum(keep_value(g, c) for c in cs)
        if g.covers(cs, lead):
            score = pts - keep + 1.0          # +1: keyingi yurish huquqi
            if g.r.win_mode == "announce" and my_points + pts >= g.r.target:
                score += 30
            options.append((score, True, cs))
        else:
            options.append((-pts - keep, False, cs))
    if g.r.forced_beat and any(o[1] for o in options):
        options = [o for o in options if o[1]]
    score, _, cs = max(options, key=lambda o: o[0])
    return cs, score


def choose_cover(g: Game, p: int) -> list[Card]:
    cs, _ = best_cover(g, g.hands[p], g.table, g.points(p))
    return cs


def choose_lead_action(g: Game, p: int, samples: int = 40, rng: random.Random | None = None):
    """('announce',) | ('swap',) | ('lead', cards)"""
    rng = rng or random.Random()
    if g.r.win_mode == "announce" and g.points(p) >= g.r.target:
        return ("announce",)
    if g.swap_card(p) is not None:
        return ("swap",)
    opp = 1 - p
    pool = unknown_cards(g, p)
    n = min(len(g.hands[opp]), len(pool))
    if not g.deck:                               # koloda tugadi - raqib qo'li aniq
        hands = [pool[:n]]
    else:
        hands = [rng.sample(pool, n) for _ in range(samples)]
    best, best_score = None, float("-inf")
    for cand in g.legal_leads(p):
        cand_pts = sum(g.value(c) for c in cand)
        cand_keep = sum(keep_value(g, c) for c in cand)
        total = 0.0
        for oh in hands:
            if len(oh) < len(cand):
                total += cand_pts                # raqib javob bera olmaydi (amalda bo'lmaydi)
                continue
            resp, _ = best_cover(g, oh, cand, g.points(opp))
            resp_pts = sum(g.value(c) for c in resp)
            resp_keep = sum(keep_value(g, c) for c in resp)
            if g.covers(resp, cand):
                total += -(cand_pts + resp_pts) - cand_keep + resp_keep * 0.7 - 1.0
            else:
                gain = cand_pts + resp_pts
                if g.r.win_mode == "announce" and g.points(p) + gain >= g.r.target:
                    gain += 30
                total += gain - cand_keep + resp_keep * 0.7
        score = total / len(hands)
        if score > best_score:
            best, best_score = cand, score
    return ("lead", best)


def bot_step(g: Game, p: int, rng: random.Random | None = None) -> str:
    """Bot bir harakat qiladi va uning tavsifini qaytaradi."""
    if g.phase == "cover":
        cards = choose_cover(g, p)
        beaten = g.covers(cards, g.table)
        lead = list(g.table)
        g.cover(p, cards)
        if beaten:
            return f"{' '.join(map(str, lead))} ni {' '.join(map(str, cards))} bilan urdi"
        return f"ura olmadi ({len(cards)} ta karta tashladi)"
    act = choose_lead_action(g, p, rng=rng)
    if act[0] == "announce":
        g.announce(p)
        return "\"Yetdi!\" deb e'lon qildi"
    if act[0] == "swap":
        up = g.swap_trump(p)
        return f"kozirni almashtirib {up} ni oldi"
    g.lead(p, act[1])
    return f"yurdi: {' '.join(map(str, act[1]))}"

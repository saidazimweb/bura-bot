"""Bura o'yini mexanikasi (bitta raund, 2 o'yinchi). Qoidalar Rules orqali beriladi."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from itertools import combinations, permutations

from .cards import SUITS, Card, make_deck, rank_order
from .rules import Rules


class GameError(ValueError):
    """Qoidaga zid harakat (xabar foydalanuvchiga ko'rsatiladi)."""


@dataclass
class RoundResult:
    winner: int | None        # None - durang
    reason: str               # count | announce | wrong_announce | bura
    points: list[int]
    took_cards: list[int] = field(default_factory=lambda: [0, 0])


@dataclass
class Trick:
    leader: int
    lead: list[Card]
    cover: list[Card]
    winner: int
    beaten: bool


class Game:
    def __init__(self, rules: Rules, first_leader: int = 0, rng: random.Random | None = None):
        rules.validate()
        self.r = rules
        self.rng = rng or random.Random()
        self.order = rank_order(rules.deck_size, rules.ten_high)
        self.strength = {rk: i for i, rk in enumerate(self.order)}
        deck = make_deck(rules.deck_size)
        self.rng.shuffle(deck)
        self.hands: list[list[Card]] = [[], []]
        for _ in range(rules.hand_size):
            for p in (first_leader, 1 - first_leader):
                self.hands[p].append(deck.pop())
        trump_card = deck.pop()
        self.trump = trump_card.suit
        deck.insert(0, trump_card)          # ochiq kozir kolodaning tagida - eng oxirida olinadi
        self.deck = deck                    # deck.pop() - ustidan olish
        self.taken: list[list[Card]] = [[], []]
        self.table: list[Card] = []
        self.leader = first_leader
        self.turn = first_leader
        self.phase = "lead"                 # lead | cover | over
        self.tricks: list[Trick] = []
        self.result: RoundResult | None = None
        self.events: list[str] = []
        self._sort()
        self._check_bura(order=(first_leader, 1 - first_leader))

    # ---------- yordamchi ----------
    @property
    def face_up(self) -> Card | None:
        return self.deck[0] if self.deck else None

    def value(self, c: Card) -> int:
        return self.r.card_values.get(c.rank, 0)

    def points(self, p: int) -> int:
        return sum(self.value(c) for c in self.taken[p])

    def is_trump(self, c: Card) -> bool:
        return c.suit == self.trump

    def sort_key(self, c: Card):
        return (self.is_trump(c), SUITS.index(c.suit), self.strength[c.rank])

    def _sort(self):
        for h in self.hands:
            h.sort(key=self.sort_key)

    def beats(self, a: Card, b: Card) -> bool:
        """a karta b kartani uradimi."""
        if a.suit == b.suit:
            return self.strength[a.rank] > self.strength[b.rank]
        return self.is_trump(a) and not self.is_trump(b)

    def covers(self, cover: list[Card], lead: list[Card]) -> bool:
        if len(cover) != len(lead):
            return False
        return any(all(self.beats(a, b) for a, b in zip(perm, lead)) for perm in permutations(cover))

    def combo(self, cards: list[Card]) -> str | None:
        """To'liq qo'l kombinatsiyasi: bura / molodka / moskva."""
        if len(cards) != self.r.hand_size:
            return None
        suits = {c.suit for c in cards}
        if suits == {self.trump} and self.r.bura != "off":
            return "bura"
        if len(suits) == 1 and suits != {self.trump}:
            return "molodka"
        if self.r.moskva != "off" and all(c.rank == self.r.moskva for c in cards):
            return "moskva"
        return None

    # ---------- yurish qoidalari ----------
    def check_lead(self, p: int, cards: list[Card]) -> str | None:
        """Xato matni yoki None (yurish to'g'ri)."""
        if self.phase != "lead" or self.turn != p:
            return "Hozir sizning yurishingiz emas"
        if not cards:
            return "Kamida bitta karta tanlang"
        if len(set(cards)) != len(cards) or any(c not in self.hands[p] for c in cards):
            return "Bu kartalar qo'lingizda yo'q"
        if len(cards) == 1:
            return None
        mode = self.r.lead_mode
        combo = self.combo(cards)
        if mode == "any":
            return None
        if mode == "same_suit":
            if len({c.suit for c in cards}) == 1 or combo == "moskva":
                return None
            return "Bir nechta karta bilan faqat bir mastdan yurish mumkin"
        # single_or_combo
        if combo == "bura" or combo == "moskva" or (combo == "molodka" and self.r.molodka):
            return None
        return "Bu variantda 1 ta karta yoki kombinatsiya (bura/molodka/moskva) bilan yuriladi"

    def legal_leads(self, p: int) -> list[list[Card]]:
        hand = self.hands[p]
        res = []
        for k in range(1, len(hand) + 1):
            for cs in combinations(hand, k):
                if self.check_lead(p, list(cs)) is None:
                    res.append(list(cs))
        return res

    def can_beat(self, p: int) -> bool:
        return any(self.covers(list(cs), self.table) for cs in combinations(self.hands[p], len(self.table)))

    # ---------- harakatlar ----------
    def lead(self, p: int, cards: list[Card]) -> None:
        err = self.check_lead(p, cards)
        if err:
            raise GameError(err)
        for c in cards:
            self.hands[p].remove(c)
        self.table = list(cards)
        self.leader = p
        self.phase = "cover"
        self.turn = 1 - p
        combo = self.combo(cards)
        self.events.append(f"{'P' + str(p)} yurdi: {' '.join(map(str, cards))}" + (f" ({combo})" if combo else ""))

    def cover(self, p: int, cards: list[Card]) -> Trick:
        if self.phase != "cover" or self.turn != p:
            raise GameError("Hozir javob berish navbati sizda emas")
        if len(cards) != len(self.table):
            raise GameError(f"Aynan {len(self.table)} ta karta tanlang")
        if len(set(cards)) != len(cards) or any(c not in self.hands[p] for c in cards):
            raise GameError("Bu kartalar qo'lingizda yo'q")
        beaten = self.covers(cards, self.table)
        if not beaten and self.r.forced_beat and self.can_beat(p):
            raise GameError("Bu variantda ura olsangiz, urishingiz shart")
        for c in cards:
            self.hands[p].remove(c)
        winner = p if beaten else self.leader
        trick = Trick(self.leader, self.table, list(cards), winner, beaten)
        self.tricks.append(trick)
        self.taken[winner].extend(self.table + list(cards))
        self.table = []
        self._draw(winner)
        self.leader = self.turn = winner
        self.phase = "lead"
        self._sort()
        if not self._check_bura(order=(winner, 1 - winner)):
            if not self.deck and not self.hands[0] and not self.hands[1]:
                self._finish_by_count()
        return trick

    def announce(self, p: int) -> RoundResult:
        if self.r.win_mode != "announce":
            raise GameError("Bu variantda e'lon qilinmaydi")
        if self.phase != "lead" or self.turn != p:
            raise GameError("E'lonni faqat o'z navbatingizda qilish mumkin")
        if self.points(p) >= self.r.target:
            return self._finish(p, "announce")
        return self._finish(1 - p, "wrong_announce")

    def swap_card(self, p: int) -> Card | None:
        """Ochiq kozir bilan almashtirsa bo'ladigan karta (eng kichik kozir)."""
        if not self.r.trump_swap or self.phase != "lead" or self.turn != p or len(self.deck) < 2:
            return None
        low = Card(self.order[0], self.trump)
        return low if low in self.hands[p] else None

    def swap_trump(self, p: int) -> Card:
        low = self.swap_card(p)
        if low is None:
            raise GameError("Kozirni almashtirib bo'lmaydi")
        up = self.deck[0]
        self.hands[p].remove(low)
        self.hands[p].append(up)
        self.deck[0] = low
        self._sort()
        self.events.append(f"P{p} kozir almashtirdi: {low} -> {up}")
        self._check_bura(order=(p,))
        return up

    # ---------- ichki ----------
    def _draw(self, first: int):
        p = first
        while self.deck and (len(self.hands[0]) < self.r.hand_size or len(self.hands[1]) < self.r.hand_size):
            if len(self.hands[p]) < self.r.hand_size:
                self.hands[p].append(self.deck.pop())
            p = 1 - p

    def _check_bura(self, order) -> bool:
        if self.r.bura != "instant" or self.phase == "over":
            return False
        for p in order:
            if self.combo(self.hands[p]) == "bura":
                self._finish(p, "bura")
                return True
        return False

    def _finish_by_count(self):
        a, b = self.points(0), self.points(1)
        self._finish(None if a == b else (0 if a > b else 1), "count")

    def _finish(self, winner: int | None, reason: str) -> RoundResult:
        self.phase = "over"
        self.turn = -1
        self.result = RoundResult(winner, reason, [self.points(0), self.points(1)],
                                  [len(self.taken[0]), len(self.taken[1])])
        return self.result

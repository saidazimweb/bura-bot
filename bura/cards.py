"""Kartalar, kolodalar va karta qiymatlari."""
from __future__ import annotations

from dataclasses import dataclass

SUITS = ("♠", "♣", "♥", "♦")
# Ranglar: V - valet, D - dama, K - korol, T - tuz
ALL_RANKS = ("6", "7", "8", "9", "10", "V", "D", "K", "T")
DEFAULT_VALUES = {"6": 0, "7": 0, "8": 0, "9": 0, "10": 10, "V": 2, "D": 3, "K": 4, "T": 11}
SUIT_NAMES = {"♠": "chillak (pika)", "♣": "qarg'a (tref)", "♥": "chirva", "♦": "g'isht (bubna)"}


@dataclass(frozen=True)
class Card:
    rank: str
    suit: str

    def __str__(self) -> str:
        return f"{self.rank}{self.suit}"

    @classmethod
    def parse(cls, text: str) -> "Card":
        text = text.strip()
        return cls(text[:-1], text[-1])


def deck_ranks(deck_size: int) -> list[str]:
    if deck_size == 36:
        return list(ALL_RANKS)
    if deck_size == 32:
        return [r for r in ALL_RANKS if r != "6"]
    raise ValueError("Kolodada 36 yoki 32 karta bo'lishi mumkin")


def rank_order(deck_size: int, ten_high: bool) -> list[str]:
    """Kuchsizdan kuchliga tartib. Buraning ko'p turlarida 10 korol va tuz orasida turadi."""
    low = [r for r in ("6", "7", "8", "9") if r in deck_ranks(deck_size)]
    if ten_high:
        return low + ["V", "D", "K", "10", "T"]
    return low + ["10", "V", "D", "K", "T"]


def make_deck(deck_size: int) -> list[Card]:
    return [Card(r, s) for s in SUITS for r in deck_ranks(deck_size)]

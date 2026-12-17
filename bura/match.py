"""Bir nechta raunddan iborat o'yin (jarima yoki g'alabalar hisobi)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .engine import Game, RoundResult
from .rules import Rules

REASONS = {
    "count": "ochkolar sanaldi",
    "announce": "\"Yetdi!\" e'loni to'g'ri chiqdi",
    "wrong_announce": "\"Yetdi!\" e'loni xato chiqdi",
    "bura": "BURA - qo'lda hammasi kozir!",
}


@dataclass
class Match:
    rules: Rules
    penalties: list[int] = field(default_factory=lambda: [0, 0])
    wins: list[int] = field(default_factory=lambda: [0, 0])
    round_no: int = 0
    next_leader: int = 0
    winner: int | None = None
    game: Game | None = None

    def new_round(self, rng: random.Random | None = None) -> Game:
        self.round_no += 1
        self.game = Game(self.rules, first_leader=self.next_leader, rng=rng)
        return self.game

    @property
    def over(self) -> bool:
        return self.winner is not None

    def penalty_for(self, res: RoundResult) -> int:
        r = self.rules
        if res.winner is None:
            return 0
        loser = 1 - res.winner
        if res.reason == "bura":
            return r.pen_bura
        if res.reason == "wrong_announce":
            return r.pen_wrong
        if res.took_cards[loser] == 0:
            return r.pen_zero
        if res.points[loser] < r.low_threshold:
            return r.pen_low
        return r.pen_normal

    def apply(self, res: RoundResult) -> int:
        """Raund natijasini hisobga qo'shadi, qo'shilgan jarimani qaytaradi."""
        pen = self.penalty_for(res)
        if res.winner is not None:
            loser = 1 - res.winner
            self.wins[res.winner] += 1
            self.penalties[loser] += pen
            self.next_leader = res.winner          # g'olib keyingi raundni boshlaydi
        else:
            self.next_leader = 1 - self.next_leader
        if self.rules.match_mode == "penalty":
            for p in (0, 1):
                if self.penalties[p] >= self.rules.penalty_limit:
                    self.winner = 1 - p
        else:
            for p in (0, 1):
                if self.wins[p] >= self.rules.wins_to:
                    self.winner = p
        return pen

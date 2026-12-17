import random

import pytest

from bura.ai import bot_step, choose_lead_action
from bura.cards import Card
from bura.engine import Game, GameError
from bura.match import Match
from bura.rules import PRESETS, Rules, cycle_setting, preset, SETTINGS


def C(s):
    return Card.parse(s)


def fixed_game(rules, hands, trump="♥", deck=None):
    g = Game(rules, rng=random.Random(1))
    g.trump = trump
    g.hands = [[C(x) for x in hands[0]], [C(x) for x in hands[1]]]
    g.deck = [C(x) for x in (deck or [])]
    g.phase, g.turn, g.leader, g.result = "lead", 0, 0, None
    return g


def test_beats_order():
    g = fixed_game(Rules(), [[], []])
    assert g.beats(C("10♠"), C("K♠"))       # 10 korolni uradi
    assert g.beats(C("T♠"), C("10♠"))
    assert not g.beats(C("K♠"), C("10♠"))
    assert g.beats(C("6♥"), C("T♠"))        # kozir
    assert not g.beats(C("T♣"), C("6♠"))    # boshqa mast
    g2 = fixed_game(Rules(ten_high=False), [[], []])
    assert g2.beats(C("K♠"), C("10♠"))


def test_multi_card_cover_and_points():
    g = fixed_game(Rules(), [["6♠", "9♠", "D♣"], ["7♠", "10♠", "T♣"]], deck=[])
    g.lead(0, [C("6♠"), C("9♠")])
    t = g.cover(1, [C("10♠"), C("7♠")])     # tartib farqi yo'q: 7>6, 10>9
    assert t.beaten and t.winner == 1
    assert g.points(1) == 10


def test_failed_cover_gives_cards_to_leader():
    g = fixed_game(Rules(), [["T♠", "D♣", "7♦"], ["6♣", "K♦", "9♣"]], deck=[])
    g.lead(0, [C("T♠")])
    t = g.cover(1, [C("K♦")])
    assert not t.beaten and g.points(0) == 15 and g.turn == 0


def test_lead_modes():
    hand = [["6♠", "9♣", "D♣"], ["7♠", "10♠", "T♣"]]
    g = fixed_game(Rules(), hand)
    assert g.check_lead(0, [C("6♠"), C("9♣")]) is not None
    assert g.check_lead(0, [C("9♣"), C("D♣")]) is None
    g = fixed_game(Rules(lead_mode="any"), hand)
    assert g.check_lead(0, [C("6♠"), C("9♣")]) is None
    g = fixed_game(Rules(lead_mode="single_or_combo"), hand)
    assert g.check_lead(0, [C("9♣"), C("D♣")]) is not None
    g = fixed_game(Rules(lead_mode="single_or_combo"), [["6♣", "9♣", "D♣"], ["7♠", "10♠", "T♣"]])
    assert g.check_lead(0, [C("6♣"), C("9♣"), C("D♣")]) is None   # molodka


def test_moskva():
    g = fixed_game(Rules(moskva="T"), [["T♠", "T♣", "T♦"], ["7♠", "10♠", "6♣"]])
    assert g.combo(g.hands[0]) == "moskva"
    assert g.check_lead(0, list(g.hands[0])) is None


def test_bura_instant_after_draw():
    g = fixed_game(Rules(), [["6♥", "7♥", "9♣"], ["T♠", "D♦", "6♣"]], deck=["7♣", "6♦", "8♥"])
    g.lead(0, [C("9♣")])
    g.cover(1, [C("6♣")])                    # 0 oladi va 8♥ ni tortadi -> bura
    assert g.phase == "over" and g.result.reason == "bura" and g.result.winner == 0


def test_forced_beat():
    g = fixed_game(Rules(forced_beat=True), [["9♠", "D♣", "7♦"], ["10♠", "K♦", "6♣"]], deck=[])
    g.lead(0, [C("9♠")])
    with pytest.raises(GameError):
        g.cover(1, [C("6♣")])
    g.cover(1, [C("10♠")])


def test_announce():
    r = Rules(win_mode="announce", target=31)
    g = fixed_game(r, [["9♠"], ["10♠"]], deck=[])
    g.taken[0] = [C("T♠"), C("T♣"), C("T♦")]
    assert choose_lead_action(g, 0)[0] == "announce"
    assert g.announce(0).winner == 0
    g = fixed_game(r, [["9♠"], ["10♠"]], deck=[])
    assert g.announce(0).winner == 1


def test_trump_swap():
    g = fixed_game(Rules(trump_swap=True), [["6♥", "9♣", "D♣"], ["7♠", "10♠", "T♣"]],
                   deck=["T♥", "7♣", "8♦"])
    assert g.swap_card(0) == C("6♥")
    g.swap_trump(0)
    assert C("T♥") in g.hands[0] and g.deck[0] == C("6♥")


@pytest.mark.parametrize("key", list(PRESETS))
def test_bot_vs_bot_all_presets(key):
    rules = preset(key)
    rng = random.Random(42)
    for _ in range(25):
        m = Match(rules)
        while not m.over:
            g = m.new_round(rng)
            steps = 0
            while g.phase != "over":
                bot_step(g, g.turn, rng)
                steps += 1
                assert steps < 200
            if g.result.reason == "count":
                assert sum(g.result.points) == 120
                assert len(g.taken[0]) + len(g.taken[1]) == rules.deck_size
            m.apply(g.result)


def test_all_settings_cycle():
    r = Rules()
    for key, *_ in SETTINGS:
        r2 = cycle_setting(r, key)
        assert getattr(r2, key) != getattr(r, key)
        Game(r2)

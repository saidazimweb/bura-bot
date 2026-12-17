import random
from itertools import combinations

from bura.engine import GameError
from bura.rules import PRESETS, preset
from bura.session import HUMAN, Session, Store


def play_human_randomly(s: Session, rng: random.Random):
    """Telegram tugmalarini bosgandek o'ynaydi."""
    for _ in range(500):
        text, kb = s.render_game()
        assert text and kb
        g = s.game
        if g.phase == "over":
            if s.match.over:
                return
            s.new_round()
            continue
        if g.phase == "lead":
            opts = g.legal_leads(HUMAN)
        else:
            opts = [list(c) for c in combinations(g.hands[HUMAN], len(g.table))]
        rng.shuffle(opts)
        for cards in opts:
            s.selected = {g.hands[HUMAN].index(c) for c in cards}
            try:
                s.act_go()
                break
            except GameError:
                continue
    raise AssertionError("o'yin tugamadi")


def test_full_matches_through_session():
    rng = random.Random(3)
    for key in PRESETS:
        s = Session(rules=preset(key), rng=random.Random(5))
        s.new_match()
        play_human_randomly(s, rng)
        assert s.match.over


def test_settings_screens_and_store(tmp_path):
    st = Store(str(tmp_path / "s.json"))
    s = st.get(42)
    s.set_cycle("hand_size")
    s.save_custom("Toshkentcha")
    st.save(42)
    s2 = Store(str(tmp_path / "s.json")).get(42)
    assert s2.rules.hand_size == 4 and "Toshkentcha" in s2.custom
    for screen in (s2.render_main, s2.render_settings, s2.render_presets):
        text, kb = screen()
        assert all(len(d.encode()) <= 64 for row in kb for _, d in row)

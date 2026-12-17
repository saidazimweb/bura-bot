import random
from itertools import combinations

import pytest

from bura.engine import GameError
from bura.room import RoomManager
from bura.rules import PRESETS, preset


def play(room, rng):
    """Ikki o'yinchi navbat bilan tugmalarni bosgandek o'ynaydi."""
    for _ in range(2000):
        g = room.game
        for seat in (0, 1):
            text, kb = room.render(seat)
            assert text and kb
            # navbati bo'lmagan o'yinchida harakat tugmasi yo'q
            has_go = any(d == "ra:go" for row in kb for _, d in row)
            assert has_go == (g.phase != "over" and g.turn == seat)
        if g.phase == "over":
            if room.match.over:
                return
            room.new_round()
            continue
        seat = g.turn
        if g.phase == "lead":
            opts = g.legal_leads(seat)
        else:
            opts = [list(c) for c in combinations(g.hands[seat], len(g.table))]
        rng.shuffle(opts)
        for cards in opts:
            room.selected[seat] = {g.hands[seat].index(c) for c in cards}
            try:
                room.act(seat, "go")
                break
            except GameError:
                continue
    raise AssertionError("o'yin tugamadi")


@pytest.mark.parametrize("key", list(PRESETS))
def test_two_humans_full_match(key):
    rng = random.Random(11)
    mgr = RoomManager(rng)
    room, _ = mgr.create(100, "Ali", preset(key))
    assert not room.full
    with pytest.raises(GameError):
        mgr.join(room.code, 100, "Ali")             # o'z xonasiga kira olmaydi
    room2, _ = mgr.join(room.code.lower(), 200, "Vali")
    assert room2 is room and room.full and room.game is not None
    play(room, rng)
    assert room.match.over
    # natija har kimga o'z nuqtai nazaridan yoziladi
    last0, last1 = room.log[-1]
    assert last0.startswith("🏁") and last1.startswith("🏁")
    room.start_match()                                # qayta o'ynash
    assert room.match.round_no == 1


def test_perspective_texts():
    seed = 0
    while True:                                       # darhol bura chiqmagan taqsimot
        mgr = RoomManager(random.Random(seed))
        room, _ = mgr.create(1, "Ali", preset("klassik"))
        mgr.join(room.code, 2, "Vali")
        if room.game.phase != "over":
            break
        seed += 1
    g = room.game
    seat = g.turn
    room.selected[seat] = {0}
    room.act(seat, "go")
    mine, theirs = room.log[-1][seat], room.log[-1][1 - seat]
    assert mine.startswith("👤 Siz yurdingiz")
    assert theirs.startswith(f"🧑 {room.names[seat]} yurdi")


def test_join_errors_and_leave():
    mgr = RoomManager(random.Random(3))
    with pytest.raises(GameError):
        mgr.join("XXXXXX", 5, "A")
    room, _ = mgr.create(1, "Ali", preset("klassik"))
    mgr.join(room.code, 2, "Vali")
    with pytest.raises(GameError):
        mgr.join(room.code, 3, "Gani")                # xona to'la
    closed = mgr.leave(2)
    assert closed is room and mgr.of(1) is None and mgr.of(2) is None
    # yangi xona ochsa, eskisi yopiladi
    r1, _ = mgr.create(1, "Ali", preset("klassik"))
    r2, old = mgr.create(1, "Ali", preset("klassik"))
    assert old is r1 and r1.code not in mgr.rooms

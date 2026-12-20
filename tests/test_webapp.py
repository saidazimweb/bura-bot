"""Web App: imzo tekshiruvi va JSON API (haqiqiy aiohttp server, internetsiz)."""
import asyncio
import random
import time
from itertools import combinations

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bura.room import RoomManager
from bura.session import Store
from bura.webapp import create_app
from bura.webauth import AuthError, make_init_data, validate_init_data

TOKEN = "123456:TEST-token"
ALI = {"id": 10, "first_name": "Ali"}
VALI = {"id": 20, "first_name": "Vali <3"}


def test_init_data_validation():
    good = make_init_data(TOKEN, ALI)
    assert validate_init_data(good, TOKEN)["id"] == 10
    with pytest.raises(AuthError):
        validate_init_data(good, "999:other-token")             # boshqa bot imzosi
    with pytest.raises(AuthError):
        validate_init_data(good.replace("Ali", "Bob"), TOKEN)   # ma'lumot o'zgartirilgan
    with pytest.raises(AuthError):
        validate_init_data(make_init_data(TOKEN, ALI, auth_date=int(time.time()) - 3 * 86400), TOKEN)
    with pytest.raises(AuthError):
        validate_init_data("", TOKEN)


def choose_move(g, seat, rng):
    if g.phase == "lead":
        opts = g.legal_leads(seat)
    else:
        opts = [list(c) for c in combinations(g.hands[seat], len(g.table))]
        if g.r.forced_beat and g.can_beat(seat):
            opts = [o for o in opts if g.covers(o, g.table)]
    return [str(c) for c in rng.choice(opts)]


def run(coro):
    return asyncio.run(coro)


def make_client(tmp_path, events=None):
    store = Store(str(tmp_path / "s.json"))
    rooms = RoomManager(random.Random(1))

    async def on_event(kind, room, who):
        if events is not None:
            events.append((kind, room.code, who))

    app = create_app(store, rooms, TOKEN, bot_link=lambda c: f"https://t.me/test_bot?start=join_{c}",
                     on_room_event=on_event)
    return TestClient(TestServer(app)), store, rooms


async def call(client, user, action, **extra):
    resp = await client.post("/api", json={"initData": make_init_data(TOKEN, user), "action": action, **extra})
    return resp.status, await resp.json()


def test_auth_required_and_page_served(tmp_path):
    async def go():
        client, *_ = make_client(tmp_path)
        async with client:
            resp = await client.post("/api", json={"initData": "user=x&hash=bad", "action": "state"})
            assert resp.status == 401
            page = await client.get("/")
            assert page.status == 200 and "telegram-web-app.js" in await page.text()
            st, d = await call(client, ALI, "state")
            assert st == 200 and d["bot"] is None and d["room"] is None and d["me"]["name"] == "Ali"
    run(go())


def test_full_bot_match_via_api(tmp_path):
    async def go():
        client, store, _ = make_client(tmp_path)
        rng = random.Random(7)
        async with client:
            st, d = await call(client, ALI, "bot_new")
            assert st == 200 and d["bot"]["round"] == 1
            # boshqa birovning kartasi bilan yurib bo'lmaydi
            st, d2 = await call(client, ALI, "bot_play", cards=["X♠"])
            if d["bot"]["phase"] != "over":
                assert st == 400 and "qo'lingizda" in d2["error"]
            for _ in range(3000):
                b = d["bot"]
                assert "hands" not in b and len(b["hand"]) <= 4          # bot kartalari ko'rinmaydi
                if b["phase"] == "over":
                    if b["match_over"]:
                        return
                    st, d = await call(client, ALI, "bot_next")
                    continue
                assert b["my_turn"]
                g = store.get(10).game
                st, d = await call(client, ALI, "bot_play", cards=choose_move(g, 0, rng))
                assert st in (200, 400), d
                if st == 400:
                    d = d["state"]
            raise AssertionError("o'yin tugamadi")
    run(go())


def test_two_players_via_api(tmp_path):
    async def go():
        events = []
        client, _, rooms = make_client(tmp_path, events)
        rng = random.Random(3)
        async with client:
            st, d = await call(client, ALI, "room_create")
            room = d["room"]
            assert st == 200 and not room["full"] and room["link"].endswith(room["code"])
            st, d = await call(client, VALI, "room_join", code=room["code"].lower())
            assert st == 200 and d["room"]["full"] and d["room"]["opp_name"] == "Ali"
            assert ("joined", room["code"], 1) in events
            r = rooms.of(10)
            users = {0: ALI, 1: VALI}
            for _ in range(5000):
                g = r.game
                if g.phase == "over":
                    if r.match.over:
                        break
                    st, _ = await call(client, users[rng.randint(0, 1)], "room_next")
                    assert st == 200
                    continue
                seat = g.turn
                # navbati bo'lmagan o'yinchi yura olmaydi
                if g.hands[1 - seat]:
                    st, _ = await call(client, users[1 - seat], "room_play", cards=[str(g.hands[1 - seat][0])])
                    assert st == 400
                st, d = await call(client, users[seat], "room_play", cards=choose_move(g, seat, rng))
                assert st == 200, d
                mine = d["room"]["game"]
                assert mine["opp"]["name"] == ("Vali <3" if seat == 0 else "Ali")
            assert r.match.over
            st, d = await call(client, VALI, "room_again")
            assert st == 200 and d["room"]["game"]["round"] == 1
            st, d = await call(client, VALI, "room_leave")
            assert st == 200 and d["room"] is None and rooms.of(10) is None
            assert ("closed", room["code"], 20) in events
            assert any(k == "changed" for k, *_ in events)
    run(go())

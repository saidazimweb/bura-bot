"""Telegram Web App uchun veb-server: sahifa (static/index.html) va JSON API.

Bot bilan bitta jarayonda ishlaydi va o'sha Store (sozlamalar, botga qarshi o'yin)
hamda RoomManager (do'st bilan o'yin) dan foydalanadi. Telegram shaxsiy chatida
chat id foydalanuvchi id bilan bir xil, shuning uchun chat va Web App bitta holatni ko'radi.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Awaitable, Callable

from aiohttp import web

from .engine import GameError
from .room import Room, RoomManager
from .session import Store
from .webauth import AuthError, validate_init_data

log = logging.getLogger("bura.web")
STATIC = os.path.join(os.path.dirname(__file__), "static")

# (hodisa, xona, harakat qilgan o'rin yoki chat id) -> bot xabar yuboradi
RoomEvent = Callable[[str, Room, int], Awaitable[None]]


def create_app(store: Store, rooms: RoomManager, token: str,
               bot_link: Callable[[str], str] = lambda code: "",
               on_room_event: RoomEvent | None = None) -> web.Application:
    app = web.Application(client_max_size=64 * 1024)

    def user_of(body: dict) -> tuple[int, str]:
        user = validate_init_data(body.get("initData", ""), token)
        name = (user.get("first_name") or user.get("username") or "O'yinchi")[:20]
        return int(user["id"]), name

    def state(uid: int, name: str) -> dict:
        s = store.get(uid)
        out = {"me": {"id": uid, "name": name}, "variant": s.rules.name, "bot": s.web_state(), "room": None}
        room = rooms.of(uid)
        if room:
            seat = room.seat_of(uid)
            room.last_seen[seat] = time.time()
            out["room"] = {"code": room.code, "full": room.full, "link": bot_link(room.code),
                           "variant": room.rules.name, "version": room.version, "host": seat == 0,
                           "opp_name": room.names[1 - seat] if room.full else None,
                           "game": room.web_state(seat) if room.full else None}
        return out

    async def emit(kind: str, room: Room | None, who: int):
        if room is None or on_room_event is None:
            return
        try:
            await on_room_event(kind, room, who)
        except Exception:                     # bildirishnoma xatosi o'yinni to'xtatmasin
            log.exception("xona hodisasi yuborilmadi")

    async def do_action(uid: int, name: str, action: str, body: dict):
        s = store.get(uid)
        cards = body.get("cards")
        if action == "state":
            return
        # --- botga qarshi ---
        if action == "bot_new":
            s.new_match()
        elif action == "bot_next":
            if not s.match or s.match.over:
                s.new_match()
            elif s.game.phase == "over":
                s.new_round()
        elif action == "bot_play":
            s.play(cards)
        elif action in ("bot_announce", "bot_swap"):
            if not s.game or s.game.phase == "over":
                raise GameError("Faol raund yo'q")
            (s.act_announce if action == "bot_announce" else s.act_swap)()
        # --- do'st bilan ---
        elif action == "room_create":
            _, old = rooms.create(uid, name, s.rules, web=True)
            await emit("closed", old, uid)
        elif action == "room_join":
            room, old = rooms.join(str(body.get("code", ""))[:12], uid, name)
            await emit("closed", old, uid)
            await emit("joined", room, 1)
        elif action == "room_leave":
            await emit("closed", rooms.leave(uid), uid)
        elif action.startswith("room_"):
            room = rooms.of(uid)
            if room is None:
                raise GameError("Xona yopilgan")
            if not room.full:
                raise GameError("Do'stingiz hali kirmadi")
            seat = room.seat_of(uid)
            if action == "room_play":
                room.act(seat, "go", cards)
            elif action == "room_announce":
                room.act(seat, "ann")
            elif action == "room_swap":
                room.act(seat, "swap")
            elif action == "room_next":
                room.new_round()
            elif action == "room_again":
                if room.match and not room.match.over:
                    raise GameError("O'yin hali tugamagan")
                room.start_match()
            else:
                raise GameError("Noma'lum harakat")
            await emit("changed", room, seat)
        else:
            raise GameError("Noma'lum harakat")

    async def api(request: web.Request) -> web.Response:
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return web.json_response({"error": "So'rov noto'g'ri"}, status=400)
        try:
            uid, name = user_of(body)
        except AuthError as err:
            return web.json_response({"error": str(err)}, status=401)
        action = str(body.get("action", "state"))
        try:
            await do_action(uid, name, action, body)
        except GameError as err:
            return web.json_response({"error": str(err), "state": state(uid, name)}, status=400)
        return web.json_response(state(uid, name))

    async def index(_request: web.Request) -> web.FileResponse:
        resp = web.FileResponse(os.path.join(STATIC, "index.html"))
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    async def health(_request: web.Request) -> web.Response:
        return web.Response(text="ok")

    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    app.router.add_post("/api", api)
    return app

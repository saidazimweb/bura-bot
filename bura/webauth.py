"""Telegram Web App foydalanuvchisini tekshirish (initData imzosi).

Telegram har bir Web App ochilganda sahifaga `initData` beradi: foydalanuvchi ma'lumoti
va bot tokeni bilan qilingan HMAC imzo. Server imzoni tekshiradi, shuning uchun
hech kim boshqa odam nomidan o'ynay olmaydi.
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl, urlencode


class AuthError(ValueError):
    pass


def _secret(token: str) -> bytes:
    return hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()


def validate_init_data(init_data: str, token: str, max_age: int = 24 * 3600, now: float | None = None) -> dict:
    """To'g'ri bo'lsa Telegram foydalanuvchisini (dict) qaytaradi, aks holda AuthError."""
    if not init_data or not isinstance(init_data, str):
        raise AuthError("initData yo'q — o'yinni Telegram ichidan oching")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if not received:
        raise AuthError("Imzo yo'q")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    expected = hmac.new(_secret(token), check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise AuthError("Imzo noto'g'ri")
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        raise AuthError("auth_date noto'g'ri") from None
    if (now or time.time()) - auth_date > max_age:
        raise AuthError("Sessiya eskirgan — o'yinni qayta oching")
    try:
        user = json.loads(pairs.get("user", ""))
        int(user["id"])
    except (ValueError, KeyError, TypeError):
        raise AuthError("Foydalanuvchi ma'lumoti yo'q") from None
    return user


def make_init_data(token: str, user: dict, auth_date: int | None = None) -> str:
    """Testlar uchun: Telegram qiladigandek imzolangan initData yasaydi."""
    pairs = {"auth_date": str(auth_date or int(time.time())), "query_id": "AAtest",
             "user": json.dumps(user, ensure_ascii=False, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    pairs["hash"] = hmac.new(_secret(token), check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)

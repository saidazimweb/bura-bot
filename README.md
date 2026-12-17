# 🃏 Bura o'yini — Telegram bot

Botga qarshi yoki do'st bilan (ikki odam) Bura o'ynaladi. Bura har joyda turlicha o'ynalgani uchun **hamma qoidalar sozlanadi**,
tayyor variantlar bor va o'z variantingizni nom bilan saqlab qo'yish mumkin.

## Ishga tushirish
1. Telegram'da @BotFather orqali bot yarating va tokenni oling.
2. O'rnatish va ishga tushirish:
```bash
pip install -r requirements.txt
```
`.env.example` dan nusxa olib `.env` qiling va ichiga tokenni yozing (`.env` GitHubga yuklanmaydi):
```bash
cp .env.example .env
```
```bash
python -m bura.bot
```
Sozlamalar `data/settings.json` ga saqlanadi (`BURA_DATA` bilan boshqa joy ko'rsatish mumkin).

Telegramsiz, terminalda sinab ko'rish:
```bash
python -m bura.cli klassik
```

## 👥 Do'st bilan o'ynash
1. Bosh menyuda **👥 Do'st bilan** ni bosing (yoki `/dost`). Bot havola va 6 belgili kod beradi.
2. Do'stingiz havolani ochadi (yoki botga `/kirish KOD` yozadi) — o'yin darhol boshlanadi.
3. Har kim o'z kartalarini faqat botning shaxsiy chatida ko'radi. Navbati kelgan o'yinchiga yangi xabar
   keladi (telefon bildirishnoma beradi), raqibning ekrani esa jim yangilanadi.
4. Qoidalar xonani ochgan o'yinchining sozlamalaridan olinadi.
5. **🚪 O'yindan chiqish** xonani yopadi va raqibga xabar beradi; o'yin oxirida **🔁 Qayta o'ynash** bor.

Faqat shaxsiy chatda ishlaydi (guruhda kartalar hammaga ko'rinib qolardi). Xonalar xotirada saqlanadi —
bot qayta ishga tushirilsa, davom etayotgan o'yinlar yo'qoladi (sozlamalar saqlanib qoladi).

## Sozlanadigan qoidalar (⚙️ Sozlamalar)
| Sozlama | Qiymatlar |
|---|---|
| Koloda | 36 / 32 (oltiliklarsiz) |
| Qo'lda | 3 / 4 karta |
| 10 ning o'rni | K va T orasida / 9 dan keyin |
| G'alaba | oxirida sanash / "Yetdi!" e'loni (31, 61, 71 ochko) |
| Yurish | bir mastdan 1–N ta / istalgan N ta / 1 ta yoki kombinatsiya |
| Bura (hammasi kozir) | darhol yutadi / oddiy yurish / yo'q |
| Molodka, Moskva (hammasi tuz yoki 10) | yoqish/o'chirish |
| Urishga majbur, kozir almashtirish (eng kichik kozir ↔ ochiq kozir) | ha/yo'q |
| Ochkoni ko'rsatish | ha / yo'q (o'zingiz sanaysiz) |
| O'yin hisobi | jarima ochkolari (6/12/21/31 gacha) / raund g'alabalari (1/3/5/7) |
| Jarimalar | oddiy, 31 dan kam, quruq, bura, xato e'lon — har biri alohida |

Karta ochkolari (`card_values`) va `low_threshold` ni `data/settings.json` da qo'lda o'zgartirsa bo'ladi.

## Tayyor variantlar (🎴)
Klassik · "31" (e'lon bilan) · To'rt kartali · 32 kartali · Qat'iy · Erkin · Tez (1 raund).
`/saqlash Nom` — joriy sozlamalarni o'z variantingiz sifatida saqlaydi.

## Tuzilishi
- `bura/engine.py` — o'yin mexanikasi (qoidalar `Rules` orqali)
- `bura/rules.py` — barcha parametrlar va variantlar
- `bura/ai.py` — bot (raqib kartalarini ko'rmaydi, Monte-Karlo bilan baholaydi)
- `bura/match.py` — raundlar va jarimalar hisobi
- `bura/view.py` — stol ekrani va harakatlar (ikkala rejim uchun umumiy)
- `bura/session.py` — botga qarshi rejim, menyular, sozlamalarni saqlash
- `bura/room.py` — ikki odam rejimi: xona, taklif kodi, navbat
- `bura/bot.py` — Telegram (aiogram 3)
- `tests/` — `python -m pytest` (Telegram qismi soxta server bilan, internetsiz tekshiriladi)

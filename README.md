# 🃏 Bura o'yini — Telegram bot

Botga qarshi yoki do'st bilan (ikki odam) Bura o'ynaladi. O'yin **Telegram Web App** (o'yin stoli sahifasi)
ichida o'tadi; Web App sozlanmagan bo'lsa, chatdagi tugmalar orqali ham o'ynash mumkin. Bura har joyda turlicha o'ynalgani uchun **hamma qoidalar sozlanadi**,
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

## ☁️ Serversiz joylash: Render (bepul)
[Render](https://render.com) GitHub'dagi kodni o'zi ishga tushiradi va HTTPS manzil beradi — Web App uchun
shu yetarli. Repozitoriyada tayyor `render.yaml` bor.

1. https://render.com ga kiring (**GitHub bilan kirish** qulay).
2. **New → Blueprint** ni bosing va `bura-bot` repozitoriyasini tanlang.
3. Render `BOT_TOKEN` ni so'raydi — @BotFather bergan tokenni kiriting va **Apply** ni bosing.
4. Bir necha daqiqada bot ishga tushadi. Telegramda botga `/start` yozing — **🃏 O'ynash** tugmasi chiqadi.

Render'da bot avtomatik **webhook** rejimida ishlaydi (Telegram xabarlarni botning HTTPS manziliga yuboradi),
Web App manzili ham o'zi aniqlanadi (`RENDER_EXTERNAL_URL`) — qo'shimcha sozlash kerak emas.

Bepul rejadagi cheklovlar (Render shartlari o'zgarishi mumkin, joriy holatini render.com'da tekshiring):
- 15 daqiqa hech kim yozmasa xizmat "uxlaydi"; keyingi xabarga javob ~1 daqiqa kechikadi
  (Telegram xabarni qayta yuboradi, xabar yo'qolmaydi).
- Uxlaganda yoki qayta joylanganda xotiradagi ma'lumot o'chadi: davom etayotgan o'yinlar va chatlarda tanlangan
  sozlamalar (variantlar) boshlang'ich holatga qaytadi.
- Bir oyda 750 soat bepul — bitta bot uchun yetarli.

Keyinchalik botni boshqa joyda (kompyuterda) polling bilan ishga tushirsangiz, u webhook'ni o'zi o'chiradi.

## ☁️ Kartasiz, uxlamaydigan joylash: alwaysdata (bepul)

Render bepul rejimda 15 daqiqa jim tursa uxlaydi. alwaysdata'ning Free rejasi karta so'ramaydi
va sayt doim yoqilgan turadi (256 MB RAM, 1 GB disk, `*.alwaysdata.net` HTTPS bilan).

1. [alwaysdata.com](https://www.alwaysdata.com/) da ro'yxatdan o'ting va **Free** rejani tanlang.
   Hisob nomi, masalan `burabot`, manzil bo'ladi: `https://burabot.alwaysdata.net`.
2. Panelda **Remote access → SSH** bo'limida parolli kirishni yoqing, keyin SSH orqali ulaning:
   ```bash
   git clone https://github.com/saidazimweb/bura-bot.git ~/bura-bot
   cd ~/bura-bot && python -m pip install --user -r requirements.txt
   ```
3. **Web → Sites → Add a site** tugmasini bosing:
   - *Type*: **User program**
   - *Command*: `python -m bura.bot` (alwaysdata `python3` emas, `python` yozishni tavsiya qiladi)
   - *Working directory*: `bura-bot`
   - *Environment*: `BOT_TOKEN=...` va `PUBLIC_URL=https://burabot.alwaysdata.net`
4. Saqlang. Bot alwaysdata bergan `IP`/`PORT` o'zgaruvchilarida tinglaydi va webhookni o'zi o'rnatadi.
   `https://burabot.alwaysdata.net/health` sahifasida `ok` chiqsa, hammasi joyida.

Yangilash uchun: SSH'da `cd ~/bura-bot && git pull`, keyin panelda saytni qayta ishga tushiring.

## 🃏 Web App (o'yin stoli)
Bot ichida veb-server ham ishlaydi (standart port 8080). Telegram Web App'ni **faqat ommaviy HTTPS manzildan**
ochadi. Render'da bu o'zi hal bo'ladi (yuqoriga qarang). O'z serveringiz bo'lsa:

1. Serverda botni ishga tushiring (`python -m bura.bot`) — u 8080-portda sahifani beradi.
2. Domen uchun HTTPS'ni yoqing va so'rovlarni 8080-portga yo'naltiring. Masalan, [Caddy](https://caddyserver.com)
   bilan `Caddyfile` (sertifikatni o'zi oladi):
   ```
   bura.example.uz {
       reverse_proxy localhost:8080
   }
   ```
3. `.env` ga `PUBLIC_URL=https://bura.example.uz` yozing va botni qayta ishga tushiring
   (bot webhook rejimiga o'tadi va Web App shu manzilda ochiladi).

Shundan keyin chatda **🃏 O'ynash** tugmasi (va chat pastidagi menyu tugmasi) o'yin stolini ochadi.
@BotFather'da qo'shimcha sozlash shart emas. Sahifa foydalanuvchini Telegram imzosi (`initData`) orqali
tekshiradi — birov boshqa odam nomidan o'ynay olmaydi.

Web App'da: botga qarshi o'yin, do'st bilan o'yin (kod yoki havola orqali), kartalarni bosib tanlash,
"Yetdi!" va kozir almashtirish, raund natijasi. Do'st bilan o'yinda sahifa o'zi yangilanadi; sahifani yopib
qo'ygan o'yinchiga navbati kelganda chatda bildirishnoma keladi.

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
- `bura/webapp.py`, `bura/webauth.py`, `bura/static/index.html` — Web App: server, imzo tekshiruvi, o'yin stoli
- `tests/` — `python -m pytest` (Telegram qismi soxta server bilan, internetsiz tekshiriladi)

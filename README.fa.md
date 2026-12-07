# ربات مدیریت Hetzner Cloud در تلگرام

[English](README.md) · **فارسی**

[![tests](https://github.com/mashkouk/hetzner-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/mashkouk/hetzner-bot/actions/workflows/tests.yml)
[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)

یک ربات تلگرام خصوصی و سبک برای مدیریت سرورهای **Hetzner Cloud** از روی گوشی: روشن/خاموش، ری‌استارت، ریست، تغییر نام، اسنپ‌شات، حذف و ساخت سرور — عملیات خطرناک با تأیید دو مرحله‌ای.

ساخته‌شده با [aiogram 3](https://aiogram.dev/) و API رسمی هتزنر. بدون نیاز به پورت ورودی؛ اتصال با long polling.

---

## پیش‌نمایش

```text
🖥 web-1
┠ شناسه: 12345678
┠ وضعیت: 🟢 روشن
┠ IPv4: 203.0.113.7
┠ مدل: cx22 · 2 vCPU / 4 GB
┠ دیسک: 40 GB
┠ دیتاسنتر: fsn1
┠ سیستم: Ubuntu 24.04
┖ ترافیک خروجی: 1.2 GB از 20.0 TB

[🔌 خاموش کردن]  [🔄 ری‌استارت]
[⏹ خاموشی نرم]  [💥 ریست سخت]
[📸 اسنپ‌شات‌ها]   [✏️ تغییر نام]
[🗑 حذف سرور]
[🔄 به‌روزرسانی]  [⬅️ لیست سرورها]
```

## امکانات

- لیست سرورها با آیکن وضعیت زنده
- کارت کامل: IPv4، مدل، دیتاسنتر، سیستم‌عامل، ترافیک، محافظت‌ها
- روشن/خاموش، خاموشی نرم، ری‌استارت و ریست سخت
- تغییر نام سرور
- لیست، ساخت و حذف اسنپ‌شات
- بازگردانی سرور از اسنپ‌شات (خطرناک، با تأیید دومرحله‌ای)
- حذف سرور (تأیید دومرحله‌ای؛ برای سرورهای محافظت‌شده دکمه‌ای نمایش داده نمی‌شود)
- ساخت سرور: لوکیشن → مدل → سیستم‌عامل → نام، همراه قیمت ماهانه
- فقط ادمین: بدون `ALLOWED_USER_IDS` ربات اجرا نمی‌شود
- ثبت عملیات حساس در journal سیستم

## نصب سریع

```bash
curl -fsSL https://raw.githubusercontent.com/mashkouk/hetzner-bot/main/install.sh | sudo bash
```

یا کلون و اجرا:

```bash
git clone https://github.com/mashkouk/hetzner-bot.git
cd hetzner-bot
sudo bash install.sh
```

نصب‌کننده سه چیز می‌پرسد:

| مقدار | از کجا |
|---|---|
| توکن ربات | [@BotFather](https://t.me/BotFather) |
| شناسهٔ عددی تلگرام | بعد از اولین اجرا `/id` بزن، یا از هر ربات شناسه‌یاب |
| توکن API هتزنر | کنسول هتزنر → Security → API tokens → **Read & Write** |

سپس کاربر سیستمی، virtualenv، فایل `.env` با مجوز `600` و سرویس systemd امن می‌سازد.

```bash
journalctl -u hetzner-bot -f    # لاگ
systemctl status hetzner-bot    # وضعیت
```

## دستورها

| دستور | کار |
|---|---|
| `/start` | لیست سرورها و منوی اصلی |
| `/servers` | لیست سرورها |
| `/new` | ساخت سرور جدید |
| `/status` | خلاصهٔ حساب |
| `/id` | شناسهٔ تلگرام شما |
| `/cancel` | لغو ویزارد فعلی |
| `/help` | راهنما |

## تنظیمات

نصب‌کننده فایل `/opt/hetzner-bot/.env` را می‌سازد:

| متغیر | الزامی | پیش‌فرض | توضیح |
|---|---|---|---|
| `BOT_TOKEN` | بله | — | توکن ربات تلگرام |
| `ALLOWED_USER_IDS` | بله | — | شناسه‌های مجاز، با فاصله یا کاما |
| `HETZNER_TOKEN` | بله | — | توکن API هتزنر |
| `HETZNER_API_BASE` | خیر | `https://api.hetzner.cloud/v1` | آدرس پایهٔ API |
| `REQUEST_TIMEOUT` | خیر | `20` | تایم‌اوت درخواست (ثانیه) |
| `LOG_LEVEL` | خیر | `INFO` | سطح لاگ پایتون |

بعد از تغییر فایل:

```bash
sudo systemctl restart hetzner-bot
```

## امنیت

- ربات با `ALLOWED_USER_IDS` خالی اجرا **نمی‌شود**؛ عمداً خصوصی است.
- توکن هتزنر می‌تواند سرور بسازد و حذف کند. فقط در `.env` نگه دار؛ در چت یا گیت نگذار.
- توکن را پروژه‌ای و با دسترسی **Read & Write** بساز.
- حذف و بازگردانی دو مرحله تأیید دارند.
- سرورهای دارای محافظت از حذف، دکمهٔ حذف ندارند.
- اگر ربات روی یکی از همان سرورها اجرا شود، خاموش کردن آن سرور ربات را هم قطع می‌کند.

## ساختار پروژه

```text
hetzner-bot/
├── bot.py          # تنظیمات، میان‌افزار احراز هویت، راه‌اندازی
├── handlers.py     # دستورها، دکمه‌ها، ویزاردها
├── hetzner.py      # کلاینت async API هتزنر
├── ui.py           # کارت‌ها، متن‌ها، کیبوردها
├── tests/          # تست کلاینت و رندر
├── install.sh      # نصب یک‌دستوری
├── requirements.txt
├── README.md       # انگلیسی
├── README.fa.md    # فارسی
└── .github/workflows/tests.yml
```

## توسعه

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest ruff
.venv/bin/python -m pytest -q
.venv/bin/ruff check --select F,E9 .

export BOT_TOKEN=... ALLOWED_USER_IDS=... HETZNER_TOKEN=...
.venv/bin/python bot.py
```

## عیب‌یابی

| نشانه | علت |
|---|---|
| `401` از هتزنر | توکن اشتباه یا لغو شده |
| `403` | توکن فقط خواندنی است؛ Read & Write بساز |
| `409` | تناقض وضعیت، مثلاً روشن کردن سرور روشن |
| `429` | محدودیت نرخ هتزنر؛ یک دقیقه صبر کن |
| ربات ساکت است | شناسهٔ تو در `ALLOWED_USER_IDS` نیست |
| سرویس ری‌استارت می‌شود | `journalctl -u hetzner-bot -n 50` |

## حذف

```bash
sudo bash install.sh --uninstall
```

## مجوز

MIT © 2026 mashkouk

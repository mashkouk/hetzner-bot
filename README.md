# Hetzner Cloud · Telegram Bot

**English** · [فارسی](README.fa.md)

[![tests](https://github.com/mashkouk/hetzner-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/mashkouk/hetzner-bot/actions/workflows/tests.yml)
[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)

A small, private Telegram bot to manage your **Hetzner Cloud** servers from your phone: power, reboot, reset, rename, snapshots, delete and create servers — with confirmation for anything destructive.

Built with [aiogram 3](https://aiogram.dev/) and the official Hetzner Cloud API. No inbound ports: the bot uses long polling.

---

## Preview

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

[🔌 خاموش کردن]  [🔄 ریاستارت]
[⏹ خاموشی نرم]  [💥 ریست سخت]
[📸 اسنپشات‌ها]   [✏️ تغییر نام]
[🗑 حذف سرور]
[🔄 به‌روزرسانی]  [⬅️ لیست سرورها]
```

## Features

- List servers with live status icons
- Full server card: IPv4, type, datacenter, OS, traffic, protection flags
- Power on/off, graceful shutdown, reboot, hard reset
- Rename servers
- List, create and delete snapshots
- Restore a server from a snapshot (destructive, double confirmation)
- Delete a server (double confirmation, hidden when delete protection is on)
- Create a server: location → type → image → name, with monthly price
- Admin-only: the bot refuses to start without `ALLOWED_USER_IDS`
- Audit log of destructive actions in the system journal

## Quick install

```bash
curl -fsSL https://raw.githubusercontent.com/mashkouk/hetzner-bot/main/install.sh | sudo bash
```

Or clone and run:

```bash
git clone https://github.com/mashkouk/hetzner-bot.git
cd hetzner-bot
sudo bash install.sh
```

The installer asks for three things:

| Value | Where to get it |
|---|---|
| Bot token | [@BotFather](https://t.me/BotFather) |
| Your Telegram user ID | send `/id` to the bot after the first start, or any ID bot |
| Hetzner API token | Hetzner Console → Security → API tokens → **Read & Write** |

It then creates a system user, a virtualenv, an `.env` file with `600` permissions, and a hardened systemd service.

```bash
journalctl -u hetzner-bot -f    # logs
systemctl status hetzner-bot    # status
```

## Commands

| Command | Description |
|---|---|
| `/start` | Server list and main menu |
| `/servers` | Server list |
| `/new` | Create a new server |
| `/status` | Account summary |
| `/id` | Your Telegram user ID |
| `/cancel` | Cancel the current wizard |
| `/help` | Help |

## Configuration

The installer writes `/opt/hetzner-bot/.env`:

| Variable | Required | Default | Description |
|---|---|---|---|
| `BOT_TOKEN` | yes | — | Telegram bot token |
| `ALLOWED_USER_IDS` | yes | — | Comma/space separated Telegram IDs |
| `HETZNER_TOKEN` | yes | — | Hetzner Cloud API token |
| `HETZNER_API_BASE` | no | `https://api.hetzner.cloud/v1` | API base URL |
| `REQUEST_TIMEOUT` | no | `20` | Request timeout in seconds |
| `LOG_LEVEL` | no | `INFO` | Python log level |

After editing the file:

```bash
sudo systemctl restart hetzner-bot
```

## Safety

- The bot **does not start** with an empty `ALLOWED_USER_IDS`; it is private by design.
- The Hetzner token can create and destroy servers. Keep it in `.env`, never in chat or git.
- Token scope: create a project-scoped token with **Read & Write**.
- Delete and rebuild require two taps.
- Servers with delete protection never show a delete button.
- If the bot runs on a server it manages, powering that server off also stops the bot.

## Project layout

```text
hetzner-bot/
├── bot.py          # settings, auth middleware, startup
├── handlers.py     # commands, callbacks, wizards
├── hetzner.py      # async Hetzner Cloud API client
├── ui.py           # cards, texts, keyboards
├── tests/          # client and rendering tests
├── install.sh      # one-command installer
├── requirements.txt
├── README.md       # English
├── README.fa.md    # Persian
└── .github/workflows/tests.yml
```

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest ruff
.venv/bin/python -m pytest -q
.venv/bin/ruff check --select F,E9 .

export BOT_TOKEN=... ALLOWED_USER_IDS=... HETZNER_TOKEN=...
.venv/bin/python bot.py
```

## Troubleshooting

| Symptom | Cause |
|---|---|
| `401` from Hetzner | Wrong or revoked token |
| `403` | Token is read-only; create a Read & Write token |
| `409` | Conflicting state, e.g. powering on a running server |
| `429` | Hetzner rate limit; wait a minute |
| Bot silent | Your ID is not in `ALLOWED_USER_IDS` |
| Service restarts | `journalctl -u hetzner-bot -n 50` |

## Uninstall

```bash
sudo bash install.sh --uninstall
```

## License

MIT © 2026 mashkouk

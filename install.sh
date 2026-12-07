#!/usr/bin/env bash
# ──────────────────────────────────────────────────────────────────────────────
#  Hetzner Cloud · Telegram Bot — installer
#  https://github.com/mashkouk/hetzner-bot
#
#  Usage:
#    curl -fsSL https://raw.githubusercontent.com/mashkouk/hetzner-bot/main/install.sh | sudo bash
#    sudo bash install.sh
#    sudo bash install.sh --reconfigure
#    sudo bash install.sh --uninstall
# ──────────────────────────────────────────────────────────────────────────────
set -euo pipefail

APP_NAME="hetzner-bot"
REPO_SLUG="${REPO_SLUG:-mashkouk/hetzner-bot}"
BRANCH="${BRANCH:-main}"
INSTALL_DIR="${INSTALL_DIR:-/opt/hetzner-bot}"
SERVICE_USER="${SERVICE_USER:-hetznerbot}"
SERVICE="${SERVICE:-hetzner-bot}"
ENV_FILE="$INSTALL_DIR/.env"

RECONFIGURE="${RECONFIGURE:-0}"
UNINSTALL=0

# ---------------------------------------------------------------- ui helpers

if [[ -t 1 ]]; then
    BOLD=$'\033[1m'; DIM=$'\033[2m'; RESET=$'\033[0m'
    CYAN=$'\033[36m'; GREEN=$'\033[32m'; RED=$'\033[31m'; YELLOW=$'\033[33m'
else
    BOLD=""; DIM=""; RESET=""; CYAN=""; GREEN=""; RED=""; YELLOW=""
fi

say()  { printf '%b\n' "$*"; }
step() { printf '\n%s%s▸ %s%s\n' "$BOLD" "$CYAN" "$*" "$RESET"; }
ok()   { printf '  %s✓%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '  %s!%s %s\n' "$YELLOW" "$RESET" "$*"; }
die()  { printf '\n%s✗ %s%s\n' "$RED" "$*" "$RESET" >&2; exit 1; }

banner() {
    say "${CYAN}${BOLD}"
    say "  ╭──────────────────────────────────────────────╮"
    say "  │   Hetzner Cloud · Telegram Bot                │"
    say "  │   installer · ${REPO_SLUG}"
    say "  ╰──────────────────────────────────────────────╯"
    say "${RESET}"
}

usage() {
    cat <<EOF
${BOLD}Hetzner Cloud Telegram Bot — installer${RESET}

  sudo bash install.sh [options]

Options:
  -r, --reconfigure   تغییر توکن‌ها / change credentials
  -u, --uninstall     حذف کامل ربات / remove everything
  -h, --help          همین راهنما / this help

Environment (for non-interactive installs):
  BOT_TOKEN, OWNER_ID, EXTRA_IDS, HETZNER_TOKEN
  INSTALL_DIR, SERVICE_USER, SERVICE, BRANCH, REPO_SLUG

Docs:
  https://github.com/${REPO_SLUG}
EOF
}

for arg in "$@"; do
    case "$arg" in
        -r|--reconfigure) RECONFIGURE=1 ;;
        -u|--uninstall)   UNINSTALL=1 ;;
        -h|--help)        usage; exit 0 ;;
        *) die "گزینهٔ ناشناخته: $arg (--help)" ;;
    esac
done

banner

[[ ${EUID:-$(id -u)} -eq 0 ]] || die "با root اجرا کن: sudo bash install.sh"

case "$INSTALL_DIR" in
    /|/opt|/usr|/etc|/var|/root) die "INSTALL_DIR نامعتبر است: $INSTALL_DIR" ;;
    /*) ;;
    *) die "INSTALL_DIR باید مسیر مطلق باشد." ;;
esac

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

# ------------------------------------------------------------------ uninstall

if [[ "$UNINSTALL" -eq 1 ]]; then
    step "حذف $APP_NAME"
    systemctl disable --now "$SERVICE" >/dev/null 2>&1 || true
    rm -f "/etc/systemd/system/${SERVICE}.service"
    systemctl daemon-reload >/dev/null 2>&1 || true
    rm -rf "$INSTALL_DIR"
    userdel "$SERVICE_USER" >/dev/null 2>&1 || true
    ok "ربات و سرویس حذف شدند."
    exit 0
fi

# -------------------------------------------------------------------- sources

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/bot.py" ]]; then
    SRC_DIR="$SCRIPT_DIR"
else
    step "دانلود سورس از GitHub"
    command -v curl >/dev/null 2>&1 || die "curl نصب نیست."
    archive="$WORK_DIR/source.tar.gz"
    curl -fsSL "https://github.com/${REPO_SLUG}/archive/refs/heads/${BRANCH}.tar.gz" \
        -o "$archive" || die "دانلود ریپو ناموفق بود."
    tar -xzf "$archive" -C "$WORK_DIR" || die "باز کردن آرشیو ناموفق بود."
    SRC_DIR="$(find "$WORK_DIR" -mindepth 1 -maxdepth 1 -type d -print -quit)"
    [[ -n "$SRC_DIR" && -f "$SRC_DIR/bot.py" ]] || die "ساختار آرشیو غیرمنتظره بود."
    ok "سورس آماده شد."
fi

# ---------------------------------------------------------------- prerequisites

step "بررسی پیش‌نیازها"
command -v python3 >/dev/null 2>&1 || die "python3 نصب نیست."
python3 - <<'PY' || die "Python 3.10+ لازم است."
import sys
raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY
command -v systemctl >/dev/null 2>&1 || die "systemd پیدا نشد."
ok "Python $(python3 -V | awk '{print $2}') · systemd"

step "نصب بسته‌های سیستم"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip curl ca-certificates >/dev/null
ok "پیش‌نیازها نصب شدند."

# ----------------------------------------------------------------- credential

if [[ -f "$ENV_FILE" && "$RECONFIGURE" != "1" ]]; then
    step "تنظیمات موجود"
    ok "فایل $ENV_FILE حفظ شد (برای تغییر: --reconfigure)"
else
    step "دریافت اطلاعات حساب"

    if [[ -z "${BOT_TOKEN:-}" ]]; then
        say "  ${DIM}توکن ربات را از @BotFather بگیر. / Get it from @BotFather.${RESET}"
        read -rsp "  توکن ربات (Bot token): " BOT_TOKEN || die "ورودی خوانده نشد."
        say ""
    fi

    if [[ -z "${OWNER_ID:-}" ]]; then
        say "  ${DIM}شناسهٔ عددی تلگرام را با /id از ربات بگیر.${RESET}"
        read -rp "  Telegram user ID: " OWNER_ID || die "ورودی خوانده نشد."
    fi

    if [[ -z "${EXTRA_IDS:-}" ]]; then
        read -rp "  کاربران مجاز دیگر، با فاصله (اختیاری / optional): " EXTRA_IDS || true
    fi

    if [[ -z "${HETZNER_TOKEN:-}" ]]; then
        say "  ${DIM}Hetzner → Security → API tokens → Read & Write${RESET}"
        read -rsp "  توکن هتزنر (Hetzner API token): " HETZNER_TOKEN || die "ورودی خوانده نشد."
        say ""
    fi

    [[ -n "$BOT_TOKEN" ]] || die "توکن ربات خالی است."
    [[ "$OWNER_ID" =~ ^[0-9]+$ ]] || die "شناسهٔ تلگرام باید عددی باشد."
    [[ -n "$HETZNER_TOKEN" ]] || die "توکن هتزنر خالی است."

    step "اعتبارسنجی توکن‌ها"
    if ! curl -fsS --max-time 15 "https://api.telegram.org/bot${BOT_TOKEN}/getMe" \
        | grep -q '"ok":true'; then
        die "توکن ربات معتبر نیست."
    fi
    ok "توکن تلگرام معتبر است."

    code="$(curl -sS -o "$WORK_DIR/hetzner.json" -w '%{http_code}' --max-time 20 \
        -H "Authorization: Bearer ${HETZNER_TOKEN}" \
        "https://api.hetzner.cloud/v1/servers?per_page=1" || true)"
    [[ "$code" == "200" ]] || die "توکن هتزنر معتبر نیست (HTTP ${code})."
    ok "توکن هتزنر معتبر است."

    ALLOWED_IDS="$OWNER_ID"
    if [[ -n "${EXTRA_IDS:-}" ]]; then
        ALLOWED_IDS="$OWNER_ID ${EXTRA_IDS//,/ }"
    fi
fi

# --------------------------------------------------------------------- install

step "کپی فایل‌ها در $INSTALL_DIR"
install -d -m 0755 "$INSTALL_DIR"
for file in bot.py handlers.py hetzner.py ui.py requirements.txt; do
    [[ -f "$SRC_DIR/$file" ]] || die "فایل $file پیدا نشد."
    install -m 0644 "$SRC_DIR/$file" "$INSTALL_DIR/$file"
done
ok "۴ ماژول پایتون کپی شد."

if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
    step "ساخت کاربر سرویس"
    useradd --system --home-dir "$INSTALL_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
    ok "کاربر $SERVICE_USER ساخته شد."
fi

if [[ ! -f "$ENV_FILE" || "$RECONFIGURE" == "1" ]]; then
    step "نوشتن فایل تنظیمات"
    umask 077
    cat > "$ENV_FILE" <<EOF
BOT_TOKEN=$BOT_TOKEN
ALLOWED_USER_IDS=$ALLOWED_IDS
HETZNER_TOKEN=$HETZNER_TOKEN
HETZNER_API_BASE=https://api.hetzner.cloud/v1
REQUEST_TIMEOUT=20
LOG_LEVEL=INFO
EOF
    ok "فایل .env با مجوز 600 ساخته شد."
fi
chmod 600 "$ENV_FILE"

step "نصب وابستگی‌های پایتون"
[[ -x "$INSTALL_DIR/.venv/bin/python" ]] || python3 -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/pip" -q install --upgrade pip
"$INSTALL_DIR/.venv/bin/pip" -q install -r "$INSTALL_DIR/requirements.txt"
ok "virtualenv آماده است."

step "ساخت سرویس systemd"
cat > "/etc/systemd/system/${SERVICE}.service" <<EOF
[Unit]
Description=Hetzner Cloud Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$INSTALL_DIR/.venv/bin/python $INSTALL_DIR/bot.py
Restart=always
RestartSec=5
TimeoutStopSec=20
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryMax=512M

[Install]
WantedBy=multi-user.target
EOF

chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
chmod 600 "$ENV_FILE"

systemctl daemon-reload
systemctl enable "$SERVICE" >/dev/null 2>&1 || true
systemctl restart "$SERVICE"
sleep 3

if [[ -z "${BOT_TOKEN:-}" && -f "$ENV_FILE" ]]; then
    BOT_TOKEN="$(sed -n 's/^BOT_TOKEN=//p' "$ENV_FILE")"
fi

step "وضعیت"
if systemctl is-active --quiet "$SERVICE"; then
    username="$(curl -fsS --max-time 10 "https://api.telegram.org/bot${BOT_TOKEN:-}/getMe" 2>/dev/null \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["username"])' 2>/dev/null || true)"
    say "${GREEN}${BOLD}"
    say "  ╭──────────────────────────────────────────────╮"
    say "  │  ✅  نصب با موفقیت انجام شد / installed       │"
    say "  ╰──────────────────────────────────────────────╯"
    say "${RESET}"
    [[ -n "$username" ]] && say "  ربات: ${BOLD}@${username}${RESET}"
    say "  سرویس: ${BOLD}${SERVICE}${RESET}"
    say "  لاگ:    ${BOLD}journalctl -u ${SERVICE} -f${RESET}"
    say "  تنظیمات: ${BOLD}${ENV_FILE}${RESET}"
    say ""
    say "  حالا در تلگرام به ربات /start بده."
else
    say ""
    warn "سرویس بالا نیامد. لاگ را ببین:"
    journalctl -u "$SERVICE" -n 30 --no-pager || true
    exit 1
fi

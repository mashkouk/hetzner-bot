"""Entry point for the Hetzner Telegram management bot."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, CallbackQuery, ErrorEvent, Message

from handlers import router
from hetzner import DEFAULT_BASE_URL, HetznerClient

BASE_DIR = Path(__file__).resolve().parent
log = logging.getLogger("hetzner-bot")


@dataclass(frozen=True)
class Settings:
    bot_token: str
    hetzner_token: str
    allowed_ids: frozenset[int]
    api_base: str = DEFAULT_BASE_URL
    timeout: float = 20.0
    log_level: str = "INFO"


class AuthMiddleware(BaseMiddleware):
    """Drop every update that does not come from an allowed Telegram user."""

    def __init__(self, allowed_ids: frozenset[int]) -> None:
        self.allowed_ids = allowed_ids

    async def __call__(self, handler, event, data):  # type: ignore[override]
        user = data.get("event_from_user")
        if user is not None and user.id in self.allowed_ids:
            return await handler(event, data)

        if isinstance(event, CallbackQuery):
            await event.answer("⛔️ دسترسی نداری", show_alert=True)
        elif isinstance(event, Message):
            await event.answer("⛔️ این ربات خصوصی است.")
        return None


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _fail(message: str) -> None:
    print(f"❌ {message}", file=sys.stderr)
    raise SystemExit(1)


def load_settings() -> Settings:
    load_env_file(BASE_DIR / ".env")

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        _fail("BOT_TOKEN تنظیم نشده است.")

    hetzner_token = os.getenv("HETZNER_TOKEN", "").strip()
    if not hetzner_token:
        _fail("HETZNER_TOKEN تنظیم نشده است.")

    raw_ids = os.getenv("ALLOWED_USER_IDS", "").replace(",", " ").split()
    try:
        allowed_ids = frozenset(int(item) for item in raw_ids)
    except ValueError:
        _fail("ALLOWED_USER_IDS باید فقط شامل شناسه‌های عددی باشد.")

    if not allowed_ids:
        _fail(
            "ALLOWED_USER_IDS خالی است. برای امنیت، ربات بدون فهرست کاربران مجاز اجرا نمی‌شود."
        )

    try:
        timeout = float(os.getenv("REQUEST_TIMEOUT", "20"))
    except ValueError:
        timeout = 20.0

    return Settings(
        bot_token=bot_token,
        hetzner_token=hetzner_token,
        allowed_ids=allowed_ids,
        api_base=os.getenv("HETZNER_API_BASE", DEFAULT_BASE_URL).strip(),
        timeout=timeout,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
    )


async def on_error(event: ErrorEvent) -> None:
    log.error("unhandled update", exc_info=event.exception)
    update = event.update
    try:
        if update.callback_query:
            await update.callback_query.answer(
                "خطای غیرمنتظره؛ دوباره تلاش کن.", show_alert=True
            )
        elif update.message:
            await update.message.answer("❌ خطای غیرمنتظره رخ داد.")
    except Exception:  # noqa: BLE001 - best effort notification only
        pass


async def run() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    api = HetznerClient(
        settings.hetzner_token,
        base_url=settings.api_base,
        timeout=settings.timeout,
    )
    dispatcher = Dispatcher(storage=MemoryStorage())

    auth = AuthMiddleware(settings.allowed_ids)
    dispatcher.message.middleware(auth)
    dispatcher.callback_query.middleware(auth)

    dispatcher.include_router(router)
    dispatcher["api"] = api
    dispatcher.errors.register(on_error)

    try:
        me = await bot.get_me()
        log.info("connected to Telegram as @%s", me.username)

        await bot.set_my_commands(
            [
                BotCommand(command="start", description="منوی سرورها"),
                BotCommand(command="servers", description="لیست سرورها"),
                BotCommand(command="new", description="ساخت سرور جدید"),
                BotCommand(command="status", description="خلاصهٔ وضعیت"),
                BotCommand(command="id", description="شناسهٔ تلگرام من"),
                BotCommand(command="cancel", description="لغو عملیات"),
                BotCommand(command="help", description="راهنما"),
            ]
        )

        await dispatcher.start_polling(
            bot, allowed_updates=dispatcher.resolve_used_update_types()
        )
    except Exception as exc:  # noqa: BLE001 - surface config/network errors clearly
        log.error("ربات متوقف شد: %s", exc)
        raise SystemExit(1) from None
    finally:
        await api.aclose()
        await bot.session.close()


def main() -> None:
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    main()

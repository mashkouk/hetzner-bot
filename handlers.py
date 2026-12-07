"""Telegram handlers for the Hetzner management bot."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from hetzner import HetznerClient, HetznerError
from ui import (
    POWER_ACTIONS,
    back_keyboard,
    confirm_keyboard,
    create_summary,
    esc,
    images_keyboard,
    list_keyboard,
    list_text,
    locations_keyboard,
    monthly_net,
    server_card,
    server_keyboard,
    snapshots_keyboard,
    snapshots_text,
    status_badge,
    types_keyboard,
)

router = Router()
log = logging.getLogger(__name__)

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")

HELP_TEXT = (
    "🤖 <b>ربات مدیریت هتزنر</b>\n\n"
    "<b>دستورها</b>\n"
    "┠ /start — منوی سرورها\n"
    "┠ /servers — لیست سرورها\n"
    "┠ /new — ساخت سرور جدید\n"
    "┠ /status — خلاصهٔ وضعیت\n"
    "┠ /id — شناسهٔ تلگرام من\n"
    "┠ /cancel — لغو عملیات در جریان\n"
    "┖ /help — همین راهنما\n\n"
    "در کارت هر سرور: روشن/خاموش، ریاستارت، ریست، اسنپشات، تغییر نام و حذف.\n\n"
    "⚠️ عملیات حذف و بازگردانی دو مرحله تأیید دارند."
)


class Rename(StatesGroup):
    name = State()


class Create(StatesGroup):
    name = State()


# --------------------------------------------------------------------- helpers


async def show(cb: CallbackQuery, text: str, keyboard=None) -> None:
    """Edit the callback message, falling back to a fresh message."""
    if cb.message is None:
        await cb.bot.send_message(cb.from_user.id, text, reply_markup=keyboard)
        return
    try:
        await cb.message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            return
        await cb.bot.send_message(
            cb.message.chat.id, text, reply_markup=keyboard
        )


async def send_list(message: Message, api: HetznerClient, page: int = 0) -> None:
    try:
        servers = await api.list_servers()
    except HetznerError as exc:
        await message.answer(f"❌ {esc(exc.message)}")
        return
    servers.sort(key=lambda item: (item.get("name") or "").lower())
    await message.answer(list_text(servers), reply_markup=list_keyboard(servers, page))


async def create_start_payload(api: HetznerClient) -> tuple[str, object]:
    locations = await api.list_locations()
    locations.sort(key=lambda item: (item.get("country") or "", item.get("name") or ""))
    return "🌍 لوکیشن سرور جدید را انتخاب کن:", locations_keyboard(locations)


def _parse_int(value: str) -> int | None:
    return int(value) if value.isdigit() else None


# -------------------------------------------------------------------- commands


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, api: HetznerClient) -> None:
    await state.clear()
    await send_list(message, api)


@router.message(Command("servers", "list"))
async def cmd_servers(message: Message, api: HetznerClient) -> None:
    await send_list(message, api)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    await message.answer(
        f"🆔 شناسهٔ شما: <code>{message.from_user.id}</code>\n"
        f"شناسهٔ چت: <code>{message.chat.id}</code>"
    )


@router.message(Command("status"))
async def cmd_status(message: Message, api: HetznerClient) -> None:
    try:
        servers = await api.list_servers()
    except HetznerError as exc:
        await message.answer(f"❌ {esc(exc.message)}")
        return

    counts: dict[str, int] = {}
    for server in servers:
        status = server.get("status") or "unknown"
        counts[status] = counts.get(status, 0) + 1

    lines = ["📊 <b>وضعیت حساب هتزنر</b>", f"┠ کل سرورها: {len(servers)}"]
    for status in ("running", "off"):
        icon, label = status_badge(status)
        lines.append(f"┠ {icon} {label}: {counts.get(status, 0)}")
    changing = sum(
        value for key, value in counts.items() if key not in {"running", "off"}
    )
    lines.append(f"┖ در حال تغییر: {changing}")

    await message.answer(
        "\n".join(lines),
        reply_markup=list_keyboard(servers, 0),
    )


@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext, api: HetznerClient) -> None:
    await state.clear()
    try:
        text, keyboard = await create_start_payload(api)
    except HetznerError as exc:
        await message.answer(f"❌ {esc(exc.message)}")
        return
    await message.answer(text, reply_markup=keyboard)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("لغو شد.")


# --------------------------------------------------------------------- listing


@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery) -> None:
    await cb.answer()


@router.callback_query(F.data.startswith("list:"))
async def cb_list(cb: CallbackQuery, api: HetznerClient) -> None:
    await cb.answer()
    page = _parse_int(cb.data.split(":", 1)[1]) if ":" in cb.data else 0
    try:
        servers = await api.list_servers()
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return
    servers.sort(key=lambda item: (item.get("name") or "").lower())
    await show(cb, list_text(servers), list_keyboard(servers, page or 0))


@router.callback_query(F.data.startswith("srv:"))
async def cb_server(cb: CallbackQuery, api: HetznerClient) -> None:
    await cb.answer()
    server_id = _parse_int(cb.data.split(":", 1)[1])
    if server_id is None:
        return
    try:
        server = await api.get_server(server_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return
    await show(cb, server_card(server), server_keyboard(server))


# ------------------------------------------------------------------- power ops


@router.callback_query(F.data.startswith("act:"))
async def cb_action(cb: CallbackQuery, api: HetznerClient) -> None:
    parts = cb.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in POWER_ACTIONS:
        await cb.answer()
        return
    server_id = int(parts[1])
    action = parts[2]

    log.info(
        "power action=%s server=%s user=%s", action, server_id, cb.from_user.id
    )
    await cb.answer(f"⏳ {POWER_ACTIONS[action]}…")
    await show(cb, f"⏳ {POWER_ACTIONS[action]} سرور <code>{server_id}</code>…")

    try:
        result = await api.server_action(server_id, action)
        if result.get("id"):
            result = await api.wait_action(server_id, result["id"], timeout=30)

        if result.get("status") == "error":
            error = (result.get("error") or {}).get("message") or "خطای نامشخص"
            await show(
                cb,
                f"❌ {esc(POWER_ACTIONS[action])} ناموفق بود:\n{esc(error)}",
                back_keyboard(server_id),
            )
            return

        server = await api.get_server(server_id)
        await show(cb, server_card(server), server_keyboard(server))
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))


# ---------------------------------------------------------------------- delete


@router.callback_query(F.data.startswith("del:"))
async def cb_delete_confirm(cb: CallbackQuery, api: HetznerClient) -> None:
    await cb.answer()
    server_id = _parse_int(cb.data.split(":", 1)[1])
    if server_id is None:
        return
    try:
        server = await api.get_server(server_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    if (server.get("protection") or {}).get("delete"):
        await show(
            cb,
            "🔒 این سرور محافظت از حذف دارد. اول از پنل هتزنر محافظت را بردار.",
            back_keyboard(server_id),
        )
        return

    ipv4 = ((server.get("public_net") or {}).get("ipv4") or {}).get("ip") or "—"
    text = (
        "⚠️ <b>حذف سرور</b>\n\n"
        f"نام: <b>{esc(server.get('name'))}</b>\n"
        f"شناسه: <code>{server_id}</code>\n"
        f"IP: <code>{esc(ipv4)}</code>\n\n"
        "تمام دیسک و اطلاعات این سرور از بین می‌رود و قابل بازگشت نیست."
    )
    await show(
        cb,
        text,
        confirm_keyboard(
            f"delok:{server_id}", f"srv:{server_id}", "🗑 بله، حذف کن", "انصراف"
        ),
    )


@router.callback_query(F.data.startswith("delok:"))
async def cb_delete(cb: CallbackQuery, api: HetznerClient) -> None:
    server_id = _parse_int(cb.data.split(":", 1)[1])
    if server_id is None:
        await cb.answer()
        return
    await cb.answer("در حال حذف…")
    log.info("delete server=%s user=%s", server_id, cb.from_user.id)
    await show(cb, f"⏳ حذف سرور <code>{server_id}</code>…")

    try:
        await api.delete_server(server_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    try:
        servers = await api.list_servers()
    except HetznerError:
        servers = []
    servers.sort(key=lambda item: (item.get("name") or "").lower())
    await show(
        cb,
        f"🗑 سرور <code>{server_id}</code> حذف شد.\n\n" + list_text(servers),
        list_keyboard(servers, 0),
    )


# ---------------------------------------------------------------------- rename


@router.callback_query(F.data.startswith("ren:"))
async def cb_rename(cb: CallbackQuery, state: FSMContext, api: HetznerClient) -> None:
    await cb.answer()
    server_id = _parse_int(cb.data.split(":", 1)[1])
    if server_id is None:
        return
    try:
        server = await api.get_server(server_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    await state.clear()
    await state.set_state(Rename.name)
    await state.update_data(server_id=server_id)
    await cb.bot.send_message(
        cb.message.chat.id if cb.message else cb.from_user.id,
        f"✏️ نام جدید برای <b>{esc(server.get('name'))}</b> را بفرست.\n"
        "فقط حروف انگلیسی، عدد، نقطه، خط تیره و زیرخط.",
    )


@router.message(Rename.name, F.text, ~F.text.startswith("/"))
async def rename_name(
    message: Message, state: FSMContext, api: HetznerClient
) -> None:
    name = (message.text or "").strip()
    if not NAME_RE.fullmatch(name):
        await message.answer(
            "❌ نام باید با حرف یا عدد شروع شود و حداکثر ۶۳ نویسه باشد "
            "(حروف انگلیسی، عدد، `.`, `-`, `_`)."
        )
        return

    data = await state.get_data()
    server_id = data.get("server_id")
    if not server_id:
        await state.clear()
        await message.answer("جلسه منقضی شد؛ دوباره از کارت سرور تلاش کن.")
        return

    try:
        server = await api.rename_server(int(server_id), name)
    except HetznerError as exc:
        await message.answer(f"❌ {esc(exc.message)}")
        return

    await state.clear()
    await message.answer(server_card(server), reply_markup=server_keyboard(server))


# ------------------------------------------------------------------- snapshots


@router.callback_query(F.data.startswith("snap:"))
async def cb_snapshots(cb: CallbackQuery, api: HetznerClient) -> None:
    await cb.answer()
    server_id = _parse_int(cb.data.split(":", 1)[1])
    if server_id is None:
        return
    try:
        server = await api.get_server(server_id)
        snapshots = [
            image
            for image in await api.list_snapshots()
            if image.get("bound_to") in (server_id, None)
        ]
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return
    await show(
        cb,
        snapshots_text(server, snapshots),
        snapshots_keyboard(server_id, snapshots),
    )


@router.callback_query(F.data.startswith("snapnew:"))
async def cb_snapshot_create(cb: CallbackQuery, api: HetznerClient) -> None:
    server_id = _parse_int(cb.data.split(":", 1)[1])
    if server_id is None:
        await cb.answer()
        return
    await cb.answer("در حال ساخت اسنپشات…")
    await show(cb, f"⏳ ساخت اسنپشات از سرور <code>{server_id}</code>…")

    description = f"snapshot {datetime.now(timezone.utc):%Y-%m-%d %H:%M}"
    try:
        result = await api.create_snapshot(server_id, description)
        action = result.get("action") or {}
        if action.get("id"):
            await api.wait_action(server_id, action["id"], timeout=25)

        server = await api.get_server(server_id)
        snapshots = [
            image
            for image in await api.list_snapshots()
            if image.get("bound_to") in (server_id, None)
        ]
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    await show(
        cb,
        "✅ اسنپشات ساخته شد.\n\n" + snapshots_text(server, snapshots),
        snapshots_keyboard(server_id, snapshots),
    )


@router.callback_query(F.data.startswith("snapdel:"))
async def cb_snapshot_delete_confirm(
    cb: CallbackQuery, api: HetznerClient
) -> None:
    parts = cb.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await cb.answer()
        return
    image_id, server_id = int(parts[1]), int(parts[2])
    await cb.answer()

    try:
        image = await api.get_image(image_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    description = image.get("description") or image.get("name") or str(image_id)
    text = (
        "⚠️ <b>حذف اسنپشات</b>\n\n"
        f"<b>{esc(description)}</b>\n"
        f"شناسه: <code>{image_id}</code>\n"
        f"حجم: {image.get('size_gb') or '?'} GB\n\n"
        "این کار برگشت‌پذیر نیست."
    )
    await show(
        cb,
        text,
        confirm_keyboard(
            f"snapdelok:{image_id}:{server_id}",
            f"snap:{server_id}",
            "🗑 بله، حذف کن",
        ),
    )


@router.callback_query(F.data.startswith("snapdelok:"))
async def cb_snapshot_delete(cb: CallbackQuery, api: HetznerClient) -> None:
    parts = cb.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await cb.answer()
        return
    image_id, server_id = int(parts[1]), int(parts[2])
    await cb.answer("در حال حذف اسنپشات…")
    log.info(
        "delete snapshot=%s server=%s user=%s",
        image_id,
        server_id,
        cb.from_user.id,
    )

    try:
        await api.delete_image(image_id)
        server = await api.get_server(server_id)
        snapshots = [
            image
            for image in await api.list_snapshots()
            if image.get("bound_to") in (server_id, None)
        ]
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    await show(
        cb,
        "🗑 اسنپشات حذف شد.\n\n" + snapshots_text(server, snapshots),
        snapshots_keyboard(server_id, snapshots),
    )


@router.callback_query(F.data.startswith("rebuild:"))
async def cb_rebuild_confirm(cb: CallbackQuery, api: HetznerClient) -> None:
    parts = cb.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await cb.answer()
        return
    server_id, image_id = int(parts[1]), int(parts[2])
    await cb.answer()

    try:
        image = await api.get_image(image_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    description = image.get("description") or image.get("name") or str(image_id)
    text = (
        "⚠️ <b>بازگردانی سرور از اسنپشات</b>\n\n"
        f"اسنپشات: <b>{esc(description)}</b>\n"
        f"سرور: <code>{server_id}</code>\n\n"
        "دیسک فعلی سرور کاملاً پاک و با این اسنپشات جایگزین می‌شود. "
        "اطلاعات فعلی از بین می‌رود."
    )
    await show(
        cb,
        text,
        confirm_keyboard(
            f"rebuildok:{server_id}:{image_id}",
            f"snap:{server_id}",
            "♻️ بله، بازگردان",
        ),
    )


@router.callback_query(F.data.startswith("rebuildok:"))
async def cb_rebuild(cb: CallbackQuery, api: HetznerClient) -> None:
    parts = cb.data.split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await cb.answer()
        return
    server_id, image_id = int(parts[1]), int(parts[2])
    await cb.answer("در حال بازگردانی…")
    log.info(
        "rebuild server=%s image=%s user=%s",
        server_id,
        image_id,
        cb.from_user.id,
    )
    await show(cb, f"⏳ بازگردانی سرور <code>{server_id}</code> از اسنپشات…")

    try:
        result = await api.rebuild_server(server_id, image_id)
        action = result.get("action") or {}
        if action.get("id"):
            await api.wait_action(server_id, action["id"], timeout=30)
        server = await api.get_server(server_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}", back_keyboard(server_id))
        return

    text = server_card(server)
    password = result.get("root_password")
    if password:
        text += (
            f"\n\n🔑 رمز روت جدید: <code>{esc(password)}</code>\n"
            "⚠️ بلافاصله بعد از ورود عوضش کن."
        )
    await show(cb, text, server_keyboard(server))


# ------------------------------------------------------------------ create flow


@router.callback_query(F.data == "new:start")
async def cb_create_start(
    cb: CallbackQuery, state: FSMContext, api: HetznerClient
) -> None:
    await cb.answer()
    await state.clear()
    try:
        text, keyboard = await create_start_payload(api)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return
    await show(cb, text, keyboard)


@router.callback_query(F.data.startswith("new:loc:"))
async def cb_create_location(
    cb: CallbackQuery, state: FSMContext, api: HetznerClient
) -> None:
    location = cb.data.split(":", 2)[2]
    if not location:
        await cb.answer()
        return
    await cb.answer()

    try:
        server_types = await api.list_server_types()
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return

    server_types = [
        item
        for item in server_types
        if item.get("architecture") == "x86" and not item.get("deprecated")
    ]

    def price_key(item: dict) -> float:
        net = monthly_net(item, location)
        try:
            return float(net) if net else 1e9
        except (TypeError, ValueError):
            return 1e9

    server_types.sort(key=lambda item: (price_key(item), item.get("name") or ""))
    server_types = server_types[:10]

    await state.clear()
    await state.update_data(location=location)
    await show(
        cb,
        f"📍 لوکیشن: <b>{esc(location)}</b>\nمدل سرور را انتخاب کن:",
        types_keyboard(server_types, location),
    )


@router.callback_query(F.data.startswith("new:type:"))
async def cb_create_type(
    cb: CallbackQuery, state: FSMContext, api: HetznerClient
) -> None:
    name = cb.data.split(":", 2)[2]
    data = await state.get_data()
    location = data.get("location")
    if not location:
        await cb.answer("جلسه منقضی شد؛ /new را بزن.", show_alert=True)
        return
    await cb.answer()

    try:
        server_types = await api.list_server_types()
        images = await api.list_system_images()
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return

    server_type = next(
        (item for item in server_types if item.get("name") == name), None
    )
    if server_type is None:
        await show(cb, "❌ این مدل پیدا نشد؛ /new را بزن.")
        return

    images = [
        image
        for image in images
        if image.get("status") == "available" and not image.get("deprecated")
    ]
    images.sort(key=lambda item: item.get("created") or "", reverse=True)
    images = images[:10]

    await state.update_data(server_type=name)
    await show(
        cb,
        f"💻 مدل: <b>{esc(name)}</b> · "
        f"{server_type.get('cores')} vCPU / {server_type.get('memory')} GB\n"
        "🖥 سیستم‌عامل را انتخاب کن:",
        images_keyboard(images),
    )


@router.callback_query(F.data.startswith("new:img:"))
async def cb_create_image(
    cb: CallbackQuery, state: FSMContext, api: HetznerClient
) -> None:
    image_id = _parse_int(cb.data.split(":", 2)[2])
    data = await state.get_data()
    if image_id is None or not data.get("location") or not data.get("server_type"):
        await cb.answer("جلسه منقضی شد؛ /new را بزن.", show_alert=True)
        return
    await cb.answer()

    try:
        image = await api.get_image(image_id)
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return

    await state.update_data(
        image_id=image_id,
        image_name=image.get("description") or image.get("name") or str(image_id),
    )
    await state.set_state(Create.name)
    await show(
        cb,
        "✏️ نام سرور را بفرست.\n"
        "مثال: <code>web-1</code>\n"
        "فقط حروف انگلیسی، عدد، نقطه، خط تیره و زیرخط.",
    )


@router.message(Create.name, F.text, ~F.text.startswith("/"))
async def create_name(
    message: Message, state: FSMContext, api: HetznerClient
) -> None:
    name = (message.text or "").strip()
    if not NAME_RE.fullmatch(name):
        await message.answer(
            "❌ نام باید با حرف یا عدد شروع شود و حداکثر ۶۳ نویسه باشد "
            "(حروف انگلیسی، عدد، `.`, `-`, `_`)."
        )
        return

    data = await state.get_data()
    if not data.get("server_type") or not data.get("image_id"):
        await state.clear()
        await message.answer("جلسه منقضی شد؛ /new را بزن.")
        return

    try:
        server_types = await api.list_server_types()
    except HetznerError as exc:
        await message.answer(f"❌ {esc(exc.message)}")
        return

    server_type = next(
        (item for item in server_types if item.get("name") == data["server_type"]),
        None,
    )
    if server_type is None:
        await state.clear()
        await message.answer("این مدل دیگر موجود نیست؛ /new را بزن.")
        return

    await state.update_data(name=name)
    await state.set_state(None)
    image = {"description": data.get("image_name"), "name": data.get("image_name")}
    await message.answer(
        create_summary({**data, "name": name}, server_type, image),
        reply_markup=confirm_keyboard(
            "new:ok", "new:cancel", "🚀 بساز", "انصراف"
        ),
    )


@router.callback_query(F.data == "new:ok")
async def cb_create_ok(
    cb: CallbackQuery, state: FSMContext, api: HetznerClient
) -> None:
    data = await state.get_data()
    if not all(data.get(key) for key in ("name", "server_type", "image_id", "location")):
        await cb.answer("جلسه منقضی شد؛ /new را بزن.", show_alert=True)
        return
    await cb.answer("در حال ساخت سرور…")
    log.info(
        "create server=%s type=%s location=%s user=%s",
        data.get("name"),
        data.get("server_type"),
        data.get("location"),
        cb.from_user.id,
    )
    await show(cb, "⏳ در حال ساخت سرور…")

    try:
        result = await api.create_server(
            name=data["name"],
            server_type=data["server_type"],
            image=int(data["image_id"]),
            location=data["location"],
        )
    except HetznerError as exc:
        await state.clear()
        await show(cb, f"❌ {esc(exc.message)}", list_keyboard([], 0))
        return

    await state.clear()
    server = result.get("server") or {}
    password = result.get("root_password")

    if server.get("id"):
        try:
            server = await api.get_server(server["id"])
            text = server_card(server)
            if password:
                text += (
                    f"\n\n🔑 رمز روت: <code>{esc(password)}</code>\n"
                    "⚠️ بلافاصله بعد از ورود عوضش کن."
                )
            await show(cb, text, server_keyboard(server))
            return
        except HetznerError:
            pass

    text = (
        f"✅ سرور <b>{esc(server.get('name') or data.get('name'))}</b> ساخته شد "
        f"(شناسه <code>{server.get('id') or '?'}</code>)."
    )
    if password:
        text += (
            f"\n\n🔑 رمز روت: <code>{esc(password)}</code>\n"
            "⚠️ بلافاصله بعد از ورود عوضش کن."
        )
    await show(cb, text, list_keyboard([], 0))


@router.callback_query(F.data == "new:cancel")
async def cb_create_cancel(
    cb: CallbackQuery, state: FSMContext, api: HetznerClient
) -> None:
    await cb.answer()
    await state.clear()
    try:
        servers = await api.list_servers()
    except HetznerError as exc:
        await show(cb, f"❌ {esc(exc.message)}")
        return
    servers.sort(key=lambda item: (item.get("name") or "").lower())
    await show(cb, list_text(servers), list_keyboard(servers, 0))


# --------------------------------------------------------------------- fallback


@router.message(F.text)
async def fallback(message: Message) -> None:
    await message.answer("برای شروع /start را بزن. /help هم راهنماست.")


@router.callback_query()
async def fallback_callback(cb: CallbackQuery) -> None:
    await cb.answer("این دکمه قدیمی است؛ /start را بزن.")

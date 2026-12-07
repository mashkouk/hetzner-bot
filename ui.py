"""Telegram rendering helpers: texts, badges and inline keyboards."""

from __future__ import annotations

import html
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

PAGE_SIZE = 6

STATUS = {
    "running": ("🟢", "روشن"),
    "off": ("⚪️", "خاموش"),
    "starting": ("🟡", "در حال روشن شدن"),
    "stopping": ("🟡", "در حال خاموش شدن"),
    "rebooting": ("🟡", "در حال ریاستارت"),
    "rebuilding": ("🟡", "در حال بازسازی"),
    "migrating": ("🟡", "در حال انتقال"),
    "deleting": ("🔴", "در حال حذف"),
    "initializing": ("🟡", "در حال راه‌اندازی"),
    "unknown": ("❔", "نامشخص"),
}

POWER_ACTIONS = {
    "poweron": "روشن کردن",
    "poweroff": "خاموش کردن",
    "reboot": "ریاستارت",
    "shutdown": "خاموشی نرم",
    "reset": "ریست سخت",
}


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else "—"), quote=False)


def shorten(value: Any, limit: int = 30) -> str:
    text = str(value if value is not None else "—")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def status_badge(status: str | None) -> tuple[str, str]:
    return STATUS.get(status or "", STATUS["unknown"])


def fmt_bytes(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    units = ("B", "KB", "MB", "GB", "TB", "PB")
    index = 0
    while number >= 1000 and index < len(units) - 1:
        number /= 1000
        index += 1
    if index == 0:
        return f"{int(number)} B"
    return f"{number:.1f} {units[index]}"


def monthly_net(server_type: dict[str, Any], location: str) -> str | None:
    for price in server_type.get("prices") or []:
        if price.get("location") == location:
            return (price.get("price_monthly") or {}).get("net")
    return None


def fmt_price(server_type: dict[str, Any], location: str) -> str:
    net = monthly_net(server_type, location)
    return f"€{net}/ماه" if net else "—"


def button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _memory(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{float(value):g} GB"
    return "—"


# --------------------------------------------------------------------- servers


def server_card(server: dict[str, Any]) -> str:
    icon, label = status_badge(server.get("status"))
    public = server.get("public_net") or {}
    ipv4 = (public.get("ipv4") or {}).get("ip") or "—"
    stype = server.get("server_type") or {}
    datacenter = server.get("datacenter") or {}
    location = datacenter.get("location") or {}
    image = server.get("image") or {}
    os_name = image.get("description") or image.get("name") or "—"

    lines = [
        f"🖥 <b>{esc(server.get('name'))}</b>",
        f"┠ شناسه: <code>{server.get('id')}</code>",
        f"┠ وضعیت: {icon} {label}",
        f"┠ IPv4: <code>{esc(ipv4)}</code>",
        (
            f"┠ مدل: <code>{esc(stype.get('name') or '—')}</code> · "
            f"{stype.get('cores') or '?'} vCPU / {_memory(stype.get('memory'))}"
        ),
        f"┠ دیسک: {stype.get('disk') or '?'} GB",
        f"┠ دیتاسنتر: {esc(location.get('name'))}",
        f"┠ سیستم: {esc(os_name)}",
    ]

    created = (server.get("created") or "")[:10]
    if created:
        lines.append(f"┠ ساخت: {created}")

    traffic = fmt_bytes(server.get("outgoing_traffic"))
    included = server.get("included_traffic")
    if included is not None:
        lines.append(f"┖ ترافیک خروجی: {traffic} از {fmt_bytes(included)}")
    else:
        lines.append(f"┖ ترافیک خروجی: {traffic}")

    flags: list[str] = []
    protection = server.get("protection") or {}
    if protection.get("delete"):
        flags.append("🔒 محافظت از حذف")
    if protection.get("rebuild"):
        flags.append("🔒 محافظت از بازسازی")
    if server.get("locked"):
        flags.append("🔐 قفل موقت")
    if flags:
        lines.insert(-1, "┠ " + " | ".join(flags))

    return "\n".join(lines)


def list_text(servers: list[dict[str, Any]]) -> str:
    running = sum(1 for item in servers if item.get("status") == "running")
    return (
        "🖥 <b>سرورهای هتزنر</b>\n"
        f"┠ تعداد: {len(servers)}\n"
        f"┠ روشن: {running} | خاموش: {len(servers) - running}\n"
        "┖ برای مدیریت، روی سرور بزن:"
    )


def list_keyboard(
    servers: list[dict[str, Any]], page: int = 0
) -> InlineKeyboardMarkup:
    pages = max(1, (len(servers) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(page, 0), pages - 1)
    chunk = servers[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    rows: list[list[InlineKeyboardButton]] = []
    for server in chunk:
        icon, _ = status_badge(server.get("status"))
        rows.append(
            [button(f"{icon} {shorten(server.get('name'), 28)}", f"srv:{server['id']}")]
        )

    rows.append(
        [
            button("➕ سرور جدید", "new:start"),
            button("🔄 به‌روزرسانی", f"list:{page}"),
        ]
    )

    if pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(button("◀️", f"list:{page - 1}"))
        nav.append(button(f"{page + 1}/{pages}", "noop"))
        if page < pages - 1:
            nav.append(button("▶️", f"list:{page + 1}"))
        rows.append(nav)

    return InlineKeyboardMarkup(inline_keyboard=rows)


def server_keyboard(server: dict[str, Any]) -> InlineKeyboardMarkup:
    sid = server["id"]
    status = server.get("status")
    locked = bool(server.get("locked"))
    protection = server.get("protection") or {}

    rows: list[list[InlineKeyboardButton]] = []
    if not locked:
        if status == "off":
            rows.append([button("⚡️ روشن کردن", f"act:{sid}:poweron")])
        elif status == "running":
            rows.append(
                [
                    button("🔌 خاموش کردن", f"act:{sid}:poweroff"),
                    button("🔄 ریاستارت", f"act:{sid}:reboot"),
                ]
            )
            rows.append(
                [
                    button("⏹ خاموشی نرم", f"act:{sid}:shutdown"),
                    button("💥 ریست سخت", f"act:{sid}:reset"),
                ]
            )
        else:
            rows.append([button("⏳ در حال تغییر وضعیت…", "noop")])

    rows.append(
        [
            button("📸 اسنپشات‌ها", f"snap:{sid}"),
            button("✏️ تغییر نام", f"ren:{sid}"),
        ]
    )
    if not protection.get("delete") and not locked:
        rows.append([button("🗑 حذف سرور", f"del:{sid}")])

    rows.append(
        [
            button("🔄 به‌روزرسانی", f"srv:{sid}"),
            button("⬅️ لیست سرورها", "list:0"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_keyboard(server_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[button("⬅️ بازگشت به سرور", f"srv:{server_id}")]]
    )


def confirm_keyboard(
    yes_data: str,
    no_data: str,
    yes_text: str = "✅ بله",
    no_text: str = "انصراف",
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[button(yes_text, yes_data), button(no_text, no_data)]]
    )


# ------------------------------------------------------------------- snapshots


def snapshots_text(server: dict[str, Any], snapshots: list[dict[str, Any]]) -> str:
    lines = [
        f"📸 <b>اسنپشات‌های {esc(server.get('name'))}</b>",
        f"┖ تعداد: {len(snapshots)}",
    ]
    if not snapshots:
        lines.append("\nاسنپشاتی ندارد. با دکمهٔ زیر یکی بساز.")
        return "\n".join(lines)

    lines.append("")
    for image in snapshots[:8]:
        description = image.get("description") or image.get("name") or "بدون توضیح"
        bound = image.get("bound_to")
        if bound == server.get("id"):
            state = "متصل به همین سرور"
        elif bound:
            state = f"متصل به سرور {bound}"
        else:
            state = "آزاد"
        lines.append(
            f"• <b>{esc(shorten(description, 40))}</b>\n"
            f"  <code>{image.get('id')}</code> · "
            f"{image.get('size_gb') or '?'} GB · "
            f"{(image.get('created') or '')[:10]} · {esc(state)}"
        )
    return "\n".join(lines)


def snapshots_keyboard(
    server_id: int, snapshots: list[dict[str, Any]]
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for image in snapshots[:8]:
        description = image.get("description") or image.get("name") or f"#{image['id']}"
        rows.append(
            [
                button(
                    "♻️ " + shorten(description, 24),
                    f"rebuild:{server_id}:{image['id']}",
                ),
                button("🗑", f"snapdel:{image['id']}:{server_id}"),
            ]
        )
    rows.append([button("➕ اسنپشات جدید", f"snapnew:{server_id}")])
    rows.append([button("⬅️ سرور", f"srv:{server_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------------------------------------------------------------------- create


def locations_keyboard(locations: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    rows = [
        [
            button(
                f"{location.get('name')} · {location.get('city') or ''}".strip(),
                f"new:loc:{location.get('name')}",
            )
        ]
        for location in locations
    ]
    rows.append([button("⬅️ لیست سرورها", "list:0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def types_keyboard(
    server_types: list[dict[str, Any]], location: str
) -> InlineKeyboardMarkup:
    rows = []
    for stype in server_types:
        price = monthly_net(stype, location)
        label = (
            f"{stype.get('name')} · {stype.get('cores')}c/"
            f"{_memory(stype.get('memory')).replace(' GB', 'G')}"
            f"{' · €' + price if price else ''}"
        )
        rows.append([button(label, f"new:type:{stype.get('name')}")])
    rows.append([button("انصراف", "new:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def images_keyboard(images: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    rows = []
    for image in images:
        label = image.get("description") or image.get("name") or f"#{image.get('id')}"
        rows.append(
            [button(shorten(label, 36), f"new:img:{image.get('id')}")]
        )
    rows.append([button("انصراف", "new:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def create_summary(
    data: dict[str, Any],
    server_type: dict[str, Any],
    image: dict[str, Any],
) -> str:
    location = data.get("location") or "—"
    return (
        "🧾 <b>ساخت سرور جدید</b>\n"
        f"┠ نام: <code>{esc(data.get('name'))}</code>\n"
        f"┠ لوکیشن: {esc(location)}\n"
        f"┠ مدل: <code>{esc(server_type.get('name'))}</code> · "
        f"{server_type.get('cores') or '?'} vCPU / "
        f"{_memory(server_type.get('memory'))} / "
        f"{server_type.get('disk') or '?'} GB\n"
        f"┠ سیستم: {esc(image.get('description') or image.get('name'))}\n"
        f"┖ قیمت: {fmt_price(server_type, location)}\n\n"
        "با تأیید، سرور ساخته و روشن می‌شود و هزینه از حساب هتزنر کم می‌شود."
    )

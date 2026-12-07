from __future__ import annotations

import asyncio
import json

import httpx
import pytest

import ui
from handlers import NAME_RE
from hetzner import HetznerClient, HetznerError


def run(coro):
    return asyncio.run(coro)


def client(handler) -> HetznerClient:
    return HetznerClient("test-token", transport=httpx.MockTransport(handler))


def server(**overrides):
    data = {
        "id": 42,
        "name": "web-1",
        "status": "running",
        "created": "2026-01-02T03:04:05+00:00",
        "public_net": {"ipv4": {"ip": "203.0.113.7"}},
        "server_type": {
            "name": "cx22",
            "cores": 2,
            "memory": 4.0,
            "disk": 40,
            "prices": [
                {
                    "location": "fsn1",
                    "price_monthly": {"net": "3.79", "gross": "4.51"},
                }
            ],
        },
        "datacenter": {"location": {"name": "fsn1", "city": "Falkenstein"}},
        "image": {"description": "Ubuntu 24.04"},
        "protection": {"delete": False, "rebuild": False},
        "locked": False,
        "outgoing_traffic": 123456789,
        "included_traffic": 20 * 10**12,
    }
    data.update(overrides)
    return data


def callbacks(keyboard) -> list[str]:
    return [
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
    ]


# ------------------------------------------------------------------ API client


def test_list_servers_follows_pagination():
    pages = {
        1: {
            "servers": [server(id=1, name="a")],
            "meta": {"pagination": {"next_page": 2}},
        },
        2: {
            "servers": [server(id=2, name="b")],
            "meta": {"pagination": {"next_page": None}},
        },
    }
    seen = []

    def handler(request):
        page = int(request.url.params["page"])
        seen.append(page)
        return httpx.Response(200, json=pages[page])

    servers = run(client(handler).list_servers())
    assert [item["id"] for item in servers] == [1, 2]
    assert seen == [1, 2]


def test_unauthorized_error_is_friendly():
    def handler(request):
        return httpx.Response(
            401,
            json={"error": {"code": "unauthorized", "message": "unable to authenticate"}},
        )

    with pytest.raises(HetznerError) as info:
        run(client(handler).list_servers())

    assert info.value.status == 401
    assert "توکن" in str(info.value)


def test_conflict_keeps_api_message():
    def handler(request):
        return httpx.Response(
            409,
            json={
                "error": {
                    "code": "conflict",
                    "message": "server is already running",
                }
            },
        )

    with pytest.raises(HetznerError) as info:
        run(client(handler).server_action(42, "poweron"))

    assert "سازگار نیست" in str(info.value)
    assert "already running" in str(info.value)


def test_action_is_polled_until_done():
    calls = {"n": 0}

    def handler(request):
        if request.url.path.endswith("/poweron"):
            return httpx.Response(200, json={"action": {"id": 7, "status": "running"}})
        calls["n"] += 1
        status = "running" if calls["n"] == 1 else "success"
        return httpx.Response(200, json={"action": {"id": 7, "status": status}})

    async def scenario():
        api = client(handler)
        action = await api.server_action(42, "poweron")
        return await api.wait_action(42, action["id"], timeout=1, interval=0.001)

    final = run(scenario())
    assert final["status"] == "success"
    assert calls["n"] == 2


def test_create_server_payload():
    captured = {}

    def handler(request):
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            201,
            json={"server": {"id": 9, "name": "new"}, "root_password": "s3cret"},
        )

    result = run(
        client(handler).create_server(
            name="new", server_type="cx22", image=1, location="fsn1"
        )
    )

    assert captured["body"] == {
        "name": "new",
        "server_type": "cx22",
        "image": 1,
        "location": "fsn1",
        "start_after_create": True,
    }
    assert result["root_password"] == "s3cret"


def test_delete_and_rename_use_expected_methods():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, request.content))
        if request.method == "PUT":
            return httpx.Response(200, json={"server": server(name="renamed")})
        return httpx.Response(200, json={})

    api = client(handler)
    run(api.delete_server(42))
    renamed = run(api.rename_server(42, "renamed"))

    assert seen[0][:2] == ("DELETE", "/v1/servers/42")
    assert seen[1][:2] == ("PUT", "/v1/servers/42")
    assert json.loads(seen[1][2]) == {"name": "renamed"}
    assert renamed["name"] == "renamed"


# --------------------------------------------------------------------- render


def test_server_card_contains_key_facts():
    text = ui.server_card(server())
    assert "web-1" in text
    assert "203.0.113.7" in text
    assert "cx22" in text
    assert "fsn1" in text
    assert "Ubuntu 24.04" in text
    assert "🟢" in text


def test_server_card_escapes_names():
    text = ui.server_card(server(name="<b>pwn</b>"))
    assert "<b>pwn</b>" not in text
    assert "&lt;b&gt;pwn&lt;/b&gt;" in text


def test_server_keyboard_for_off_server_offers_poweron():
    keyboard = ui.server_keyboard(server(status="off"))
    assert "act:42:poweron" in callbacks(keyboard)


def test_server_keyboard_for_running_server_has_all_actions():
    data = callbacks(ui.server_keyboard(server()))
    for action in ("poweroff", "reboot", "shutdown", "reset"):
        assert f"act:42:{action}" in data


def test_protected_server_hides_delete_button():
    keyboard = ui.server_keyboard(
        server(protection={"delete": True, "rebuild": False})
    )
    assert "del:42" not in callbacks(keyboard)


def test_locked_server_hides_power_buttons():
    data = callbacks(ui.server_keyboard(server(locked=True)))
    assert not any(item.startswith("act:") for item in data)


def test_list_keyboard_paginates():
    servers = [server(id=index, name=f"s{index}") for index in range(1, 8)]
    page0 = ui.list_keyboard(servers, 0)
    assert "srv:1" in callbacks(page0)
    assert "srv:7" not in callbacks(page0)
    assert "list:1" in callbacks(page0)

    page1 = ui.list_keyboard(servers, 1)
    assert "srv:7" in callbacks(page1)


def test_callback_data_is_within_telegram_limit():
    long_name = "x" * 50
    keyboards = [
        ui.server_keyboard(server()),
        ui.list_keyboard([server(id=index) for index in range(1, 9)], 0),
        ui.snapshots_keyboard(
            42,
            [{"id": 987654, "description": long_name, "bound_to": 42}],
        ),
        ui.locations_keyboard([{"name": "fsn1", "city": "Falkenstein"}]),
        ui.types_keyboard(
            [
                {
                    "name": "cpx11",
                    "cores": 2,
                    "memory": 2,
                    "prices": [
                        {"location": "fsn1", "price_monthly": {"net": "5.00"}}
                    ],
                }
            ],
            "fsn1",
        ),
        ui.images_keyboard([{"id": 123456, "description": long_name}]),
    ]
    for keyboard in keyboards:
        for row in keyboard.inline_keyboard:
            for button in row:
                assert len(button.callback_data.encode("utf-8")) <= 64


def test_bytes_and_price_formatting():
    assert ui.fmt_bytes(None) == "—"
    assert ui.fmt_bytes(1024) == "1.0 KB"
    assert ui.fmt_bytes(20 * 10**12) == "20.0 TB"

    stype = server()["server_type"]
    assert ui.monthly_net(stype, "fsn1") == "3.79"
    assert ui.monthly_net(stype, "hel1") is None
    assert ui.fmt_price(stype, "fsn1") == "€3.79/ماه"


def test_create_summary_mentions_price_and_name():
    data = {"name": "api-1", "location": "fsn1", "server_type": "cx22"}
    stype = server()["server_type"]
    text = ui.create_summary(data, stype, {"description": "Ubuntu 24.04"})
    assert "api-1" in text
    assert "€3.79/ماه" in text


def test_name_validation():
    assert NAME_RE.fullmatch("web-1")
    assert NAME_RE.fullmatch("a" * 63)
    assert not NAME_RE.fullmatch("")
    assert not NAME_RE.fullmatch("-web")
    assert not NAME_RE.fullmatch("a" * 64)
    assert not NAME_RE.fullmatch("نام فارسی")

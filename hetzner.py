"""Async client for the Hetzner Cloud API.

Only the endpoints needed by the bot are implemented. Errors are converted
into :class:`HetznerError` with a Persian, user-facing message so handlers can
show them directly in Telegram.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://api.hetzner.cloud/v1"

STATUS_HINTS = {
    400: "درخواست نامعتبر است.",
    401: "توکن هتزنر نامعتبر یا لغو شده است.",
    403: "این توکن اجازهٔ این عملیات را ندارد.",
    404: "موردی با این شناسه پیدا نشد؛ شاید قبلاً حذف شده باشد.",
    409: "این عملیات با وضعیت فعلی سرور سازگار نیست.",
    422: "پارامترهای درخواست معتبر نیستند.",
    423: "سرور قفل است و فعلاً قابل تغییر نیست.",
    429: "محدودیت نرخ درخواست هتزنر؛ چند لحظه بعد دوباره تلاش کن.",
    500: "خطای داخلی سرویس هتزنر.",
    502: "دروازهٔ هتزنر پاسخ معتبری نداد.",
    503: "سرویس هتزنر موقتاً در دسترس نیست.",
}


class HetznerError(Exception):
    """API or transport failure with a message safe to show to the user."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


class HetznerClient:
    def __init__(
        self,
        token: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": "hetzner-telegram-bot/1.0",
            },
            timeout=httpx.Timeout(timeout),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------ core

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise HetznerError(
                "ارتباط با API هتزنر برقرار نشد؛ اینترنت سرور را بررسی کن."
            ) from exc

        if response.status_code >= 400:
            api_message = ""
            code = None
            try:
                payload = response.json() or {}
                error = payload.get("error") or {}
                api_message = str(error.get("message") or "")
                code = error.get("code")
            except ValueError:
                pass

            text = STATUS_HINTS.get(
                response.status_code, f"خطای API هتزنر (HTTP {response.status_code})"
            )
            if api_message and api_message.lower() not in text.lower():
                text = f"{text}\n{api_message}"
            raise HetznerError(text, status=response.status_code, code=code)

        if response.status_code == 204 or not response.content:
            return {}
        try:
            data = response.json()
        except ValueError as exc:
            raise HetznerError("پاسخ API قابل خواندن نبود.") from exc
        return data if isinstance(data, dict) else {"data": data}

    @staticmethod
    def _next_page(data: dict[str, Any]) -> int | None:
        pagination = (data.get("meta") or {}).get("pagination") or {}
        return pagination.get("next_page")

    # ---------------------------------------------------------------- servers

    async def list_servers(self) -> list[dict[str, Any]]:
        servers: list[dict[str, Any]] = []
        page: int | None = 1
        while page and len(servers) < 500:
            data = await self._request(
                "GET", "/servers", params={"page": page, "per_page": 50}
            )
            servers.extend(data.get("servers") or [])
            page = self._next_page(data)
        return servers

    async def get_server(self, server_id: int) -> dict[str, Any]:
        data = await self._request("GET", f"/servers/{server_id}")
        return data.get("server") or {}

    async def server_action(self, server_id: int, action: str) -> dict[str, Any]:
        data = await self._request(
            "POST", f"/servers/{server_id}/actions/{action}"
        )
        return data.get("action") or {}

    async def wait_action(
        self,
        server_id: int,
        action_id: int,
        *,
        timeout: float = 25.0,
        interval: float = 1.0,
    ) -> dict[str, Any]:
        """Poll an action until it finishes or the timeout expires."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        action: dict[str, Any] = {}
        while True:
            data = await self._request(
                "GET", f"/servers/{server_id}/actions/{action_id}"
            )
            action = data.get("action") or {}
            if action.get("status") in {"success", "error"}:
                return action
            if loop.time() >= deadline:
                return action
            await asyncio.sleep(interval)

    async def delete_server(self, server_id: int) -> dict[str, Any]:
        return await self._request("DELETE", f"/servers/{server_id}")

    async def rename_server(self, server_id: int, name: str) -> dict[str, Any]:
        data = await self._request(
            "PUT", f"/servers/{server_id}", json={"name": name}
        )
        return data.get("server") or {}

    async def create_server(
        self,
        *,
        name: str,
        server_type: str,
        image: int | str,
        location: str,
        start_after_create: bool = True,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/servers",
            json={
                "name": name,
                "server_type": server_type,
                "image": image,
                "location": location,
                "start_after_create": start_after_create,
            },
        )

    # --------------------------------------------------------------- snapshots

    async def list_snapshots(self) -> list[dict[str, Any]]:
        images: list[dict[str, Any]] = []
        page: int | None = 1
        while page and len(images) < 300:
            data = await self._request(
                "GET",
                "/images",
                params={"type": "snapshot", "page": page, "per_page": 50},
            )
            images.extend(data.get("images") or [])
            page = self._next_page(data)
        images.sort(key=lambda item: item.get("created") or "", reverse=True)
        return images

    async def get_image(self, image_id: int) -> dict[str, Any]:
        data = await self._request("GET", f"/images/{image_id}")
        return data.get("image") or {}

    async def create_snapshot(
        self, server_id: int, description: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/servers/{server_id}/actions/create_image",
            json={"type": "snapshot", "description": description},
        )

    async def delete_image(self, image_id: int) -> dict[str, Any]:
        return await self._request("DELETE", f"/images/{image_id}")

    async def rebuild_server(
        self, server_id: int, image_id: int
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/servers/{server_id}/actions/rebuild",
            json={"image": image_id},
        )

    # ----------------------------------------------------------------- catalog

    async def list_locations(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/locations", params={"per_page": 50})
        return data.get("locations") or []

    async def list_server_types(self) -> list[dict[str, Any]]:
        data = await self._request(
            "GET", "/server_types", params={"per_page": 50}
        )
        return data.get("server_types") or []

    async def list_system_images(self) -> list[dict[str, Any]]:
        data = await self._request(
            "GET",
            "/images",
            params={
                "type": "system",
                "architecture": "x86",
                "per_page": 50,
            },
        )
        return data.get("images") or []

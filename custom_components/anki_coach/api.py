"""Talks to the Anki MCP server."""
from __future__ import annotations

from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant


class CannotConnect(Exception):
    """The server does not answer."""


class WrongToken(Exception):
    """The server refuses the token."""


class Refused(Exception):
    """The server says no; the message is for the person."""


def assist_entries(hass: HomeAssistant, server: Server) -> list[ConfigEntry]:
    """What gives this server to Assist: entries of Home Assistant's own MCP integration."""
    return [e for e in hass.config_entries.async_entries("mcp") if e.data.get(CONF_URL) == server.mcp_url]


class Server:
    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self.url, self._token, self._session = url.rstrip("/"), token, session

    @property
    def mcp_url(self) -> str:
        """For Home Assistant's own MCP integration, which is only given an address."""
        return f"{self.url}/{self._token}/mcp"

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with self._session.post(
                f"{self.url}/api/{path}", json=body, allow_redirects=False,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=150, sock_connect=10),     # a first sync takes long
            ) as r:
                if r.status == 401:
                    raise WrongToken
                if r.status not in (200, 400):
                    raise CannotConnect
                answer = await r.json()
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise CannotConnect from None
        if not isinstance(answer, dict):
            raise CannotConnect
        if answer.get("error"):
            raise Refused(str(answer["error"]))
        return answer

    async def tool(self, name: str, **arguments: Any) -> dict[str, Any]:
        return await self._post(f"tool/{name}", arguments)

    async def connect(self, webhook_url: str, time_zone: str) -> dict[str, Any]:
        return await self._post("connect", {"webhook_url": webhook_url, "time_zone": time_zone})

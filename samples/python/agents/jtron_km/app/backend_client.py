"""Thin async client for the Jtron Maintenance RAG backend.

The backend uses cookie auth (jtron_session). We log in once at startup with a
service account and let httpx's cookie jar carry the cookie on later requests.

Per A2A task the flow is:
    1. ensure_logged_in()
    2. create_session(title) -> session_id
    3. stream_message(session_id, content) -> yields ("token"|"citation"|"error"|"done", payload)
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)


@dataclass
class BackendConfig:
    base_url: str
    email: str
    password: str
    request_timeout_s: float = 300.0
    connect_timeout_s: float = 10.0


class JtronBackendClient:
    def __init__(self, cfg: BackendConfig):
        self._cfg = cfg
        timeout = httpx.Timeout(cfg.request_timeout_s, connect=cfg.connect_timeout_s)
        # verify=False: the Jtron backend serves HTTPS with a self-signed cert
        # for LAN traffic. Both the KM agent and the backend live on the same
        # host, so the TLS is only there because the backend is a dual-purpose
        # (browser + API) server. Disabling verification is fine in this path.
        self._client = httpx.AsyncClient(
            base_url=cfg.base_url, timeout=timeout, verify=False
        )
        self._logged_in = False

    async def aclose(self) -> None:
        await self._client.aclose()

    async def ensure_logged_in(self) -> None:
        if self._logged_in:
            return
        resp = await self._client.post(
            "/auth/login",
            json={"email": self._cfg.email, "password": self._cfg.password},
        )
        resp.raise_for_status()
        self._logged_in = True
        logger.info("logged into jtron backend as %s", self._cfg.email)

    @staticmethod
    def _act_as(act_as: str | None) -> dict[str, str]:
        # The backend accepts this only from allow-listed service accounts
        # (ACT_AS_SERVICE_ACCOUNTS) and then saves the chat under that user.
        return {"X-Act-As-User": act_as} if act_as else {}

    async def create_session(
        self, title: str = "A2A conversation", act_as: str | None = None
    ) -> str:
        await self.ensure_logged_in()
        resp = await self._client.post(
            "/sessions", json={"title": title[:200]}, headers=self._act_as(act_as)
        )
        resp.raise_for_status()
        return resp.json()["id"]

    async def judge_scores(
        self, session_id: str, message_id: str, act_as: str | None = None
    ) -> dict | None:
        """The backend's stored LLM Judge result for one answer (or None)."""
        await self.ensure_logged_in()
        resp = await self._client.get(
            f"/sessions/{session_id}/messages", headers=self._act_as(act_as)
        )
        resp.raise_for_status()
        for m in resp.json():
            if str(m.get("id")) == message_id:
                return m.get("judge_scores")
        return None

    async def stream_message(
        self, session_id: str, content: str, act_as: str | None = None
    ) -> AsyncIterator[tuple[str, object]]:
        """POST /sessions/{id}/messages and yield parsed SSE events.

        Yields ("token", str), ("citation", dict), ("error", str), ("done", str).
        """
        await self.ensure_logged_in()
        async with self._client.stream(
            "POST",
            f"/sessions/{session_id}/messages",
            json={"content": content},
            headers={"Accept": "text/event-stream", **self._act_as(act_as)},
        ) as resp:
            resp.raise_for_status()
            # Server-sent events: an event's data may span several "data:" lines
            # (a token with a line break in it); they are joined with "\n", and
            # only the one space after "data:" is dropped. The event is complete
            # at the blank line that ends it.
            event, lines = "message", []
            async for raw in resp.aiter_lines():
                if raw == "":
                    if lines:
                        for item in self._sse_item(event, "\n".join(lines)):
                            yield item
                    event, lines = "message", []
                    continue
                if raw.startswith(":"):  # comment / keep-alive ping
                    continue
                if raw.startswith("event:"):
                    event = raw[len("event:") :].strip()
                    continue
                if raw.startswith("data:"):
                    value = raw[len("data:") :]
                    lines.append(value[1:] if value.startswith(" ") else value)
            if lines:  # stream ended without the final blank line
                for item in self._sse_item(event, "\n".join(lines)):
                    yield item

    @staticmethod
    def _sse_item(event: str, data: str) -> list[tuple[str, object]]:
        if event == "citation":
            try:
                return [("citation", json.loads(data))]
            except json.JSONDecodeError:
                return [("citation", {"raw": data})]
        return [(event, data)]

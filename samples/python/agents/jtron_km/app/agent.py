"""JtronKmAgent — streams answers from the Jtron RAG backend over A2A.

One jtron session row is created per A2A contextId, so a multi-turn A2A
conversation lands as one browsable thread in the backend's Postgres.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterable
from typing import Any

from app.backend_client import BackendConfig, JtronBackendClient

logger = logging.getLogger(__name__)


class JtronKmAgent:
    SUPPORTED_CONTENT_TYPES = ["text", "text/plain"]

    def __init__(self, cfg: BackendConfig):
        self._client = JtronBackendClient(cfg)
        # Keyed by (user, context): the backend session belongs to that user.
        self._session_by_context: dict[tuple[str | None, str], str] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get_or_create_session(
        self, context_id: str, first_query: str, user_email: str | None
    ) -> str:
        key = (user_email, context_id)
        session_id = self._session_by_context.get(key)
        if session_id is not None:
            return session_id
        title = first_query.strip().splitlines()[0][:80] or "A2A conversation"
        session_id = await self._client.create_session(title=title, act_as=user_email)
        self._session_by_context[key] = session_id
        logger.info(
            "mapped A2A context %s -> jtron session %s (user: %s)",
            context_id, session_id, user_email or "service account",
        )
        return session_id

    async def stream(
        self, query: str, context_id: str, user_email: str | None = None
    ) -> AsyncIterable[dict[str, Any]]:
        """Yield progress dicts shaped for the A2A executor.

        Each dict: {is_task_complete, require_user_input, content, citations?}.
        content is the cumulative answer text; citations is the final list.
        """
        session_id = await self._get_or_create_session(context_id, query, user_email)

        collected_text: list[str] = []
        citations: list[dict] = []
        saw_error: str | None = None

        try:
            async for event, payload in self._client.stream_message(
                session_id, query, act_as=user_email
            ):
                if event == "token":
                    collected_text.append(str(payload))
                    yield {
                        "is_task_complete": False,
                        "require_user_input": False,
                        "content": "".join(collected_text),
                    }
                elif event == "citation":
                    if isinstance(payload, dict):
                        citations.append(payload)
                elif event == "error":
                    saw_error = str(payload)
                    break
                elif event == "done":
                    break
        except Exception as exc:  # noqa: BLE001
            saw_error = f"backend call failed: {exc}"
            logger.exception("jtron backend stream failed")

        final_text = "".join(collected_text)
        if saw_error and not final_text:
            yield {
                "is_task_complete": False,
                "require_user_input": True,
                "content": f"[error] {saw_error}",
                "citations": citations,
            }
            return

        if saw_error:
            final_text += f"\n\n[warning] {saw_error}"

        yield {
            "is_task_complete": True,
            "require_user_input": False,
            "content": final_text or "(no response)",
            "citations": citations,
        }

"""A2A executor that bridges TaskUpdater <-> JtronKmAgent.stream()."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterable, AsyncIterator
from typing import Any

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    InternalError,
    Part,
    TaskState,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError

from app.agent import JtronKmAgent

logger = logging.getLogger(__name__)

# The host agent reads our event stream with a 30 s timeout, and the DGX answer
# plus the Judge's scoring can each take longer than that without producing an
# event. Send a bare "working" status whenever we have been silent this long.
_HEARTBEAT_S = 15.0


async def _with_heartbeat(
    items: AsyncIterable[dict[str, Any]], every: float
) -> AsyncIterator[dict[str, Any] | None]:
    """Yield items from `items`, or None after each `every` seconds of silence."""
    it = items.__aiter__()
    nxt = asyncio.ensure_future(it.__anext__())
    try:
        while True:
            done, _ = await asyncio.wait({nxt}, timeout=every)
            if not done:
                yield None
                continue
            try:
                item = nxt.result()
            except StopAsyncIteration:
                return
            yield item
            nxt = asyncio.ensure_future(it.__anext__())
    finally:
        if not nxt.done():
            nxt.cancel()


class JtronKmAgentExecutor(AgentExecutor):
    def __init__(self, agent: JtronKmAgent):
        self.agent = agent

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        query = context.get_user_input()
        task = context.current_task
        if not task:
            task = new_task(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.contextId)
        # Set by the host agent from the signed-in UI user. Absent (e.g. the
        # CLI test client) -> the chat is saved under the service account.
        metadata = (context.message.metadata if context.message else None) or {}
        user_email = metadata.get("user_email") or None

        try:
            async for item in _with_heartbeat(
                self.agent.stream(query, task.contextId, user_email), _HEARTBEAT_S
            ):
                if item is None:
                    await updater.update_status(TaskState.working)
                    continue
                is_complete = item["is_task_complete"]
                need_input = item["require_user_input"]
                content = item["content"]

                if not is_complete and not need_input:
                    await updater.update_status(
                        TaskState.working,
                        new_agent_text_message(content, task.contextId, task.id),
                    )
                elif need_input:
                    await updater.update_status(
                        TaskState.input_required,
                        new_agent_text_message(content, task.contextId, task.id),
                        final=True,
                    )
                    break
                else:
                    # content is the full Markdown reply: answer, References,
                    # and the LLM Judge's scores (see app/report.py).
                    await updater.add_artifact(
                        [Part(root=TextPart(text=content))], name="jtron_km_answer"
                    )
                    await updater.complete()
                    break
        except Exception as exc:  # noqa: BLE001
            logger.exception("jtron_km executor failure")
            raise ServerError(error=InternalError()) from exc

    async def cancel(self, request: RequestContext, event_queue: EventQueue):
        raise ServerError(error=UnsupportedOperationError())

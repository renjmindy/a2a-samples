"""A2A executor that bridges TaskUpdater <-> JtronKmAgent.stream()."""

from __future__ import annotations

import json
import logging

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
            async for item in self.agent.stream(query, task.contextId, user_email):
                is_complete = item["is_task_complete"]
                need_input = item["require_user_input"]
                content = item["content"]
                citations = item.get("citations") or []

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
                    parts = [Part(root=TextPart(text=content))]
                    if citations:
                        parts.append(
                            Part(
                                root=TextPart(
                                    text="\n\n---\nSources:\n"
                                    + json.dumps(citations, ensure_ascii=False, indent=2)
                                )
                            )
                        )
                    await updater.add_artifact(parts, name="jtron_km_answer")
                    await updater.complete()
                    break
        except Exception as exc:  # noqa: BLE001
            logger.exception("jtron_km executor failure")
            raise ServerError(error=InternalError()) from exc

    async def cancel(self, request: RequestContext, event_queue: EventQueue):
        raise ServerError(error=UnsupportedOperationError())

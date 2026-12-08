"""CLI smoke test for the Jtron KM A2A agent.

Usage:
    uv run python -m app.test_client                # defaults to http://localhost:9001
    uv run python -m app.test_client --base http://192.168.3.56:9001
    uv run python -m app.test_client --query "更換電源模組的標準步驟是什麼？"
"""

from __future__ import annotations

import asyncio
import json
import logging
from uuid import uuid4

import click
import httpx
from a2a.client import A2ACardResolver, A2AClient
from a2a.types import MessageSendParams, SendStreamingMessageRequest


async def _run(base_url: str, query: str, streaming: bool) -> None:
    logging.basicConfig(level=logging.INFO)
    timeout = httpx.Timeout(300.0, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout) as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=base_url)
        card = await resolver.get_agent_card()
        print("=== Agent Card ===")
        print(card.model_dump_json(indent=2, exclude_none=True))

        client = A2AClient(httpx_client=httpx_client, agent_card=card)

        # Note: no taskId on a new conversation — the server generates one.
        # Passing a client-made taskId tells the server "resume task X", which
        # errors (-32001) if X doesn't exist. For multi-turn, reuse the taskId
        # the server returned on the first turn.
        payload = {
            "message": {
                "role": "user",
                "parts": [{"kind": "text", "text": query}],
                "messageId": uuid4().hex,
                "contextId": uuid4().hex,
            }
        }

        if streaming:
            req = SendStreamingMessageRequest(
                id=str(uuid4()), params=MessageSendParams(**payload)
            )
            print("\n=== Streaming response ===")
            async for chunk in client.send_message_streaming(req):
                print(json.dumps(chunk.model_dump(mode="json", exclude_none=True), indent=2, ensure_ascii=False))
                print("---")
        else:
            from a2a.types import SendMessageRequest

            req = SendMessageRequest(
                id=str(uuid4()), params=MessageSendParams(**payload)
            )
            resp = await client.send_message(req)
            print("\n=== Response ===")
            print(json.dumps(resp.model_dump(mode="json", exclude_none=True), indent=2, ensure_ascii=False))


@click.command()
@click.option("--base", "base_url", default="http://localhost:9001", help="Agent base URL")
@click.option("--query", default="請問更換電源模組的標準步驟是什麼？")
@click.option("--streaming/--no-streaming", default=True)
def main(base_url: str, query: str, streaming: bool) -> None:
    asyncio.run(_run(base_url.rstrip("/"), query, streaming))


if __name__ == "__main__":
    main()

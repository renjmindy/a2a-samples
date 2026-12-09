"""Launch the Jtron KM A2A remote agent on 127.0.0.1:9002 by default.

Default is localhost-only because the KM agent is called from the mesop UI
on the same box. To expose externally, pass --host 0.0.0.0 and open the
chosen port in the firewall.
"""

from __future__ import annotations

import logging
import os
import sys

import click
import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from dotenv import load_dotenv

from app.agent import JtronKmAgent
from app.agent_executor import JtronKmAgentExecutor
from app.backend_client import BackendConfig

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MissingConfigError(RuntimeError):
    pass


def _load_backend_config() -> BackendConfig:
    # Use https (backend serves TLS with a self-signed cert for browser use)
    # and 127.0.0.1 not localhost (dodges IPv6 docker-proxy quirks).
    base_url = os.getenv("JTRON_BASE_URL", "https://127.0.0.1:9000")
    email = os.getenv("JTRON_SERVICE_EMAIL")
    password = os.getenv("JTRON_SERVICE_PASSWORD")
    if not email or not password:
        raise MissingConfigError(
            "JTRON_SERVICE_EMAIL and JTRON_SERVICE_PASSWORD must be set in .env"
        )
    return BackendConfig(base_url=base_url.rstrip("/"), email=email, password=password)


@click.command()
@click.option("--host", default="127.0.0.1", help="Interface to bind")
@click.option("--port", default=9002, help="TCP port")
@click.option(
    "--public-url",
    default=None,
    help="URL advertised in the agent card (e.g. http://127.0.0.1:9002/)",
)
def main(host: str, port: int, public_url: str | None) -> None:
    try:
        cfg = _load_backend_config()
    except MissingConfigError as e:
        logger.error("%s", e)
        sys.exit(1)

    advertised = public_url or f"http://{host}:{port}/"

    agent = JtronKmAgent(cfg)
    executor = JtronKmAgentExecutor(agent)

    capabilities = AgentCapabilities(streaming=True, pushNotifications=False)
    skill = AgentSkill(
        id="jtron_km_wiki",
        name="Jtron Maintenance KM / Wikipedia",
        description=(
            "Answers maintenance SOP, operating-procedure, and knowledge-base "
            "questions using the Jtron Maintenance RAG backend. Returns the "
            "answer plus citations (source document, page, snippet, score)."
        ),
        tags=["maintenance", "sop", "wiki", "km", "jtron"],
        examples=[
            "更換電源模組的標準步驟是什麼？",
            "測試軟體的 Log 要從哪個畫面匯出？",
        ],
    )
    agent_card = AgentCard(
        name="Jtron KM Agent",
        description="Maintenance knowledge-base agent backed by the Jtron RAG pipeline.",
        url=advertised,
        version="0.1.0",
        defaultInputModes=JtronKmAgent.SUPPORTED_CONTENT_TYPES,
        defaultOutputModes=JtronKmAgent.SUPPORTED_CONTENT_TYPES,
        capabilities=capabilities,
        skills=[skill],
    )

    handler = DefaultRequestHandler(
        agent_executor=executor,
        task_store=InMemoryTaskStore(),
    )
    server = A2AStarletteApplication(agent_card=agent_card, http_handler=handler)

    logger.info("Jtron KM agent card advertised at %s", advertised)
    logger.info("Backend: %s (user: %s)", cfg.base_url, cfg.email)

    uvicorn.run(server.build(), host=host, port=port)


if __name__ == "__main__":
    main()

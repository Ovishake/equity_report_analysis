"""The objects both front ends share, created once per process."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from dotenv import load_dotenv

from wcr.gui.gpu import GpuReader
from wcr.gui.logs import ActivityFeed, setup_gui_logging
from wcr.gui.ollama import OllamaClient
from wcr.gui.runs import RunStore
from wcr.gui.session import RunSession
from wcr.gui.settings import GuiSettings

log = logging.getLogger(__name__)


@dataclass
class Core:
    settings: GuiSettings
    feed: ActivityFeed
    ollama: OllamaClient
    store: RunStore
    session: RunSession
    gpu: GpuReader
    frontend: str

    def pick_llm(self, installed: list[str]) -> str | None:
        """The configured default if installed, else the first installed model."""
        if self.settings.default_llm in installed:
            return self.settings.default_llm
        return installed[0] if installed else None


def make_core(frontend: str, config: str = "config/gui.toml") -> Core:
    load_dotenv()                 # EDGAR_IDENTITY on the host; containers get it from env_file
    settings = GuiSettings.load(config)
    feed = setup_gui_logging(settings.log_dir, frontend, settings.activity_lines)
    ollama = OllamaClient(settings.ollama_url)
    store = RunStore(settings.runs_db, settings.audit_db)
    from wcr.gui.traced import TracedPipelineFactory     # Langfuse traces when .env has the keys
    session = RunSession(settings, ollama, store, make_pipeline=TracedPipelineFactory(frontend))
    log.info("core ready", extra={"frontend": frontend, "model": settings.default_llm})
    return Core(settings, feed, ollama, store, session, GpuReader(), frontend)

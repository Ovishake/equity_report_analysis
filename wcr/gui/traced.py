"""Langfuse tracing for GUI runs (same traces as `make run` / `wcr.traced_main`).

Tracing is OFF unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set (`.env`; the containers
get it through `env_file`). See `wcr.tracing` for what is sent and the safety rules.

Why a pipeline wrapper instead of a change in `session.py`: the constitution (v2.2.0) adds features
in new files. `RunSession` already takes a `make_pipeline` factory; this module supplies one whose
pipeline runs inside a `wcr.run` trace and whose assessor records one `wcr.assess` observation per
change. Session wrappers (progress, cancel) still attach to it exactly as before.
"""
from __future__ import annotations

import logging
import threading

from wcr.gui.compose import build_pipeline, enable_system_certs
from wcr.tracing import TracedAssessor, Tracing, TracingSettings

log = logging.getLogger(__name__)


class TracedPipeline:
    """Holds a real `Pipeline`; `run` goes through `Tracing.run_traced`, everything else passes through.

    `RunSession` reads and replaces `sec`, `comparer` and `assessor`, and reads `prompt_version`
    and `audit`; those land on the real pipeline, so its `run` uses the session's wrappers.
    """

    def __init__(self, inner, tracing: Tracing, tags: list[str], metadata: dict[str, str]):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_tracing", tracing)
        object.__setattr__(self, "_tags", tags)
        object.__setattr__(self, "_metadata", metadata)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def __setattr__(self, name, value) -> None:
        setattr(self._inner, name, value)

    def run(self, ticker: str, mode: str):
        try:
            return self._tracing.run_traced(self._inner, ticker, mode, tags=self._tags, metadata=self._metadata)
        finally:
            self._tracing.flush()      # send now: the GUI process lives on, nothing flushes at exit


class TracedPipelineFactory:
    """`make_pipeline` for `RunSession`. Langfuse is started on the first run (in the worker thread,
    so a slow or failing auth check never delays the page) and retried on later runs until it works."""

    def __init__(self, frontend: str, settings: TracingSettings | None = None, build=build_pipeline,
                 make_tracing=Tracing):
        self.frontend = frontend
        self.settings = settings or TracingSettings.from_env()
        self.build = build
        self.make_tracing = make_tracing      # tests pass one with an in-memory exporter
        self.tracing: Tracing | None = None
        self._mx = threading.Lock()
        enable_system_certs()          # RunSession skips this when given a factory; Langfuse needs it too
        log.info("gui tracing", extra={"frontend": frontend, "enabled": self.settings.enabled})

    def _tracing(self) -> Tracing:
        with self._mx:
            if self.tracing is None or (self.settings.enabled and not self.tracing.active):
                self.tracing = self.make_tracing(self.settings)
                if self.tracing.start():
                    log.info("langfuse tracing on", extra={"frontend": self.frontend})
            return self.tracing

    def __call__(self, gui, llm_model: str, embed_model: str, mode: str):
        pipeline = self.build(gui, llm_model, embed_model, mode)
        tracing = self._tracing()
        if not tracing.active:
            return pipeline
        pipeline.assessor = TracedAssessor(pipeline.assessor, tracing)
        return TracedPipeline(pipeline, tracing, tags=["gui", self.frontend],
                              metadata={"frontend": self.frontend, "embed_model": embed_model})

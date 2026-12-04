"""Optional Langfuse tracing for LLM calls (spec 008).

Tracing is OFF unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set (usually in `.env`).
When it is on:

- pydantic-ai's own OpenTelemetry instrumentation records every model request (model, tokens,
  latency). We do not wrap pydantic-ai; we only switch its instrumentation on.
- `Tracing.run_traced` opens one `wcr.run` trace per pipeline run.
- `TracedAssessor` opens one `wcr.assess` observation per change, with IDs, flags, labels,
  attempt count and an abstain-reason category.

Safety rules (constitution VIII, spec FR-006/FR-008/FR-009):

- No filing text (OLD/NEW, prompt, answer, rationale, evidence) is sent unless
  WCR_TRACE_CONTENT=1.
- Keys are never logged or printed. Warnings carry only an exception type name.
- Errors raised by the app are recorded on spans by type only; their messages may quote filing
  text, so they are caught before the span context manager would record them.
- A tracing failure never stops or changes a run: it logs one warning and falls back.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from wcr.models import Assessment, Candidate

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:3000"
_OFF = {"0", "false", "no", "off"}
_ON = {"1", "true", "yes", "on"}

VALIDATION_FAILED = "model output failed validation after retries"   # text from LlmAssessor


def _safe_url(url: str) -> str:
    """Drop any user:password@ part, so a URL can be shown without secrets."""
    try:
        parts = urlsplit(url)
        if parts.username or parts.password:
            host = parts.hostname or ""
            netloc = f"***@{host}" + (f":{parts.port}" if parts.port else "")
            return urlunsplit(parts._replace(netloc=netloc))
    except ValueError:
        return "<invalid url>"
    return url


def _flag(value: str | None) -> str:
    return (value or "").strip().lower()


@dataclass(frozen=True)
class TracingSettings:
    enabled: bool
    capture_content: bool
    public_key: str | None
    secret_key: str | None
    base_url: str

    @staticmethod
    def from_env(env: Mapping[str, str] | None = None) -> TracingSettings:
        """Read tracing settings from the environment (`.env` is loaded into it by the launcher)."""
        env = os.environ if env is None else env
        public_key = (env.get("LANGFUSE_PUBLIC_KEY") or "").strip() or None
        secret_key = (env.get("LANGFUSE_SECRET_KEY") or "").strip() or None
        switched_off = (_flag(env.get("WCR_TRACING")) in _OFF
                        or _flag(env.get("LANGFUSE_TRACING_ENABLED")) in _OFF)
        base_url = ((env.get("LANGFUSE_BASE_URL") or "").strip()
                    or (env.get("LANGFUSE_HOST") or "").strip()
                    or DEFAULT_BASE_URL)
        return TracingSettings(
            enabled=bool(public_key and secret_key) and not switched_off,
            capture_content=_flag(env.get("WCR_TRACE_CONTENT")) in _ON,
            public_key=public_key,
            secret_key=secret_key,
            base_url=base_url,
        )

    def __repr__(self) -> str:   # never show key values
        return (f"TracingSettings(enabled={self.enabled}, capture_content={self.capture_content}, "
                f"public_key={'set' if self.public_key else None}, "
                f"secret_key={'set' if self.secret_key else None}, base_url={_safe_url(self.base_url)!r})")

    __str__ = __repr__


def abstain_reason(a: Assessment | None, error: bool = False) -> str | None:
    """Map an assessment to a fixed category. The model's own rationale is never returned."""
    if error:
        return "error"
    if a is None or not a.abstain:
        return None
    if a.rationale.startswith("rewrite:"):
        return "rewrite"
    if a.rationale == VALIDATION_FAILED:
        return "validation_failed"
    return "model_abstained"


class AttemptCounter:
    """OTel span processor (duck-typed, no base class) that counts model requests.

    pydantic-ai names each model request span "chat <model>"; a retry is another such span.
    Assumes one assessment at a time, which matches the sequential `Pipeline.run`.
    """

    def __init__(self):
        self.count = 0

    def reset(self) -> None:
        self.count = 0

    def on_start(self, span, parent_context=None) -> None:
        pass

    def _on_ending(self, span) -> None:
        pass

    def on_end(self, span) -> None:
        if span.name.startswith("chat "):
            self.count += 1

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


class Tracing:
    """Start Langfuse + pydantic-ai instrumentation if configured; otherwise do nothing.

    Usage:
        tracing = Tracing(TracingSettings.from_env())
        tracing.start()
        run_id, results = tracing.run_traced(pipeline, "AAPL", "yoy")
        tracing.flush()
    """

    def __init__(self, settings: TracingSettings, *, tracer_provider=None, span_exporter=None,
                 check_auth: bool = True):
        self.settings = settings
        self.tracer_provider = tracer_provider
        self.span_exporter = span_exporter
        self.check_auth = check_auth
        self.client = None
        self.active = False
        self.attempts = AttemptCounter()
        self._warned = False

    def warn(self, reason: str) -> None:
        """Log at most one warning per Tracing object, with no text beyond a reason code."""
        if not self._warned:
            self._warned = True
            log.warning("tracing disabled", extra={"reason": reason})

    def start(self) -> bool:
        if not self.settings.enabled:
            return False
        try:
            from langfuse import Langfuse
            from opentelemetry.sdk.trace import TracerProvider
            from pydantic_ai import Agent
            from pydantic_ai.models.instrumented import InstrumentationSettings

            # Our own provider: never replace the process-wide OTel provider.
            provider = self.tracer_provider or TracerProvider()
            provider.add_span_processor(self.attempts)
            self.client = Langfuse(public_key=self.settings.public_key,
                                   secret_key=self.settings.secret_key,
                                   base_url=self.settings.base_url,
                                   tracer_provider=provider,
                                   span_exporter=self.span_exporter)
            if self.check_auth and not self.client.auth_check():
                raise AuthCheckFailed()
            Agent.instrument_all(InstrumentationSettings(
                tracer_provider=provider, include_content=self.settings.capture_content))
        except Exception as e:
            self.warn(type(e).__name__)
            self._close_client()
            return False
        self.tracer_provider = provider
        self.active = True
        return True

    def run_traced(self, pipeline, ticker: str, mode: str, *, tags: list[str] | None = None,
                   metadata: dict[str, Any] | None = None):
        """Run the pipeline inside one `wcr.run` trace. Returns exactly what `pipeline.run` returns.

        The bake-off (spec 004) can tag its runs to compare candidates in Langfuse:
            tracing.run_traced(pipeline, "AAPL", "yoy",
                               tags=["candidate:qwen2.5:3b|v1"], metadata={"bakeoff": "b1"})
        """
        if not self.active:
            return pipeline.run(ticker, mode)
        meta = {"ticker": ticker, "mode": mode, "model": pipeline.model,
                "prompt_version": pipeline.prompt_version, **(metadata or {})}
        meta = {str(k): str(v) for k, v in meta.items()}

        def open_spans(stack: ExitStack):
            from langfuse import propagate_attributes
            stack.enter_context(propagate_attributes(trace_name="wcr.run", metadata=meta,
                                                     tags=["wcr", ticker, mode, *(tags or [])]))
            return stack.enter_context(self.client.start_as_current_observation(
                name="wcr.run", as_type="span", metadata=meta))

        stack, span = self._open(open_spans)
        if span is None:
            return pipeline.run(ticker, mode)
        try:
            run_id, results = pipeline.run(ticker, mode)
        except Exception as e:      # recorded by type only (message may hold filing text)
            self._safe(span.update, level="ERROR", status_message=type(e).__name__)
            self._safe(stack.close)
            raise
        self._safe(span.update, metadata={"run_id": run_id, "changes": len(results),
                                          "abstained": sum(a.abstain for _, a in results)})
        self._safe(stack.close)
        return run_id, results

    def _open(self, open_spans):
        """Enter tracing context managers; on failure warn once and return (None, None)."""
        stack = ExitStack()
        try:
            return stack, open_spans(stack)
        except Exception as e:
            self.warn(type(e).__name__)
            self._safe(stack.close)
            return None, None

    def flush(self) -> None:
        if self.active and self.client is not None:
            self._safe(self.client.flush)

    def _safe(self, fn, *args, **kwargs) -> None:
        """Call a tracing function; a failure becomes one warning, never an exception."""
        try:
            fn(*args, **kwargs)
        except Exception as e:
            self.warn(type(e).__name__)

    def _close_client(self) -> None:
        if self.client is not None:
            try:
                self.client.shutdown()
            except Exception:
                pass
            self.client = None


class AuthCheckFailed(Exception):
    """Langfuse rejected the keys. Only the class name is ever logged."""


class TracedAssessor:
    """Holds a real assessor (no inheritance) and records one `wcr.assess` observation per call."""

    def __init__(self, inner, tracing: Tracing):
        self.inner = inner
        self.tracing = tracing

    def assess(self, c: Candidate) -> Assessment:
        t = self.tracing
        if not t.active:
            return self.inner.assess(c)

        content = t.settings.capture_content
        t.attempts.reset()

        def open_spans(stack: ExitStack):
            return stack.enter_context(t.client.start_as_current_observation(
                name="wcr.assess", as_type="span",
                metadata={"candidate_id": c.id, "section": c.section,
                          "numbers_changed": c.numbers_changed, "signal_changed": c.signal_changed},
                input={"section": c.section, "old": c.old, "new": c.new} if content else None))

        stack, span = t._open(open_spans)
        if span is None:
            return self.inner.assess(c)
        try:
            a = self.inner.assess(c)
        except Exception as e:      # recorded by type only (message may hold filing text)
            t._safe(span.update, level="ERROR", status_message=type(e).__name__,
                    output={"abstain_reason": abstain_reason(None, error=True)},
                    metadata={"attempts": t.attempts.count})
            t._safe(stack.close)
            raise
        output = {"abstain": a.abstain, "change_type": a.change_type,
                  "direction": a.direction, "abstain_reason": abstain_reason(a)}
        if content:
            output["rationale"] = a.rationale
            output["evidence"] = list(a.evidence)
        t._safe(span.update, output=output, metadata={"attempts": t.attempts.count})
        t._safe(stack.close)
        return a

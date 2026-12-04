"""One analysis run at a time, in a worker thread, with progress, cancel and token counts.

The pipeline is not changed: thin wrappers around its sec, comparer and assessor objects report the
stage, the number of items, and check the cancel flag between items.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from wcr.gui.ollama import OllamaClient, ServiceUnavailable
from wcr.gui.runs import RunSnapshot, RunStore
from wcr.gui.settings import GuiSettings
from wcr.gui.tokens import TokenCounter, TokenUsage
from wcr.models import Assessment, Candidate

log = logging.getLogger(__name__)

MODES = ("yoy", "sequential")
TICKER = re.compile(r"^[A-Z0-9.\-]{1,10}$")
ACTIVE = ("starting", "fetching", "embedding", "assessing", "stopping")

STAGE_TEXT = {
    "idle": "Ready",
    "starting": "Loading models…",
    "fetching": "Downloading the two 10-Q filings from SEC EDGAR…",
    "embedding": "Comparing sentences (embedding)…",
    "assessing": "Explaining each change with the reasoning model…",
    "stopping": "Stopping…",
    "completed": "Run complete",
    "cancelled": "Run cancelled",
    "failed": "Run failed",
}


class InvalidRequest(ValueError):
    """The user's input cannot start a run. The message is shown as is."""


class RunBusy(RuntimeError):
    """A run is already active (here or in the other front end)."""


class RunCancelled(Exception):
    """Raised inside the worker to stop the pipeline between items."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class RunRequest:
    ticker: str
    mode: str
    llm_model: str
    embed_model: str


def validate(ticker: str | None, mode: str | None, llm_model: str | None, embed_model: str | None,
             settings: GuiSettings) -> RunRequest:
    """Ticker: trimmed, upper-cased, 1-10 chars of A-Z, 0-9, `.` or `-`; empty rejected."""
    t = "".join((ticker or "").split()).upper()
    if not t:
        raise InvalidRequest("Enter an equity ticker, for example AAPL.")
    if not TICKER.match(t):
        raise InvalidRequest("A ticker has 1 to 10 letters, digits, '.' or '-'.")
    if mode not in MODES:
        raise InvalidRequest("Choose Sequential or YoY.")
    if not llm_model:
        raise InvalidRequest("Choose a reasoning model. Install one with `ollama pull qwen2.5:3b`.")
    if embed_model not in settings.embed_options:
        raise InvalidRequest("Choose an embedding model from the list.")
    return RunRequest(t, mode, llm_model, embed_model)


@dataclass(frozen=True)
class RunView:
    status: str = "idle"
    request: RunRequest | None = None
    run_id: str | None = None
    done: int = 0
    total: int | None = None
    tokens: TokenUsage = field(default_factory=TokenUsage)
    results: tuple[tuple[Candidate, Assessment], ...] = ()
    error: str | None = None
    started_at: str | None = None
    ended_at: str | None = None

    @property
    def active(self) -> bool:
        return self.status in ACTIVE

    @property
    def stage_text(self) -> str:
        return STAGE_TEXT.get(self.status, self.status)

    @property
    def progress(self) -> float | None:
        """0..1 while assessing, None when the total is not known yet."""
        if not self.total:
            return None
        return min(self.done / self.total, 1.0)


class RunLock:
    """One run at a time across processes (both containers share gui_data/).

    The file holds the start time; its modified time is a heartbeat, refreshed every `heartbeat_s`
    while the run is alive. A process killed mid-run (container restart, crash) stops the heartbeat,
    so its lock is taken over after `dead_after_s` instead of blocking runs for `stale_after_s`.
    """

    def __init__(self, path: str, stale_after_s: float = 7200, clock: Callable[[], float] = time.time,
                 heartbeat_s: float = 15, dead_after_s: float = 90):
        self.path = Path(path)
        self.stale_after_s = stale_after_s
        self.clock = clock
        self.heartbeat_s = heartbeat_s
        self.dead_after_s = dead_after_s
        self._beat_stop: threading.Event | None = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                reason = self._stale()
                if reason:
                    log.warning("stale run lock removed", extra={"reason": reason})
                    self.path.unlink(missing_ok=True)
                    continue
                return False
            with os.fdopen(fd, "w") as f:
                f.write(str(self.clock()))
            self._start_heartbeat()
            return True
        return False

    def _stale(self) -> str | None:
        """Why the existing lock may be removed, or None if its run still looks alive."""
        try:
            started = float(self.path.read_text().strip() or 0)
            beat = self.path.stat().st_mtime
        except (OSError, ValueError):
            return "unreadable"
        now = self.clock()
        if now - started > self.stale_after_s:
            return "older than limit"
        if now - beat > self.dead_after_s:
            return "no heartbeat"
        return None

    def _start_heartbeat(self) -> None:
        stop = self._beat_stop = threading.Event()

        def beat() -> None:
            while not stop.wait(self.heartbeat_s):
                try:
                    os.utime(self.path)
                except OSError:          # released, or the folder went away
                    return
        threading.Thread(target=beat, name="qre-lock-heartbeat", daemon=True).start()

    def release(self) -> None:
        if self._beat_stop is not None:
            self._beat_stop.set()
            self._beat_stop = None
        self.path.unlink(missing_ok=True)


# ---------- wrappers around the pipeline's parts ----------

class ProgressSec:
    def __init__(self, inner, session: RunSession):
        self.inner, self.session = inner, session

    def latest_pair(self, ticker, mode):
        self.session._set(status="fetching")
        new, old = self.inner.latest_pair(ticker, mode)
        self.session._accessions = (new.ref.accession_no, old.ref.accession_no)
        self.session._check_cancel()
        self.session._set(status="embedding")
        return new, old


class ProgressComparer:
    def __init__(self, inner, session: RunSession):
        self.inner, self.session = inner, session

    @property
    def embedder(self):   # Pipeline.run releases the embedder before the LLM step
        return self.inner.embedder

    @property
    def store(self):
        return getattr(self.inner, "store", None)

    def compare(self, new, old):
        candidates = self.inner.compare(new, old)
        self.session._check_cancel()
        self.session._set(status="assessing", total=len(candidates))
        log.info("changes found", extra={"run_id": self.session._run_id(), "total": len(candidates)})
        return candidates


class CancellableAssessor:
    def __init__(self, inner, session: RunSession):
        self.inner, self.session = inner, session

    def assess(self, c: Candidate) -> Assessment:
        self.session._check_cancel()
        a = self.inner.assess(c)
        self.session._add_result(c, a)
        return a


# ---------- the session ----------

def friendly(e: BaseException, ticker: str) -> str:
    """Turn an exception into a message for the screen (never a stack trace)."""
    name = type(e).__name__
    text = str(e)
    if isinstance(e, ServiceUnavailable) or name in ("APIConnectionError", "ConnectError", "ConnectTimeout") \
            or "Connection refused" in text and "11434" in text:
        return "Model service unavailable. Start Ollama and retry."
    if name == "ModelHTTPError" and "not found" in text.lower():
        return "The selected reasoning model is not installed in Ollama."
    if "EDGAR_IDENTITY" in text:
        return "SEC identity is missing: add EDGAR_IDENTITY (name and email) to .env."
    if "10-Q" in text or "NotFound" in name or "no company" in text.lower():
        return f"No 10-Q filings found for {ticker} in this mode."
    if name in ("ResponseHandlingException", "UnexpectedResponse") or "6333" in text:
        return "Vector store unavailable. Start Qdrant (make qdrant-up) and retry."
    if name in ("ConnectionError", "ReadTimeout", "Timeout", "SSLError"):
        return "Could not reach SEC EDGAR. Check the network and retry."
    return f"The analysis failed ({name}). See the activity log for details."


class RunSession:
    """Usage:
        session = RunSession(settings, ollama, store)
        session.start(validate("aapl", "yoy", "qwen2.5:3b", "snowflake/...", settings))
        session.view()          # poll once a second
        session.cancel()        # stop between items
        session.stop_model()    # cancel, then unload the reasoning model
    """

    def __init__(self, settings: GuiSettings, ollama: OllamaClient, store: RunStore,
                 make_pipeline: Callable | None = None, lock: RunLock | None = None):
        if make_pipeline is None:
            from wcr.gui.compose import build_pipeline, enable_system_certs
            enable_system_certs()
            make_pipeline = build_pipeline
        self.settings = settings
        self.ollama = ollama
        self.store = store
        self.make_pipeline = make_pipeline
        self.lock = lock or RunLock(settings.run_lock, settings.stale_lock_hours * 3600)
        self._mx = threading.Lock()
        self._view = RunView()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._tokens: TokenCounter | None = None
        self._accessions: tuple[str | None, str | None] = (None, None)
        self._prompt_version = "unknown"
        self._unload_after: str | None = None

    # --- public ---

    def view(self) -> RunView:
        with self._mx:
            v = self._view
        if self._tokens is not None and v.active:
            v = replace(v, tokens=self._tokens.usage(), run_id=v.run_id or self._tokens.run_id)
        return v

    def start(self, request: RunRequest) -> None:
        request = validate(request.ticker, request.mode, request.llm_model, request.embed_model, self.settings)
        with self._mx:
            if self._view.active:
                raise RunBusy("A run is already in progress.")
            if not self.lock.acquire():
                raise RunBusy("Another run is in progress.")
            self._cancel.clear()
            self._unload_after = None
            self._accessions = (None, None)
            self._view = RunView(status="starting", request=request, started_at=_now())
            self._thread = threading.Thread(target=self._work, args=(request,), name="qre-run", daemon=True)
            self._thread.start()
        log.info("run requested", extra={"ticker": request.ticker, "mode": request.mode,
                                         "llm_model": request.llm_model, "embed_model": request.embed_model})

    def cancel(self) -> bool:
        """True if a run was active and will stop."""
        with self._mx:
            if not self._view.active:
                return False
            self._cancel.set()
            self._view = replace(self._view, status="stopping")
        log.info("cancel requested", extra={"run_id": self._run_id()})
        return True

    def stop_model(self, model: str | None = None) -> str:
        """Cancel any active run, then unload the reasoning model. Returns a message for the screen."""
        v = self.view()
        model = model or (v.request.llm_model if v.request else None)
        cancelled = self.cancel()
        if cancelled and model:
            # A model call may still be in flight; Ollama would keep the model loaded after it.
            # The worker unloads again once the run has really stopped.
            self._unload_after = model
        loaded = [m.name for m in self.ollama.loaded()]
        targets = [model] if model in loaded else ([] if model else loaded)
        for name in targets:
            self.ollama.unload(name)
        log.info("stop model", extra={"model": model, "count": len(targets), "status": v.status})
        if cancelled:
            return "Run cancelled and model stopped."
        return "Model stopped." if targets else "Nothing was running."

    def unload_gpu(self) -> str:
        """Free every loaded model from RAM and VRAM. Not allowed during a run."""
        if self.view().active:
            raise RunBusy("Stop the run first.")
        loaded = self.ollama.loaded()
        for m in loaded:
            self.ollama.unload(m.name)
        log.info("gpu unload", extra={"count": len(loaded)})
        return f"Unloaded {len(loaded)} model(s) from the GPU." if loaded else "No model was loaded."

    def wait(self, timeout: float | None = None) -> None:
        """Tests and scripts: block until the worker ends."""
        if self._thread is not None:
            self._thread.join(timeout)

    # --- worker side ---

    def _run_id(self) -> str | None:
        return self._view.run_id or (self._tokens.run_id if self._tokens else None)

    def _set(self, **changes) -> None:
        with self._mx:
            if self._view.status == "stopping" and "status" in changes:
                changes.pop("status")          # keep showing "Stopping…" once asked
            self._view = replace(self._view, **changes)
        if "status" in changes:
            log.info("stage", extra={"run_id": self._run_id(), "stage": changes["status"]})

    def _add_result(self, c: Candidate, a: Assessment) -> None:
        with self._mx:
            self._view = replace(self._view, done=self._view.done + 1, results=self._view.results + ((c, a),))
            done, total = self._view.done, self._view.total
        log.info("change explained", extra={"run_id": self._run_id(), "done": done, "total": total,
                                            "candidate_id": c.id})

    def _check_cancel(self) -> None:
        if self._cancel.is_set():
            raise RunCancelled()

    def _work(self, req: RunRequest) -> None:
        counter = TokenCounter(thread_id=threading.get_ident()).attach()
        self._tokens = counter
        pipeline = None
        status, error = "failed", None
        t0 = time.perf_counter()
        try:
            pipeline = self.make_pipeline(self.settings, req.llm_model, req.embed_model, req.mode)
            self._prompt_version = getattr(pipeline, "prompt_version", "unknown")
            self._check_cancel()
            pipeline.sec = ProgressSec(pipeline.sec, self)
            pipeline.comparer = ProgressComparer(pipeline.comparer, self)
            pipeline.assessor = CancellableAssessor(pipeline.assessor, self)
            run_id, _ = pipeline.run(req.ticker, req.mode)
            with self._mx:
                self._view = replace(self._view, run_id=run_id)
            status = "completed"
        except RunCancelled:
            status = "cancelled"
        except Exception as e:   # shown as a friendly message; details go to the log
            error = friendly(e, req.ticker)
            log.exception("run failed", extra={"run_id": counter.run_id, "error": type(e).__name__})
        finally:
            counter.detach()
            self._close(pipeline)
            self._finish(req, status, error, counter, round(time.perf_counter() - t0, 1))
            self.lock.release()
            self._late_unload()

    def _late_unload(self) -> None:
        model, self._unload_after = self._unload_after, None
        if not model:
            return
        try:
            if any(m.name == model for m in self.ollama.loaded()):
                self.ollama.unload(model)
            log.info("model unloaded after stop", extra={"model": model})
        except Exception as e:
            log.warning("late unload failed", extra={"model": model, "error": type(e).__name__})

    def _finish(self, req: RunRequest, status: str, error: str | None, counter: TokenCounter,
                seconds: float) -> None:
        with self._mx:
            v = replace(self._view, status=status, error=error, tokens=counter.usage(),
                        run_id=self._view.run_id or counter.run_id, ended_at=_now())
            self._view = v
        log.info("run " + status, extra={"run_id": v.run_id, "status": status, "done": v.done, "total": v.total,
                                         "input_tokens": v.tokens.input_tokens,
                                         "output_tokens": v.tokens.output_tokens, "seconds": seconds})
        if status in ("completed", "cancelled") and v.run_id:
            try:
                self.store.save(RunSnapshot(
                    v.run_id, v.started_at or _now(), v.ended_at or _now(), req.ticker, req.mode, req.llm_model,
                    req.embed_model, self._prompt_version, self._accessions[0], self._accessions[1], status,
                    v.tokens.input_tokens, v.tokens.output_tokens, v.results))
            except Exception as e:
                log.exception("snapshot save failed", extra={"run_id": v.run_id, "error": type(e).__name__})

    @staticmethod
    def _close(pipeline) -> None:
        """Release the Qdrant folder lock and the audit connection of this run."""
        if pipeline is None:
            return
        comparer = getattr(pipeline, "comparer", None)
        store = getattr(comparer, "store", None)
        for obj in (store, getattr(pipeline, "audit", None)):
            close = getattr(obj, "close", None)
            if close:
                try:
                    close()
                except Exception:
                    pass

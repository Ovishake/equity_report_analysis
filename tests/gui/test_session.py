"""RunSession with a fake pipeline: no SEC, no models, no Ollama."""
import logging
import os
import threading
import time

import pytest

from tests.test_compare import filing
from wcr.gui.ollama import LoadedModel
from wcr.gui.runs import RunStore
from wcr.gui.session import (InvalidRequest, RunBusy, RunLock, RunRequest, RunSession, friendly,
                             validate)
from wcr.gui.settings import GuiSettings
from wcr.models import Assessment, Candidate

EMBED = "snowflake/snowflake-arctic-embed-xs"
SETTINGS = GuiSettings.load("config/gui.toml", env={})


def cand(i):
    return Candidate(id=f"c{i}", section="risk_factors", old=f"old {i}", new=f"new {i}",
                     similarity=0.9, unchanged=False)


class FakeSec:
    def latest_pair(self, ticker, mode):
        return filing("new-1", "2026-09-27"), filing("old-1", "2025-09-27")


class FakeComparer:
    def __init__(self, n):
        self.n = n
        self.embedder = object()

    def compare(self, new, old):
        return [cand(i) for i in range(self.n)]


class FakeAssessor:
    def __init__(self, gate: threading.Event | None = None):
        self.gate = gate
        self.log = logging.getLogger("wcr.assess")

    def assess(self, c):
        if self.gate:
            self.gate.wait(5)
        self.log.info("assessed", extra={"candidate_id": c.id, "input_tokens": 10, "output_tokens": 2})
        if c.id == "c1":
            return Assessment(change_type="other", direction="neutral", rationale="unsure", abstain=True)
        return Assessment(change_type="risk_added", direction="more_negative", evidence=("x y z",), rationale="r")


class FakePipeline:
    """Same shape as wcr.main.Pipeline.run: logs 'run started', then sec -> compare -> assess."""

    def __init__(self, n=3, gate=None, fail=None):
        self.sec, self.comparer, self.assessor = FakeSec(), FakeComparer(n), FakeAssessor(gate)
        self.prompt_version = "v1"
        self.fail = fail
        self.seen = {}

    def run(self, ticker, mode):
        logging.getLogger("wcr.main").info("run started", extra={"run_id": "run-1", "ticker": ticker})
        if self.fail:
            raise self.fail
        new, old = self.sec.latest_pair(ticker, mode)
        results = [(c, self.assessor.assess(c)) for c in self.comparer.compare(new, old)]
        return "run-1", results


class FakeOllama:
    def __init__(self, loaded=()):
        self._loaded = list(loaded)
        self.unloaded = []

    def loaded(self):
        return [LoadedModel(n, 1, 1) for n in self._loaded]

    def unload(self, name):
        self.unloaded.append(name)
        self._loaded.remove(name)


def make(tmp_path, pipeline=None, ollama=None, factory_seen=None):
    pipeline = pipeline or FakePipeline()

    def factory(settings, llm, embed, mode):
        if factory_seen is not None:
            factory_seen.update(llm=llm, embed=embed, mode=mode)
        return pipeline
    store = RunStore(str(tmp_path / "runs.sqlite"))
    return RunSession(SETTINGS, ollama or FakeOllama(), store, make_pipeline=factory,
                      lock=RunLock(str(tmp_path / "run.lock"))), store


def req(ticker="aapl", mode="yoy", llm="qwen2.5:3b", embed=EMBED):
    return RunRequest(ticker, mode, llm, embed)


def wait_until(pred, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.01)
    return False


# ---------- validation (FR-002, FR-003) ----------

def test_ticker_is_trimmed_and_upper_cased():
    assert validate("  brk.b ", "yoy", "m", EMBED, SETTINGS).ticker == "BRK.B"


@pytest.mark.parametrize("ticker", ["", "   ", "AA PL$", "ABCDEFGHIJK", None])
def test_bad_tickers_are_rejected(ticker):
    with pytest.raises(InvalidRequest):
        validate(ticker, "yoy", "m", EMBED, SETTINGS)


def test_bad_mode_model_or_embedder_rejected():
    with pytest.raises(InvalidRequest):
        validate("AAPL", "weekly", "m", EMBED, SETTINGS)
    with pytest.raises(InvalidRequest):
        validate("AAPL", "yoy", "", EMBED, SETTINGS)
    with pytest.raises(InvalidRequest):
        validate("AAPL", "yoy", "m", "not/in-list", SETTINGS)


# ---------- a full run (US1, US2, FR-022) ----------

def test_run_completes_and_saves_snapshot(tmp_path):
    seen = {}
    session, store = make(tmp_path, factory_seen=seen)
    session.start(req())
    session.wait(5)
    v = session.view()
    assert v.status == "completed" and v.run_id == "run-1"
    assert (v.done, v.total) == (3, 3)
    assert v.tokens.input_tokens == 30 and v.tokens.output_tokens == 6
    assert seen == {"llm": "qwen2.5:3b", "embed": EMBED, "mode": "yoy"}

    snap = store.get("run-1")
    assert snap.status == "completed" and snap.ticker == "AAPL"
    assert snap.llm_model == "qwen2.5:3b" and snap.embed_model == EMBED
    assert len(snap.findings) == 3 and snap.abstained == 1          # abstained kept (FR-007)
    assert snap.input_tokens == 30 and snap.new_accession == "new-1"
    assert not (tmp_path / "run.lock").exists()


def test_tokens_grow_while_running(tmp_path):
    gate = threading.Event()
    session, _ = make(tmp_path, pipeline=FakePipeline(n=3, gate=gate))
    session.start(req())
    assert wait_until(lambda: session.view().status == "assessing")
    assert session.view().tokens.total == 0
    gate.set()
    session.wait(5)
    assert session.view().tokens.total == 36


def test_second_start_is_busy(tmp_path):
    gate = threading.Event()
    session, _ = make(tmp_path, pipeline=FakePipeline(gate=gate))
    session.start(req())
    with pytest.raises(RunBusy):
        session.start(req())
    gate.set()
    session.wait(5)


def test_lock_held_by_other_process_is_busy(tmp_path):
    session, _ = make(tmp_path)
    (tmp_path / "run.lock").write_text(str(time.time()))
    with pytest.raises(RunBusy, match="Another run"):
        session.start(req())


def test_stale_lock_is_ignored(tmp_path):
    session, _ = make(tmp_path)
    (tmp_path / "run.lock").write_text(str(time.time() - 3 * 3600))
    session.start(req())
    session.wait(5)
    assert session.view().status == "completed"


def test_lock_of_killed_run_is_taken_over(tmp_path):
    """A container restarted mid-run leaves its lock behind; no heartbeat means it is dead."""
    session, _ = make(tmp_path)
    lock = tmp_path / "run.lock"
    lock.write_text(str(time.time() - 300))           # started 5 minutes ago, well under the 2-hour limit
    old = time.time() - 120
    os.utime(lock, (old, old))                         # last heartbeat 2 minutes ago
    session.start(req())
    session.wait(5)
    assert session.view().status == "completed"


def test_heartbeat_keeps_a_long_run_locked(tmp_path):
    path = tmp_path / "run.lock"
    owner = RunLock(str(path), heartbeat_s=0.05, dead_after_s=0.5)
    other = RunLock(str(path), heartbeat_s=0.05, dead_after_s=0.5)
    assert owner.acquire()
    time.sleep(1.0)                                    # longer than dead_after_s: only the heartbeat saves it
    assert not other.acquire()
    owner.release()
    assert other.acquire()
    other.release()


def test_failure_is_friendly_and_not_saved(tmp_path):
    session, store = make(tmp_path, pipeline=FakePipeline(fail=ValueError("need at least two 10-Q filings")))
    session.start(req("zzzz"))
    session.wait(5)
    v = session.view()
    assert v.status == "failed"
    assert v.error == "No 10-Q filings found for ZZZZ in this mode."
    assert store.list() == []
    assert not (tmp_path / "run.lock").exists()


def test_friendly_messages():
    class APIConnectionError(Exception):
        pass
    assert "Model service unavailable" in friendly(APIConnectionError("x"), "T")
    assert "EDGAR_IDENTITY" in friendly(ValueError("EDGAR_IDENTITY is not set"), "T")
    assert "Traceback" not in friendly(RuntimeError("boom"), "T")


# ---------- cancel and stop (US4) ----------

def test_cancel_saves_cancelled_snapshot_with_partial_results(tmp_path):
    gate = threading.Event()
    session, store = make(tmp_path, pipeline=FakePipeline(n=5, gate=gate))
    session.start(req())
    assert wait_until(lambda: session.view().status == "assessing")
    assert session.cancel()
    assert session.view().status == "stopping"
    gate.set()                       # the item in flight finishes, then the run stops
    session.wait(5)
    v = session.view()
    assert v.status == "cancelled" and 1 <= v.done < 5
    snap = store.get("run-1")
    assert snap.status == "cancelled" and len(snap.findings) == v.done


def test_cancel_when_idle_does_nothing(tmp_path):
    session, _ = make(tmp_path)
    assert session.cancel() is False
    assert session.view().status == "idle"


def test_stop_model_while_running_cancels_then_unloads(tmp_path):
    gate = threading.Event()
    ollama = FakeOllama(loaded=["qwen2.5:3b"])
    session, store = make(tmp_path, pipeline=FakePipeline(n=5, gate=gate), ollama=ollama)
    session.start(req())
    assert wait_until(lambda: session.view().status == "assessing")
    msg = session.stop_model()
    gate.set()
    session.wait(5)
    assert msg == "Run cancelled and model stopped."
    assert ollama.unloaded == ["qwen2.5:3b"]
    assert ollama.loaded() == []


def test_stop_model_unloads_again_after_in_flight_call(tmp_path):
    """The model call in flight reloads the model; the worker unloads it once the run ends."""
    gate = threading.Event()
    ollama = FakeOllama(loaded=["qwen2.5:3b"])
    pipeline = FakePipeline(n=5, gate=gate)
    session, store = make(tmp_path, pipeline=pipeline, ollama=ollama)
    session.start(req())
    assert wait_until(lambda: session.view().status == "assessing")
    session.stop_model()
    ollama._loaded.append("qwen2.5:3b")      # Ollama keeps it after the in-flight request
    gate.set()
    session.wait(5)
    assert ollama.loaded() == [] and ollama.unloaded == ["qwen2.5:3b", "qwen2.5:3b"]
    assert session.view().status == "cancelled"
    assert store.get("run-1").status == "cancelled"


def test_stop_model_when_idle(tmp_path):
    ollama = FakeOllama(loaded=["qwen2.5:3b"])
    session, _ = make(tmp_path, ollama=ollama)
    assert session.stop_model("qwen2.5:3b") == "Model stopped."
    assert session.stop_model("qwen2.5:3b") == "Nothing was running."


def test_unload_gpu(tmp_path):
    ollama = FakeOllama(loaded=["a", "b"])
    session, _ = make(tmp_path, ollama=ollama)
    assert session.unload_gpu() == "Unloaded 2 model(s) from the GPU."
    assert session.unload_gpu() == "No model was loaded."


def test_unload_gpu_refused_during_run(tmp_path):
    gate = threading.Event()
    session, _ = make(tmp_path, pipeline=FakePipeline(gate=gate))
    session.start(req())
    with pytest.raises(RunBusy):
        session.unload_gpu()
    gate.set()
    session.wait(5)

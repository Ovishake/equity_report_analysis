"""Offline tests for wcr.tracing (spec 008). No network, no Ollama, no Langfuse server.

Spans go to an in-memory OpenTelemetry exporter. Langfuse keeps one client per public key,
so each test uses a fresh random key and the clients are reset afterwards.
"""
import json
import logging
import uuid

import pytest
from langfuse._client.resource_manager import LangfuseResourceManager
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from tests.test_compare import DIM, FakeEmbedder
from tests.test_pipeline import FakeAssessor, FakeSec
from wcr.assess import LlmAssessor
from wcr.audit import AuditLog
from wcr.compare import Comparer
from wcr.main import Pipeline
from wcr.models import Assessment, Candidate
from wcr.store import SentenceStore
from wcr.tracing import (AttemptCounter, TracedAssessor, Tracing, TracingSettings,
                         abstain_reason)

MARKER = "ZZ-FILING-TEXT"
SECRET = "sk-lf-TOP-SECRET-VALUE"
OBS_META = "langfuse.observation.metadata."
TRACE_META = "langfuse.trace.metadata."


# --- fixtures and helpers ------------------------------------------------------

@pytest.fixture(autouse=True)
def clean_global_state():
    """pydantic-ai instrumentation and Langfuse clients are process-wide: restore both."""
    saved = Agent._instrument_default
    yield
    Agent.instrument_all(saved)
    LangfuseResourceManager.reset()


def settings(enabled=True, content=False, base_url="http://127.0.0.1:9") -> TracingSettings:
    return TracingSettings(enabled=enabled, capture_content=content,
                           public_key=f"pk-lf-test-{uuid.uuid4().hex}", secret_key=SECRET,
                           base_url=base_url)


def started(content=False) -> tuple[Tracing, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    tracing = Tracing(settings(content=content), span_exporter=exporter, check_auth=False)
    assert tracing.start() is True
    return tracing, exporter


def spans(tracing: Tracing, exporter: InMemorySpanExporter) -> list:
    tracing.flush()
    return list(exporter.get_finished_spans())


def named(all_spans, name):
    return [s for s in all_spans if s.name == name]


def meta(attrs, key, prefix=OBS_META):
    """Langfuse stores metadata values JSON-encoded."""
    return json.loads(attrs[prefix + key])


def all_attribute_text(all_spans) -> str:
    return "\n".join(f"{k}={v}" for s in all_spans for k, v in (s.attributes or {}).items())


def pipeline(tmp_path, assessor, tag="p"):
    store = SentenceStore(path=str(tmp_path / f"q-{tag}"), dim=DIM)
    audit = AuditLog(str(tmp_path / f"audit-{tag}.sqlite"))
    p = Pipeline(FakeSec(), Comparer(FakeEmbedder(), store, match_min=0.7),
                 assessor, audit, model="fake", prompt_version="v0")
    return p, store, audit


class MarkerAssessor:
    """Answers with filing-like text in rationale and evidence."""

    def assess(self, c):
        return Assessment(change_type="risk_added", direction="more_negative",
                          evidence=(f"{MARKER} evidence",), rationale=f"{MARKER} rationale")


class BoomAssessor:
    def assess(self, c):
        raise RuntimeError(f"failed on {MARKER}")


def candidate(**kw) -> Candidate:
    base = dict(id="c1", section="risk_factors", old=f"We may face delays {MARKER}.",
                new=f"We will face delays {MARKER}.", similarity=0.9, unchanged=False,
                signal_changed=True)
    return Candidate(**(base | kw))


# --- settings (T003, T006) -------------------------------------------------------

def test_no_keys_means_off():
    assert TracingSettings.from_env({}).enabled is False
    assert TracingSettings.from_env({"LANGFUSE_PUBLIC_KEY": "pk"}).enabled is False
    assert TracingSettings.from_env({"LANGFUSE_PUBLIC_KEY": " ", "LANGFUSE_SECRET_KEY": " "}).enabled is False


def test_both_keys_turn_tracing_on_with_local_default_url():
    s = TracingSettings.from_env({"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"})
    assert s.enabled is True and s.capture_content is False
    assert s.base_url == "http://localhost:3000"


@pytest.mark.parametrize("switch", [("WCR_TRACING", "false"), ("WCR_TRACING", "0"),
                                    ("LANGFUSE_TRACING_ENABLED", "False")])
def test_kill_switches(switch):
    env = {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk", switch[0]: switch[1]}
    assert TracingSettings.from_env(env).enabled is False


def test_content_capture_is_opt_in():
    assert TracingSettings.from_env({"WCR_TRACE_CONTENT": "TRUE"}).capture_content is True
    assert TracingSettings.from_env({"WCR_TRACE_CONTENT": "1"}).capture_content is True
    assert TracingSettings.from_env({"WCR_TRACE_CONTENT": "maybe"}).capture_content is False
    assert TracingSettings.from_env({}).capture_content is False


def test_base_url_prefers_base_url_then_host():
    assert TracingSettings.from_env({"LANGFUSE_HOST": "http://h"}).base_url == "http://h"
    assert TracingSettings.from_env({"LANGFUSE_HOST": "http://h",
                                     "LANGFUSE_BASE_URL": "http://b"}).base_url == "http://b"


def test_repr_never_shows_keys():
    s = TracingSettings.from_env({"LANGFUSE_PUBLIC_KEY": "pk-lf-PUBLIC", "LANGFUSE_SECRET_KEY": SECRET})
    for text in (repr(s), str(s), f"{s}"):
        assert SECRET not in text and "pk-lf-PUBLIC" not in text and "set" in text


def test_repr_hides_credentials_in_url():
    s = TracingSettings.from_env({"LANGFUSE_BASE_URL": "https://user:hunter2@lf.example:3000/x"})
    assert "hunter2" not in repr(s) and "user" not in repr(s) and "lf.example:3000" in repr(s)


# --- start-up (T004, T005, T006) -------------------------------------------------

def test_disabled_start_does_nothing():
    before = Agent._instrument_default
    t = Tracing(settings(enabled=False))
    assert t.start() is False and t.active is False and t.client is None
    assert Agent._instrument_default is before


def test_unreachable_server_disables_tracing_with_one_safe_warning(caplog):
    caplog.set_level(logging.WARNING, logger="wcr.tracing")
    before = Agent._instrument_default
    t = Tracing(settings(), check_auth=True)
    assert t.start() is False and t.active is False
    assert Agent._instrument_default is before            # no instrumentation installed
    records = [r for r in caplog.records if r.name == "wcr.tracing"]
    assert [r.getMessage() for r in records] == ["tracing disabled"]
    assert SECRET not in caplog.text


def test_instrumentation_flag_follows_content_setting(monkeypatch):
    seen = []
    monkeypatch.setattr(Agent, "instrument_all", staticmethod(lambda s=True: seen.append(s)))
    for content in (False, True):
        Tracing(settings(content=content), span_exporter=InMemorySpanExporter(),
                check_auth=False).start()
    assert [s.include_content for s in seen] == [False, True]


def test_flush_never_raises():
    class BadClient:
        def flush(self):
            raise ConnectionError("down")

    t = Tracing(settings())
    t.active, t.client = True, BadClient()
    t.flush()   # must not raise


# --- abstain reasons (T008, T009) ----------------------------------------------

def test_abstain_reason_categories():
    assert abstain_reason(LlmAssessor.abstain("rewrite: old and new are too different to compare")) == "rewrite"
    assert abstain_reason(LlmAssessor.abstain("model output failed validation after retries")) == "validation_failed"
    assert abstain_reason(Assessment(change_type="other", direction="neutral",
                                     rationale="anything", abstain=True)) == "model_abstained"
    assert abstain_reason(Assessment(change_type="legal", direction="neutral", rationale="x")) is None
    assert abstain_reason(None, error=True) == "error"


def test_attempt_counter_counts_only_model_requests():
    class S:
        def __init__(self, name):
            self.name = name

    counter = AttemptCounter()
    for name in ("chat qwen2.5:3b", "agent run", "chat qwen2.5:3b", "running tool"):
        counter.on_end(S(name))
    assert counter.count == 2
    counter.reset()
    assert counter.count == 0


# --- one trace per run (US1: T007) ---------------------------------------------

def test_run_trace_groups_one_assess_span_per_change(tmp_path):
    tracing, exporter = started()
    p, store, audit = pipeline(tmp_path, None)
    p.assessor = TracedAssessor(FakeAssessor(), tracing)

    run_id, results = tracing.run_traced(p, "TEST", "yoy")
    out = spans(tracing, exporter)

    runs, assesses = named(out, "wcr.run"), named(out, "wcr.assess")
    assert len(runs) == 1 and len(assesses) == len(results) == 1
    root = runs[0]
    assert all(s.context.trace_id == root.context.trace_id for s in assesses)
    assert all(s.parent.span_id == root.context.span_id for s in assesses)
    attrs = root.attributes
    assert attrs["langfuse.trace.name"] == "wcr.run"
    assert set(attrs["langfuse.trace.tags"]) >= {"wcr", "TEST", "yoy"}
    assert meta(attrs, "run_id") == run_id
    assert meta(attrs, "changes") == 1 and meta(attrs, "abstained") == 0
    assert meta(attrs, "model") == "fake" and meta(attrs, "prompt_version") == "v0"
    a = assesses[0].attributes
    assert meta(a, "candidate_id") == results[0][0].id
    assert meta(a, "attempts") == 0      # fake assessor makes no model call
    assert audit.run(run_id) == results              # audit unchanged by tracing
    store.close()
    audit.close()


def test_real_assessor_retry_is_traced_with_attempts_and_no_text():
    """A real LlmAssessor + pydantic-ai agent, with an offline FunctionModel that retries once."""
    calls = []

    def model(messages, info: AgentInfo) -> ModelResponse:
        calls.append(1)
        evidence = ["not in the text at all"] if len(calls) == 1 else [f"will face delays {MARKER}"]
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
            "change_type": "risk_added", "direction": "more_negative",
            "evidence": evidence, "rationale": f"{MARKER} why"})])

    tracing, exporter = started(content=False)
    real = LlmAssessor("qwen2.5:3b", instructions="label the change")
    traced = TracedAssessor(real, tracing)
    with real.agent.override(model=FunctionModel(model)):
        a = traced.assess(candidate())
    out = spans(tracing, exporter)

    assert a.abstain is False and len(calls) == 2
    chats = [s for s in out if s.name.startswith("chat ")]
    assert len(chats) == 2                                    # one span per attempt
    assess = named(out, "wcr.assess")[0]
    assert meta(assess.attributes, "attempts") == 2
    assert all(c.context.trace_id == assess.context.trace_id for c in chats)
    assert MARKER not in all_attribute_text(out)              # nothing from OLD/NEW/answer


# --- content capture (US2: T014) -----------------------------------------------

def test_no_filing_text_in_any_span_when_content_off(tmp_path):
    tracing, exporter = started(content=False)
    p, store, audit = pipeline(tmp_path, None)
    p.assessor = TracedAssessor(MarkerAssessor(), tracing)
    tracing.run_traced(p, "TEST", "yoy")
    text = all_attribute_text(spans(tracing, exporter))
    assert MARKER not in text and "will face" not in text
    store.close()
    audit.close()


def test_content_on_sends_text():
    tracing, exporter = started(content=True)
    TracedAssessor(MarkerAssessor(), tracing).assess(candidate())
    attrs = named(spans(tracing, exporter), "wcr.assess")[0].attributes
    assert MARKER in attrs["langfuse.observation.output"]
    assert MARKER in attrs["langfuse.observation.input"]


# --- tracing never gets in the way (US3: T017, T018) ---------------------------

def test_results_identical_untraced_disabled_and_unreachable(tmp_path, caplog):
    caplog.set_level(logging.WARNING, logger="wcr.tracing")

    def pairs(results):
        return [(c.new, a) for c, a in results]

    p1, *close1 = pipeline(tmp_path, FakeAssessor(), "plain")
    _, plain = p1.run("TEST", "yoy")

    off = Tracing(settings(enabled=False))
    off.start()
    p2, *close2 = pipeline(tmp_path, TracedAssessor(FakeAssessor(), off), "off")
    _, disabled = off.run_traced(p2, "TEST", "yoy")
    assert not [r for r in caplog.records if r.name == "wcr.tracing"]

    down = Tracing(settings(), check_auth=True)
    down.start()
    p3, *close3 = pipeline(tmp_path, TracedAssessor(FakeAssessor(), down), "down")
    _, unreachable = down.run_traced(p3, "TEST", "yoy")
    down.flush()

    assert pairs(plain) == pairs(disabled) == pairs(unreachable)
    assert [r.getMessage() for r in caplog.records if r.name == "wcr.tracing"] == ["tracing disabled"]
    for c in (*close1, *close2, *close3):
        c.close()


def test_assessor_error_is_reraised_and_recorded_by_type_only():
    tracing, exporter = started(content=False)
    with pytest.raises(RuntimeError, match=MARKER):
        TracedAssessor(BoomAssessor(), tracing).assess(candidate())
    out = spans(tracing, exporter)
    attrs = named(out, "wcr.assess")[0].attributes
    assert attrs["langfuse.observation.level"] == "ERROR"
    assert attrs["langfuse.observation.status_message"] == "RuntimeError"
    assert MARKER not in all_attribute_text(out)
    assert all(MARKER not in str(e.attributes) for s in out for e in s.events)


def test_pipeline_error_is_reraised_and_run_marked_error(tmp_path):
    tracing, exporter = started()
    p, store, audit = pipeline(tmp_path, BoomAssessor())
    with pytest.raises(RuntimeError):
        tracing.run_traced(p, "TEST", "yoy")
    root = named(spans(tracing, exporter), "wcr.run")[0]
    assert root.attributes["langfuse.observation.level"] == "ERROR"
    store.close()
    audit.close()


def test_broken_client_falls_back_to_untraced_call(caplog):
    class BrokenClient:
        def start_as_current_observation(self, **kw):
            raise RuntimeError("client broken")

    t = Tracing(settings())
    t.active, t.client = True, BrokenClient()
    a = TracedAssessor(FakeAssessor(), t).assess(candidate())
    assert a == FakeAssessor().assess(candidate())
    assert [r.getMessage() for r in caplog.records if r.name == "wcr.tracing"] == ["tracing disabled"]


# --- bake-off tags (US4: T020) -------------------------------------------------

def test_bakeoff_tags_and_metadata(tmp_path):
    tracing, exporter = started()
    p, store, audit = pipeline(tmp_path, FakeAssessor())
    tracing.run_traced(p, "TEST", "yoy", tags=["candidate:x"], metadata={"bakeoff": "b1"})
    root = named(spans(tracing, exporter), "wcr.run")[0]
    assert "candidate:x" in root.attributes["langfuse.trace.tags"]
    assert meta(root.attributes, "bakeoff", TRACE_META) == "b1"
    store.close()
    audit.close()

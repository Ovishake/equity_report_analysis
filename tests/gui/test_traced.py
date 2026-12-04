"""GUI runs produce the same Langfuse spans as `make run`. Offline: in-memory exporter, no server."""
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tests.gui.test_session import SETTINGS, FakeOllama, FakePipeline, req, wait_until
from tests.test_tracing import clean_global_state, settings  # noqa: F401  (autouse fixture)
from wcr.gui.runs import RunStore
from wcr.gui.session import RunLock, RunSession
from wcr.gui.traced import TracedPipelineFactory
from wcr.tracing import Tracing, TracingSettings


class ModelPipeline(FakePipeline):
    model = "fake-llm"


def session_with(tmp_path, factory):
    return RunSession(SETTINGS, FakeOllama(), RunStore(str(tmp_path / "runs.sqlite")), make_pipeline=factory,
                      lock=RunLock(str(tmp_path / "run.lock")))


def test_gui_run_is_traced_and_progress_still_works(tmp_path):
    exporter = InMemorySpanExporter()
    factory = TracedPipelineFactory(
        "nicegui", settings(), build=lambda *a: ModelPipeline(n=3),
        make_tracing=lambda s: Tracing(s, span_exporter=exporter, check_auth=False))
    session = session_with(tmp_path, factory)

    session.start(req())
    assert wait_until(lambda: not session.view().active)

    v = session.view()
    assert v.status == "completed" and v.done == 3 and v.run_id == "run-1"
    names = [s.name for s in exporter.get_finished_spans()]
    assert names.count("wcr.run") == 1
    assert names.count("wcr.assess") == 3
    run_span = next(s for s in exporter.get_finished_spans() if s.name == "wcr.run")
    assert {"gui", "nicegui"} <= set(run_span.attributes["langfuse.trace.tags"])


def test_no_keys_means_plain_pipeline(tmp_path):
    off = TracingSettings(enabled=False, capture_content=False, public_key=None, secret_key=None, base_url="x")
    pipeline = ModelPipeline(n=2)
    factory = TracedPipelineFactory("streamlit", off, build=lambda *a: pipeline)
    assert factory(SETTINGS, "m", "e", "yoy") is pipeline

"""End to end with fakes: no SEC, no model download, no Ollama."""
from wcr.assess import LlmAssessor
from wcr.audit import AuditLog
from wcr.compare import Comparer
from wcr.main import Pipeline, load_settings
from wcr.models import Assessment
from wcr.store import SentenceStore
from tests.test_compare import DIM, FakeEmbedder, filing

OLD_RF = "We may face supply delays in Asia this year. Our patent case in Texas is still pending."


class FakeSec:
    def latest_pair(self, ticker, mode):
        return (filing("new-1", "2026-09-27", risk_factors=OLD_RF.replace("may face", "will face")),
                filing("old-1", "2025-09-27", risk_factors=OLD_RF))


class FakeAssessor:
    def assess(self, c):
        if c.signal_changed:
            return Assessment(change_type="risk_added", direction="more_negative",
                              evidence=("will face supply delays",), rationale="may to will")
        return LlmAssessor.abstain("not sure")


def test_pipeline_runs_end_to_end_and_audits(tmp_path):
    store = SentenceStore(path=str(tmp_path / "q"), dim=DIM)
    audit = AuditLog(str(tmp_path / "audit.sqlite"))
    pipeline = Pipeline(FakeSec(), Comparer(FakeEmbedder(), store, match_min=0.7),
                        FakeAssessor(), audit, model="fake", prompt_version="v0")

    run_id, results = pipeline.run("TEST")

    assert len(results) == 1
    c, a = results[0]
    assert "will face" in c.new and a.change_type == "risk_added"
    assert audit.run(run_id) == results   # every result is in the audit log
    store.close()
    audit.close()


def test_settings_fall_back_to_defaults():
    s = load_settings("config/default.toml")
    assert s["llm"]["model"] == "qwen2.5:3b"
    assert s["compare"]["top_k"] == 25
import sqlite3

import pytest

from wcr.audit import AuditLog
from wcr.gui.runs import RunSnapshot, RunStore
from wcr.models import Assessment, Candidate

C1 = Candidate(id="n/risk/new/0", section="risk_factors", old="We may face delays in Asia.",
               new="We will face delays in Asia.", similarity=0.9, unchanged=False, signal_changed=True)
A1 = Assessment(change_type="risk_added", direction="more_negative", evidence=("will face delays",),
                rationale="may to will")
A2 = Assessment(change_type="other", direction="neutral", rationale="not sure", abstain=True)


def snap(run_id="r1", started="2026-12-03T10:00:00+00:00", status="completed", findings=((C1, A1), (C1, A2))):
    return RunSnapshot(run_id, started, started, "AAPL", "yoy", "qwen2.5:3b", "snowflake/x", "v1",
                       "new-1", "old-1", status, 100, 20, tuple(findings))


@pytest.fixture
def store(tmp_path):
    return RunStore(str(tmp_path / "gui" / "runs.sqlite"), str(tmp_path / "audit.sqlite"))


def test_save_and_get_round_trip(store):
    store.save(snap())
    got = store.get("r1")
    assert got.ticker == "AAPL" and got.mode == "yoy" and got.status == "completed"
    assert got.findings == ((C1, A1), (C1, A2))
    assert got.total_tokens == 120 and got.abstained == 1
    assert got.source == "snapshot"


def test_snapshots_are_append_only(store):
    store.save(snap())
    db = sqlite3.connect(store.runs_db)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("UPDATE run_snapshots SET ticker = 'X'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("DELETE FROM run_snapshots")
    db.close()


def test_list_newest_first_and_includes_audit_only_runs(store, tmp_path):
    audit = AuditLog(str(tmp_path / "audit.sqlite"))
    audit.record_assessment("old-run", "MSFT", "n2", "o2", C1, A1, "qwen2.5:7b", "v1")
    audit.record_assessment("r1", "AAPL", "new-1", "old-1", C1, A1, "qwen2.5:3b", "v1")  # also a snapshot
    audit.close()
    store.save(snap("r1", "2000-01-01T00:00:00+00:00"))
    store.save(snap("r2", "2999-01-01T00:00:00+00:00", status="cancelled"))

    items = store.list()
    assert [i.run_id for i in items] == ["r2", "old-run", "r1"]   # newest first, no duplicate r1
    old = items[1]
    assert old.source == "audit" and old.mode is None and old.embed_model is None and old.total_tokens is None
    assert items[0].status == "cancelled" and items[0].findings_count == 2

    got = store.get("old-run")
    assert got.source == "audit" and got.mode is None and got.input_tokens is None
    assert got.findings == ((C1, A1),)


def test_audit_is_opened_read_only(store, tmp_path):
    AuditLog(str(tmp_path / "audit.sqlite")).close()
    db = store._audit()
    with pytest.raises(sqlite3.OperationalError):
        db.execute("INSERT INTO reviews (ts, candidate_id, reviewer, accepted) VALUES ('t','c','r',1)")
    db.close()


def test_missing_audit_file_is_fine(tmp_path):
    store = RunStore(str(tmp_path / "runs.sqlite"), str(tmp_path / "nope.sqlite"))
    assert store.list() == [] and store.get("x") is None


def test_two_stores_share_one_file(tmp_path):
    """Two containers mount the same gui_data folder (FR-015)."""
    a = RunStore(str(tmp_path / "runs.sqlite"))
    b = RunStore(str(tmp_path / "runs.sqlite"))
    a.save(snap("from-a"))
    assert [i.run_id for i in b.list()] == ["from-a"]

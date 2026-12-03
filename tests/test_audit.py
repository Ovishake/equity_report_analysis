import sqlite3

import pytest

from wcr.audit import AuditLog
from wcr.models import Assessment, Candidate, ReviewDecision

C = Candidate(id="c1", section="risk_factors", old="We may face delays.", new="We will face delays.",
              similarity=0.98, unchanged=False, signal_changed=True)
A = Assessment(change_type="risk_added", direction="more_negative",
               evidence=("will face delays",), rationale="may to will")


@pytest.fixture
def audit(tmp_path):
    a = AuditLog(str(tmp_path / "audit.sqlite"))
    yield a
    a.close()


def record(audit, run_id="r1"):
    audit.record_assessment(run_id, "TEST", "new-1", "old-1", C, A, "qwen2.5:3b", "v1")


def test_assessment_round_trip(audit):
    record(audit)
    assert audit.run("r1") == [(C, A)]
    assert audit.latest_run_id() == "r1"


def test_update_is_blocked(audit):
    record(audit)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        audit.db.execute("UPDATE assessments SET model = 'other'")


def test_delete_is_blocked(audit):
    record(audit)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        audit.db.execute("DELETE FROM assessments")


def test_corrections_become_labels(audit):
    fixed = Assessment(change_type="wording_only", direction="neutral", evidence=("face delays",),
                       rationale="same meaning")
    audit.record_review(ReviewDecision(candidate_id="c1", accepted=True), reviewer="me")
    audit.record_review(ReviewDecision(candidate_id="c2", accepted=False, corrected=fixed), reviewer="me")
    assert audit.corrections() == [("c2", fixed)]


def test_reviews_are_append_only_too(audit):
    audit.record_review(ReviewDecision(candidate_id="c1", accepted=True), reviewer="me")
    with pytest.raises(sqlite3.IntegrityError):
        audit.db.execute("DELETE FROM reviews")
import json
import logging
import sqlite3
from datetime import datetime, timezone

from wcr.models import Assessment, Candidate, ReviewDecision

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS assessments (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    run_id         TEXT NOT NULL,
    candidate_id   TEXT NOT NULL,
    ticker         TEXT NOT NULL,
    new_accession  TEXT NOT NULL,
    old_accession  TEXT NOT NULL,
    model          TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    candidate      TEXT NOT NULL,   -- JSON
    assessment     TEXT NOT NULL    -- JSON
);
CREATE TABLE IF NOT EXISTS reviews (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ts           TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    reviewer     TEXT NOT NULL,
    accepted     INTEGER NOT NULL,
    corrected    TEXT              -- JSON, only when not accepted
);
"""

# Append-only: the database itself refuses UPDATE and DELETE.
for _table in ("assessments", "reviews"):
    for _action in ("UPDATE", "DELETE"):
        SCHEMA += f"""
CREATE TRIGGER IF NOT EXISTS no_{_action.lower()}_{_table}
BEFORE {_action} ON {_table}
BEGIN SELECT RAISE(ABORT, '{_table} is append-only'); END;
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AuditLog:
    """Append-only record of every LLM assessment and every human review.

    Usage:
        audit = AuditLog("audit.sqlite")
        audit.record_assessment(run_id, "AAPL", new_acc, old_acc, candidate, assessment, "qwen2.5:3b", "v1")
        audit.record_review(ReviewDecision(candidate_id="...", accepted=True), reviewer="me")
    """

    def __init__(self, path: str = "audit.sqlite"):
        self.db = sqlite3.connect(path, check_same_thread=False)   # NiceGUI uses other threads
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def record_assessment(self, run_id: str, ticker: str, new_accession: str, old_accession: str,
                          candidate: Candidate, assessment: Assessment,
                          model: str, prompt_version: str) -> None:
        with self.db:   # commits, or rolls back on error
            self.db.execute(
                "INSERT INTO assessments (ts, run_id, candidate_id, ticker, new_accession, old_accession,"
                " model, prompt_version, candidate, assessment) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (_now(), run_id, candidate.id, ticker, new_accession, old_accession, model,
                 prompt_version, candidate.model_dump_json(), assessment.model_dump_json()))
        log.info("assessment recorded", extra={"run_id": run_id, "candidate_id": candidate.id})

    def record_review(self, decision: ReviewDecision, reviewer: str) -> None:
        corrected = decision.corrected.model_dump_json() if decision.corrected else None
        with self.db:
            self.db.execute(
                "INSERT INTO reviews (ts, candidate_id, reviewer, accepted, corrected) VALUES (?,?,?,?,?)",
                (_now(), decision.candidate_id, reviewer, int(decision.accepted), corrected))
        log.info("review recorded", extra={"candidate_id": decision.candidate_id,
                                           "accepted": decision.accepted})

    def run(self, run_id: str) -> list[tuple[Candidate, Assessment]]:
        """All (candidate, assessment) pairs of one run, in the order they were recorded."""
        rows = self.db.execute(
            "SELECT candidate, assessment FROM assessments WHERE run_id = ? ORDER BY id", (run_id,))
        return [(Candidate.model_validate_json(r["candidate"]),
                 Assessment.model_validate_json(r["assessment"])) for r in rows]

    def latest_run_id(self) -> str | None:
        row = self.db.execute("SELECT run_id FROM assessments ORDER BY id DESC LIMIT 1").fetchone()
        return row["run_id"] if row else None

    def corrections(self) -> list[tuple[str, Assessment]]:
        """Human corrections = new labels for the next bake-off."""
        rows = self.db.execute("SELECT candidate_id, corrected FROM reviews WHERE accepted = 0 ORDER BY id")
        return [(r["candidate_id"], Assessment.model_validate_json(r["corrected"]))
                for r in rows if r["corrected"]]

    def close(self) -> None:
        self.db.close()
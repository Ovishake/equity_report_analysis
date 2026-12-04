"""Run history: immutable snapshots of GUI runs, plus a read-only view of older audit-only runs."""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from wcr.models import Assessment, Candidate

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS run_snapshots (
    run_id         TEXT PRIMARY KEY,
    started_at     TEXT NOT NULL,
    ended_at       TEXT NOT NULL,
    ticker         TEXT NOT NULL,
    mode           TEXT NOT NULL,
    llm_model      TEXT NOT NULL,
    embed_model    TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    new_accession  TEXT,
    old_accession  TEXT,
    status         TEXT NOT NULL CHECK (status IN ('completed', 'cancelled')),
    input_tokens   INTEGER NOT NULL,
    output_tokens  INTEGER NOT NULL,
    findings       TEXT NOT NULL      -- JSON list of {candidate, assessment}
);
CREATE TRIGGER IF NOT EXISTS no_update_run_snapshots BEFORE UPDATE ON run_snapshots
BEGIN SELECT RAISE(ABORT, 'run_snapshots is append-only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete_run_snapshots BEFORE DELETE ON run_snapshots
BEGIN SELECT RAISE(ABORT, 'run_snapshots is append-only'); END;
"""

Finding = tuple[Candidate, Assessment]


@dataclass(frozen=True)
class RunSnapshot:
    run_id: str
    started_at: str
    ended_at: str
    ticker: str
    mode: str | None              # None = not recorded (audit-only run)
    llm_model: str
    embed_model: str | None
    prompt_version: str
    new_accession: str | None
    old_accession: str | None
    status: str                   # completed | cancelled
    input_tokens: int | None
    output_tokens: int | None
    findings: tuple[Finding, ...] = field(default_factory=tuple)
    source: str = "snapshot"      # snapshot | audit

    @property
    def total_tokens(self) -> int | None:
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return self.input_tokens + self.output_tokens

    @property
    def abstained(self) -> int:
        return sum(a.abstain for _, a in self.findings)


@dataclass(frozen=True)
class RunListItem:
    run_id: str
    started_at: str
    ticker: str
    mode: str | None
    llm_model: str
    embed_model: str | None
    status: str
    findings_count: int
    total_tokens: int | None
    source: str


def _findings_json(findings) -> str:
    return json.dumps([{"candidate": c.model_dump(mode="json"), "assessment": a.model_dump(mode="json")}
                       for c, a in findings])


def _findings_from_json(text: str) -> tuple[Finding, ...]:
    return tuple((Candidate.model_validate(f["candidate"]), Assessment.model_validate(f["assessment"]))
                 for f in json.loads(text))


class RunStore:
    """Usage:
        store = RunStore("gui_data/runs.sqlite", "audit.sqlite")
        store.save(snapshot)
        store.list()            # newest first
        store.get(run_id)
    """

    def __init__(self, runs_db: str, audit_db: str | None = None):
        self.runs_db = runs_db
        self.audit_db = audit_db
        Path(runs_db).parent.mkdir(parents=True, exist_ok=True)
        with self._runs() as db:
            db.executescript(SCHEMA)

    # A short-lived connection per call: safe across threads and across the two containers.
    def _runs(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.runs_db, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=DELETE")   # not WAL: the file is shared through a bind mount
        return db

    def _audit(self) -> sqlite3.Connection | None:
        """Open the audit log read-only, or None if it does not exist yet."""
        if not self.audit_db or not Path(self.audit_db).exists():
            return None
        uri = Path(self.audit_db).resolve().as_uri() + "?mode=ro"
        db = sqlite3.connect(uri, uri=True, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def save(self, s: RunSnapshot) -> None:
        db = self._runs()
        try:
            with db:
                db.execute(
                    "INSERT INTO run_snapshots (run_id, started_at, ended_at, ticker, mode, llm_model, embed_model,"
                    " prompt_version, new_accession, old_accession, status, input_tokens, output_tokens, findings)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (s.run_id, s.started_at, s.ended_at, s.ticker, s.mode, s.llm_model, s.embed_model,
                     s.prompt_version, s.new_accession, s.old_accession, s.status, s.input_tokens or 0,
                     s.output_tokens or 0, _findings_json(s.findings)))
        finally:
            db.close()
        log.info("snapshot saved", extra={"run_id": s.run_id, "status": s.status, "count": len(s.findings)})

    def list(self) -> list[RunListItem]:
        items: list[RunListItem] = []
        db = self._runs()
        try:
            for r in db.execute("SELECT run_id, started_at, ticker, mode, llm_model, embed_model, status,"
                                " input_tokens, output_tokens, json_array_length(findings) AS n FROM run_snapshots"):
                items.append(RunListItem(r["run_id"], r["started_at"], r["ticker"], r["mode"], r["llm_model"],
                                         r["embed_model"], r["status"], r["n"],
                                         r["input_tokens"] + r["output_tokens"], "snapshot"))
        finally:
            db.close()

        known = {i.run_id for i in items}
        audit = self._audit()
        if audit is not None:
            try:
                for r in audit.execute("SELECT run_id, MIN(ts) AS ts, ticker, model, COUNT(*) AS n"
                                       " FROM assessments GROUP BY run_id"):
                    if r["run_id"] not in known:
                        items.append(RunListItem(r["run_id"], r["ts"], r["ticker"], None, r["model"], None,
                                                 "completed", r["n"], None, "audit"))
            except sqlite3.DatabaseError as e:
                log.warning("audit list failed", extra={"error": type(e).__name__})
            finally:
                audit.close()

        items.sort(key=lambda i: i.started_at, reverse=True)
        return items

    def get(self, run_id: str) -> RunSnapshot | None:
        db = self._runs()
        try:
            r = db.execute("SELECT * FROM run_snapshots WHERE run_id = ?", (run_id,)).fetchone()
        finally:
            db.close()
        if r:
            return RunSnapshot(r["run_id"], r["started_at"], r["ended_at"], r["ticker"], r["mode"], r["llm_model"],
                               r["embed_model"], r["prompt_version"], r["new_accession"], r["old_accession"],
                               r["status"], r["input_tokens"], r["output_tokens"],
                               _findings_from_json(r["findings"]), "snapshot")
        return self._get_audit(run_id)

    def _get_audit(self, run_id: str) -> RunSnapshot | None:
        audit = self._audit()
        if audit is None:
            return None
        try:
            rows = audit.execute("SELECT * FROM assessments WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
        finally:
            audit.close()
        if not rows:
            return None
        first, last = rows[0], rows[-1]
        findings = tuple((Candidate.model_validate_json(r["candidate"]),
                          Assessment.model_validate_json(r["assessment"])) for r in rows)
        return RunSnapshot(run_id, first["ts"], last["ts"], first["ticker"], None, first["model"], None,
                           first["prompt_version"], first["new_accession"], first["old_accession"],
                           "completed", None, None, findings, "audit")

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CompareMode(StrEnum):
    SEQUENTIAL = "sequential"          # Q3 vs Q2
    YEAR_OVER_YEAR = "year_over_year"  # Q3 vs last year's Q3 (removes seasonality)


class ChangeKind(StrEnum):
    UNCHANGED = "unchanged"
    MODIFIED = "modified"
    ADDED = "added"
    REMOVED = "removed"


class ChangeType(StrEnum):
    NEW_RISK = "new_risk"
    RISK_ESCALATED = "risk_escalated"
    RISK_EASED = "risk_eased"
    GUIDANCE = "guidance"
    LITIGATION = "litigation"
    LIQUIDITY = "liquidity"
    EXECUTIVE = "executive"
    CUSTOMER_CONCENTRATION = "customer_concentration"
    QUANTITATIVE = "quantitative"
    BOILERPLATE = "boilerplate"
    OTHER = "other"


class Direction(StrEnum):
    WORSE = "worse"
    BETTER = "better"
    NEUTRAL = "neutral"


class FilingRef(Frozen):
    ticker: str
    form: str
    accession_no: str
    filing_date: date
    period: date | None = None


class Sentence(Frozen):
    section: str
    index: int
    text: str


class Filing(Frozen):
    ref: FilingRef
    sentences: tuple[Sentence, ...]


class AlignedChange(Frozen):
    kind: ChangeKind
    section: str
    old_text: str | None
    new_text: str | None
    similarity: float = Field(ge=-1.0, le=1.0)
    numbers_changed: bool = False
    signal_changed: bool = False   # e.g. "may" -> "will", "not" added

    @property
    def triage_priority(self) -> float:
        """Cheap pre-LLM ranking: new/removed text, changed numbers and signal words first."""
        base = 1.0 if self.kind in (ChangeKind.ADDED, ChangeKind.REMOVED) else 1.0 - self.similarity
        return base + 0.5 * self.numbers_changed + 0.7 * self.signal_changed


class Assessment(Frozen):
    change_type: ChangeType
    direction: Direction
    evidence: str = Field(description="Shortest exact phrase from OLD or NEW that carries the change")
    rationale: str = Field(max_length=400)
    abstain: bool = False


class ScoredChange(Frozen):
    change: AlignedChange
    assessment: Assessment
    severity: float


class Report(Frozen):
    id: UUID = Field(default_factory=uuid4)
    current: FilingRef
    prior: FilingRef
    model: str
    prompt_version: str
    stats: dict[ChangeKind, int]
    rewrite_flag: bool
    changes: tuple[ScoredChange, ...]


class ReviewDecision(Frozen):
    report_id: UUID
    change_index: int = Field(ge=0)
    accepted: bool
    corrected_type: ChangeType | None = None
    reviewer: str = Field(min_length=1, max_length=64)


# --- pure text helpers -------------------------------------------------------
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"])")
_NUMBER = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
_SIGNAL = re.compile(r"\b(may|might|could|will|not|no longer|substantial doubt|going concern|waive[rd]?|"
                     r"default|impair\w*|material weakness|terminat\w*|resign\w*)\b", re.I)


def split_sentences(text: str, min_chars: int) -> list[str]:
    parts = (" ".join(p.split()) for p in _SENTENCE_END.split(text))
    return [p for p in parts if len(p) >= min_chars]


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w%$.]+", " ", text.lower()).split())


def numbers_differ(old: str, new: str) -> bool:
    return set(_NUMBER.findall(old)) != set(_NUMBER.findall(new))


def signals_differ(old: str, new: str) -> bool:
    return sorted(m.lower() for m in _SIGNAL.findall(old)) != sorted(m.lower() for m in _SIGNAL.findall(new))


# --- domain errors -----------------------------------------------------------
class WcrError(Exception):
    """Base class for all domain errors."""


class FilingNotFound(WcrError):
    pass


class ParseError(WcrError):
    pass


class ClassificationError(WcrError):
    pass


class ReportNotFound(WcrError):
    pass
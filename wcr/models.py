# wcr/models.py
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FROZEN = ConfigDict(frozen=True)


class FilingRef(BaseModel):
    model_config = FROZEN
    ticker: str
    accession_no: str
    period_end: date


class Filing10Q(BaseModel):
    """One 10-Q with the text of each section. None = section not found."""
    model_config = FROZEN
    ref: FilingRef
    sections: dict[str, str | None]


class Candidate(BaseModel):
    """One NEW sentence and its closest OLD sentence."""
    model_config = FROZEN
    id: str
    section: str
    old: str | None
    new: str | None
    similarity: float = Field(ge=0, le=1)
    unchanged: bool            # exact normalized text match
    numbers_changed: bool = False
    signal_changed: bool = False


class Assessment(BaseModel):
    """LLM output."""
    model_config = FROZEN
    change_type: Literal["risk_added", "risk_removed", "guidance", "legal", "wording_only", "other"]
    direction: Literal["more_negative", "more_positive", "neutral"]
    evidence: tuple[str, ...] = ()
    rationale: str
    abstain: bool = False


class ReviewDecision(BaseModel):
    model_config = FROZEN
    candidate_id: str
    accepted: bool
    corrected: Assessment | None = None
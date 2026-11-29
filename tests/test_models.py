from datetime import date
import pytest
from pydantic import ValidationError
from wcr.models import FilingRef, Assessment, ReviewDecision

def test_filingref_parses_date():
    f = FilingRef(ticker="AAPL", accession_no="0000320193-26-000010", period_end="2026-09-27")
    assert f.period_end == date(2026, 9, 27)   # str becomes date

def test_assessment_rejects_unknown_change_type():
    with pytest.raises(ValidationError):
        Assessment(change_type="vibes", direction="neutral", rationale="x")

def test_assessment_evidence_becomes_tuple():
    a = Assessment(change_type="other", direction="neutral", rationale="x", evidence=["may", "will"])
    assert a.evidence == ("may", "will")       # list in, tuple out: frozen all the way down

def test_review_validates_nested_assessment():
    with pytest.raises(ValidationError):
        ReviewDecision(candidate_id="1", accepted=False,
                       corrected={"change_type": "bad", "direction": "neutral", "rationale": "x"})
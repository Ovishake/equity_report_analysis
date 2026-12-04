import os
from datetime import date
from types import SimpleNamespace

import pytest

from wcr.models import FilingRef
from wcr.sec import SecFilings


# ---------- helpers ----------

def fake_tenq(items: dict):
    """A fake TenQ: returns text for a (part, item) key, else None."""
    return SimpleNamespace(get_item_with_part=lambda part, item: items.get((part, item)))


def ref(period: str) -> FilingRef:
    """A FilingRef with only the period end that matters for the tests."""
    return FilingRef(ticker="TEST", accession_no=period, period_end=period)


# ---------- identity ----------

def test_missing_identity_fails_fast(monkeypatch):
    monkeypatch.delenv("EDGAR_IDENTITY", raising=False)
    with pytest.raises(ValueError):
        SecFilings()


def test_identity_from_argument(monkeypatch):
    monkeypatch.delenv("EDGAR_IDENTITY", raising=False)
    sec = SecFilings(identity="Jane Doe jane@example.com")
    assert sec.lookback == 8


def test_identity_from_env(monkeypatch):
    monkeypatch.setenv("EDGAR_IDENTITY", "Jane Doe jane@example.com")
    sec = SecFilings()
    assert sec.lookback == 8


# ---------- extract_sections ----------

def test_extract_maps_part_and_item():
    tenq = fake_tenq({
        ("Part I", "Item 1"): "financial statements",
        ("Part II", "Item 1"): "legal text",
    })
    sections = SecFilings.extract_sections(tenq)
    assert sections["legal"] == "legal text"   # Part II Item 1, not Part I Item 1


def test_extract_missing_and_blank_become_none():
    tenq = fake_tenq({
        ("Part I", "Item 2"): "  mdna  ",   # spaces are stripped
        ("Part I", "Item 3"): "   ",        # blank -> None
    })
    sections = SecFilings.extract_sections(tenq)
    assert sections == {"mdna": "mdna", "market_risk": None, "legal": None, "risk_factors": None}


# ---------- pick_pair ----------

def test_pick_sequential_takes_previous_period():
    refs = [ref("2026-03-28"), ref("2026-09-27"), ref("2026-06-28")]   # any order
    new, old = SecFilings.pick_pair(refs, "sequential")
    assert new.period_end == date(2026, 9, 27)
    assert old.period_end == date(2026, 6, 28)


def test_pick_yoy_takes_same_quarter_last_year():
    refs = [ref("2026-09-27"), ref("2026-06-28"), ref("2025-12-27"), ref("2025-09-27")]
    new, old = SecFilings.pick_pair(refs, "yoy")
    assert new.period_end == date(2026, 9, 27)
    assert old.period_end == date(2025, 9, 27)


def test_pick_yoy_without_match_raises():
    refs = [ref("2026-09-27"), ref("2026-06-28")]   # no filing one year back
    with pytest.raises(ValueError):
        SecFilings.pick_pair(refs, "yoy")


def test_pick_needs_two_filings():
    with pytest.raises(ValueError):
        SecFilings.pick_pair([ref("2026-09-27")], "sequential")


# ---------- real SEC call (run with: pytest -m integration) ----------

@pytest.mark.integration
@pytest.mark.skipif(not os.environ.get("EDGAR_IDENTITY"), reason="EDGAR_IDENTITY not set")
def test_real_filing():
    new, old = SecFilings().latest_pair("AAPL", "yoy")
    assert new.ref.period_end > old.ref.period_end
    assert new.sections["mdna"]   # every 10-Q has MD&A
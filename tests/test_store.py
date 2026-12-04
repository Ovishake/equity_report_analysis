import pytest

from wcr.models import FilingRef
from wcr.store import SentenceStore

OLD = FilingRef(ticker="TEST", accession_no="old-1", period_end="2025-09-27")
NEW = FilingRef(ticker="TEST", accession_no="new-1", period_end="2026-09-27")


@pytest.fixture
def store(tmp_path):
    s = SentenceStore(path=str(tmp_path / "qdrant"), dim=3)   # tiny 3-d vectors, new folder per test
    yield s
    s.close()


def test_nearest_finds_closest_sentence(store):
    store.add_filing(OLD, "risk_factors", ["Supply risk.", "Legal risk."], [[1, 0, 0], [0, 1, 0]])
    hit = store.nearest([0.9, 0.1, 0], "old-1", "risk_factors")[0]
    assert hit.text == "Supply risk."
    assert hit.idx == 0
    assert hit.score > 0.9


def test_nearest_only_searches_given_filing_and_section(store):
    store.add_filing(OLD, "risk_factors", ["Old risk."], [[0, 0, 1]])
    store.add_filing(OLD, "mdna", ["Old mdna."], [[1, 0, 0]])
    store.add_filing(NEW, "risk_factors", ["New risk."], [[1, 0, 0]])
    hit = store.nearest([1, 0, 0], "old-1", "risk_factors")[0]
    assert hit.text == "Old risk."   # the better matches are in other filings/sections


def test_nearest_returns_unrelated_point_with_low_score(store):
    store.add_filing(OLD, "risk_factors", ["Legal risk."], [[0, 1, 0]])
    hit = store.nearest([1, 0, 0], "old-1", "risk_factors")[0]
    assert hit.score < 0.1   # caller must treat this as "no match"


def test_nearest_on_unknown_filing_is_empty(store):
    assert store.nearest([1, 0, 0], "missing", "risk_factors") == []


def test_add_again_replaces_not_duplicates(store):
    store.add_filing(OLD, "mdna", ["A.", "B."], [[1, 0, 0], [0, 1, 0]])
    store.add_filing(OLD, "mdna", ["A.", "B."], [[1, 0, 0], [0, 1, 0]])
    assert store.client.count(store.collection).count == 2


def test_has_filing(store):
    assert not store.has_filing("old-1")
    store.add_filing(OLD, "mdna", ["A."], [[1, 0, 0]])
    assert store.has_filing("old-1")


def test_first_seen_returns_earliest_period(store):
    store.add_filing(OLD, "risk_factors", ["We may face supply delays."], [[1, 0, 0]])
    store.add_filing(NEW, "risk_factors", ["We  MAY face supply delays."], [[1, 0, 0]])
    assert store.first_seen("TEST", "risk_factors", "We may face supply delays.") == "2025-09-27"
    assert store.first_seen("TEST", "risk_factors", "We will face supply delays.") is None


def test_sentences_and_vectors_must_match(store):
    with pytest.raises(ValueError):
        store.add_filing(OLD, "mdna", ["A.", "B."], [[1, 0, 0]])
import zlib

import pytest

from wcr.compare import Comparer, normalize, numbers, signal_words, split_sentences
from wcr.models import Filing10Q, FilingRef
from wcr.store import SentenceStore

DIM = 64


class FakeEmbedder:
    """Bag of words hashed into 64 slots. Sentences that share words get similar vectors."""

    def embed(self, sentences: list[str]) -> list[list[float]]:
        vectors = []
        for s in sentences:
            v = [0.0] * DIM
            for word in normalize(s).split():
                v[zlib.crc32(word.encode()) % DIM] += 1.0
            vectors.append(v)
        return vectors


def filing(acc: str, period: str, **sections) -> Filing10Q:
    base = {"mdna": None, "market_risk": None, "legal": None, "risk_factors": None}
    return Filing10Q(ref=FilingRef(ticker="TEST", accession_no=acc, period_end=period),
                     sections=base | sections)


@pytest.fixture
def comparer(tmp_path):
    store = SentenceStore(path=str(tmp_path / "q"), dim=DIM)
    yield Comparer(FakeEmbedder(), store, match_min=0.7)
    store.close()


# ---------- helpers ----------

def test_split_keeps_abbreviations_together():
    text = "Sales in the U.S. grew strongly this quarter. Costs at Apple Inc. rose by a small amount."
    assert split_sentences(text) == ["Sales in the U.S. grew strongly this quarter.",
                                     "Costs at Apple Inc. rose by a small amount."]


def test_split_drops_short_headings():
    assert split_sentences("Item 1A. Risk factors are listed below in this section.") == \
        ["Risk factors are listed below in this section."]


def test_numbers_and_signal_words():
    assert numbers("Revenue rose 5.2% to $1,200 million.") == ["5.2%", "1,200"]
    assert signal_words("We MAY not succeed.") == {"may", "not"}


# ---------- compare ----------

OLD_RF = ("We may face supply delays in Asia this year. "
          "Our patent case in Texas is still pending in court. "
          "Currency rates can change our reported revenue a lot.")


def test_may_to_will_is_a_change_not_unchanged(comparer):
    new = filing("n", "2026-09-27", risk_factors=OLD_RF.replace("may face", "will face"))
    old = filing("o", "2025-09-27", risk_factors=OLD_RF)
    changes = comparer.compare(new, old)
    assert len(changes) == 1
    c = changes[0]
    assert "will face" in c.new and "may face" in c.old   # matched to its OLD sentence
    assert c.signal_changed and c.similarity > 0.7


def test_same_text_with_other_spaces_is_unchanged(comparer):
    new = filing("n", "2026-09-27", risk_factors=OLD_RF.replace(" ", "   ").upper())
    old = filing("o", "2025-09-27", risk_factors=OLD_RF)
    assert comparer.compare(new, old) == []


def test_added_and_removed_sentences(comparer):
    new = filing("n", "2026-09-27",
                 risk_factors="We may face supply delays in Asia this year. "
                              "A cyber attack hit our main data center in June.")
    old = filing("o", "2025-09-27", risk_factors=OLD_RF)
    changes = comparer.compare(new, old)
    added = [c for c in changes if c.old is None]
    removed = [c for c in changes if c.new is None]
    assert [c.new for c in added] == ["A cyber attack hit our main data center in June."]
    assert len(removed) == 2   # patent case and currency sentences are gone


def test_number_change_is_flagged(comparer):
    new = filing("n", "2026-09-27", mdna="Revenue grew 2% compared with the prior year period.")
    old = filing("o", "2025-09-27", mdna="Revenue grew 5% compared with the prior year period.")
    c = comparer.compare(new, old)[0]
    assert c.numbers_changed and not c.signal_changed


def test_missing_section_is_skipped_not_all_added(comparer):
    new = filing("n", "2026-09-27", risk_factors=OLD_RF)
    old = filing("o", "2025-09-27")   # old filing has no risk factors section
    assert comparer.compare(new, old) == []


def test_signal_changes_rank_first_and_top_k_cuts(tmp_path):
    store = SentenceStore(path=str(tmp_path / "q"), dim=DIM)
    comparer = Comparer(FakeEmbedder(), store, match_min=0.7, top_k=1)
    new = filing("n", "2026-09-27",
                 mdna="Revenue grew 2% compared with the prior year period.",
                 risk_factors=OLD_RF.replace("may face", "will face"))
    old = filing("o", "2025-09-27",
                 mdna="Revenue grew 5% compared with the prior year period.",
                 risk_factors=OLD_RF)
    changes = comparer.compare(new, old)
    store.close()
    assert len(changes) == 1
    assert changes[0].section == "risk_factors"   # signal change beats number change
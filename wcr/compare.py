import logging
import re
from typing import Callable

from wcr.embed import Embedder
from wcr.models import Candidate, Filing10Q
from wcr.store import SentenceStore

log = logging.getLogger(__name__)

# Words that change the strength or direction of a statement.
# If domain.py already has SIGNAL_WORDS, import it from there instead.
SIGNAL_WORDS = {
    "may", "might", "could", "will", "would", "shall", "must", "expect", "expects",
    "anticipate", "believe", "likely", "unlikely", "not", "no", "never",
    "material", "materially", "significant", "substantial", "adverse", "adversely",
}

ABBREVIATIONS = ["U.S.", "Inc.", "Corp.", "Co.", "Ltd.", "No.", "e.g.", "i.e.", "vs."]

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?%?", re.ASCII)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"])")
WORD = re.compile(r"[a-z]+", re.ASCII)


def normalize(text: str) -> str:
    """Same text = same normalized string. Only spaces and letter case are ignored."""
    return " ".join(text.split()).casefold()


def split_sentences(text: str, min_chars: int = 25) -> list[str]:
    """Split a section into sentences. Short lines (headings, page numbers) are dropped."""
    for abbr in ABBREVIATIONS:   # hide dots that do not end a sentence
        text = text.replace(abbr, abbr.replace(".", "<DOT>"))
    sentences = []
    for part in SENTENCE_END.split(" ".join(text.split())):
        part = part.replace("<DOT>", ".").strip()
        if len(part) >= min_chars:
            sentences.append(part)
    return sentences


def numbers(text: str) -> list[str]:
    return NUMBER.findall(text)


def signal_words(text: str) -> set[str]:
    return set(WORD.findall(text.casefold())) & SIGNAL_WORDS


def default_rank(c: Candidate) -> tuple:
    """Triage order: signal word changes first, then number changes, then the biggest rewrites."""
    return (c.signal_changed, c.numbers_changed, 1 - c.similarity)


class Comparer:
    """Find the sentences that changed between two 10-Q filings.

    Usage:
        comparer = Comparer(Embedder(), SentenceStore())
        candidates = comparer.compare(new, old)   # top 25 changes, most important first
    """

    def __init__(self, embedder: Embedder, store: SentenceStore,
                 match_min: float = 0.80, top_k: int = 25,
                 rank: Callable[[Candidate], tuple] = default_rank):
        self.embedder = embedder
        self.store = store
        self.match_min = match_min   # below this score, the NEW sentence has no OLD match
        self.top_k = top_k
        self.rank = rank             # Strategy: swap the ranking without changing this class

    def compare(self, new: Filing10Q, old: Filing10Q) -> list[Candidate]:
        candidates = []
        for section, new_text in new.sections.items():
            old_text = old.sections.get(section)
            if new_text is None or old_text is None:
                # Missing is not the same as empty: do not report every sentence as added.
                log.warning("section skipped", extra={"section": section,
                                                      "new_missing": new_text is None,
                                                      "old_missing": old_text is None})
                continue
            candidates += self.compare_section(new, old, section, new_text, old_text)

        candidates.sort(key=self.rank, reverse=True)
        log.info("compare done", extra={"new": new.ref.accession_no, "old": old.ref.accession_no,
                                        "changes": len(candidates), "kept": min(len(candidates), self.top_k)})
        return candidates[: self.top_k]

    def compare_section(self, new: Filing10Q, old: Filing10Q, section: str,
                        new_text: str, old_text: str) -> list[Candidate]:
        new_sents = split_sentences(new_text)
        old_sents = split_sentences(old_text)

        # 1. Store both filings' vectors (upsert: running again does not duplicate).
        new_vecs = self.embedder.embed(new_sents)
        self.store.add_filing(old.ref, section, old_sents, self.embedder.embed(old_sents))
        self.store.add_filing(new.ref, section, new_sents, new_vecs)

        old_norms = {normalize(s) for s in old_sents}
        new_norms = {normalize(s) for s in new_sents}
        matched_old = set()
        out = []

        # 2. Each NEW sentence: unchanged, modified or added.
        for i, (sent, vec) in enumerate(zip(new_sents, new_vecs)):
            if normalize(sent) in old_norms:
                continue   # exact same text = unchanged. Similarity is NOT used for this.
            hits = self.store.nearest(vec, old.ref.accession_no, section)
            score = max(hits[0].score, 0.0) if hits else 0.0
            if score >= self.match_min:   # modified: compare with its closest OLD sentence
                old_sent = hits[0].text
                matched_old.add(normalize(old_sent))
                out.append(self._candidate(f"{new.ref.accession_no}/{section}/new/{i}",
                                           section, old_sent, sent, score))
            else:                         # added: no OLD sentence is close enough
                out.append(self._candidate(f"{new.ref.accession_no}/{section}/new/{i}",
                                           section, None, sent, score))

        # 3. OLD sentences that are gone and were not matched to a modified one.
        for j, sent in enumerate(old_sents):
            key = normalize(sent)
            if key not in new_norms and key not in matched_old:
                out.append(self._candidate(f"{new.ref.accession_no}/{section}/old/{j}",
                                           section, sent, None, 0.0))

        log.info("section compared", extra={"section": section, "new_sentences": len(new_sents),
                                            "old_sentences": len(old_sents), "changes": len(out)})
        return out

    @staticmethod
    def _candidate(cid: str, section: str, old: str | None, new: str | None, score: float) -> Candidate:
        old_t, new_t = old or "", new or ""
        return Candidate(
            id=cid, section=section, old=old, new=new,
            similarity=min(score, 1.0), unchanged=False,
            numbers_changed=numbers(old_t) != numbers(new_t),
            signal_changed=signal_words(old_t) != signal_words(new_t),
        )
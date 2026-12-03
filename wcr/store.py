import logging
import uuid
from typing import NamedTuple

from qdrant_client import QdrantClient
from qdrant_client.models import (Distance, FieldCondition, Filter, MatchValue,
                                  PointStruct, VectorParams)

from wcr.models import FilingRef

log = logging.getLogger(__name__)


class Hit(NamedTuple):
    text: str
    score: float   # cosine similarity, 1.0 = same direction
    idx: int       # sentence position in its section


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _where(**fields) -> Filter:
    """Filter that keeps only points whose payload matches all fields."""
    return Filter(must=[FieldCondition(key=k, match=MatchValue(value=v)) for k, v in fields.items()])


class SentenceStore:
    """Store sentence vectors of 10-Q sections and find the closest old sentence.

    Usage:
        store = SentenceStore()                             # local folder, no server
        store = SentenceStore(url="http://localhost:6333")  # Qdrant server with web UI
        store.add_filing(ref, "risk_factors", sentences, vectors)
        store.nearest(vector, old_ref.accession_no, "risk_factors")
    """

    def __init__(self, path: str = "qdrant_data", url: str | None = None,
                 dim: int = 384, collection: str = "sentences"):
        # timeout: the default 5 s is too short when a low-RAM machine is swapping
        self.client = QdrantClient(url=url, timeout=60) if url else QdrantClient(path=path)
        self.collection = collection
        if not self.client.collection_exists(collection):
            self.client.create_collection(
                collection, vectors_config=VectorParams(size=dim, distance=Distance.COSINE))

    def has_filing(self, accession_no: str) -> bool:
        """True if this filing is already stored, so we can skip embedding it again."""
        result = self.client.count(self.collection, count_filter=_where(accession_no=accession_no))
        return result.count > 0

    def add_filing(self, ref: FilingRef, section: str,
                   sentences: list[str], vectors: list[list[float]]) -> None:
        """Store all sentences of one section. Running it again replaces, it does not duplicate."""
        points = []
        for idx, (text, vector) in enumerate(zip(sentences, vectors, strict=True)):
            # Same filing + section + position -> same id, so upsert replaces the old point.
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{ref.accession_no}/{section}/{idx}"))
            points.append(PointStruct(id=point_id, vector=vector, payload={
                "ticker": ref.ticker,
                "accession_no": ref.accession_no,
                "period_end": ref.period_end.isoformat(),
                "section": section,
                "idx": idx,
                "text": text,
                "norm": _norm(text),
            }))
        if points:
            self.client.upsert(self.collection, points=points)
        log.info("sentences stored", extra={"accession_no": ref.accession_no,
                                            "section": section, "count": len(points)})

    def nearest(self, vector: list[float], accession_no: str, section: str, limit: int = 1) -> list[Hit]:
        """Closest sentences in one section of one filing.

        Qdrant always returns the nearest points, even if they are unrelated.
        The caller must check hit.score (low score = the sentence is new).
        """
        result = self.client.query_points(
            self.collection, query=vector, limit=limit,
            query_filter=_where(accession_no=accession_no, section=section))
        return [Hit(p.payload["text"], p.score, p.payload["idx"]) for p in result.points]

    def first_seen(self, ticker: str, section: str, text: str) -> str | None:
        """Earliest period_end where this exact sentence appeared, or None."""
        points, _ = self.client.scroll(
            self.collection, limit=1000, with_vectors=False,
            scroll_filter=_where(ticker=ticker, section=section, norm=_norm(text)))
        periods = [p.payload["period_end"] for p in points]
        return min(periods) if periods else None

    def close(self) -> None:
        """Release the folder lock (local mode allows only one open client)."""
        self.client.close()
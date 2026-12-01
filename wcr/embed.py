import logging
import time

from fastembed import TextEmbedding

log = logging.getLogger(__name__)


class Embedder:
    """Turn sentences into vectors with a small local model (CPU, no API key).

    Usage:
        emb = Embedder()
        vectors = emb.embed(["We may face delays.", "We will face delays."])
        emb.similarity(vectors[0], vectors[1])   # about 0.98
    """

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", cache_dir: str | None = None):
        self.model_name = model_name
        self.cache_dir = cache_dir
        self._model = None   # loaded on first use, so startup and tests stay fast

    @property
    def model(self) -> TextEmbedding:
        if self._model is None:
            # First call downloads the model (about 70 MB) and caches it.
            self._model = TextEmbedding(model_name=self.model_name, cache_dir=self.cache_dir)
        return self._model

    @property
    def dim(self) -> int:
        """Vector size. Qdrant needs it to create a collection."""
        return len(self.embed(["dim"])[0])

    def embed(self, sentences: list[str]) -> list[list[float]]:
        """Return one vector for each sentence, in the same order."""
        if not sentences:
            return []
        start = time.perf_counter()
        vectors = [v.tolist() for v in self.model.embed(sentences)]
        log.info("embedded", extra={"model": self.model_name, "count": len(sentences),
                                    "seconds": round(time.perf_counter() - start, 2)})
        return vectors

    @staticmethod
    def similarity(a: list[float], b: list[float]) -> float:
        """Cosine similarity: 1.0 = same meaning, near 0 = unrelated."""
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(y * y for y in b) ** 0.5
        return dot / (norm_a * norm_b)
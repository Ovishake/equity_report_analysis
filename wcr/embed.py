import gc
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

    def __init__(self, model_name: str = "snowflake/snowflake-arctic-embed-xs", cache_dir: str | None = None,
                 batch_size: int = 32):
        """
        Default model is snowflake arctic xs
        """
        self.model_name = model_name
        self.cache_dir = cache_dir
        # fastembed's default is 256. Attention memory grows with batch x tokens^2, so a batch
        # of 256 long sentences (512 tokens) needs about 3 GB for ONE matrix -> "bad allocation".
        self.batch_size = batch_size
        self._model = None   # loaded on first use, so startup and tests stay fast

    @property
    def model(self) -> TextEmbedding:
        if self._model is None:
            # First call downloads the model (under 100 MB) and caches it.
            self._model = TextEmbedding(model_name=self.model_name, cache_dir=self.cache_dir)
        return self._model

    def release(self) -> None:
        """Free the model's RAM (ONNX keeps its peak memory until the session is dropped).
        Call this before the LLM step so Ollama can load its model. The next embed() reloads it."""
        if self._model is not None:
            self._model = None
            gc.collect()

    @property
    def dim(self) -> int:
        """Vector size. Qdrant needs it to create a collection."""
        return len(self.embed(["dim"])[0])

    def embed(self, sentences: list[str]) -> list[list[float]]:
        """Return one vector for each sentence, in the same order."""
        if not sentences:
            return []
        start = time.perf_counter()
        # Embed short sentences with short ones: each batch is padded to its longest sentence,
        # so sorting by length cuts wasted memory and time. Results go back in the input order.
        order = sorted(range(len(sentences)), key=lambda i: len(sentences[i]))
        vectors: list[list[float]] = [[] for _ in sentences]
        for i, v in zip(order, self.model.embed([sentences[i] for i in order],
                                                batch_size=self.batch_size)):
            vectors[i] = v.tolist()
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
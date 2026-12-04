import pytest

from wcr.embed import Embedder


# ---------- no model needed ----------

def test_empty_input_does_not_load_model():
    emb = Embedder()
    assert emb.embed([]) == []
    assert emb._model is None   # model was not downloaded


def test_similarity_same_vector_is_one():
    assert Embedder.similarity([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(1.0)


def test_similarity_opposite_vectors_is_minus_one():
    assert Embedder.similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)


def test_similarity_unrelated_vectors_is_zero():
    assert Embedder.similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


# ---------- real model (run with: pytest -m integration) ----------

@pytest.fixture(scope="module")
def emb():
    # Same cache as the pipeline (config/default.toml): the model is already downloaded there,
    # so no HTTPS call is needed (HTTPS is intercepted on this machine).
    return Embedder(cache_dir=".cache/fastembed")


@pytest.mark.integration
def test_one_vector_per_sentence(emb):
    vectors = emb.embed(["One.", "Two.", "Three."])
    assert len(vectors) == 3
    assert len(vectors[0]) == emb.dim == 384


@pytest.mark.integration
def test_similar_sentences_score_higher_than_unrelated(emb):
    a, b, c = emb.embed([
        "Revenue increased due to higher iPhone sales.",
        "Higher iPhone sales increased revenue.",
        "The company is a defendant in a patent lawsuit.",
    ])
    assert emb.similarity(a, b) > emb.similarity(a, c)


@pytest.mark.integration
def test_may_to_will_looks_almost_identical(emb):
    """The bug story: embeddings cannot see this change. Exact text must decide."""
    old, new = emb.embed(["We may face supply delays in Asia.",
                          "We will face supply delays in Asia."])
    assert emb.similarity(old, new) > 0.9
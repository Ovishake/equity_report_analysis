from wcr.gui.compose import collection_for, needs_new_index, pipeline_settings
from wcr.gui.settings import GuiSettings
from wcr.main import load_settings
from wcr.store import SentenceStore
from wcr.models import FilingRef

DEFAULT = "snowflake/snowflake-arctic-embed-xs"


def test_default_model_keeps_existing_collection():
    assert collection_for(DEFAULT, DEFAULT) == "sentences"


def test_other_models_get_their_own_collection():
    assert collection_for("BAAI/bge-small-en-v1.5", DEFAULT) == "sentences__baai_bge_small_en_v1_5"
    assert collection_for("snowflake/snowflake-arctic-embed-s", DEFAULT) != collection_for(DEFAULT, DEFAULT)


def test_pipeline_settings_carry_gui_choices():
    gui = GuiSettings.load("config/gui.toml", env={"WCR_OLLAMA_URL": "http://h:11434",
                                                   "WCR_QDRANT_URL": "http://h:6333"})
    s = pipeline_settings(gui, "qwen2.5:7b", "BAAI/bge-small-en-v1.5", "sequential",
                          load=lambda path: load_settings("config/default.toml"))
    assert s["llm"]["model"] == "qwen2.5:7b"
    assert s["llm"]["base_url"] == "http://h:11434/v1"
    assert s["embed"]["model"] == "BAAI/bge-small-en-v1.5"
    assert s["qdrant"]["url"] == "http://h:6333"
    assert s["qdrant"]["collection"] == "sentences__baai_bge_small_en_v1_5"
    assert s["sec"]["mode"] == "sequential"
    # the loaded defaults are not changed for the next call
    assert load_settings("config/default.toml")["sec"]["mode"] in ("yoy", "sequential")


def test_needs_new_index_per_collection(tmp_path):
    a = SentenceStore(path=str(tmp_path / "q"), dim=4, collection="sentences")
    try:
        client = a.client
        assert needs_new_index(client, "sentences")                 # exists but empty
        assert needs_new_index(client, "sentences__other")          # does not exist
        ref = FilingRef(ticker="T", accession_no="acc-1", period_end="2026-01-01")
        a.add_filing(ref, "risk_factors", ["one sentence here"], [[1.0, 0.0, 0.0, 0.0]])
        assert not needs_new_index(client, "sentences")
        assert needs_new_index(client, "sentences__other")          # other model untouched
    finally:
        a.close()

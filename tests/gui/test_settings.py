from wcr.gui.settings import GuiSettings


def test_loads_file_defaults():
    s = GuiSettings.load("config/gui.toml", env={})
    assert s.title == "Quarterly Report Explainer"
    assert s.streamlit_port != s.nicegui_port
    assert s.default_embed in s.embed_options
    assert s.llm_base_url == "http://localhost:11434/v1"


def test_env_overrides_urls_and_data_dir():
    s = GuiSettings.load("config/gui.toml", env={
        "WCR_OLLAMA_URL": "http://host.docker.internal:11434/",
        "WCR_QDRANT_URL": "http://host.docker.internal:6333",
        "WCR_GUI_DATA_DIR": "/data",
    })
    assert s.llm_base_url == "http://host.docker.internal:11434/v1"
    assert s.qdrant_url == "http://host.docker.internal:6333"
    assert s.runs_db.replace("\\", "/") == "/data/runs.sqlite"
    assert s.run_lock.replace("\\", "/") == "/data/run.lock"
    assert s.log_dir.replace("\\", "/") == "/data/logs"

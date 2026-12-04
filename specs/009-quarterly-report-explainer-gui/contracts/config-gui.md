# Contract: `config/gui.toml` and environment overrides

```toml
[app]
title = "Quarterly Report Explainer"
subtitle = "What changed between two 10-Q filings"

[ports]
streamlit = 8501
nicegui = 8080

[models]
default_llm = "qwen2.5:3b"          # falls back to the first installed model
default_embed = "snowflake/snowflake-arctic-embed-xs"
embed_options = [
  "snowflake/snowflake-arctic-embed-xs",
  "snowflake/snowflake-arctic-embed-s",
  "BAAI/bge-small-en-v1.5",
  "sentence-transformers/all-MiniLM-L6-v2",
]

[paths]
runs_db = "gui_data/runs.sqlite"
run_lock = "gui_data/run.lock"
log_dir = "gui_data/logs"
audit_db = "audit.sqlite"
pipeline_config = "config/default.toml"

[services]
ollama_url = "http://localhost:11434"
qdrant_url = "http://localhost:6333"

[run]
stale_lock_hours = 2
activity_lines = 200                   # recent log lines kept for the on-screen activity log
```

Pipeline settings (`config/default.toml`) are read as today by `wcr.main.load_settings`. The GUI overrides only
`llm.model`, `embed.model`, `qdrant.url`, `llm.base_url` and `sec.mode` per run.

| Env var | Overrides | Used by |
|---|---|---|
| `WCR_OLLAMA_URL` | `[services] ollama_url` (and `llm.base_url` = this + `/v1`) | containers |
| `WCR_QDRANT_URL` | `[services] qdrant_url` | containers |
| `WCR_GUI_DATA_DIR` | folder of `runs_db`, `run_lock` and `log_dir` | containers |
| `EDGAR_IDENTITY` | SEC User-Agent identity (already used) | both |

No secret is stored in this file.

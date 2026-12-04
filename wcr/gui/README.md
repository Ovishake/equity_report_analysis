# Quarterly Report Explainer (GUI)

A local GUI over the What Changed pipeline: enter a ticker, pick **Sequential** (vs the previous
quarter) or **YoY** (vs the same quarter last year), choose the reasoning and embedding models, and
see what changed between two 10-Q filings, with evidence. Two front ends with the same features:

| Front end | URL | Container |
|---|---|---|
| Streamlit | http://localhost:8501 | `quarterly-report-explainer-streamlit` |
| NiceGUI | http://localhost:8080 | `quarterly-report-explainer-nicegui` |

Both are bound to `127.0.0.1` only: other devices on the network cannot open them.

Analysis of public SEC filings. Not investment advice.

## Features

- Ticker textbox, Sequential/YoY drop-down, reasoning-model drop-down (installed Ollama models),
  embedding-model drop-down (list in `config/gui.toml`).
- Live progress and **token use** (input / output / total) of the current run.
- **History** of earlier runs (newest first); open any run and **Save as PDF**.
- **Stop model** (asks first; cancels a running analysis, then removes the model from memory) and
  **Unload from GPU** (frees every loaded model; disabled during a run).
- **Hardware** panel: NVIDIA GPU name and memory, or "No NVIDIA GPU detected".
- **Activity log** tab: what the app is doing, as it happens.

## Prerequisites

- Ollama running with a model, for example `ollama pull qwen2.5:3b`.
- Qdrant: `make qdrant-up` (http://localhost:6333).
- `.env` with `EDGAR_IDENTITY="Your Name your@email"` (SEC rule).
- `audit.sqlite` must exist before the containers start (run the CLI once, or
  `uv run python -c "from wcr.audit import AuditLog; AuditLog('audit.sqlite')"`). Otherwise Docker
  creates a folder with that name.

## Run on the host

```text
uv sync --extra gui
uv run streamlit run wcr/gui/streamlit_app.py --server.port 8501
uv run python -m wcr.gui.nicegui_app
```

## Run in Docker

```text
docker compose -f docker-compose.gui.yml up -d --build                                # both front ends
docker compose -f docker-compose.gui.yml -f docker-compose.gui.gpu.yml up -d --build  # + GPU panel
docker compose -f docker-compose.gui.yml down
```

If HTTPS is intercepted on your network (antivirus or proxy), put its root CA as a PEM `*.crt` file in
`docker/certs/` before building. The folder is git-ignored.

## Logs

Every front end writes JSON lines (IDs and counts only, never filing text) to:

- stderr (`docker logs quarterly-report-explainer-nicegui`)
- `gui_data/logs/gui-<frontend>.log` (rotated at 5 MB, 5 files)
- the **Activity log** tab (last 200 lines, newest first in Streamlit)

Events include: page opened, models listed, run requested, each stage (fetching, embedding,
assessing), each change explained (`done/total`), tokens, run completed / cancelled / failed,
snapshot saved, history opened, PDF saved, stop / unload, GPU detection.

## Data

| File | What |
|---|---|
| `gui_data/runs.sqlite` | one immutable snapshot per completed or cancelled GUI run (UPDATE/DELETE blocked) |
| `gui_data/run.lock` | one run at a time across both containers (heartbeat every 15 s; a lock with no heartbeat for 90 s, e.g. from a container killed mid-run, is taken over; hard limit 2 hours) |
| `audit.sqlite` | the pipeline's append-only audit log; the GUI reads older runs from it read-only |
| Qdrant `sentences` | vectors of the default embedding model; other models use `sentences__<model>` |

## Known limits

- **Cancel** takes effect between changes: a model call already running finishes first. The screen
  shows "Stopping…" at once, and the model is unloaded again when the run has stopped.
- **Tokens**: a change whose answers all fail validation is logged without usage, so its tokens are
  not counted. Skipped rewrites use no tokens.
- **First run with a new embedding model** is slower: it builds that model's index.
- **PDF** uses the built-in PDF fonts: characters outside Latin-1 become `?`.
- **Older runs** (from before the GUI) show "not recorded" for mode, embedding model and tokens.
- **Ollama from containers**: reached at `host.docker.internal:11434`. On this setup (Docker Desktop
  on Windows) that works with Ollama's default settings. If it does not on yours, start Ollama with
  `OLLAMA_HOST=0.0.0.0`, which exposes Ollama (not the GUI) to your network.
- Only one run at a time, across both front ends.

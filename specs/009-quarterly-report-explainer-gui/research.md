# Research: Quarterly Report Explainer GUI

No `NEEDS CLARIFICATION` items remain from the spec. The items below are design choices and checks.

## R1. How does a UI run the pipeline without blocking?
- **Decision**: `RunSession` starts `Pipeline.run` in one worker thread; the UI reads an immutable `RunView` (status, stage, done/total, token totals, results so far) once a second.
- **Rationale**: `Pipeline.run` is blocking and returns only at the end. Streamlit (`st.fragment(run_every=1)`) and NiceGUI (`ui.timer`) both poll easily.
- **Alternatives**: async tasks (the pipeline is sync and would need rewriting); a subprocess per run (harder progress and cancel).

## R2. Progress and cancel without editing `Pipeline`
- **Decision**: wrap, do not edit. `ProgressComparer` delegates to the real `Comparer`, exposes `.embedder` (the pipeline calls `comparer.embedder.release`), and reports `len(candidates)` as the total. `CancellableAssessor` delegates to `LlmAssessor.assess`, stores each `(candidate, assessment)`, and raises `RunCancelled` before the next item when the cancel flag is set.
- **Rationale**: `Pipeline` accepts any objects with `compare` and `assess`; the fake-based tests in `tests/test_pipeline.py` prove it.
- **Limit**: cancel takes effect between items. An LLM call already running finishes first (seconds on the RTX 4050). The UI shows "Stopping..." at once. Cancel during SEC download or embedding takes effect at the next item. SC-004's 5 s applies to idle unload; for a cancel it applies to showing "Stopping...".
- **Alternatives**: kill the thread (unsafe); edit `Pipeline.run` (not allowed).

## R3. Token consumption
- **Decision**: a logging handler on logger `wcr.assess` reads the `input_tokens` and `output_tokens` extras of the existing `"assessed"` record, and `run_id` from the `"run started"` record of `wcr.main`. The sums go to the run view and the snapshot.
- **Rationale**: no change to `LlmAssessor`. Values are counts only (Principle VIII).
- **Limit**: when all retries fail, `LlmAssessor` logs "llm abstain" without usage, so those calls are not counted. Skipped "rewrite" items use no tokens. Documented as a known limit.
- **Alternatives**: reimplement `assess` in the GUI (duplicates the guardrail); read Ollama counters (not per run).

## R4. Listing, loading state, and unloading models (Ollama 0.3.11 is installed)
- **Decision**: `GET /api/tags` for installed models; `GET /api/ps` for loaded models (`size_vram`, `size`); unload with `POST /api/generate {"model": m, "keep_alive": 0}`. The base URL comes from config or env (`http://localhost:11434` on the host, `http://host.docker.internal:11434` in containers).
- **Rationale**: documented, stable endpoints; same effect as `ollama stop`.
- **"Stop model" vs "Unload from GPU"**: both end in `keep_alive: 0`. Stop model first asks for confirmation and cancels any active run (spec Clarification 1). Unload from GPU only unloads, and is disabled during a run.
- **Check**: in the quickstart, confirm `/api/ps` is empty after unload and `nvidia-smi` memory drops.

## R5. Embedding model list and per-model index
- **Decision**: a curated list in `config/gui.toml` of fastembed models (default `snowflake/snowflake-arctic-embed-xs`, plus `snowflake/snowflake-arctic-embed-s`, `BAAI/bge-small-en-v1.5`, `sentence-transformers/all-MiniLM-L6-v2`). Collection name = `sentences__` + a slug of the model name, except the configured default, which keeps `sentences` so existing data is reused. Dimension comes from `Embedder.dim`, as `build()` does today.
- **Rationale**: `SentenceStore` already takes a `collection` argument, so no store change is needed. The first run with a new model embeds the filings again (`has_filing` is per collection), hence the "slower" warning (FR-021).
- **Alternatives**: list every fastembed model (many are too large for 6 GB VRAM/8 GB RAM); one index with rebuild (loses data).

## R6. GPU information
- **Decision**: run `nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader,nounits` with a 3 s timeout. A missing binary, non-zero exit, or timeout gives "No NVIDIA GPU detected".
- **In containers**: `nvidia-smi` exists only with the NVIDIA Container Toolkit (Docker Desktop on WSL2 supports it). `docker-compose.gui.gpu.yml` adds the device reservation with `NVIDIA_DRIVER_CAPABILITIES=utility`. Without it the panel says "No NVIDIA GPU detected" and still shows the model's VRAM from `/api/ps`. A separate override file keeps the default stack startable on machines without a GPU.
- **Seen on this machine**: `NVIDIA GeForce RTX 4050 Laptop GPU, 586 MiB used, 6141 MiB total`.

## R7. History and snapshots
- **Decision**: `RunStore` writes one snapshot row at the end of a completed or cancelled run into `gui_data/runs.sqlite` (UPDATE/DELETE blocked by triggers; journal mode DELETE, not WAL, because two containers share the file through a bind mount). Older runs come from `audit.sqlite` opened read-only (`file:...?mode=ro`), grouped by `run_id`, with ticker, time, model, prompt version and findings; other fields show "not recorded".
- **Rationale**: matches Clarification 3; audit rows hold no mode, embedding model or tokens.
- **Failed runs** (SEC down, Ollama down) are shown as an error and not stored as snapshots.

## R8. One run at a time across both containers
- **Decision**: `gui_data/run.lock`, created with exclusive create, holding a start time; a lock older than 2 hours is treated as stale. A second start shows "Another run is in progress."
- **Rationale**: one GPU, one audit database, two processes.

## R9. PDF
- **Decision**: `fpdf2`. Content: title "Quarterly Report Explainer", run details (ticker, mode, models, time, status), token totals, then each finding with label, explanation, evidence, OLD and NEW text. Text is mapped to Latin-1 (curly quotes and dashes translated, other characters replaced with `?`).
- **Rationale**: pure Python, small, works in a slim container, no font download.
- **Limit**: non-Latin characters degrade to `?`.
- **Alternatives**: `reportlab` (larger API), WeasyPrint (system libraries), browser print (not a saved file).

## R10. Look and feel across two frameworks
- **Decision**: `theme.py` holds one palette (navy header, teal accent, soft grey surface, green/amber/red status chips), fonts and the app copy. Streamlit reads `.streamlit/config.toml` plus a small CSS block; NiceGUI sets Quasar brand colors and uses Tailwind utility classes. The layout is the same in both: header, left panel (inputs, models, token panel, hardware, stop buttons), main area with tabs "Analysis" and "History".
- **Known limits to document in `wcr/gui/README.md`**: cancel granularity (R2); uncounted tokens after failed retries (R3); the first run per embedding model is slow (R5); PDF Latin-1 (R9); Ollama must listen where the container can reach it (R11).

## R11. Reaching host services from containers
- **Decision**: `host.docker.internal` for Ollama (`11434`) and Qdrant (`6333`, started by `make qdrant-up`). Compose adds `extra_hosts: host.docker.internal:host-gateway` for Docker setups without Desktop.
- **Risk**: Ollama on Windows binds to `127.0.0.1`. Docker Desktop normally forwards `host.docker.internal` to the host loopback, but if the quickstart check fails, set `OLLAMA_HOST=0.0.0.0` for Ollama. That exposes Ollama (not the GUI) on the network, so the README notes it.
- **Also**: SEC fetches need `EDGAR_IDENTITY` (passed with `env_file: .env`). On this machine HTTPS is intercepted, so the GUI calls `truststore.inject_into_ssl()` when the module is importable, as `make run` does.

## R12. Containers
- **Decision**: one `docker/Dockerfile.gui` (`python:3.12-slim`, uv, `uv sync --frozen --extra gui --no-dev`), build arg `APP` selects the command. Streamlit: `streamlit run wcr/gui/streamlit_app.py --server.address 0.0.0.0 --server.port 8501`. NiceGUI: `python -m wcr.gui.nicegui_app` on `8080`. Ports are published as `127.0.0.1:<port>:<port>` (FR-023). Mounts: `./gui_data`, `./audit.sqlite`, `./config`, `./.cache`.
- **Container names**: `quarterly-report-explainer-streamlit`, `quarterly-report-explainer-nicegui` (FR-001).

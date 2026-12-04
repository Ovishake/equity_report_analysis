---

description: "Task list for the Quarterly Report Explainer GUI"
---

# Tasks: Quarterly Report Explainer GUI

**Input**: Design documents from `specs/009-quarterly-report-explainer-gui/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. Constitution Principle VII and plan.md require offline unit tests (fakes, no network, no models). Real Ollama, Docker and GPU checks are manual steps in quickstart.md.

**Organization**: Tasks are grouped by user story. Every story is delivered in both front ends (Streamlit and NiceGUI).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US5, from spec.md
- Existing files stay intact (constitution v2.2.0). Only `pyproject.toml` and `uv.lock` change (T001, T002). Everything else is a new file.
- `wcr/gui/streamlit_app.py` and `wcr/gui/nicegui_app.py` are edited by several stories, so those tasks run in story order. Within one story, the Streamlit and NiceGUI tasks are `[P]`.

## Path Conventions

Single project. New code in `wcr/gui/`, tests in `tests/gui/`, config in `config/gui.toml`, containers in `docker/` and `docker-compose.gui*.yml` (see plan.md Project Structure).

---

## Phase 1: Setup (Shared Infrastructure)

- [X] T001 Add optional dependency group `gui = ["streamlit", "fpdf2"]` under `[project.optional-dependencies]` in `pyproject.toml` (existing file: this is the one approved exception listed in plan.md; keep `dev` unchanged)
- [X] T002 Run `uv lock` and `uv sync --extra gui` to update `uv.lock`; confirm `uv run pytest -q` still passes for the existing tests
- [X] T003 Create empty `wcr/gui/__init__.py`, `tests/gui/__init__.py`, and `gui_data/.gitignore` (ignore everything except itself)
- [X] T004 [P] Create `config/gui.toml` exactly as in `contracts/config-gui.md` (`[app]`, `[ports]` 8501 and 8080, `[models]`, `[paths]`, `[services]`)
- [X] T005 [P] Create `.streamlit/config.toml` with a light theme using the palette from `contracts/ui-contract.md` (primary `#0D9488`, background `#FFFFFF`, secondary background `#F4F6F8`, text `#0F2A4A`) and `[browser] gatherUsageStats = false`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the shared core every story uses. No story work starts before this phase is done.

- [X] T006 [P] Write `tests/gui/test_settings.py`: loads `config/gui.toml`; env vars `WCR_OLLAMA_URL`, `WCR_QDRANT_URL`, `WCR_GUI_DATA_DIR` override the file; title equals "Quarterly Report Explainer"
- [X] T007 Implement `GuiSettings.load(path="config/gui.toml")` in `wcr/gui/settings.py` per `contracts/core-api.md` and `contracts/config-gui.md` (typed dataclass; also derives `llm.base_url` = Ollama URL + `/v1`)
- [X] T008 [P] Create `wcr/gui/theme.py`: one palette (navy `#0F2A4A`, teal `#0D9488`, surface `#F4F6F8`, status chip colors green/amber/red/grey), font stack, spacing and radius, the app title and subtitle, and a `chip_for(assessment)` helper returning label text and color (abstained = grey "Abstained"); no framework imports
- [X] T009 [P] Write `tests/gui/test_tokens.py`: a log record from logger `wcr.assess` with message "assessed" and extras `input_tokens=10, output_tokens=5` adds to the totals; a `wcr.main` "run started" record with `run_id` sets `run_id`; other records are ignored; `reset()` clears; tokens are `None`-safe
- [X] T010 Implement `TokenCounter` (a `logging.Handler`) in `wcr/gui/tokens.py` per research R3: reads only `run_id`, `input_tokens`, `output_tokens` (counts and IDs only, Principle VIII); thread-safe; methods `attach()`, `detach()`, `reset()`, `usage()`
- [X] T011 [P] Write `tests/gui/test_runs.py` using `tmp_path`: save then get a snapshot; UPDATE and DELETE on `run_snapshots` are refused by triggers; `list()` is newest first; an audit-only run (rows in a temp `audit.sqlite` made with the existing `AuditLog`) is listed with `mode`, `embed_model` and tokens as `None`; the audit file is opened read-only (a write through the store fails); two `RunStore` objects on the same file see each other's snapshots (US5 shared history, FR-015)
- [X] T012 Implement `RunSnapshot`, `RunListItem` and `RunStore` in `wcr/gui/runs.py` per data-model.md. Table `run_snapshots` columns: `run_id TEXT PRIMARY KEY`, `started_at`, `ended_at` (UTC ISO TEXT), `ticker`, `mode` (`yoy` / `sequential`), `llm_model`, `embed_model`, `prompt_version`, `new_accession`, `old_accession`, `status` (`completed` or `cancelled`), `input_tokens`, `output_tokens` (INTEGER), `findings` (JSON list of `{candidate, assessment}` using the existing pydantic models). UPDATE/DELETE blocked by triggers; journal mode DELETE (not WAL); audit opened with `file:...?mode=ro`; audit-only runs grouped by `run_id`
- [X] T013 [P] Write `tests/gui/test_ollama.py` with `httpx.MockTransport`: `list_models` parses `/api/tags`; `loaded` parses `/api/ps` including `size_vram`; `unload` sends `POST /api/generate` with `{"model": m, "keep_alive": 0}`; connection errors become `ServiceUnavailable`
- [X] T014 Implement `OllamaClient`, `LoadedModel` and `ServiceUnavailable` in `wcr/gui/ollama.py` per research R4 (httpx, 5 s timeout, base URL injected)
- [X] T015 [P] Write `tests/gui/test_compose.py`: `collection_for(model, default_model)` returns `sentences` for the default model and `sentences__<slug>` (lowercase, non-alphanumeric to `_`) otherwise; `build_pipeline` with fakes passes `llm.model`, `embed.model`, `qdrant.url`, `llm.base_url` and `sec.mode` into the settings it hands over
- [X] T016 Implement `wcr/gui/compose.py`: `collection_for(...)` and `build_pipeline(settings, llm_model, embed_model, mode)` that reuses `wcr.main.load_settings` and wires the existing `Embedder`, `SentenceStore(collection=...)`, `Comparer`, `LlmAssessor`, `SecFilings`, `AuditLog` and `Pipeline` (same wiring as `wcr.main.build`, plus the collection name). Call `truststore.inject_into_ssl()` when importable. Reads the prompt file as `build` does. Add a module docstring pointing to the Complexity Tracking row in plan.md

**Checkpoint**: settings, theme, tokens, store, Ollama client and composition exist and pass their unit tests.

---

## Phase 3: User Story 1 - Run an analysis from the screen (Priority: P1) 🎯 MVP

**Goal**: enter a ticker, pick sequential or YoY, run, and see findings with progress (FR-001 to FR-003, FR-006 to FR-008, FR-017, FR-018, FR-022).

**Independent Test**: quickstart step 3 in either front end; results match `make run TICKER=AAPL MODE=yoy`.

### Tests for User Story 1

- [X] T017 [P] [US1] Write `tests/gui/test_session.py` (fake pipeline factory, fake Ollama, `tmp_path` store and lock): ticker is trimmed and upper-cased; empty ticker, a ticker with characters other than A-Z, 0-9, `.`, `-`, or a ticker longer than 10 characters raises `InvalidRequest`; mode other than `yoy`/`sequential` raises `InvalidRequest`; a successful run goes through `starting` to `completed`, reports `done`/`total`, and saves one `completed` snapshot with tokens and findings (abstained findings included, FR-007); a second `start()` while running raises `RunBusy` (FR-008); a held lock file from another process also raises `RunBusy`; a stale lock older than 2 hours is ignored; a pipeline error becomes `failed` with a friendly message (no stack trace) and saves no snapshot; a missing-filings error gives "No 10-Q filings found for <TICKER> in this mode."

### Implementation for User Story 1

- [X] T018 [US1] Implement `RunRequest`, `RunView`, `InvalidRequest`, `RunBusy`, `RunCancelled`, `ProgressComparer`, `CancellableAssessor` and `RunSession` (`start`, `view`) in `wcr/gui/session.py` per research R1, R2, R8, data-model.md and `contracts/core-api.md`. Ticker rule verbatim: "trimmed, upper-cased, 1-10 chars of A-Z, 0-9, `.` or `-`; empty rejected". Worker thread; `RunView` immutable; lock file `gui_data/run.lock` by exclusive create with start time, stale after 2 hours; `CancellableAssessor` already checks a cancel flag (public `cancel()` comes in US4); attach `TokenCounter` for the run; at the end write the snapshot with `RunStore.save`; map exceptions to friendly messages (FR-018); logs carry IDs and counts only
- [X] T019 [P] [US1] Create `wcr/gui/streamlit_app.py` (first version): page title and header "Quarterly Report Explainer" with subtitle, theme CSS from `theme.py`, left panel with the equity textbox (inline validation message), mode drop-down (default from config), **Run analysis** button (disabled while running), progress via `st.fragment(run_every=1)` reading `RunSession.view()`, findings list with chips, OLD/NEW text, evidence and explanation, friendly error banner. Keep `GuiSettings`, `RunSession` and `RunStore` in `st.cache_resource` so reruns share one session
- [X] T020 [P] [US1] Create `wcr/gui/nicegui_app.py` (first version): same layout, copy and colors as T019 using `ui.header`, `ui.left_drawer`, `ui.input`, `ui.select`, `ui.button`, `ui.timer(1.0, ...)` for progress, `ui.card` for findings; Quasar brand colors from `theme.py`; `main()` runs `ui.run(host="0.0.0.0", port=<ports.nicegui>, reload=False, title="Quarterly Report Explainer", show=False)` and `if __name__ in {"__main__", "__mp_main__"}: main()`
- [X] T021 [US1] Manual check, quickstart step 3 without Docker: `uv run streamlit run wcr/gui/streamlit_app.py` and `uv run python -m wcr.gui.nicegui_app`; run AAPL, confirm results and the empty-ticker message in both

**Checkpoint**: US1 works in both front ends on the host. MVP.

---

## Phase 4: User Story 2 - Choose models and see token use (Priority: P2)

**Goal**: reasoning and embedding drop-downs, per-model index notice, live token panel (FR-004, FR-005, FR-009, FR-021).

**Independent Test**: quickstart step 4; a different model pair runs, the token panel is non-zero, a new `sentences__...` collection appears and `sentences` is intact.

### Tests for User Story 2

- [X] T022 [P] [US2] Extend `tests/gui/test_compose.py` with `needs_new_index(store_client, collection)`: false when the collection exists and has points, true otherwise (use `SentenceStore(path=tmp_path, collection=...)` with a small `dim`); and a test that the first and the second embedding model use different collections without touching each other
- [X] T023 [P] [US2] Extend `tests/gui/test_session.py`: the model names in the request reach the pipeline factory and the snapshot (`llm_model`, `embed_model`); `view().tokens` increases while the fake pipeline logs "assessed" records; a request with an embedding model not in the configured list raises `InvalidRequest`

### Implementation for User Story 2

- [X] T024 [US2] Add `needs_new_index(...)` to `wcr/gui/compose.py` and make `RunSession.start` reject an `embed_model` outside `GuiSettings.embed_options` and an `llm_model` that is empty (`wcr/gui/session.py`)
- [X] T025 [P] [US2] In `wcr/gui/streamlit_app.py` add the reasoning-model drop-down (from `OllamaClient.list_models`, default `default_llm` or first installed, empty-state message and disabled Run when none), the embedding-model drop-down (default `default_embed`) with the notice "First run with this model will be slower" when `needs_new_index` is true, and the token panel (input / output / total, live)
- [X] T026 [P] [US2] In `wcr/gui/nicegui_app.py` add the same two drop-downs, the notice, the empty state and the token panel
- [ ] T027 [US2] Manual check, quickstart step 4

**Checkpoint**: US1 and US2 both work.

---

## Phase 5: User Story 3 - Review past results and save as PDF (Priority: P2)

**Goal**: History list, open a past run, save any run as PDF (FR-011, FR-012, FR-022).

**Independent Test**: quickstart step 5; the PDF has the same ticker, mode, models, time, tokens and findings as the screen.

### Tests for User Story 3

- [X] T028 [P] [US3] Write `tests/gui/test_pdf.py`: `render_pdf` returns bytes starting with `%PDF`; the extracted text (use `fpdf2` output text via a tiny parse of the page content, or assert on the input strings passed to the writer through a fake) contains the title "Quarterly Report Explainer", ticker, mode, both model names, token totals and every finding including an abstained one; curly quotes and em dashes become ASCII equivalents and an emoji becomes `?` without raising; 40 findings paginate to more than one page; an audit-only run (tokens `None`) prints "not recorded"

### Implementation for User Story 3

- [X] T029 [US3] Implement `render_pdf(run) -> bytes` in `wcr/gui/pdf.py` with `fpdf2` per research R9 (title, run details, token totals, findings with label, explanation, evidence, OLD and NEW text; Latin-1-safe text mapping; automatic page breaks; footer with page number)
- [X] T030 [P] [US3] In `wcr/gui/streamlit_app.py` add the **History** tab (table newest first from `RunStore.list()`: time, ticker, mode, reasoning model, embedding model, status chip, findings, tokens; "not recorded" for gaps; empty state "No saved runs yet."), an **Open** action that shows the saved run in the Analysis layout, and `st.download_button` "Save as PDF" on a finished or opened run (file name `quarterly-report-<ticker>-<run_id>.pdf`)
- [X] T031 [P] [US3] In `wcr/gui/nicegui_app.py` add the same History tab (`ui.table`), Open action, and a "Save as PDF" button using `ui.download`
- [X] T032 [US3] Manual check, quickstart step 5, including a run made before this feature (audit-only)

**Checkpoint**: US1 to US3 work.

---

## Phase 6: User Story 4 - Stop the model and free the GPU (Priority: P3)

**Goal**: confirmed Stop model, Unload from GPU, model status, and the hardware panel (FR-010, FR-019, FR-020).

**Independent Test**: quickstart step 6; `/api/ps` is empty after stop, `nvidia-smi` memory drops after unload, the GPU is shown.

### Tests for User Story 4

- [X] T033 [P] [US4] Write `tests/gui/test_gpu.py` with a fake runner: one CSV line `NVIDIA GeForce RTX 4050 Laptop GPU, 586, 6141` parses to name, used and total MiB; two GPUs give two entries; `FileNotFoundError`, a non-zero exit code and `subprocess.TimeoutExpired` each give an empty list ("No NVIDIA GPU detected") and never raise
- [X] T034 [P] [US4] Extend `tests/gui/test_session.py`: `cancel()` during a run sets `stopping`, ends in `cancelled`, saves one `cancelled` snapshot with the findings so far, and never a `completed` one; `stop_model()` while running cancels and then calls `unload` with the run's model; `stop_model()` when idle only unloads and reports "Model stopped"; with nothing loaded it reports "Nothing was running" and does not raise; `cancel()` when idle does nothing

### Implementation for User Story 4

- [X] T035 [US4] Implement `GpuReader` and `GpuInfo` in `wcr/gui/gpu.py` per research R6 (`nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader,nounits`, 3 s timeout, injectable runner)
- [X] T036 [US4] Add `RunSession.cancel()` and `RunSession.stop_model()` in `wcr/gui/session.py` per `contracts/core-api.md` (cancel sets the flag and the `stopping` status at once; the worker raises `RunCancelled` before the next item; unload through `OllamaClient`; the snapshot is saved as `cancelled`)
- [X] T037 [P] [US4] In `wcr/gui/streamlit_app.py` add: model status (loaded or stopped plus VRAM from `OllamaClient.loaded`), **Stop model** with a confirmation dialog ("Cancel the running analysis and stop the model?" Confirm / Keep running), **Unload from GPU** (disabled during a run or when nothing is loaded), the hardware panel (GPU name, memory used and total, or "No NVIDIA GPU detected"), refreshed after each action and every 5 s
- [X] T038 [P] [US4] In `wcr/gui/nicegui_app.py` add the same controls using `ui.dialog` for the confirmation and `ui.timer(5.0, ...)` for the hardware refresh
- [X] T039 [US4] Manual check, quickstart step 6

**Checkpoint**: US1 to US4 work on the host.

---

## Phase 7: User Story 5 - Two front ends, each in its own container (Priority: P2)

**Goal**: both front ends in Docker, on different ports, bound to localhost, sharing history (FR-013 to FR-015, FR-023).

**Independent Test**: quickstart steps 2, 5 and 7.

- [X] T040 [US5] Create `docker/Dockerfile.gui` per research R12 and `contracts/containers.md`: `python:3.12-slim`, install uv, copy `pyproject.toml`, `uv.lock`, `wcr/`, `config/`, `.streamlit/`; `uv sync --frozen --extra gui --no-dev`; `ARG APP` (`streamlit` or `nicegui`) selects the command; non-root user; `EXPOSE` the right port
- [X] T041 [US5] Create `docker-compose.gui.yml`: services `quarterly-report-explainer-streamlit` (`127.0.0.1:8501:8501`) and `quarterly-report-explainer-nicegui` (`127.0.0.1:8080:8080`) with `container_name`, `build.args.APP`, `env_file: .env`, env `WCR_OLLAMA_URL=http://host.docker.internal:11434` and `WCR_QDRANT_URL=http://host.docker.internal:6333`, `extra_hosts: host.docker.internal:host-gateway`, volumes `./gui_data`, `./audit.sqlite`, `./config:ro`, `./.cache`, healthchecks (`/_stcore/health` and `/`), `restart: unless-stopped`
- [X] T042 [P] [US5] Create `docker-compose.gui.gpu.yml`: adds `deploy.resources.reservations.devices` (driver `nvidia`, count 1, capabilities `[gpu]`) and `NVIDIA_DRIVER_CAPABILITIES=utility` to both services
- [X] T043 [P] [US5] Add a `.dockerignore` (new file) excluding `.venv`, `.git`, `qdrant_storage`, `qdrant_data`, `*.sqlite`, `.cache`, `.env`, `__pycache__`, `specs`, `tests`
- [X] T044 [US5] Manual check, quickstart steps 2, 5 and 7: both containers healthy; ports bound to `127.0.0.1` only (`docker port`); a run made in one front end appears in the other's History; stopping one container leaves the other working; if Ollama is not reachable from the containers, apply research R11 and record the outcome in `wcr/gui/README.md`

**Checkpoint**: all five stories work.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T045 [P] Write `wcr/gui/README.md`: how to run on the host and in Docker (commands from `contracts/containers.md`), the ports, and the known limits from research R2, R3, R5, R9, R11 (cancel granularity, uncounted tokens after failed retries, slow first run per embedding model, PDF Latin-1, Ollama reachability); state that the product is analysis of public filings and not investment advice
- [ ] T046 [P] Visual pass on both front ends against `contracts/ui-contract.md` Theme: same palette, spacing, chip colors and copy; check at 1366x768 and 1920x1080 (FR-017, SC-008); fix differences only in `theme.py`, the two app files, or `.streamlit/config.toml`
- [X] T047 Run `uv run pytest -q`; all new tests pass and all existing tests still pass
- [X] T048 Check Principle VIII: grep the new modules for log calls that include filing text, ticker lists or findings; logs may carry only IDs and counts
- [X] T049 Check "existing code intact": `git diff --name-only main` lists no existing file other than `pyproject.toml` and `uv.lock`
- [ ] T050 Run all of `quickstart.md` end to end and note results (including SC-001 to SC-008) in the PR description

---

## Dependencies & Execution Order

### Phase dependencies
- Setup (Phase 1) has no dependencies. T002 needs T001.
- Foundational (Phase 2) needs Phase 1 and blocks every story.
- US1 (Phase 3) needs Phase 2. US2, US3, US4 each need Phase 2 and the US1 front-end files (they extend them), so run them after US1.
- US5 (Phase 7) needs the working front ends from US1; it can run beside US2 to US4 because it touches only Docker files, but its manual check (T044) should come after US2 to US4 so the containers show all features.
- Polish needs everything it checks.

### Within a story
Tests first and failing, then core code, then the two front ends, then the manual check.

### Task-level notes
- T007 needs T006's tests; T010 needs T009; T012 needs T011; T014 needs T013; T016 needs T007, T012, T014.
- T018 needs T007, T010, T012, T014, T016. T019 and T020 need T018 and T008.
- T036 needs T018 and T034's tests. T037 and T038 need T035 and T036.
- T029 needs T012 (snapshot type). T030 and T031 need T029.

### Parallel opportunities
- Phase 1: T004 and T005 together.
- Phase 2: T006, T008, T009, T011, T013, T015 (all new test or theme files) together; then T007, T010, T012, T014 in parallel (different files).
- Per story: the two front-end tasks (for example T019 with T020, T025 with T026, T030 with T031, T037 with T038).
- US3's T028 and US4's T033 and T034 can be written while US2 is in progress.

### Parallel example: User Story 1
```text
T017 test_session.py            (before T018)
T018 session.py
T019 streamlit_app.py  |  T020 nicegui_app.py      (together)
```

## Implementation Strategy

1. **MVP**: Phases 1, 2, 3 (US1). Run on the host, stop and validate with quickstart step 3.
2. **Increment**: US2 (models, tokens), then US3 (History, PDF), then US4 (stop, unload, GPU), validating after each.
3. **Containers**: US5 can start as soon as US1 works, so the Docker path is proven early; re-run T044 at the end.
4. **Polish**: README, visual pass, full test run, constitution checks.

Deliver one story at a time; each leaves both front ends working.

## Notes

- 50 tasks. Constitution gates are T001 (approval), T048 and T049.
- Do not edit existing files other than `pyproject.toml` and `uv.lock`. If a task seems to need another existing file, stop and raise it instead.
- Commit after each task or logical group.

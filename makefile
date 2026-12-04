# Makefile  (Windows: winget install ezwinports.make)
# Makefile (Linux / macOS / WSL)
UV_RUN := uv run --env-file .env
# uv trusts the OS certificate store (HTTPS is intercepted on this machine), as the Dockerfile does.
export UV_SYSTEM_CERTS := 1
TICKER ?= AAPL
MODE   ?= yoy
MODEL  ?= qwen2.5:3b

# Read .env so make itself can see its variables (not exported: uv loads them for Python).
-include .env

# GUI containers (docker-compose.gui.yml). The NVIDIA override (hardware panel) is added automatically
# when nvidia-smi on the host lists a GPU. Force it with GPU=1, turn it off with GPU=0.
# Recursive (=), so nvidia-smi only runs when a gui-* target uses it. The Sysnative path is for the
# 32-bit ezwinports make, which Windows redirects away from System32 (where nvidia-smi.exe lives).
GPU ?= $(if $(findstring GPU ,$(shell nvidia-smi -L 2>&1) $(shell C:/Windows/Sysnative/nvidia-smi.exe -L 2>&1)),1,0)
COMPOSE = docker compose -f docker-compose.gui.yml $(if $(filter 1,$(GPU)),-f docker-compose.gui.gpu.yml)

.PHONY: help install test demo-sec ui flow clean check-env debug-env pull run serve stop-model stop-all qdrant-up qdrant-down go \
	gui-up gui-down gui-restart gui-logs gui-ps test-all test-unit test-integration test-docker check-tracing

help:
	@echo "install   sync dependencies"
	@echo "test      run pytest (every test)"
	@echo "test-all  ONE command: unit + integration tests, Docker config check, Langfuse key check"
	@echo "test-unit         offline tests only (fast, no network)"
	@echo "test-integration  tests that call SEC EDGAR / download models"
	@echo "test-docker       validate both compose files"
	@echo "check-tracing     check the Langfuse keys in .env are accepted"
	@echo "demo-sec  fetch one 10-Q section"
	@echo "ui        start NiceGUI app"
	@echo "flow      run Metaflow bake-off"
	@echo "clean     remove caches"
	@echo "go        qdrant-up + pull + run (TICKER=AAPL MODE=yoy)"
	@echo "qdrant-up   start Qdrant server (Docker)"
	@echo "qdrant-down stop Qdrant server"
	@echo "gui-up      build images + start Qdrant, Streamlit (8501), NiceGUI (8080); GPU auto-detected (GPU=0 to disable)"
	@echo "gui-down    stop and remove the GUI containers + stop Qdrant"
	@echo "gui-restart gui-down then gui-up"
	@echo "gui-logs    follow GUI container logs"
	@echo "gui-ps      show GUI container status"

install:
	uv sync

test:
	$(UV_RUN) pytest -q

# ---------- tests ----------
# One command for everything; stops at the first part that fails.
test-all: test-unit test-integration test-docker check-tracing
	@echo "All checks passed."

test-unit:
	$(UV_RUN) pytest -q -m "not integration"

# -rs lists skipped tests (e.g. the SEC test skips when EDGAR_IDENTITY is missing).
test-integration:
	$(UV_RUN) pytest -q -rs -m integration

test-docker:
	docker compose -f docker-compose.gui.yml config --quiet
	docker compose -f docker-compose.gui.yml -f docker-compose.gui.gpu.yml config --quiet
	@echo "Compose files OK."

# Langfuse auth check only: sends no trace. Passes when tracing is switched off (no keys).
check-tracing:
	$(UV_RUN) python -c "import truststore; truststore.inject_into_ssl(); from wcr.tracing import Tracing, TracingSettings; s = TracingSettings.from_env(); print(s); ok = Tracing(s).start(); print('Langfuse:', 'keys accepted' if ok else ('OFF (no keys)' if not s.enabled else 'REJECTED or unreachable')); raise SystemExit(0 if ok or not s.enabled else 1)"

demo-sec:
	$(UV_RUN) python -m wcr.demo_sec

ui:
	$(UV_RUN) python -m wcr.app

flow:
	$(UV_RUN) python flows/bakeoff.py run --max-workers 1

clean:
	$(UV_RUN) python -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in ['.pytest_cache', '.ruff_cache', *pathlib.Path('.').rglob('__pycache__')]]"

check-env:
	$(UV_RUN) python -c "import os; [print(k, 'set' if os.environ.get(k) else 'MISSING') for k in ['EDGAR_IDENTITY', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY', 'LANGFUSE_BASE_URL']]"

debug-env:
	@echo file: [$(wildcard .env)]
	@echo make sees: [$(if $(EDGAR_IDENTITY),yes,no)]

pull:
	ollama pull $(MODEL)

# Runs the traced entry point: same output as wcr.main, plus Langfuse traces when the
# LANGFUSE_* keys are in .env (no keys = no tracing). truststore makes Python use the Windows
# certificate store, which is needed here because HTTPS is intercepted on this machine.
run:
	$(UV_RUN) python -c "import truststore, runpy, sys; truststore.inject_into_ssl(); sys.argv = ['wcr.traced_main', '$(TICKER)', '--mode', '$(MODE)']; runpy.run_module('wcr.traced_main', run_name='__main__')"

# One command: start Qdrant, make sure the model is pulled, run the pipeline.
# Assumes Ollama is already running (the Windows app starts it automatically).
go: qdrant-up pull run

serve:
	ollama serve

stop-model:
	ollama stop $(MODEL)

# Stop everything `make go` started: Qdrant container, loaded model, Ollama itself.
# Leading "-" keeps going if one part is already stopped.
stop-all:
	-docker stop qdrant
	-ollama stop $(MODEL)
	-powershell -NoProfile -Command "Get-Process 'ollama*' -ErrorAction SilentlyContinue | Stop-Process -Force"

# Qdrant server + web UI at http://localhost:6333/dashboard (needs Docker Desktop running).
# Reuses the container if it exists, otherwise creates it. Data persists in ./qdrant_storage.
qdrant-up:
	docker start qdrant || docker run -d --name qdrant -p 6333:6333 -v "$(CURDIR)/qdrant_storage:/qdrant/storage" qdrant/qdrant

qdrant-down:
	docker stop qdrant

# ---------- GUI in Docker ----------
# One command: Qdrant up, model pulled, images (re)built, both front ends started in the background.
# Ollama runs on the host (the Windows app starts it); the containers reach it via host.docker.internal.
gui-up: qdrant-up pull audit.sqlite
	@echo "NVIDIA GPU: $(if $(filter 1,$(GPU)),detected - hardware panel enabled,not used)"
	$(COMPOSE) up -d --build
	@echo "Streamlit: http://localhost:8501"
	@echo "NiceGUI:   http://localhost:8080"

# Stop everything gui-up started (Ollama is left running; use stop-all for that).
# With the containers gone no run can be active, so a lock left by a run killed mid-way is removed.
gui-down:
	-$(COMPOSE) down
	-docker stop qdrant
	-uv run python -c "import pathlib; pathlib.Path('gui_data/run.lock').unlink(missing_ok=True)"

gui-restart: gui-down gui-up

gui-logs:
	$(COMPOSE) logs -f

gui-ps:
	$(COMPOSE) ps

# Compose bind-mounts this file; if it is missing Docker would create a directory in its place.
audit.sqlite:
	uv run python -c "open('audit.sqlite', 'a').close()"

# Examples
# make go TICKER=MSFT
# make go TICKER=NVDA MODE=sequential
# Contract: containers

| Item | Streamlit service | NiceGUI service |
|---|---|---|
| Container name | `quarterly-report-explainer-streamlit` | `quarterly-report-explainer-nicegui` |
| Inside port | 8501 | 8080 |
| Host binding | `127.0.0.1:8501` | `127.0.0.1:8080` |
| Command | `streamlit run wcr/gui/streamlit_app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true` | `python -m wcr.gui.nicegui_app` (host `0.0.0.0`, port 8080, no reload) |

**Image**: one `docker/Dockerfile.gui`, base `python:3.12-slim`, uv installs from `uv.lock` with the `gui` extra; build arg `APP` selects the command.

**Volumes** (both services): `./gui_data:/app/gui_data` (snapshots, lock), `./audit.sqlite:/app/audit.sqlite`, `./config:/app/config:ro`, `./.cache:/app/.cache` (fastembed models).

**Env**: `env_file: .env` (EDGAR_IDENTITY), `WCR_OLLAMA_URL=http://host.docker.internal:11434`, `WCR_QDRANT_URL=http://host.docker.internal:6333`, `extra_hosts: host.docker.internal:host-gateway`.

**Commands**:
```text
docker compose -f docker-compose.gui.yml up -d --build                                  # both, no GPU panel
docker compose -f docker-compose.gui.yml -f docker-compose.gui.gpu.yml up -d --build    # adds the NVIDIA device
docker compose -f docker-compose.gui.yml down
```

**Health**: each service has a healthcheck on its port (Streamlit `/_stcore/health`, NiceGUI `/`).
Stopping one service does not affect the other (US5-3).

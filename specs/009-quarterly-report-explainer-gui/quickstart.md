# Quickstart: validate the Quarterly Report Explainer GUI

Prerequisites: Docker Desktop running; Ollama running with `qwen2.5:3b` pulled; `.env` with `EDGAR_IDENTITY`;
Qdrant started with `make qdrant-up`; optional NVIDIA GPU with the Container Toolkit.

## 1. Offline checks (no network, no models)
```text
uv sync --extra gui
uv run pytest tests/gui -q
```
Expected: all pass (Ollama, `nvidia-smi` and the pipeline are fakes).

## 2. Start both front ends
```text
docker compose -f docker-compose.gui.yml -f docker-compose.gui.gpu.yml up -d --build
```
Expected: two healthy containers. Open http://localhost:8501 (Streamlit) and http://localhost:8080 (NiceGUI);
both show "Quarterly Report Explainer". From another device on the network, neither port answers (FR-023).

## 3. Run an analysis (US1, US2)
In either UI: ticker `AAPL`, mode `YoY`, default models, Run. Expected: progress, then findings with label,
explanation and evidence; token panel non-zero (SC-007). Compare with `make run TICKER=AAPL MODE=yoy`: same findings (FR-006).
An empty ticker shows an inline message and no run starts.

## 4. Models and embeddings (US2)
Pick a second installed reasoning model and `snowflake/snowflake-arctic-embed-s`. Expected: a notice that the first run is slower;
the run completes; the Qdrant dashboard (http://localhost:6333/dashboard) shows a new `sentences__...` collection and the old `sentences` is intact.

## 5. History and PDF (US3, SC-002, SC-003)
Open History in the **other** front end: the run from step 3 is listed (FR-015). Open it, Save as PDF.
Expected: the PDF shows title, ticker, mode, models, time, tokens and every finding. Runs made before this feature
appear with "not recorded" for mode, embedding model and tokens.

## 6. Stop and unload (US4, SC-004)
Start a run, press Stop model, choose Keep running (nothing changes), press again and Confirm. Expected: "Stopping...", then
"Run cancelled", saved in History as cancelled; model status "stopped"; `curl localhost:11434/api/ps` lists no model.
Run again, wait until idle, press Unload from GPU. Expected: `nvidia-smi` memory drops back (about 0.6 GB used with no model, as seen on this machine).
The hardware panel shows `NVIDIA GeForce RTX 4050 Laptop GPU` and its memory; without the GPU override it shows "No NVIDIA GPU detected".

## 7. Independence (US5-3)
`docker stop quarterly-report-explainer-streamlit`: NiceGUI keeps working, and the reverse.

## 8. Failure messages
Stop Ollama, press Run: "Model service unavailable" with Retry, no stack trace.

If step 3 cannot reach Ollama from the container, see research R11 (`OLLAMA_HOST`).

# Contract: shared core (`wcr/gui/`)

Both front ends use only these methods. Plain classes, created once per process in each front end.

```text
GuiSettings.load(path="config/gui.toml") -> GuiSettings        # env overrides applied

OllamaClient(base_url, http=None)
  .list_models() -> list[str]                  # GET /api/tags; raises ServiceUnavailable
  .loaded() -> list[LoadedModel]               # GET /api/ps (name, size_vram)
  .unload(model: str) -> None                  # POST /api/generate keep_alive=0

GpuReader(run=subprocess.run)
  .read() -> GpuInfo                           # never raises; empty list when none

RunSession(settings, ollama, store, make_pipeline=compose.build_pipeline)
  .start(request: RunRequest) -> None          # raises InvalidRequest, RunBusy
  .view() -> RunView                           # cheap, thread-safe, called every second
  .cancel() -> None                            # sets the flag; status becomes "stopping"
  .stop_model() -> None                        # cancel() if active, then ollama.unload(model)

RunStore(runs_db, audit_db)
  .save(snapshot: RunSnapshot) -> None
  .list() -> list[RunListItem]                 # newest first, snapshots + audit-only runs
  .get(run_id) -> RunSnapshot                  # audit-only runs come back with "not recorded" gaps

render_pdf(run) -> bytes                       # PDF; title "Quarterly Report Explainer"
```

Errors are typed (`InvalidRequest`, `RunBusy`, `ServiceUnavailable`, `RunCancelled`); the front ends turn
them into friendly messages (FR-018). `RunSession` is the only object that changes run state.

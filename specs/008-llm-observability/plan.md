# Implementation Plan: LLM Observability with Langfuse

**Branch**: `008-llm-observability` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/008-llm-observability/spec.md`

**User input (2026-12-03 re-plan)**: "make the langfuse observability with the option to provide the
langfuse api or related stuff at the .env". All Langfuse settings (keys, server address, and the
SDK's own tuning variables) are read from `.env`. No setting needs a code change (SC-003). See
[contracts/env-settings.md](./contracts/env-settings.md) and research.md R8.

**User constraint** (now constitution v2.2.0, Development Workflow): keep existing code intact,
change an existing file only to fix an error, and add features in new files. The tracing feature
is **new files only**. The only existing file changed is listed under "Existing Files Changed".

## Summary

Send one Langfuse trace per pipeline run, with one observation per assessed change and the
pydantic-ai model calls (tokens, latency, attempts) nested inside it. Prompt and answer text are off
by default. The approach adds two new modules:

- `wcr/tracing.py`: reads tracing settings from the environment (`.env`), starts the Langfuse
  client, and switches on pydantic-ai's built-in OpenTelemetry instrumentation with
  `Agent.instrument_all(InstrumentationSettings(include_content=False))`. It also holds
  `TracedAssessor`, a small wrapper object that adds run and change metadata around the existing
  `LlmAssessor.assess()`.
- `wcr/traced_main.py`: a launcher that reuses `wcr.main.load_settings`, `build` and
  `print_report` unchanged, wraps the assessor, and runs the pipeline inside one run trace.

With no Langfuse keys in `.env`, the launcher behaves exactly like `python -m wcr.main`.

## Technical Context

**Language/Version**: Python 3.12 (uv, Windows)

**Primary Dependencies**: `langfuse` 5.2.0 and `opentelemetry-sdk` 1.45.2 (already in `pyproject.toml`
and installed), and `pydantic-ai-slim` 2.77.0 (already used by `wcr/assess.py`). No new dependency.

**Storage**: none new. Traces go to Langfuse; the audit log is unchanged.

**Testing**: pytest with an in-memory OpenTelemetry span exporter and fake assessors. No network,
no Ollama, no Langfuse.

**Target Platform**: Windows laptop, 8 GB RAM / 6 GB VRAM, self-hosted Langfuse (Docker) on
localhost.

**Project Type**: CLI pipeline (single project, package `wcr/`)

**Performance Goals**: tracing adds at most 5% to run time (SC-005). Spans are exported in a
background batch thread.

**Constraints**: existing files changed only to fix errors (constitution v2.2.0); offline by default; no filing text in traces unless
content capture is on; credentials only in `.env`.

**Scale/Scope**: up to 25 assessed changes per run, up to 3 model attempts each, so at most
about 75 model-call spans per run.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Status | Notes |
|---|-----------|--------|-------|
| I | Local only | PASS | Langfuse self-hosted on localhost is the documented default. A hosted URL is the user's choice (spec Assumptions). |
| II | Code decides change | PASS | Not touched. |
| III | Typed, evidence-bound answers | PASS | The guardrail and retries in `LlmAssessor` are not touched. Tracing only observes them. |
| IV | Append-only audit | PASS | Audit is unchanged. Trace model and prompt version come from the same settings that are passed to the audit. |
| V | Simple classes | PASS | `Tracing` and `TracedAssessor` are plain classes. `TracedAssessor` holds the real assessor and does not inherit from it. No wrapper around pydantic-ai: we call its own `instrument_all`. |
| VI | One composition root, settings in config | **JUSTIFIED DEVIATION** | See Complexity Tracking: a second launcher, and settings read from `.env`. |
| VII | Offline unit tests | PASS | New tests use an in-memory exporter and fakes. |
| VIII | Safe logs | PASS | Tracing warnings log only exception type and IDs. Prompt content in traces is opt-in and kept apart from logs (spec Assumption). |
| IX | Small scope | PASS | About 150 new lines of app code. |
| X | Known limits documented | PASS | Limits are listed in research.md R6 and quickstart.md. |

**Gate result**: PASS, with the two deviations justified below.

**Post-design re-check (after Phase 1, incl. 2026-12-03 `.env` re-plan)**: PASS. The `.env`
additions add no code path and no new dependency; the one new existing-file change (`.env.example`)
is justified in Complexity Tracking. The design adds no inheritance, no new
storage, and no network access in tests.

## Project Structure

### Documentation (this feature)

```text
specs/008-llm-observability/
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── env-settings.md  # .env keys and their meaning
│   └── trace-schema.md  # what one run trace contains
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
wcr/
├── tracing.py           # NEW: Tracing (setup from env, run trace, flush) + TracedAssessor
├── traced_main.py       # NEW: launcher, `python -m wcr.traced_main AAPL`
└── (all existing modules unchanged)

tests/
├── test_tracing.py      # NEW: offline tests with an in-memory span exporter
└── (all existing tests unchanged)

.env.example             # EXISTING: append the LANGFUSE_* and WCR_TRACE* keys, with no values
```

**Structure Decision**: single project. New code goes in the existing `wcr/` package as two new
modules, and new tests go in `tests/`. Nothing existing moves. The only existing files changed are listed under "Existing Files Changed".

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| VI: second entry point `wcr/traced_main.py` next to `wcr/main.py` | Existing code changes only for error fixes (constitution v2.2.0), and `wcr/main.py` is the only place that builds the `Pipeline`. The launcher reuses `load_settings()` and `build()` from `wcr.main` unchanged, so object wiring still lives in one place. The launcher only wraps one object. | Editing `wcr/main.py` to call `tracing.setup()` is the clean fix, but it is a feature change, and the constitution (v2.2.0) allows edits to existing files only to fix errors. Recommended follow-up: once edits are allowed, move the two calls into `main.main()` and delete the launcher. Using a `sitecustomize.py` or `.pth` hook was rejected because it is hidden magic. |
| VI: tracing settings come from `.env`, not `config/default.toml` | The spec and the user say "configured via .env". Keys are secrets, and `config/default.toml` is an existing file that must not change. | Adding a `[tracing]` table to `default.toml` would edit an existing file. Non-secret toggles (`WCR_TRACE_CONTENT`) stay in `.env` next to the keys, so all tracing setup is in one place. |
| Development Workflow: append tracing keys to the existing `.env.example` | The user asked to configure Langfuse in `.env`. `.env.example` is the one tracked template that tells a developer which keys `.env` takes; leaving the keys out makes the feature undiscoverable. The change only appends lines; the `EDGAR_IDENTITY` line stays as is. | A new file such as `.env.langfuse.example` is ignored by the `.env.*` rule in `.gitignore`, so it could not be committed without editing `.gitignore` too. A template outside the root (for example `config/langfuse.env.example`) splits the `.env` docs across two files. |
| `makefile` has no `run-traced` target | The makefile is an existing file. | The run command is documented in quickstart.md instead: `uv run --env-file .env python -m wcr.traced_main AAPL`. |

## Existing Files Changed (error fixes only)

| File | Error | Fix |
|------|-------|-----|
| `tests/test_pipeline.py` | Fails at collection: `from wcr.assess import abstain` raises ImportError, because `abstain` is a static method of `LlmAssessor`. This blocks the test gate ("unit tests MUST pass before merge"). The other tests pass: 50 passed, 1 skipped. | Change the import to `from wcr.assess import LlmAssessor` and call `LlmAssessor.abstain(...)`. Fixing the test is the smaller change: the app code is correct and `wcr/assess.py` stays untouched. |

| `.env.example` | Not an error: a justified deviation (see Complexity Tracking). The template lacks the keys this feature reads. | Append a commented `# Langfuse tracing (optional)` block with `LANGFUSE_PUBLIC_KEY=`, `LANGFUSE_SECRET_KEY=`, `LANGFUSE_BASE_URL=http://localhost:3000`, `WCR_TRACING=`, `WCR_TRACE_CONTENT=`. No values. Existing lines unchanged. |
| `.gitignore` | Not an error: added on the user's request at implement time (2026-12-03). | Append an Observability block ignoring a local Langfuse checkout/data (`langfuse/`, `langfuse_data/`) and exported trace dumps (`*.traces.json`). Existing rules unchanged; `.env` and `.env.*` were already ignored. |

No other existing file is changed. Moving tracing set-up into `wcr/main.py` would be cleaner, but
it is a feature change, not an error fix, so the launcher workaround stays (see Complexity
Tracking).

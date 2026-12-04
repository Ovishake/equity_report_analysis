# Quickstart: Validate LLM Observability

## Prerequisites

- `uv sync` done. `langfuse`, `opentelemetry-sdk` and `python-dotenv` are already dependencies.
- Ollama running with the configured model (`make pull`).
- For the traced scenarios: a local Langfuse at `http://localhost:3000`, for example
  Langfuse's own `docker compose up` from its repository. Create a project and copy its keys.

## Scenario 1: tracing off gives an identical run (SC-004, FR-007)

1. Make sure `.env` has no `LANGFUSE_*` keys.
2. `uv run --env-file .env python -m wcr.traced_main AAPL --mode yoy`
3. **Expect**: the same report as `make run TICKER=AAPL`, and no tracing log lines.

## Scenario 2: traced run, content off (SC-001, SC-002)

1. Add `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL=http://localhost:3000`
   to `.env`.
2. Run the same command.
3. **Expect** in Langfuse: one trace `wcr.run` with `run_id` equal to the printed `run_id`, one
   `wcr.assess` per change, and generations with model, tokens and latency. No OLD/NEW text appears
   anywhere. See [trace-schema.md](./contracts/trace-schema.md).

## Scenario 3: content capture on

1. Add `WCR_TRACE_CONTENT=1`. Run again.
2. **Expect**: generations now show the prompt and answer, and `wcr.assess` shows the rationale and
   evidence.

## Scenario 4: Langfuse down (FR-008)

1. Stop Langfuse and keep the keys. Run again.
2. **Expect**: one stderr JSON warning `tracing disabled`, and the run and report complete normally.

## Scenario 5: offline unit tests (FR-012)

`uv run pytest -q tests/test_tracing.py`. It needs no network, no Ollama and no Langfuse.

## Known limits

See [research.md R6](./research.md#r6-known-limits-principle-x). In short:
- Per-attempt failure reasons only appear with content on.
- Only `wcr.traced_main` is traced. `wcr.main` is not.
- Bake-off tags wait for spec 004.

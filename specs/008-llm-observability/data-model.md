# Data Model: LLM Observability with Langfuse

No database tables are added or changed. These entities exist only in memory and in Langfuse.

## TracingSettings (from environment)

| Field | Source | Type | Default | Rule |
|-------|--------|------|---------|------|
| enabled | `WCR_TRACING`, `LANGFUSE_TRACING_ENABLED` + keys present | bool | true if both keys are set | False when either key is missing (empty counts as missing), when `WCR_TRACING` is `0` or `false`, or when `LANGFUSE_TRACING_ENABLED` is `false` |
| capture_content | `WCR_TRACE_CONTENT` | bool | false | Only `1` or `true` (any case) turns it on |
| public_key | `LANGFUSE_PUBLIC_KEY` | str, secret | none | Never logged |
| secret_key | `LANGFUSE_SECRET_KEY` | str, secret | none | Never logged |
| base_url | `LANGFUSE_BASE_URL` or `LANGFUSE_HOST` | URL | `http://localhost:3000` | Default is the local self-hosted Langfuse |
| environment | `LANGFUSE_TRACING_ENVIRONMENT` | str | none | Optional, passed to Langfuse |

## Run Trace (one per pipeline run)

| Field | Type | When set | Notes |
|-------|------|----------|-------|
| name | str | start | `wcr.run` |
| tags | list[str] | start | `["wcr", ticker, mode]`, plus caller tags such as `candidate:<id>` |
| metadata.ticker, .mode | str | start | |
| metadata.model, .prompt_version | str | start | From the same settings that are given to the audit log |
| metadata.run_id | str | end | Same `run_id` as the audit log |
| metadata.changes, .abstained | int | end | Counts only |
| level | enum | end | `ERROR` if the run raised an exception |

## Assess Observation (one per assessed change, child of Run Trace)

| Field | Type | Notes |
|-------|------|-------|
| name | str | `wcr.assess` |
| metadata.candidate_id | str | `Candidate.id` |
| metadata.section | str | Section name, not text |
| metadata.numbers_changed, .signal_changed | bool | |
| metadata.attempts | int | Number of model request spans. 0 for a rewrite skip |
| output.abstain | bool | |
| output.change_type, .direction | str | Labels only |
| output.abstain_reason | enum | `rewrite`, `validation_failed`, `model_abstained`, `error`, or null |
| output.rationale, .evidence | str, list | **Only when capture_content is true** |

## Model Generation (child of Assess Observation, from pydantic-ai)

One per model request (attempt). It is emitted by pydantic-ai instrumentation, not by our code.

| Field | Notes |
|-------|-------|
| model | For example `qwen2.5:3b` |
| usage input/output tokens | As reported by Ollama. Empty if unknown |
| start/end time | Gives the latency |
| input/output messages | **Only when capture_content is true** (`include_content`) |

## State

`disabled` → (keys set) → `starting` → auth OK → `active` → `flushed` at exit.
`starting` → auth fails → `disabled`, with one warning log. In every state the pipeline result is
unchanged.

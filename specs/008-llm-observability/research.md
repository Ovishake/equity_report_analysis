# Research: LLM Observability with Langfuse

All Technical Context unknowns are resolved below. I checked versions against the installed
`.venv` on 2026-12-03: langfuse 5.2.0, pydantic-ai-slim 2.77.0, opentelemetry-sdk 1.45.2 and
python-dotenv 1.2.4.

## R1. How to capture model, tokens, latency and retries without editing `wcr/assess.py`

- **Decision**: Use pydantic-ai's built-in OpenTelemetry instrumentation. Call
  `Agent.instrument_all(InstrumentationSettings(include_content=<flag>))` once at start-up.
  It applies to every `Agent`, including the one already created inside `LlmAssessor`.
- **Rationale**: pydantic-ai then emits one span per agent run and one span per model request,
  using the OpenTelemetry GenAI conventions: model name, `gen_ai.usage.input_tokens` and
  `output_tokens`, and duration. A retry after a failed guardrail check is another model request
  span inside the same agent run, so attempts = the number of model request spans.
  `pydantic-ai` is in `langfuse.KNOWN_LLM_INSTRUMENTATION_SCOPE_PREFIXES`, so Langfuse exports
  and renders these spans as generations by default.
- **Alternatives considered**: Langfuse's `@observe` on `assess`, which needs an edit to
  `assess.py`. Langfuse's OpenAI drop-in client, which needs an edit to how the model is built.
  Monkey-patching `Agent.run_sync`, which is hidden and fragile.

## R2. How to send spans to Langfuse

- **Decision**: Create `langfuse.Langfuse(...)` from environment variables. In SDK v5 it sets up
  an OpenTelemetry `TracerProvider` with a batching Langfuse exporter. Pass the same provider to
  `InstrumentationSettings(tracer_provider=...)`.
- **Rationale**: one provider, one exporter, batched in the background, so the run is not
  blocked (SC-005). The SDK reads `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and
  `LANGFUSE_BASE_URL` (or `LANGFUSE_HOST`).
- **Alternatives considered**: a raw OTLP exporter to Langfuse's OTel endpoint. It works, but
  it duplicates what the SDK already does and loses the SDK's flush and auth check.

## R3. Grouping by run, and change IDs

- **Decision**: The launcher opens one root observation, `wcr.run`, around `pipeline.run(...)`.
  It uses `langfuse.propagate_attributes(trace_name="wcr.run", tags=[...], metadata={ticker, mode,
  model, prompt_version})`. `TracedAssessor.assess(c)` opens a child observation `wcr.assess`
  with metadata `{candidate_id, section, numbers_changed, signal_changed}`. The pydantic-ai spans
  nest inside it automatically through the OTel context.
  After the run, the root is updated with `run_id`, `changes` and `abstained`.
- **Rationale**: `run_id` is created inside `Pipeline.run`, which we may not edit, so it is
  attached when the run ends. One trace per run gives the "grouped by run" view (FR-004). Each
  `wcr.assess` observation is the spec's "per-call trace" (FR-002), now a child observation.
- **Alternatives considered**: one Langfuse trace per call plus a session ID. That needs the run
  ID before the run starts. A launcher-made session ID would differ from the audit `run_id` and
  confuse readers.
- **Spec note**: FR-002 says "one trace per language-model call". This design gives one
  observation per call inside one trace per run, which meets FR-002's intent and FR-004. Clarify
  the wording in the spec if needed.

## R4. Outcome and abstain reason without filing text

- **Decision**: `TracedAssessor` records `abstain`, `change_type` and `direction` from the
  returned `Assessment`. The abstain reason is mapped to a fixed category:
  - `rewrite` comes from the code string "rewrite: ...".
  - `validation_failed` comes from "model output failed validation after retries".
  - `model_abstained` covers any other abstention, where the rationale was written by the model.
  - `error` is used when an exception is raised.
  The free-text `rationale` and `evidence` are sent only when content capture is on.
- **Rationale**: model-written rationale and evidence quote filing text (Principle VIII, FR-006).

## R5. On/off, failure handling, flush

- **Decision**:
  - Tracing is on only when both `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set and
    `WCR_TRACING` is not `0` or `false`.
  - Content capture is on only when `WCR_TRACE_CONTENT=1` or `true`.
  - At start-up, `auth_check()` runs once with a short timeout. If it fails, one warning is logged
    (exception type only), tracing is disabled for the run, and no instrumentation is installed.
  - At exit, `flush()` is called inside try/except.
- **Rationale**: FR-001, FR-007, FR-008 and FR-013. If tracing is off, `instrument_all` is never
  called, so pydantic-ai makes no OTel calls and results are identical (SC-004).
- **Alternatives considered**: always installing instrumentation and dropping spans. That costs
  run time and risks side effects when tracing is off.
- **Loading `.env`**: the makefile already runs Python with `uv run --env-file .env`. The
  launcher also calls `dotenv.load_dotenv()` (python-dotenv is already installed), so
  `python -m wcr.traced_main` works directly too.

## R6. Known limits (Principle X)

1. **Per-attempt failure reason**: the reason a guardrail rejected an attempt is the
   `ModelRetry` message, which quotes evidence. It only appears in traces when content capture is
   on. With content off, a trace shows the number of attempts and the final outcome category, but
   not the reason for each failed attempt. FR-003 is met in part.
2. **Rewrite skips**: a change skipped as a rewrite makes no model call. Its `wcr.assess`
   observation has no generation child, outcome `abstain`, and reason `rewrite`.
3. **Token counts**: these are as reported by Ollama. If they are missing, the span has no usage
   attribute and Langfuse shows it as empty, not zero (FR-010).
4. **Bake-off tagging (User Story 4)**: the bake-off flow (`flows/bakeoff.py`) is not in the repo
   yet. `Tracing.run_trace()` accepts `tags` and `metadata`, so the bake-off can pass
   `candidate=...` and `bakeoff=...` when it is built (spec 004). Nothing more is done here.
5. **Second entry point**: tracing only works through `wcr.traced_main`. `wcr.main` stays
   untraced until it may be edited (plan Complexity Tracking).
7. **Langfuse going down mid-run**: the start-up check gives one `tracing disabled` warning. If
   the server dies after start-up, the Langfuse SDK's background exporter may log its own export
   errors (logger `langfuse`). The run and its results are not affected.
8. **Exception messages**: when an assessment or run raises, only the exception type is put on
   the span; the message (which may quote filing text) is not recorded.
6. **Hosted Langfuse**: setting `LANGFUSE_BASE_URL` to a cloud host sends metadata, and content
   if enabled, off the machine.

## R7. Testing without network

- **Decision**: build `Tracing` with an injected `TracerProvider` that uses the SDK's
  `InMemorySpanExporter`, and use a fake Langfuse-like client or Langfuse with
  `tracing_enabled=True` and a `span_exporter=` override. Assert on span names, attributes, and
  that no content attributes appear when content is off. Use a fake assessor, the same pattern as
  the existing `tests/test_pipeline.py`.
- **Rationale**: Principle VII. Langfuse 5.2 accepts `span_exporter` and `tracer_provider` in
  its constructor, so tests need no server.

## R8. Configuring Langfuse from `.env` (re-plan, 2026-12-03)

- **Decision**: `.env` is the only place a developer configures Langfuse. `TracingSettings.from_env`
  reads the keys, address and our two switches. Every other Langfuse option is left to the SDK,
  which reads its own `LANGFUSE_*` variables (checked in the installed 5.2.0 source:
  `LANGFUSE_SAMPLE_RATE`, `LANGFUSE_TIMEOUT`, `LANGFUSE_FLUSH_AT`, `LANGFUSE_FLUSH_INTERVAL`,
  `LANGFUSE_RELEASE`, `LANGFUSE_DEBUG`, `LANGFUSE_TRACING_ENVIRONMENT`, `LANGFUSE_HOST`,
  `LANGFUSE_TRACING_ENABLED`). The tracked template is the existing `.env.example`, with keys
  appended.
- **Rationale**: meets the user request and SC-003 (no code change to switch or tune tracing).
  Passing SDK variables through keeps `wcr/tracing.py` small (Principle IX) and stays correct as
  the SDK adds options. `LANGFUSE_TRACING_ENABLED=false` is honoured by us too, so the SDK switch
  never leaves pydantic-ai instrumented with nowhere to send spans.
- **Alternatives considered**: a `WCR_LANGFUSE_*` prefix for every option (duplicates the SDK and
  confuses readers of the Langfuse docs); a `[tracing]` table in `config/default.toml` (edits an
  existing file, and keys must not live there); a separate `.env.langfuse.example` (ignored by
  `.gitignore`'s `.env.*` rule).

# Tasks: LLM Observability with Langfuse

**Input**: Design documents from `specs/008-llm-observability/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. Spec FR-012 and constitution Principle VII require offline unit tests.

**Organization**: Tasks are grouped by user story. Most feature code lives in one new file,
`wcr/tracing.py`, so few tasks can run in parallel.

**Constitution rule (v2.2.0)**: existing files change only to fix errors. The only existing file
changed is `tests/test_pipeline.py` (T001). Every other task creates a new file or edits a file
created in this feature.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label (US1 to US4 from spec.md)

## Path Conventions

- App code: `wcr/` (package at repo root)
- Tests: `tests/`
- Run tests: `uv run --env-file .env pytest -q` (or `make test`)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Get the test gate green and document the settings.

- [X] T001 Fix the collection error in `tests/test_pipeline.py`, which is the only existing file changed and is an error fix. Replace `from wcr.assess import abstain` with `from wcr.assess import LlmAssessor`, and replace the call `abstain("not sure")` in `FakeAssessor.assess` with `LlmAssessor.abstain("not sure")`. Do not touch `wcr/assess.py`. Verify that `uv run pytest -q` collects every test and that `test_pipeline_runs_end_to_end_and_audits` passes. If it then fails for another reason, report it before going further.
- [X] T002 [P] Append a `# Langfuse tracing (optional)` block to the existing `.env.example` (keep the `EDGAR_IDENTITY` lines unchanged) with these keys and empty values, each with a one-line comment from `specs/008-llm-observability/contracts/env-settings.md`: `LANGFUSE_PUBLIC_KEY=`, `LANGFUSE_SECRET_KEY=`, `LANGFUSE_BASE_URL=http://localhost:3000`, `WCR_TRACING=`, `WCR_TRACE_CONTENT=`. Put no real values in it. `.gitignore` already allows `.env.example`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The settings and set-up core that every story uses. It covers the "off" behaviour that US3 relies on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Create `wcr/tracing.py` with a frozen dataclass `TracingSettings(enabled: bool, capture_content: bool, public_key: str | None, secret_key: str | None, base_url: str)` and a static method `TracingSettings.from_env(env: Mapping[str, str] = os.environ)`. Rules from data-model.md:
  - `enabled` is true only if both `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are non-empty, and `WCR_TRACING` is not `0` or `false` (any case).
  - `capture_content` is true only if `WCR_TRACE_CONTENT` is `1` or `true` (any case). The default is false.
  - `base_url` is `LANGFUSE_BASE_URL`, else `LANGFUSE_HOST`, else `"http://localhost:3000"`.
  - Add a `__repr__` that never prints the keys. Show them as `"set"` or `None`.
- [X] T004 In `wcr/tracing.py`, add the plain class `Tracing` (no base class). The constructor is `Tracing(settings: TracingSettings, *, tracer_provider=None, span_exporter=None, check_auth: bool = True)`. Add a method `start() -> bool`:
  - If `settings.enabled` is false, return False and do nothing else. Make no import side effects and call no `instrument_all`.
  - Otherwise create an `opentelemetry.sdk.trace.TracerProvider` (or use the injected one) and create `langfuse.Langfuse(public_key=..., secret_key=..., base_url=..., tracer_provider=provider, span_exporter=span_exporter)`.
  - If `check_auth` is true, call `client.auth_check()`. On any exception or a False result, log one warning with `log.warning("tracing disabled", extra={"reason": type(e).__name__})`, using `"AuthCheckFailed"` for a False result, set `self.active = False`, and return False. Never log keys or URLs with credentials.
  - On success, call `pydantic_ai.Agent.instrument_all(InstrumentationSettings(tracer_provider=provider, include_content=settings.capture_content))` from `pydantic_ai.models.instrumented`, set `self.active = True`, and return True.
- [X] T005 In `wcr/tracing.py`, add `Tracing.flush()`. If active, call `client.flush()` inside try/except, and log any exception once as a warning with `reason` set to the type name. Never raise.
- [X] T006 [P] Create `tests/test_tracing.py` with offline tests for T003 to T005 that use only fakes and `opentelemetry.sdk.trace.export.in_memory_span_exporter.InMemorySpanExporter`:
  - `from_env({})` gives `enabled` False.
  - Both keys give `enabled` True.
  - Keys plus `WCR_TRACING=false` give False.
  - `WCR_TRACE_CONTENT` defaults to False, and `"TRUE"` gives True.
  - `repr()` does not contain the key values.
  - `Tracing(disabled).start()` returns False, and `Agent._instrument_default` is unchanged. Save and restore it in a fixture.
  - `start()` with `check_auth=True` against `base_url="http://127.0.0.1:9"` returns False and logs exactly one `tracing disabled` record (use `caplog`).
  - A fixture MUST reset pydantic-ai global instrumentation after each test by calling `Agent.instrument_all(False)`.

**Checkpoint**: Settings parse correctly, tracing stays fully off when not configured, and a failed start-up is harmless.

---

## Phase 3: User Story 1 - Trace every language-model call (Priority: P1) 🎯 MVP

**Goal**: One Langfuse trace per run, holding one `wcr.assess` observation per change. The pydantic-ai model generations (model, tokens, latency) nest inside, together with the attempt count and outcome.

**Independent Test**: Run a fake pipeline with tracing set to an in-memory exporter. There is one `wcr.run` root, N `wcr.assess` children with `candidate_id`, `attempts` and the outcome, and `run_id` equals the returned run ID.

### Tests for User Story 1

- [X] T007 [P] [US1] In `tests/test_tracing.py`, add a test that builds `Tracing(settings_enabled, span_exporter=InMemorySpanExporter(), check_auth=False)`, calls `start()`, and wraps a fake assessor in `TracedAssessor`. Reuse `FakeSec`, `FakeEmbedder`, `filing` and `FakeAssessor` from `tests/test_pipeline.py` and `tests/test_compare.py`. Run `tracing.run_traced(pipeline, "TEST", "yoy")`, then `flush()`. Assert:
  - exactly one span named `wcr.run`
  - one `wcr.assess` span per result
  - every `wcr.assess` span has the `wcr.run` trace ID
  - the `wcr.run` metadata includes the returned `run_id`, `changes` and `abstained`
  Read Langfuse attributes from the span's `attributes`, where the keys start with `langfuse.observation.metadata.` or `langfuse.trace.metadata.`. Check the exact key names against the langfuse 5.2 `LangfuseOtelSpanAttributes`.
- [X] T008 [P] [US1] In `tests/test_tracing.py`, add a test for the abstain-reason mapping:
  - `LlmAssessor.abstain("rewrite: old and new are too different to compare")` maps to `rewrite`.
  - `LlmAssessor.abstain("model output failed validation after retries")` maps to `validation_failed`.
  - `Assessment(abstain=True, rationale="anything")` from the model maps to `model_abstained`.
  - A non-abstain answer maps to `None`.
  - An assessor that raises gives reason `error` on the span, and the exception is re-raised.

### Implementation for User Story 1

- [X] T009 [US1] In `wcr/tracing.py`, add the function `abstain_reason(a: Assessment | None, error: bool = False) -> str | None` from research.md R4:
  - `"error"` if `error`
  - `None` if `not a.abstain`
  - `"rewrite"` if `a.rationale.startswith("rewrite:")`
  - `"validation_failed"` if `a.rationale == "model output failed validation after retries"`
  - otherwise `"model_abstained"`
- [X] T010 [US1] In `wcr/tracing.py`, add the plain class `AttemptCounter`, which is a duck-typed OTel span processor with no base class. It has the methods `on_start(span, parent_context=None)`, `on_end(span)`, `shutdown()`, `force_flush(timeout_millis=30000) -> bool`, `_on_ending(span)`, plus `reset()` and the attribute `count`. `on_end` adds 1 to `count` when `span.name` starts with `"chat "`, which is pydantic-ai's model-request span name. In `Tracing.start()`, add the counter to the provider with `provider.add_span_processor(self.attempts)`. Note in a docstring that it assumes one assessment at a time, which matches the sequential `Pipeline.run`.
- [X] T011 [US1] In `wcr/tracing.py`, add the plain class `TracedAssessor(inner, tracing: Tracing)` with no inheritance. It holds `inner` and exposes `assess(c: Candidate) -> Assessment`.
  - If `tracing.active` is false, return `inner.assess(c)` directly.
  - Otherwise call `tracing.attempts.reset()` and open `client.start_as_current_observation(name="wcr.assess", as_type="span", metadata={"candidate_id": c.id, "section": c.section, "numbers_changed": c.numbers_changed, "signal_changed": c.signal_changed})`, then call `inner.assess(c)`.
  - Update the span with `output={"abstain": a.abstain, "change_type": a.change_type, "direction": a.direction, "abstain_reason": abstain_reason(a)}` and `metadata={"attempts": tracing.attempts.count}`.
  - On an exception, update with `level="ERROR"`, `output={"abstain_reason": "error"}` and `status_message=type(e).__name__`, then re-raise.
  - NEVER put `c.old`, `c.new`, `a.rationale` or `a.evidence` in the span here. US2 adds them conditionally.
- [X] T012 [US1] In `wcr/tracing.py`, add `Tracing.run_traced(pipeline, ticker: str, mode: str, *, tags: list[str] | None = None, metadata: dict | None = None)`.
  - If not active, return `pipeline.run(ticker, mode)`.
  - Otherwise open `langfuse.propagate_attributes(trace_name="wcr.run", tags=["wcr", ticker, mode, *(tags or [])], metadata={str keys: str values})` and, inside it, `client.start_as_current_observation(name="wcr.run", as_type="span", metadata={"ticker": ticker, "mode": mode, "model": pipeline.model, "prompt_version": pipeline.prompt_version, **(metadata or {})})`.
  - Call `run_id, results = pipeline.run(ticker, mode)`, then update the span with `metadata={"run_id": run_id, "changes": len(results), "abstained": sum(a.abstain for _, a in results)}`.
  - On an exception, set `level="ERROR"` and `status_message=type(e).__name__` and re-raise. Return `(run_id, results)` unchanged.
- [X] T013 [US1] Create `wcr/traced_main.py`, a launcher that reuses `wcr.main` unchanged. It has `main()` that:
  1. parses the same arguments as `wcr.main.main` (`ticker`, `--mode` with choices `yoy` and `sequential`, and `--config` with default `config/default.toml`)
  2. calls `dotenv.load_dotenv()`, which does not override variables already set
  3. calls `wcr.log.setup_logging()`
  4. calls `settings = wcr.main.load_settings(args.config)` and `pipeline = wcr.main.build(settings)`
  5. calls `tracing = Tracing(TracingSettings.from_env())` and `tracing.start()`
  6. if `tracing.active`, sets `pipeline.assessor = TracedAssessor(pipeline.assessor, tracing)`
  7. inside `try`, calls `run_id, results = tracing.run_traced(pipeline, args.ticker.upper(), args.mode or settings["sec"]["mode"])`, then `wcr.main.print_report(results)`, then `print(f"\nrun_id: {run_id}  changes: {len(results)}")`, and in `finally` calls `tracing.flush()`
  Add `if __name__ == "__main__": main()` and a module docstring that names the plan's Complexity Tracking justification.

**Checkpoint**: `uv run pytest -q tests/test_tracing.py` passes offline. With local Langfuse and keys, quickstart Scenario 2 shows the trace tree from `contracts/trace-schema.md`.

---

## Phase 4: User Story 2 - Prompt content stays out unless enabled (Priority: P1)

**Goal**: With content off (the default), no prompt, answer, rationale or evidence text appears in any span. With `WCR_TRACE_CONTENT=1`, it appears.

**Independent Test**: Run the US1 test with a fake assessor whose `Candidate` text is a unique marker such as `"ZZ-FILING-TEXT"`. With content off, no attribute value of any exported span contains the marker. With content on, the `wcr.assess` output contains the rationale and evidence.

### Tests for User Story 2

- [X] T014 [P] [US2] In `tests/test_tracing.py`, add a test with `capture_content=False`. Build candidates and a fake assessor whose rationale and evidence contain `"ZZ-FILING-TEXT"`, run `run_traced`, and assert that no span attribute in the `InMemorySpanExporter` output contains `"ZZ-FILING-TEXT"`. Add a second test with `capture_content=True` that asserts the marker does appear in the `wcr.assess` output.
- [X] T015 [P] [US2] In `tests/test_tracing.py`, add a test that checks the instrumentation flag. After `start()` with `capture_content=False`, the `InstrumentationSettings` given to `Agent.instrument_all` has `include_content is False`. Capture it with `monkeypatch` on `Agent.instrument_all`. With `True`, it has `include_content is True`.

### Implementation for User Story 2

- [X] T016 [US2] In `wcr/tracing.py` `TracedAssessor.assess`, when `tracing.settings.capture_content` is true, also add `input={"section": c.section, "old": c.old, "new": c.new}` at open, and `output["rationale"] = a.rationale` and `output["evidence"] = list(a.evidence)` at update. With it false, keep the exact metadata-only behaviour from T011. Check that the `InstrumentationSettings(include_content=settings.capture_content)` from T004 is the only switch for pydantic-ai prompt and answer content.

**Checkpoint**: The default traces carry no filing text, as SC-002 requires.

---

## Phase 5: User Story 3 - Tracing never gets in the way (Priority: P1)

**Goal**: Results are identical with tracing off, with Langfuse unreachable, and with tracing on. Failures produce one warning and never stop a run.

**Independent Test**: Run the fake pipeline three ways: untraced `pipeline.run`, `Tracing(disabled).run_traced`, and `Tracing(enabled, check_auth=True, base_url unreachable).run_traced`. All three give the same `results`, and the audit rows match.

### Tests for User Story 3

- [X] T017 [P] [US3] In `tests/test_tracing.py`, add a test that runs the fake pipeline three times as described above, each with a fresh `SentenceStore` and `AuditLog` in `tmp_path`. Assert that the lists of `(candidate.new, assessment)` pairs are equal, and that only the unreachable case logs a `tracing disabled` warning, exactly once.
- [X] T018 [P] [US3] In `tests/test_tracing.py`, add a test that `Tracing.flush()` never raises when the client's `flush` raises. Use a fake client set on `tracing.client`. Also test that `TracedAssessor` re-raises the inner exception unchanged when tracing is active.

### Implementation for User Story 3

- [X] T019 [US3] Review `wcr/tracing.py` against FR-007, FR-008 and FR-013:
  - Every Langfuse or OTel call in `start`, `run_traced`, `TracedAssessor.assess` and `flush` that is not the wrapped `inner.assess` or `pipeline.run` must be inside try/except. A tracing error must lead to one warning and a fall-back to the untraced call.
  - Add a `self._warned` flag so that at most one warning is logged per process.
  - Set a short Langfuse `timeout` (for example 5 seconds) in the constructor so a dead server cannot stall the run.

**Checkpoint**: SC-004 holds: same results with Langfuse down as with tracing off.

---

## Phase 6: User Story 4 - Compare setups in the bake-off (Priority: P3)

**Goal**: Bake-off runs can tag traces with their candidate and bake-off.

**Independent Test**: `run_traced(..., tags=["candidate:qwen2.5:3b|v1|arctic-xs"], metadata={"bakeoff": "b1"})` gives a `wcr.run` trace with those tags and that metadata.

- [X] T020 [P] [US4] In `tests/test_tracing.py`, add a test that calls `run_traced` with `tags=["candidate:x"]` and `metadata={"bakeoff": "b1"}`. Assert that the `wcr.run` span attributes include the tag `candidate:x` and the metadata `bakeoff=b1`.
- [X] T021 [US4] In `wcr/tracing.py`, check that `run_traced` passes `tags` and `metadata` through as in T012. Add a docstring example that shows how the future bake-off flow (spec 004, `flows/bakeoff.py`, not yet in the repo) should call it. Do NOT create `flows/bakeoff.py` here.

**Checkpoint**: The bake-off can tag traces with no further tracing code.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T022 [P] Update `specs/008-llm-observability/quickstart.md` if any command or env key changed during implementation, and keep the Known limits section in step with research.md R6.
- [X] T023 Run the full suite, `uv run --env-file .env pytest -q`. All tests must pass offline: the 50 existing tests, `test_pipeline` (fixed in T001), and the new tracing tests. Paste the summary line into the PR description.
- [ ] T024 Do a manual validation with a local Langfuse, following `quickstart.md` Scenarios 1 to 4. Confirm that the `run_id` in Langfuse matches the printed `run_id` and the audit log, and that no OLD/NEW text appears with content off.
- [X] T025 [P] Search `wcr/tracing.py` and `wcr/traced_main.py` for any logging of `old`, `new`, `rationale`, `evidence` or the keys. There must be none (Principle VIII, FR-009).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none. T001 and T002 are independent.
- **Foundational (Phase 2)**: T003 → T004 → T005. T006 can be written alongside, against the agreed API.
- **US1 (Phase 3)**: depends on Phase 2. T009 → T010 → T011 → T012 → T013.
- **US2 (Phase 4)**: depends on T011 (it extends `TracedAssessor`).
- **US3 (Phase 5)**: depends on T012 and T013. T019 hardens the code from US1 and US2.
- **US4 (Phase 6)**: depends on T012.
- **Polish (Phase 7)**: after all stories.

### User Story Dependencies

- US1 is the MVP and the base for US2, US3 and US4, because they all live in the same file.
- US2, US3 and US4 can be done in any order after US1.

### Within Each Story

- Write the tests first ([P], in `tests/test_tracing.py`) and check that they fail, then implement in `wcr/tracing.py`.

### Parallel Opportunities

- T001 ∥ T002
- T006 ∥ T003 to T005 (test file vs app file)
- T007 ∥ T008, then T014 ∥ T015, then T017 ∥ T018 (test tasks, separate test functions)
- T022 ∥ T025

## Parallel Example: User Story 1

```text
Task: "T007 [US1] run-trace structure test in tests/test_tracing.py"
Task: "T008 [US1] abstain-reason mapping test in tests/test_tracing.py"
# then, in order, in wcr/tracing.py: T009 → T010 → T011 → T012, then T013 in wcr/traced_main.py
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1: fix the test gate (T001) and add `.env.example` (T002).
2. Phase 2: settings and start-up (T003 to T006).
3. Phase 3: US1 (T007 to T013).
4. **Stop and validate**: run the offline tests, then quickstart Scenarios 1 and 2.

### Incremental Delivery

1. MVP (US1) traces runs. US1 already sends no text, because T011 sends metadata only.
2. US2 adds the opt-in content switch.
3. US3 hardens failure handling.
4. US4 adds tags for the bake-off.

## Notes

- Only `tests/test_pipeline.py` (T001) is an existing file that changes, as an error fix under constitution v2.2.0.
- Check the langfuse 5.2 attribute key names (T007) against the installed package. Do not guess.
- Commit after each phase.

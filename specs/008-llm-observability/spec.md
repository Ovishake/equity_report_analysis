# Feature Specification: LLM Observability with Langfuse

**Feature Branch**: `008-llm-observability`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Observability Send LLM traces (model, tokens, latency, retries) to Langfuse. Prompt content off by default."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trace every language-model call (Priority: P1)

When tracing is turned on, every language-model call made by the app is sent to Langfuse as a trace. Each trace shows the model, prompt version, tokens in and out, latency, the number of retries, and the outcome (label or abstain, with the abstain reason). The developer opens Langfuse and sees, per run, which calls were slow, costly in tokens, or retried.

**Why this priority**: This is the core of the feature: seeing how the small local model actually behaves.

**Independent Test**: Turn tracing on, run the pipeline on one filing pair, and open Langfuse. There is one trace per labeled change, each with model, prompt version, token counts, latency, retry count, and outcome.

**Acceptance Scenarios**:

1. **Given** tracing is on, **When** a run labels 25 changes, **Then** Langfuse shows 25 language-model calls grouped under that run.
2. **Given** a call that succeeded on its second attempt, **When** traced, **Then** the trace shows 2 attempts, each with its own latency and failure reason, and the final outcome.
3. **Given** a call that ended in abstention, **When** traced, **Then** the trace shows the abstain reason (for example: invalid answer format, evidence not found, timeout).
4. **Given** a traced call, **When** viewed, **Then** it shows the setup that actually ran (model and prompt version), matching the audit record.

---

### User Story 2 - Prompt content stays out unless explicitly enabled (Priority: P1)

By default, traces contain no prompt text and no model answer text, only metadata. The developer can turn on content capture with a separate setting, for debugging, and turn it off again.

**Why this priority**: Prompts contain filing text. Keeping content out by default protects the project rule that logs never carry filing text, and keeps traces small.

**Independent Test**: Run with tracing on and content capture off; no trace contains prompt or answer text. Turn content capture on; traces then contain them.

**Acceptance Scenarios**:

1. **Given** tracing on and content capture off, **When** a call is traced, **Then** the trace has no prompt text and no answer text.
2. **Given** tracing on and content capture on, **When** a call is traced, **Then** the trace includes the prompt and the answer.
3. **Given** content capture on but tracing off, **When** the app runs, **Then** nothing is sent.

---

### User Story 3 - Tracing never gets in the way (Priority: P1)

Tracing is off unless configured in the local environment file. When it is off, or when the Langfuse service is unreachable, the app runs exactly as before and produces the same results.

**Why this priority**: The app must run offline on a laptop; observability is a helper, not a dependency.

**Independent Test**: Run with no tracing settings, then with settings pointing to a stopped Langfuse. Both runs finish with the same results as a run before this feature.

**Acceptance Scenarios**:

1. **Given** no tracing settings, **When** the app runs, **Then** no tracing calls are made.
2. **Given** tracing settings but Langfuse is down, **When** the app runs, **Then** the run finishes with the same results and a single warning is logged.
3. **Given** tracing on, **When** unit tests run, **Then** they need no network and no Langfuse.

---

### User Story 4 - Compare setups in the bake-off (Priority: P3)

When the bake-off (spec 004) runs with tracing on, each trace is tagged with its candidate, so the developer can compare latency, tokens, and retries across candidates in Langfuse.

**Why this priority**: Nice for analysis and demos; the bake-off leaderboard already reports the main numbers.

**Independent Test**: Run a bake-off with two candidates. In Langfuse, traces can be filtered by candidate.

**Acceptance Scenarios**:

1. **Given** a bake-off with tracing on, **When** traces are viewed, **Then** each one is tagged with its candidate and bake-off.

---

### Edge Cases

- The model server does not report token counts: tokens are shown as unknown, not as zero.
- A call is cancelled mid-run (for example, the user stops the run): the trace is closed with outcome "cancelled" where possible.
- Many calls in a short time: tracing sends in the background and does not slow the run noticeably.
- Tracing credentials are wrong: a single warning is logged and the run continues untraced.
- A run ends before all traces are sent: the app waits briefly to send remaining traces, then exits without error.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Tracing MUST be off unless enabled by settings in the local environment file.
- **FR-002**: With tracing on, the system MUST send one trace per language-model call to Langfuse.
- **FR-003**: Each trace MUST include: run identifier, change identifier, model, prompt version, tokens in, tokens out, total latency, number of attempts, per-attempt latency and failure reason, and outcome (label or abstain with reason).
- **FR-004**: Traces MUST be grouped by run, so all calls of one run can be viewed together.
- **FR-005**: The model and prompt version in a trace MUST be the ones that actually ran, matching the audit record.
- **FR-006**: Prompt and answer text MUST NOT be included in traces unless a separate content-capture setting is turned on; it MUST be off by default.
- **FR-007**: With tracing off, the app MUST make no tracing calls and produce identical results.
- **FR-008**: A tracing failure (service down, bad credentials, timeout) MUST NOT stop, slow noticeably, or change a run; it MUST be logged once as a warning with no filing text.
- **FR-009**: Tracing credentials MUST live only in the local environment file and MUST NOT be logged or committed.
- **FR-010**: Unknown values (for example, token counts not reported) MUST be shown as unknown, not zero.
- **FR-011**: Bake-off traces MUST be tagged with candidate and bake-off identifiers.
- **FR-012**: Unit tests MUST run without Langfuse or network access (constitution Principle VII).

### Key Entities

- **Trace**: One language-model call with its metadata, attempts, and outcome; optionally its content.
- **Attempt**: One try within a call, with latency and failure reason.
- **Run Group**: All traces of one pipeline run or bake-off.
- **Tracing Settings**: On/off, Langfuse address, credentials, content capture on/off.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With tracing on, 100% of language-model calls in a run appear in Langfuse.
- **SC-002**: With content capture off, 0 traces contain prompt or answer text.
- **SC-003**: Turning tracing or content capture on or off requires only editing the local environment file, with zero code changes.
- **SC-004**: A run with Langfuse unreachable produces results identical to a run with tracing off.
- **SC-005**: Tracing adds no more than 5% to total run time.
- **SC-006**: A developer can find the slowest call of a run in Langfuse in under 1 minute.

## Assumptions

- Langfuse is self-hosted on the local machine by default, to stay within constitution Principle I (local only). Pointing it at a hosted Langfuse service sends metadata (and content, if enabled) off the machine; this is the developer's choice and a documented limit.
- Turning on content capture sends filing text into traces. Constitution Principle VIII forbids filing text in logs; this feature treats traces as separate from logs, keeps content off by default, and documents the exception. If that reading is not accepted, the content-capture option needs a constitution amendment.
- This feature replaces the tracing part of spec 006 (User Story 4 and FR-009 to FR-014); spec 006 should defer to this spec for tracing.
- Only language-model calls are traced; embedding calls and SEC requests are out of scope.
- Retries are the app's own retries of a failed or invalid model answer; their limit is an existing setting.
- No cost in money is tracked, since all models run locally; tokens and latency stand in for cost.

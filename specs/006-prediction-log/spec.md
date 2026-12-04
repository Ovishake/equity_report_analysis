# Feature Specification: Timestamped Prediction Log for Q3 2026 Filings

**Feature Branch**: `006-prediction-log`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Log predictions for Q3 2026 filings now, with a timestamp, and also keep a langfuse option open that can be configured via .env"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record predictions now, before outcomes are known (Priority: P1)

The developer runs the pipeline over a fixed list of companies' Q3 2026 10-Q filings and records, for each filing, a prediction: whether it has flagged risk changes, and therefore whether a material 8-K event is expected in the follow-up window (spec 005). Each prediction gets a timestamp at the moment it is recorded. Predictions cannot be edited or deleted afterwards.

**Why this priority**: A back-test can be tuned after the fact. Predictions recorded before the outcome is known are an honest, out-of-sample test, and they make a strong interview story.

**Independent Test**: Record predictions for three companies, then try to change one. The change is refused, and each prediction shows its filing, its flag status, and its recording time.

**Acceptance Scenarios**:

1. **Given** a list of companies, **When** predictions are recorded, **Then** each company's Q3 2026 10-Q gets one prediction with filing identity, flag status, setup used, and recording time.
2. **Given** a recorded prediction, **When** anything tries to change or delete it, **Then** the attempt is refused.
3. **Given** a company that has not filed its Q3 2026 10-Q yet, **When** predictions are recorded, **Then** it is listed as "not yet filed" and can be recorded later, with its own later timestamp.
4. **Given** predictions already recorded for a filing, **When** the run is repeated, **Then** no duplicate is created and the original timestamp is kept.

---

### User Story 2 - Prove when the predictions were made (Priority: P1)

After recording, the system produces a short fingerprint of the full prediction set. The developer can publish or commit that fingerprint, so anyone can later check that the predictions were not changed.

**Why this priority**: A timestamp written by the same tool that is being tested is weak evidence. A published fingerprint makes the claim checkable by others.

**Independent Test**: Record predictions, note the fingerprint, change one stored value by hand outside the app, and run the check. It reports a mismatch.

**Acceptance Scenarios**:

1. **Given** a recorded prediction set, **When** it is sealed, **Then** a fingerprint and the sealing time are shown and stored.
2. **Given** a sealed set and its fingerprint, **When** the check runs on unchanged data, **Then** it confirms a match.
3. **Given** a sealed set whose data was altered, **When** the check runs, **Then** it reports a mismatch.

---

### User Story 3 - Score predictions once outcomes are in (Priority: P2)

When the follow-up windows have ended, the developer scores the recorded predictions against the 8-K events that actually happened, using the measurement from spec 005.

**Why this priority**: This closes the loop, but it can only happen months after recording.

**Independent Test**: With a small set of predictions and known later 8-Ks, the score matches a hand count.

**Acceptance Scenarios**:

1. **Given** predictions whose windows have ended, **When** scored, **Then** the report uses only 8-K events filed after the prediction's recording time.
2. **Given** predictions whose windows have not ended, **When** scored, **Then** they are reported as pending.

---

### User Story 4 - Optional tracing to Langfuse (Priority: P3)

The developer can turn on tracing to a Langfuse instance by setting values in the local environment file. When those values are absent, the app runs exactly as before with no tracing and no network calls for it.

**Why this priority**: Tracing helps debugging and looks good in a demo, but the app must work without it.

**Independent Test**: Run once with no tracing settings: no trace is sent. Run with tracing settings pointing to a local instance: each language-model call appears as a trace with model, prompt version, timing, and outcome.

**Acceptance Scenarios**:

1. **Given** no tracing settings, **When** the app runs, **Then** no tracing happens and nothing fails.
2. **Given** valid tracing settings, **When** the app runs, **Then** each language-model call is traced with run and change identifiers, model, prompt version, duration, and result (label or abstain).
3. **Given** tracing settings but the tracing service is down, **When** the app runs, **Then** the run still completes and the failure is logged once.
4. **Given** tracing is on, **When** a trace is sent, **Then** it contains no filing text by default.

---

### Edge Cases

- A company files a 10-Q/A (amendment) for Q3 2026: the original 10-Q is used; the amendment is noted.
- A company's fiscal Q3 does not match the calendar: the filing for the period ending nearest to September 30, 2026 is used, and the period end date is recorded.
- Some Q3 2026 10-Qs were filed weeks before today, so some 8-K events may already have happened: only 8-Ks after the recording time count in scoring, and the report shows how many days of each window were already past at recording time.
- The pipeline abstains on every change for a filing: the prediction still uses the code-set flags, so it is still recorded.
- The prediction run is interrupted: predictions already recorded stay; a rerun completes the rest.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST record one prediction per company for its Q3 2026 10-Q, covering a fixed company list kept in settings.
- **FR-002**: Each prediction MUST store the company, filing identity, filing date, period end date, flag status, the flagged changes, the setup that ran (model, prompt version, embedding model), and the recording time.
- **FR-003**: Recording time MUST be the actual time of recording, in UTC, set by the system, not by the user.
- **FR-004**: Predictions MUST be append-only: no edit or delete is possible (constitution Principle IV).
- **FR-005**: Rerunning MUST NOT create duplicates or change existing timestamps; it MUST only add predictions for filings not yet recorded.
- **FR-006**: System MUST seal a prediction set by computing a fingerprint over its content, and MUST store the fingerprint with the sealing time.
- **FR-007**: System MUST provide a check that confirms whether stored predictions still match a given fingerprint.
- **FR-008**: Scoring MUST count only 8-K events filed after each prediction's recording time, and MUST report how much of each window had already passed when it was recorded.
- **FR-009**: Tracing to Langfuse MUST be off unless enabled by settings in the local environment file.
- **FR-010**: With tracing off, the app MUST make no tracing calls and behave exactly as before.
- **FR-011**: With tracing on, each language-model call MUST be traced with identifiers, model, prompt version, duration, and result.
- **FR-012**: Traces MUST NOT include filing text by default (constitution Principle VIII).
- **FR-013**: A tracing failure MUST NOT stop or change a run.
- **FR-014**: Tracing credentials MUST live only in the local environment file and MUST NOT be committed or logged.

### Key Entities

- **Prediction**: One recorded expectation for one Q3 2026 10-Q, with its evidence, setup, and recording time. Immutable.
- **Prediction Set**: All predictions recorded for the Q3 2026 study.
- **Seal**: A fingerprint of a prediction set and the time it was made.
- **Outcome**: The material 8-K events, if any, that followed a prediction within its window.
- **Trace**: An optional record of one language-model call sent to Langfuse.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of companies on the list have either a recorded prediction or a "not yet filed" status after a run.
- **SC-002**: 0 recorded predictions can be changed or deleted.
- **SC-003**: Any change to stored predictions is detected by the fingerprint check in 100% of tests.
- **SC-004**: Turning tracing on or off requires only editing the local environment file, with zero code changes.
- **SC-005**: With tracing off, run results are identical to a run before this feature.
- **SC-006**: When scored, 100% of counted events are dated after the prediction's recording time.

## Assumptions

- "Q3 2026" means the quarter ending on or near September 30, 2026. Most of these 10-Qs were filed in October and November 2026, so they are available on 2026-12-03.
- A prediction is the flag status from code (numbers and signal words in Risk Factors and Legal Proceedings), matching the definition in spec 005, so it does not depend on LLM labels.
- The company list is chosen by the developer before recording and is stored with the prediction set.
- Publishing the fingerprint (for example in a git commit or a public post) is the developer's action; the system only produces and checks it.
- Langfuse is assumed self-hosted on the local machine, to stay within constitution Principle I (local only). Pointing it at a hosted Langfuse service sends trace data off the machine; that is the developer's choice and is documented as a known limit.
- Sending filing text to traces is not offered in this feature; it would need a constitution amendment.
- This feature depends on spec 001 (pipeline) and spec 005 (8-K follow-up) for scoring.

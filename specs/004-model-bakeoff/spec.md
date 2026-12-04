# Feature Specification: Model Bake-off and Leaderboard

**Feature Branch**: `004-model-bakeoff`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Compare LLM models, prompt versions and embedding models on the synthetic set. Use hard gates, then a score. Store the winner, so the app uses it with no code change. Show a leaderboard."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a bake-off over candidate setups (Priority: P1)

A developer lists candidate language models, prompt versions, and embedding models. The system runs every combination on the synthetic test set (spec 003) and records the results for each candidate.

**Why this priority**: Choosing a model by gut feeling is not defensible in an interview or in production. This produces the evidence.

**Independent Test**: List two language models, two prompt versions, and one embedding model. Four candidates are evaluated on the same cases, each with its own result record.

**Acceptance Scenarios**:

1. **Given** a list of candidates, **When** the bake-off runs, **Then** every combination is evaluated on the same test cases.
2. **Given** a candidate that cannot be loaded or crashes, **When** the bake-off runs, **Then** that candidate is marked failed with a reason and the others still finish.
3. **Given** a bake-off already run for some candidates, **When** it is run again with one new candidate, **Then** only the new candidate needs to be evaluated.

---

### User Story 2 - Apply hard gates, then rank by score (Priority: P1)

Each candidate must first pass every hard gate. Only candidates that pass all gates are ranked by a single score. A candidate that fails any gate cannot win, no matter how high its score.

**Why this priority**: Some failures are unacceptable regardless of accuracy, for example invented evidence or a model that does not fit the laptop. Gates make that rule explicit.

**Independent Test**: Include one candidate with the best accuracy but one failed gate. It is shown as disqualified and does not win.

**Acceptance Scenarios**:

1. **Given** a candidate whose accepted labels ever carry evidence not found in the text, **When** gated, **Then** it fails the evidence gate.
2. **Given** a candidate that does not fit in 8 GB RAM and 6 GB video memory, **When** gated, **Then** it fails the hardware gate.
3. **Given** a candidate whose answers too often break the required answer format, **When** gated, **Then** it fails the format gate.
4. **Given** a candidate that reports too many same-meaning rewords as real changes, **When** gated, **Then** it fails the false-alarm gate.
5. **Given** candidates that pass all gates, **When** ranked, **Then** they are ordered by score, highest first.

---

### User Story 3 - Store the winner so the app uses it with no code change (Priority: P1)

The top-ranked candidate that passed all gates is stored as the winner. The next time the app runs, it uses the winner's language model, prompt version, and embedding model, with no code change. If no stored winner exists, the app uses the default settings.

**Why this priority**: The bake-off only matters if its result reaches the app safely and visibly.

**Independent Test**: Run a bake-off, then run the app. The audit records show the winner's model and prompt version. Remove the stored winner and run again; the audit records show the defaults.

**Acceptance Scenarios**:

1. **Given** a bake-off with at least one candidate passing all gates, **When** it finishes, **Then** the winner is stored with the date and its scores.
2. **Given** a stored winner, **When** the app runs, **Then** it uses the winner's setup and the audit records name it.
3. **Given** a bake-off where no candidate passes all gates, **When** it finishes, **Then** no winner is stored and the previous winner (or the defaults) stays in use.
4. **Given** a winner using a different embedding model than earlier runs, **When** the app runs, **Then** stored sentence vectors from the old embedding model are not mixed with the new ones.

---

### User Story 4 - View the leaderboard (Priority: P2)

The developer views a leaderboard listing every candidate with its gate results, score, key metrics, and whether it is the current winner.

**Why this priority**: The leaderboard explains the choice. It is useful, but the winner works without it.

**Independent Test**: After a bake-off, the leaderboard lists all candidates, marks the winner, and shows which gate each disqualified candidate failed.

**Acceptance Scenarios**:

1. **Given** a finished bake-off, **When** the leaderboard is shown, **Then** each candidate shows its gate results, score, accuracy, abstention rate, false-alarm rate, and speed.
2. **Given** disqualified candidates, **When** shown, **Then** they appear below qualified ones with the failed gate named.
3. **Given** the current winner, **When** shown, **Then** it is clearly marked.

---

### Edge Cases

- Only one candidate is listed: it is gated and, if it passes, becomes the winner.
- Two candidates tie on score: the faster one wins; if still tied, the smaller one wins.
- A candidate abstains on everything: it cannot fail the evidence gate but scores lowest; it may still be gated out by a minimum-coverage gate.
- The local model server is not running: all language-model candidates are marked failed and no winner is stored.
- The test set changes between bake-offs: results from different test sets are not ranked together.
- The stored winner names a model that is no longer installed: the app falls back to defaults and says so in its logs.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The developer MUST be able to list candidate language models, prompt versions, and embedding models in settings.
- **FR-002**: System MUST evaluate every combination of listed candidates on the same synthetic test set from spec 003.
- **FR-003**: System MUST apply these hard gates to each candidate: (a) zero accepted labels with evidence not found in the text, (b) runs within 8 GB RAM and 6 GB video memory, (c) answer-format failure rate at or below a set limit, (d) false-alarm rate on rewords at or below a set limit, (e) answered (non-abstained) share at or above a set minimum.
- **FR-004**: Gate limits MUST be stored in settings, not fixed in code.
- **FR-005**: System MUST compute one score for candidates passing all gates, combining change-type accuracy, direction accuracy, and abstention rate with weights stored in settings.
- **FR-006**: A candidate that fails any gate MUST NOT be selected as winner.
- **FR-007**: System MUST store the winner with its setup, scores, test-set identity, and date.
- **FR-008**: The app MUST use the stored winner's setup on its next run with no code change, and MUST use default settings when no winner is stored.
- **FR-009**: If no candidate passes all gates, the system MUST NOT replace the current winner.
- **FR-010**: The audit trail MUST record the setup that actually ran (constitution Principle IV), whether winner or default.
- **FR-011**: System MUST NOT mix sentence vectors from different embedding models.
- **FR-012**: System MUST show a leaderboard of all candidates with gate results, score, key metrics, and the current winner marked.
- **FR-013**: Bake-off results MUST be kept so earlier bake-offs can be compared and a winner can be traced to its evidence.
- **FR-014**: The bake-off MUST run locally with no paid service.

### Key Entities

- **Candidate**: One combination of language model, prompt version, and embedding model.
- **Gate Result**: Pass or fail for one gate on one candidate, with the measured value and the limit.
- **Candidate Result**: All metrics, gate results, and the score for one candidate on one test set.
- **Bake-off**: One run over a set of candidates on one test set, with its date.
- **Winner**: The stored chosen candidate, its scores, and the bake-off it came from.
- **Leaderboard**: The ranked view of candidate results for a bake-off.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a bake-off, the next app run uses the winner's setup in 100% of cases, verified from the audit trail, with zero code edits.
- **SC-002**: 0 winners have failed any hard gate.
- **SC-003**: A developer can read the leaderboard and explain why the winner was chosen in under 2 minutes.
- **SC-004**: A bake-off of at least 6 candidates finishes unattended on the target laptop.
- **SC-005**: Removing the stored winner returns the app to default settings on its next run.
- **SC-006**: Every stored winner can be traced to the bake-off and test set that chose it.

## Assumptions

- The synthetic test set from spec 003 exists and is the only scoring data.
- Embedding models are judged by how often each changed sentence is paired with its true old sentence; language models and prompt versions are judged on change type and direction.
- Starting gate limits: format failures at most 5%, reword false alarms at most 10%, answered share at least 50%. These are defaults in settings and can be changed.
- Starting score: equal weight on change-type and direction accuracy, minus a penalty for abstentions. Weights live in settings.
- The stored winner overrides only the language model, prompt version, and embedding model; all other settings stay as configured.
- Candidates are limited to models available locally; downloading models is the developer's job.
- Synthetic results are a best case; this limit is shown on the leaderboard (constitution Principle X).
- The leaderboard is for the developer, local only; sharing it is out of scope.

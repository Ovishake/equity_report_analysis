# Feature Specification: Review Changes Page

**Feature Branch**: `002-review-changes-page`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "An analyst opens a page, picks a run, sees each change with OLD and NEW side by side, the LLM label and its evidence highlighted, and clicks Accept or Correct. A correction stores a new label. Abstained items come first."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Review a run's changes side by side (Priority: P1)

An analyst opens the review page and picks one past run from a list. The page shows every change in that run. For each change it shows the OLD sentence and the NEW sentence side by side, the label the LLM gave, and the evidence phrase highlighted inside the sentence it came from. Abstained items are listed first, followed by labeled items.

**Why this priority**: Without a readable view of results, the pipeline output is hard to check. This is the minimum useful slice, even with no buttons.

**Independent Test**: Pick a run containing both abstained and labeled changes. All changes appear, abstained ones first, each with OLD, NEW, label, and highlighted evidence.

**Acceptance Scenarios**:

1. **Given** past runs exist, **When** the analyst opens the page, **Then** the runs are listed and one can be picked.
2. **Given** a picked run, **When** it loads, **Then** each change shows OLD and NEW side by side.
3. **Given** a labeled change, **When** it is shown, **Then** the label is visible and its evidence phrase is highlighted in the OLD or NEW text.
4. **Given** a run with both abstained and labeled changes, **When** it loads, **Then** all abstained changes appear before any labeled change.
5. **Given** an added or removed change, **When** it is shown, **Then** the missing side is shown as empty, not as an error.

---

### User Story 2 - Accept the LLM label (Priority: P1)

The analyst agrees with a label and clicks Accept. The decision is saved and the item shows as reviewed.

**Why this priority**: Confirming correct labels is the most common review action and builds trust in the labels.

**Independent Test**: Click Accept on a labeled change, reload the page, and the item still shows as accepted. The original label is unchanged.

**Acceptance Scenarios**:

1. **Given** a labeled change, **When** the analyst clicks Accept, **Then** an acceptance is saved and the item shows as accepted.
2. **Given** an accepted item, **When** the page is reloaded, **Then** it still shows as accepted.

---

### User Story 3 - Correct a label or resolve an abstention (Priority: P1)

The analyst clicks Correct, chooses the right label, and saves. This stores a new label for that change. The original LLM result is kept and is never overwritten. This also resolves abstained items, which have no label to accept.

**Why this priority**: Abstained items come first because they need a human. Without Correct, they cannot be resolved.

**Independent Test**: Correct an abstained item and a labeled item. Both show the new label as current and the original LLM result is still visible in history.

**Acceptance Scenarios**:

1. **Given** an abstained item, **When** the analyst chooses a label and saves, **Then** the item shows that label as the current one.
2. **Given** a labeled item, **When** the analyst corrects it, **Then** the new label is current and the original LLM label remains visible as history.
3. **Given** an item corrected twice, **When** shown, **Then** the latest correction is current and both corrections are in history.
4. **Given** the analyst opens Correct but cancels, **When** the page reloads, **Then** nothing was changed.

---

### Edge Cases

- No runs exist: the page says so and offers nothing to pick.
- A run has zero changes: the page says there are no changes.
- Evidence phrase cannot be found in either text: it is shown without highlight and marked as unverified, never hidden.
- The same evidence phrase appears more than once: all occurrences are highlighted.
- A very long sentence: it wraps and stays readable side by side.
- Two clicks in quick succession (double Accept): only one decision is recorded.
- The store cannot be written: the analyst sees a clear error and the item stays unchanged.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The page MUST list existing runs and let the analyst pick one.
- **FR-002**: For a picked run, the page MUST show every change with OLD and NEW text side by side.
- **FR-003**: The page MUST show the LLM label for each change, or show that the LLM abstained.
- **FR-004**: The page MUST highlight the evidence phrase inside the OLD or NEW text where it occurs.
- **FR-005**: The page MUST order abstained items before labeled items.
- **FR-006**: The analyst MUST be able to Accept a labeled change.
- **FR-007**: The analyst MUST be able to Correct any change (labeled or abstained) by choosing a label.
- **FR-008**: A correction MUST store a new label and MUST NOT modify or delete the original LLM result.
- **FR-009**: Each human decision (accept or correct) MUST be stored as a new audit record, with the time and the kind of decision.
- **FR-010**: The current label of a change MUST be the latest human correction if one exists, otherwise the LLM label.
- **FR-011**: The page MUST show which items are reviewed (accepted or corrected) and which are pending.
- **FR-012**: The page MUST run locally, without network access or paid services.
- **FR-013**: Logs MUST contain only identifiers and counts, never filing text.

### Key Entities

- **Run**: One execution of the comparison pipeline for a pair of filings.
- **Change**: One reported sentence change in a run, with OLD and NEW text.
- **LLM Result**: The label and evidence given by the model, or an abstention. Immutable.
- **Human Decision**: An accept or a correction for a change, with the chosen label and time. Append-only.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An analyst can pick a run and see its first change within 3 seconds for a run of 25 changes.
- **SC-002**: 100% of abstained items appear before all labeled items.
- **SC-003**: An analyst can accept a correct label with a single click.
- **SC-004**: An analyst can resolve an abstained item in 3 actions or fewer (open Correct, choose label, save).
- **SC-005**: 100% of corrections keep the original LLM result retrievable.
- **SC-006**: 100% of accepted or corrected decisions are still present after the page is reloaded.

## Assumptions

- The page has a single local analyst; sign-in and multi-user roles are out of scope.
- The set of allowed labels is the same set the LLM uses.
- Runs are identified by the audit records created by the existing pipeline (spec 001); this page does not start new runs.
- Human decisions are stored in the same append-only audit trail as LLM results, as new records.
- Exporting, filtering, search, and editing of the OLD or NEW text are out of scope.
- The page is for local desktop use; mobile layout is out of scope.

x`# Feature Specification: Evaluation Test Set and Scoring

**Feature Branch**: `003-eval-test-set`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Make a labelled test set from real 10-Q sentences by applying known edits (may→will, number change, added risk, removed risk, reword with the same meaning). Score the pipeline and a baseline (diff + Loughran-McDonald word lists) on change type and direction."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Build a labelled test set with known answers (Priority: P1)

A developer builds a test set from real 10-Q sentences. For each chosen sentence the system applies one known edit and records the correct answer. The edit types are: modal change (may → will), number change, added risk, removed risk, and a reword that keeps the same meaning. Because the edit is made by the system, the right answer is known without manual labeling.

**Why this priority**: Without ground truth, accuracy claims cannot be checked. This is the foundation for everything else.

**Independent Test**: Build the set from a fixed list of source sentences. Every case has an OLD text, a NEW text, a change type, and a direction, and the same input always produces the same set.

**Acceptance Scenarios**:

1. **Given** a real 10-Q sentence containing "may", **When** the may→will edit is applied, **Then** the case records change type "modal change" and the direction toward stronger certainty.
2. **Given** a sentence containing a number, **When** the number edit is applied, **Then** the case records change type "number change" and whether the number went up or down.
3. **Given** a sentence, **When** a risk statement is added to the NEW side, **Then** the case records "added risk" and the direction toward more risk.
4. **Given** a sentence that states a risk, **When** it is removed from the NEW side, **Then** the case records "removed risk" and the direction toward less risk.
5. **Given** a sentence, **When** a same-meaning reword is applied, **Then** the case records "no meaningful change" and no direction.
6. **Given** the same source sentences and the same settings, **When** the set is built twice, **Then** the two sets are identical.

---

### User Story 2 - Score the pipeline on change type and direction (Priority: P1)

The developer runs the existing pipeline on every test case and compares its label with the known answer. The score covers two things: whether the change type is right, and whether the direction is right. Abstentions are counted separately and are not counted as correct or wrong guesses.

**Why this priority**: This is the result that shows whether the pipeline works and how often it abstains.

**Independent Test**: Run the scorer on a small set where the expected result is known by hand. The reported counts match.

**Acceptance Scenarios**:

1. **Given** a test set, **When** the pipeline is scored, **Then** the report gives accuracy for change type and for direction, overall and per edit type.
2. **Given** cases where the pipeline abstains, **When** scored, **Then** the report shows the abstention rate separately and accuracy on the answered cases.
3. **Given** reword cases, **When** scored, **Then** the report shows how often a same-meaning reword was wrongly reported as a change.

---

### User Story 3 - Compare against a simple baseline (Priority: P2)

The developer also scores a baseline that uses a plain text diff plus Loughran-McDonald finance word lists (for example, uncertainty and negative words) to guess change type and direction. The report shows pipeline and baseline side by side on the same cases.

**Why this priority**: A result means little unless it beats a simple, well-known alternative. The comparison shows whether the LLM adds value.

**Independent Test**: Run the baseline on the same set. It produces a type and direction for each case, and the comparison table lists both methods per edit type.

**Acceptance Scenarios**:

1. **Given** a test set, **When** the baseline is scored, **Then** its accuracy for type and direction is reported the same way as for the pipeline.
2. **Given** both scores, **When** the report is produced, **Then** it shows both methods side by side with the same cases and the same metrics.
3. **Given** a case where the word lists cannot decide, **When** the baseline runs, **Then** it reports "undecided", counted like an abstention.

---

### Edge Cases

- A source sentence has no "may" or no number: it is skipped for that edit type, and the skip is counted in the report.
- A number edit would produce the same number: it is rejected and another edit is used or the case is skipped.
- The remove-risk edit leaves an empty NEW side: allowed, as a removed sentence.
- The test set is small for one edit type: the report shows the case count next to each score so weak numbers are visible.
- The local model is not running: the pipeline is scored as all abstentions, and the report says so.
- A reworded sentence contains a signal word by accident: the case is kept, and the report shows it as a hard case.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST build a test set from real 10-Q sentences, taken from filings already available to the project.
- **FR-002**: System MUST apply exactly one known edit per case, from: modal change (may→will), number change, added risk, removed risk, same-meaning reword.
- **FR-003**: Each case MUST store the OLD text, NEW text, edit type (change type), direction, and the source filing and section it came from.
- **FR-004**: Building the set MUST be repeatable: the same inputs and settings produce the same set.
- **FR-005**: System MUST run the existing pipeline on each case and record its label, including abstentions.
- **FR-006**: System MUST run a baseline using a plain text diff and Loughran-McDonald word lists on each case.
- **FR-007**: System MUST score both methods on change type and on direction, overall and per edit type.
- **FR-008**: Abstentions and "undecided" results MUST be reported as a separate rate and MUST NOT be counted as correct.
- **FR-009**: The report MUST show the number of cases behind each score.
- **FR-010**: The report MUST show the pipeline and the baseline side by side.
- **FR-011**: Reword cases MUST measure false alarms: same-meaning rewords reported as real changes.
- **FR-012**: The test set and report MUST be saved so that a later run can be compared with an earlier one.
- **FR-013**: Scoring MUST run locally, with no paid service and no network access beyond obtaining filings.
- **FR-014**: The report MUST state its known limits, including that the edits are synthetic and may be easier than real filings.

### Key Entities

- **Test Case**: One OLD/NEW pair with its known change type, direction, and source.
- **Edit Type**: One of the five known edits.
- **Method Result**: The label a method (pipeline or baseline) produced for a case, or an abstention.
- **Score Report**: Accuracy for type and direction, abstention rate, and case counts, per method and per edit type.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The test set contains at least 20 cases for each of the five edit types.
- **SC-002**: 100% of test cases have a recorded change type and source; 100% of non-reword cases also have a direction.
- **SC-003**: Building the set twice from the same inputs gives byte-identical results.
- **SC-004**: One command produces a single report showing both methods on the same cases.
- **SC-005**: A developer can read the report and state in under 2 minutes which edit types the pipeline handles better than the baseline, and which worse.
- **SC-006**: Scoring a full set finishes on an 8 GB RAM, 6 GB VRAM laptop.

## Assumptions

- Added-risk text comes from a fixed list of real risk sentences taken from the same filings, not invented by the language model, so the answer stays known.
- Same-meaning rewords are produced by fixed rules or a hand-reviewed list, not by the pipeline's own model, to avoid grading the model on its own output.
- Direction means: more or less certainty (modal), up or down (numbers), more or less risk (added or removed risk). Rewords have no direction.
- The Loughran-McDonald word lists are a public finance dictionary used as-is; obtaining them is a dependency.
- This feature measures quality only; it does not change the pipeline.
- Test cases use public filings and contain filing text, so they are stored locally and are not logged (constitution Principle VIII).
- Results from synthetic edits show a best case, not performance on real filings.

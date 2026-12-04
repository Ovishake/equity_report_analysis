# Feature Specification: Sentence Age ("In Filings Since")

**Feature Branch**: `007-sentence-age`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "For each changed sentence, show since which quarter the old version had been in the filings."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See how long the old wording had stood (Priority: P1)

For each changed or removed sentence, the analyst sees the quarter since which the old wording had appeared, unchanged, in the company's filings, for example "in filings since Q2 2023 (10 quarters)". A sentence that had stood for years and now changes is more notable than one that changes every quarter.

**Why this priority**: This is the whole feature. It turns "this sentence changed" into "this sentence changed for the first time in three years".

**Independent Test**: Use a company whose older filings are known. For a changed sentence whose old wording first appeared in a known quarter, the shown quarter and count match.

**Acceptance Scenarios**:

1. **Given** a changed sentence whose old wording appears unchanged in the old filing and in each of the five 10-Qs before it, **When** the result is shown, **Then** it shows the quarter of the earliest of those five and "6 quarters".
2. **Given** a changed sentence whose old wording first appeared in the old filing itself, **When** shown, **Then** it shows that quarter and "1 quarter".
3. **Given** a removed sentence, **When** shown, **Then** it gets an "in filings since" quarter the same way.
4. **Given** an added sentence, **When** shown, **Then** it shows "new" and no quarter.

---

### User Story 2 - Respect the history limit honestly (Priority: P2)

The system only looks back a limited number of quarters. When the old wording is present in every filing it checked, it shows "at least since" the earliest checked quarter, not a false start date.

**Why this priority**: A wrong "since" date would mislead; an honest lower bound does not.

**Independent Test**: Set the look-back to 4 quarters for a sentence present in all 4. The result reads "at least since" the 4th quarter back.

**Acceptance Scenarios**:

1. **Given** old wording present in all checked filings, **When** shown, **Then** it reads "at least since <earliest checked quarter>".
2. **Given** an earlier filing that could not be retrieved, **When** shown, **Then** the result stops at the last retrieved quarter and reads "at least since".

---

### User Story 3 - Rank and filter by age (Priority: P3)

The analyst can sort or filter changes by how long the old wording had stood, to see long-standing changes first.

**Why this priority**: Helpful for triage, but the age shown on each change already gives most of the value.

**Independent Test**: Sort a run by age. Changes appear from longest-standing to newest, with "at least since" values treated as at least their shown age.

**Acceptance Scenarios**:

1. **Given** a run with changes of different ages, **When** sorted by age, **Then** the longest-standing appear first.

---

### Edge Cases

- The old wording appeared, disappeared, and came back: only the unbroken run ending at the old filing counts, and the earlier appearance is ignored.
- The wording differs only in spacing or letter case in an earlier filing: treated as the same wording (same normalization as the pipeline).
- The wording differs by one word in an earlier filing: treated as different wording; no similarity matching is used.
- The fourth quarter has no 10-Q (it is covered by the annual report): a missing fourth quarter does not break the run.
- The old wording moved to a different section in an earlier filing: it still counts, since the wording was in the filings.
- The same sentence appears twice in one filing: it counts once for that quarter.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: For each changed or removed sentence, the system MUST find the earliest quarter of the unbroken run of 10-Qs, ending at the old filing, in which the old wording appeared.
- **FR-002**: "Same wording" MUST mean equal after the pipeline's text normalization; similarity scores MUST NOT be used (constitution Principle II).
- **FR-003**: The system MUST show the start quarter and the number of quarters for each changed or removed sentence.
- **FR-004**: Added sentences MUST be shown as "new" with no start quarter.
- **FR-005**: When the run reaches the oldest checked filing, or an earlier filing cannot be retrieved, the system MUST show "at least since" that quarter.
- **FR-006**: The look-back limit MUST be a setting.
- **FR-007**: A missing fourth-quarter 10-Q MUST NOT break a run.
- **FR-008**: The system MUST search all four extracted sections of each earlier filing, not only the section the change is in.
- **FR-009**: The age MUST be stored with each change so it appears in the audit trail and the review page (spec 002).
- **FR-010**: The analyst MUST be able to sort changes by age.
- **FR-011**: Logs MUST contain only identifiers and counts, never sentence text.

### Key Entities

- **Filing History**: The company's earlier 10-Qs within the look-back limit, with their quarters and extracted sentences.
- **Sentence Age**: For one changed or removed sentence: start quarter, number of quarters, and whether it is exact or a lower bound ("at least").

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of changed and removed sentences show either a start quarter or a clearly marked lower bound.
- **SC-002**: 100% of added sentences show "new".
- **SC-003**: On a hand-checked sample of 20 changes, the shown start quarter matches a manual check of earlier filings in every case.
- **SC-004**: An analyst can identify the longest-standing change in a run within 10 seconds.
- **SC-005**: Repeating a run gives identical ages.

## Assumptions

- Only 10-Q filings are searched; annual reports (10-K) are not, so wording that only appeared in an annual report is not counted. This is a documented limit.
- Default look-back is 8 quarters, the same as the existing filing look-back setting.
- Quarters are shown as the company's fiscal quarter and year, as reported in the filing.
- The count of quarters includes the old filing itself.
- Earlier filings are fetched the same way as in spec 001, following SEC fair-access rules.
- Sentence splitting errors in earlier filings can shorten a run; this is a documented limit.

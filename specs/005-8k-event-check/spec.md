# Feature Specification: 8-K Event Follow-up Check

**Feature Branch**: `005-8k-event-check`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "For each filing, check whether the company filed an 8-K within 90 days. Measure whether flagged risk changes come before 8-K events more often than unflagged ones."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find 8-K events after each 10-Q (Priority: P1)

For each analyzed 10-Q, the system looks up the company's 8-K filings in the 90 days after the 10-Q was filed. It records whether a material 8-K event happened in that window, which event types, and on which day.

**Why this priority**: The 8-K is the outcome to measure against. Without it there is nothing to compare.

**Independent Test**: For one company with known 8-K dates, the recorded events match those dates and types, and 8-Ks outside the 90-day window are excluded.

**Acceptance Scenarios**:

1. **Given** a 10-Q filed on a date, **When** checked, **Then** only 8-Ks filed after that date and within 90 days are counted.
2. **Given** a company that filed only routine 8-Ks (for example, an earnings release) in the window, **When** checked, **Then** the filing is recorded as having no material event, and the routine 8-Ks are listed separately.
3. **Given** a company with a material 8-K (for example, an executive departure or an impairment) in the window, **When** checked, **Then** the event type and filing date are recorded.
4. **Given** a 10-Q filed less than 90 days ago, **When** checked, **Then** it is marked "window not complete" and left out of the measurement.

---

### User Story 2 - Measure whether flagged risk changes come before events (Priority: P1)

The developer runs a measurement over all checked filings. Filings with at least one flagged risk change are compared with filings without one. The report shows how often a material 8-K followed in each group and whether the difference is larger than chance would explain.

**Why this priority**: This is the question the feature answers: do flagged changes carry real early-warning signal?

**Independent Test**: Run the measurement on a small hand-built set where the counts are known. The reported rates, difference, and uncertainty match hand calculation.

**Acceptance Scenarios**:

1. **Given** checked filings, **When** measured, **Then** the report shows, for flagged and unflagged groups: number of filings, number followed by a material 8-K, and the rate.
2. **Given** both rates, **When** reported, **Then** the report shows the difference, a range of uncertainty around it, and whether it is statistically meaningful.
3. **Given** fewer filings than needed for a reliable result, **When** reported, **Then** the report says the sample is too small and does not state a conclusion.
4. **Given** results, **When** reported, **Then** the report also breaks the rates down by 8-K event type.

---

### User Story 3 - Inspect the cases behind the numbers (Priority: P3)

The developer can list each filing with its flagged risk changes and the 8-K events that followed, to check individual cases by eye.

**Why this priority**: Useful for trust and for the interview story, but the measurement stands without it.

**Independent Test**: Pick a filing from the report; its list entry shows the same flag status and events used in the counts.

**Acceptance Scenarios**:

1. **Given** a measurement, **When** the case list is shown, **Then** each filing shows its company, date, flag status, and following events with their dates.

---

### Edge Cases

- A company files several material 8-Ks in the window: the filing counts once as "followed by an event"; all events are listed.
- An 8-K is filed on the same day as the 10-Q: it is excluded, since it is not "after" the 10-Q.
- An 8-K is later amended (8-K/A): the amendment is not counted as a separate event.
- The 10-Q itself had abstained-only risk changes: it is grouped by the flags set by code (number and signal-word flags), not by the LLM label.
- The SEC filing index cannot be reached: the affected filings are marked "unknown" and left out of the measurement, and the count of unknowns is reported.
- One company dominates the sample: the report shows the number of distinct companies so the reader can judge.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST, for each analyzed 10-Q, find the company's 8-K filings dated after the 10-Q filing date and no more than 90 days after it.
- **FR-002**: The window length MUST be a setting, with 90 days as the default.
- **FR-003**: System MUST classify each 8-K as material or routine by its reported item types, using a list of material item types kept in settings.
- **FR-004**: System MUST record, per 10-Q, whether a material 8-K followed, plus the event types and dates.
- **FR-005**: System MUST exclude 10-Qs whose 90-day window has not yet ended, and 10-Qs whose 8-K history could not be retrieved, and MUST report how many were excluded and why.
- **FR-006**: A 10-Q is "flagged" when at least one kept change in the Risk Factors or Legal Proceedings sections has a number or signal-word flag; otherwise it is "unflagged".
- **FR-007**: System MUST report, for flagged and unflagged groups, the filing count, the count followed by a material 8-K, and the rate.
- **FR-008**: System MUST report the difference between the two rates with an uncertainty range and a significance result.
- **FR-009**: System MUST refuse to state a conclusion when either group has fewer filings than a minimum set in settings.
- **FR-010**: System MUST break down rates by 8-K event type and report the number of distinct companies.
- **FR-011**: The report MUST state that the result shows association, not cause.
- **FR-012**: Results MUST be saved so a later measurement can be compared with an earlier one.
- **FR-013**: All 8-K lookups MUST follow SEC fair-access rules, and logs MUST contain only identifiers and counts.

### Key Entities

- **Analyzed Filing**: A 10-Q already processed by the pipeline, with its company, filing date, and flag status.
- **8-K Event**: An 8-K filing with its company, date, item types, and material or routine class.
- **Follow-up Window**: The days after a 10-Q in which 8-K events are counted.
- **Measurement**: Group counts, rates, difference, uncertainty, significance, exclusions, and the settings used.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of included 10-Qs have a recorded follow-up result (event or no event).
- **SC-002**: 100% of excluded 10-Qs are counted in the report with a reason.
- **SC-003**: A developer can read the report and answer "do flagged filings see more material 8-Ks, and how sure are we?" in under 2 minutes.
- **SC-004**: Rerunning the measurement on the same data gives identical numbers.
- **SC-005**: The measurement covers at least 50 filings per group before a conclusion is stated (default minimum).

## Assumptions

- "Filed an 8-K" means a material 8-K. Routine items (earnings results, Regulation FD disclosure, other events, exhibits only) are excluded by default, because almost every company files those every quarter and would make every filing "followed by an event".
- Default material item types include: entry into or termination of a material agreement, bankruptcy, impairments, restructuring or exit costs, non-reliance on prior financial statements, auditor changes, director or officer changes, and delisting notices. The list lives in settings.
- The unit of comparison is the 10-Q filing, not the single sentence change.
- Flag status uses the code-set flags (numbers and signal words), not LLM labels, so the result does not depend on which model won the bake-off.
- The analyzed filings come from running the existing pipeline over many companies; choosing which companies is the developer's job.
- Results are historical and are not investment advice (constitution, Technical Constraints).
- Known limits: small samples, overlap between companies' events and market-wide events, and the fact that some risk changes in a 10-Q may report an event that already happened.

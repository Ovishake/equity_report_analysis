# Feature Specification: What Changed 10-Q Pipeline

**Feature Branch**: `001-what-changed-pipeline`

**Created**: 2026-12-03

**Status**: Implemented (specification written after the fact to describe existing behavior)

**Input**: User description: "The existing pipeline: get the newest 10-Q and the 10-Q from one year earlier from SEC EDGAR, cut out 4 sections, find changed sentences (exact text decides unchanged, embeddings find the matching old sentence), flag number and signal-word changes, keep the top 25, ask a local LLM to label each change with checked evidence or abstain, and store every result in an append-only audit log."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See what changed between two quarterly filings (Priority: P1)

An analyst names a company. The system fetches the company's newest 10-Q and the 10-Q from the same quarter one year earlier, and reports the sentences that changed in four sections: MD&A, Market Risk, Legal Proceedings, and Risk Factors. Text that is identical after normalization is never reported.

**Why this priority**: This is the core value: reading two long filings is slow, and a short list of real changes saves the analyst hours.

**Independent Test**: Run it on two filings that differ in a known set of sentences (and are otherwise identical). The report contains exactly those sentences and nothing else.

**Acceptance Scenarios**:

1. **Given** two filings with one rewritten sentence, **When** the analyst runs the comparison, **Then** that sentence is reported as changed and every identical sentence is omitted.
2. **Given** a sentence that differs only by spacing or letter case, **When** compared, **Then** it is treated as unchanged.
3. **Given** a sentence present only in the new filing, **When** compared, **Then** it is reported as added with no old counterpart.
4. **Given** a sentence present only in the old filing, **When** compared, **Then** it is reported as removed.
5. **Given** a changed sentence, **When** it is reported, **Then** it is paired with the most closely matching old sentence.

---

### User Story 2 - Triage by what matters most (Priority: P2)

Changes that alter a number, or add or remove a signal word (for example "may" to "will", "not" added, "going concern"), are flagged. The system keeps only the 25 highest-priority changes, with flagged ones ranked first.

**Why this priority**: Filings can contain hundreds of edits. Triage keeps the report readable and the labeling work bounded.

**Independent Test**: Feed more than 25 changes, some flagged. The report has exactly 25, and every flagged change is included before unflagged ones.

**Acceptance Scenarios**:

1. **Given** a change where "$4.2 million" became "$5.1 million", **When** compared, **Then** it is flagged as a number change.
2. **Given** a change where "may" became "will", **When** compared, **Then** it is flagged as a signal-word change.
3. **Given** more than 25 changes, **When** triaged, **Then** only the top 25 are kept, flagged changes first.

---

### User Story 3 - Get a label with checked evidence, or an abstention (Priority: P2)

Each kept change is labeled by a local language model. A label is accepted only if its quoted evidence is an exact phrase from the old or new sentence. Otherwise the system abstains.

**Why this priority**: Language models can invent facts. An honest "I don't know" is safer than a confident guess.

**Independent Test**: Use a stand-in model that returns an answer with invented evidence. The change is recorded as abstained.

**Acceptance Scenarios**:

1. **Given** a model answer quoting a phrase that appears in the old or new text, **When** checked, **Then** the label is accepted.
2. **Given** a model answer with evidence not found in either text, **When** checked, **Then** the system abstains.
3. **Given** a model that is unreachable, times out, or returns malformed output, **When** asked, **Then** the system abstains and continues with the remaining changes.

---

### User Story 4 - Review a permanent audit trail (Priority: P3)

Every result, including abstentions, is stored in an audit log that cannot be edited or deleted. Each record shows the model and prompt version that actually ran.

**Why this priority**: Reviewers need to trust and reproduce results, but the report is useful before the trail is reviewed.

**Independent Test**: After a run, try to update or delete an audit row. The attempt is refused, and every labeled change has a matching record.

**Acceptance Scenarios**:

1. **Given** a completed run, **When** the audit log is read, **Then** each kept change has one record with its result, model, and prompt version.
2. **Given** an existing audit record, **When** anything tries to change or delete it, **Then** the change is refused.

---

### Edge Cases

- No prior-year 10-Q exists within the lookback window: the run stops with a clear message.
- A section cannot be found in a filing: that section is skipped and the gap is reported, not silently ignored.
- The two filings are identical: the report is empty and says so.
- The local language model is not running: every change is abstained, and the run still finishes.
- The SEC identity (name and email) is not configured: the run stops before any request is made.
- A sentence is split or merged between filings: it appears as one removed and one added sentence, or as a changed sentence, and the limit is documented.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST fetch the newest 10-Q for a given company and the 10-Q from the same quarter one year earlier from SEC EDGAR.
- **FR-002**: System MUST extract exactly four sections from each filing: MD&A, Market Risk, Legal Proceedings, and Risk Factors.
- **FR-003**: System MUST decide whether a sentence changed by comparing normalized exact text, and MUST NOT use a similarity score to decide a sentence is unchanged.
- **FR-004**: System MUST pair each changed sentence with its best matching old sentence using embeddings, and MUST report sentences with no match as added or removed.
- **FR-005**: System MUST flag changes where numbers differ.
- **FR-006**: System MUST flag changes where signal words differ.
- **FR-007**: System MUST rank changes with flagged and larger changes first and keep only the top 25.
- **FR-008**: System MUST ask a locally running language model to label each kept change, using a fixed, typed answer format.
- **FR-009**: System MUST accept a label only when its evidence is an exact phrase from the old or new text, and MUST otherwise abstain.
- **FR-010**: System MUST store every result, including abstentions, in an append-only audit log that refuses edits and deletes.
- **FR-011**: Each audit record MUST include the model and prompt version that actually ran.
- **FR-012**: System MUST keep all processing local except the requests to SEC EDGAR, and MUST NOT use paid or hosted AI services.
- **FR-013**: System MUST write logs that contain only identifiers and counts, never filing text.
- **FR-014**: System MUST document its known limits.

### Key Entities

- **Filing**: One 10-Q for a company and period, holding its four extracted sections.
- **Section**: A named part of a filing (MD&A, Market Risk, Legal Proceedings, Risk Factors) split into sentences.
- **Change**: A sentence that was added, removed, or rewritten, with its old counterpart, number flag, signal-word flag, and priority.
- **Assessment**: The label for a change, its quoted evidence, or an abstention.
- **Audit Record**: An immutable entry of a change's result, model, prompt version, and time.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a pair of filings, an analyst gets a ranked report of at most 25 changes in a single run with no manual steps.
- **SC-002**: 100% of identical-after-normalization sentences are excluded from the report.
- **SC-003**: 100% of accepted labels carry evidence that appears verbatim in the old or new text.
- **SC-004**: 100% of kept changes have an audit record, and 0 audit records can be altered or removed.
- **SC-005**: The run completes on a laptop with 8 GB RAM and 6 GB video memory, without any paid service.
- **SC-006**: Unit tests pass with no network and no language model available.

## Assumptions

- Only 10-Q filings of US-listed companies are in scope; 10-K and other forms are out of scope.
- "Same quarter one year earlier" is the default comparison. A sequential (previous quarter) mode also exists and is configurable.
- Users supply the SEC-required contact identity in local configuration.
- The report is an analysis of public filings and is not investment advice.
- Known limits: sentence splitting can be wrong around abbreviations and tables, section extraction depends on filing format, and small local models label less accurately than large ones.
- Config currently contains similarity thresholds (`match_min`, `rewrite_below`). Their use must be reconciled with FR-003 and the constitution (the pairing step may use them; deciding "unchanged" may not).

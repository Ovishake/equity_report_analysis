# Feature Specification: Quarterly Report Explainer GUI

**Feature Branch**: `feat/gui`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "The GUI of the codebase that implements the results, help us see and save as PDF earlier results that we ran. A stop-model action to remove the model. A drop-down to select the reasoning model. A drop-down to select the embedding model. A place to show token consumption. Both a Streamlit and a NiceGUI front end, on different ports, via Docker containers. A textbox to enter the equity and a drop-down for sequential/YoY mode. Visually appealing. Name: 'Quarterly Report Explainer'."

## Clarifications

### Session 2026-12-03

- Q: What should "Stop model" do while an analysis is still running? → A: It asks for confirmation first; if confirmed it cancels the run (saved as "cancelled", never as complete) and then stops the model. A separate "Unload from GPU" button frees the model from GPU memory, and the screen shows the NVIDIA GPU(s) on the machine when available.
- Q: When the user picks a different embedding model than the one used for earlier filings, what should happen? → A: A separate index is kept per embedding model; the first run with a new model builds its index, and the screen warns that this first run will be slower.
- Q: Should a finished run's results be saved so History can show them in full later? → A: Yes. A full snapshot (inputs, models, tokens, all findings) is saved for each completed or cancelled run, and History and PDFs are built from it.
- Q: Should the app be reachable only from this computer, or from other devices on the network? → A: Local only; both front ends are reachable only from this computer (localhost), with no login.
- Q: How should token consumption be shown beyond the current run? → A: Current run only (input, output, total); no session or all-time running totals. A past run's own totals appear when it is opened from History and in its PDF.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run an analysis from the screen (Priority: P1)

A user opens "Quarterly Report Explainer", types an equity ticker into a textbox, picks a comparison mode (sequential = this quarter vs the previous quarter; YoY = this quarter vs the same quarter last year) from a drop-down, and starts the analysis. The screen shows progress, then the list of what changed between the two filings, each change with its label, short explanation, and the supporting evidence text.

**Why this priority**: Without this the GUI has no value. It is the core MVP.

**Independent Test**: Enter a valid ticker, choose a mode, run. Results appear on screen and match what the existing command-line run produces for the same inputs.

**Acceptance Scenarios**:

1. **Given** the app is open, **When** the user enters "AAPL", selects "YoY", and starts the run, **Then** a progress indicator appears and, on completion, the detected changes are listed with label, explanation, and evidence.
2. **Given** the textbox is empty or has an unknown ticker, **When** the user starts the run, **Then** a clear, friendly message explains the problem and no run starts.
3. **Given** a run is in progress, **When** the user looks at the screen, **Then** they see that work is ongoing and cannot start a second run by accident.
4. **Given** the model cannot answer for a change, **When** results are shown, **Then** that change is shown as "abstained" and not hidden.

---

### User Story 2 - Choose models and see token use (Priority: P2)

Before running, the user picks the reasoning model from one drop-down and the embedding model from another. Both lists show only models available on the user's machine. During and after a run, a token panel shows how many tokens were consumed (input, output, total) for that run.

**Why this priority**: Lets the user compare models, which is the purpose of this demo, and see the cost of each choice.

**Independent Test**: Select a different reasoning model and embedding model, run, and confirm the results record those models and the token panel shows non-zero counts.

**Acceptance Scenarios**:

1. **Given** several models are installed, **When** the user opens a model drop-down, **Then** only installed models are listed and the configured default is pre-selected.
2. **Given** a completed run, **When** the user views the token panel, **Then** input, output, and total tokens for that run are shown.
3. **Given** the user selects an embedding model not used before, **When** they start a run, **Then** a notice says the first run with this model will be slower, and the run builds an index for that model without touching indexes of other models.
4. **Given** no model is installed, **When** the app opens, **Then** the drop-down shows an explanatory empty state and the run action is disabled.

---

### User Story 3 - Review past results and save as PDF (Priority: P2)

The user opens a "History" view listing earlier runs (date/time, ticker, mode, models used). They open any run to see its full results, and can save that run's results as a PDF file.

**Why this priority**: Past runs are already recorded; making them visible and shareable is the second main ask.

**Independent Test**: With at least one earlier run recorded, open History, open a run, press "Save as PDF", and open the file: it shows the same ticker, mode, models, date, and changes as the screen.

**Acceptance Scenarios**:

1. **Given** earlier runs exist, **When** the user opens History, **Then** runs are listed newest first with ticker, mode, models, and time.
2. **Given** a run is open, **When** the user presses "Save as PDF", **Then** a readable PDF titled "Quarterly Report Explainer" is downloaded containing the run's details and all changes.
3. **Given** a fresh run has just finished, **When** the user presses "Save as PDF", **Then** the same PDF is produced for it.
4. **Given** no runs exist, **When** the user opens History, **Then** a friendly empty message is shown.

---

### User Story 4 - Stop the model and free the GPU (Priority: P3)

A "Stop model" button, after the user confirms, removes the currently loaded reasoning model so the machine's memory is freed. A separate "Unload from GPU" button frees the model from GPU memory. A hardware panel shows the NVIDIA GPU(s) on the machine (name, total and used GPU memory) when available. The screen confirms each action and shows the model state. Running again loads the model again automatically.

**Why this priority**: Useful on modest hardware, but not needed to get results.

**Independent Test**: Run an analysis so a model is loaded, press "Stop model", and confirm the screen reports the model as unloaded and system memory used by it is released.

**Acceptance Scenarios**:

1. **Given** a model is loaded, **When** the user presses "Stop model", **Then** the model is unloaded and the screen shows "Model stopped".
2. **Given** no model is loaded, **When** the user presses "Stop model", **Then** a message says nothing was running, with no error.
3. **Given** a run is in progress, **When** the user presses "Stop model", **Then** a confirmation asks whether to cancel the run and stop the model; on "Confirm" the run is cancelled and saved as "cancelled", on "Keep running" nothing changes, and no half-finished result is ever saved as complete.
4. **Given** the model is loaded on the GPU, **When** the user presses "Unload from GPU", **Then** the model leaves GPU memory and the GPU memory-used figure drops.
5. **Given** the machine has an NVIDIA GPU, **When** the user opens the app, **Then** the hardware panel shows its name and GPU memory used/total; **Given** no NVIDIA GPU is detected, **Then** the panel says "No NVIDIA GPU detected" and the GPU button is disabled.

---

### User Story 5 - Two front ends, each in its own container (Priority: P2)

The same "Quarterly Report Explainer" experience is offered by two front ends, one built with Streamlit and one with NiceGUI. Each runs in its own Docker container and is reachable on its own port, so both can be open at the same time.

**Why this priority**: Explicitly requested; allows a side-by-side comparison of the two front ends.

**Independent Test**: Start both containers with one command; open each port in a browser; both show the same features and the same history.

**Acceptance Scenarios**:

1. **Given** the containers are started, **When** the user opens the Streamlit port and the NiceGUI port, **Then** each shows the Quarterly Report Explainer with all features above.
2. **Given** a run is done in one front end, **When** the user opens History in the other, **Then** the run appears there too.
3. **Given** one container is stopped, **When** the user uses the other, **Then** it keeps working.

---

### Edge Cases

- Local model service is not running or not reachable: the screen shows a clear "model service unavailable" message and offers retry.
- Filing data cannot be fetched (offline, no filings for that ticker/mode): clear message, no partial run saved as complete.
- Ticker typed in lowercase or with spaces: normalized before use.
- Switching back to a previously used embedding model reuses its existing index with no rebuild.
- Very long result lists: shown in a scrollable/paged view; the PDF paginates properly.
- A run takes several minutes on modest hardware: progress stays visible and the page does not appear frozen.
- Token counts unavailable for an older run: shown as "not recorded", not as zero.
- The same run opened in both front ends at once: no data is lost or duplicated.
- Opening or exporting an old run never re-runs the analysis, even if models or filings have since changed.
- Existing audit records must never be altered or deleted by the GUI.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The product MUST be titled "Quarterly Report Explainer" everywhere a name is shown (page title, header, PDF, container names).
- **FR-002**: Users MUST be able to enter an equity ticker in a textbox; the value MUST be trimmed and upper-cased, and empty or unknown values MUST give a clear message.
- **FR-003**: Users MUST be able to pick the comparison mode from a drop-down with exactly two options: sequential and YoY; the configured default MUST be pre-selected.
- **FR-004**: Users MUST be able to pick the reasoning model from a drop-down listing only models installed locally.
- **FR-005**: Users MUST be able to pick the embedding model from a drop-down listing the supported embedding models.
- **FR-021**: The system MUST keep a separate index per embedding model, MUST NOT mix or overwrite indexes between models, and MUST warn before a run that needs a new index to be built.
- **FR-006**: Starting a run MUST produce the same results as the existing command-line run for the same ticker, mode, and models.
- **FR-007**: Results MUST show, for each change, its label, explanation, and evidence text; abstained items MUST be shown as abstained.
- **FR-008**: The system MUST show progress while a run is in progress and MUST prevent starting a second run at the same time.
- **FR-009**: The system MUST show token consumption (input, output, total) for the current run in a token panel that updates during the run, and MUST show a past run's own totals when it is opened from History (where recorded). Session or all-time running totals are out of scope.
- **FR-010**: A "Stop model" action MUST ask for confirmation, then cancel any run in progress (saved as "cancelled") and stop the loaded reasoning model, and confirm the new state on screen.
- **FR-019**: An "Unload from GPU" action MUST free the reasoning model from GPU memory and confirm the new state on screen.
- **FR-020**: The screen MUST show the available NVIDIA GPU(s) (name, GPU memory used and total) when present, refreshed after load/unload actions, and a clear "No NVIDIA GPU detected" message otherwise.
- **FR-022**: The system MUST save a full snapshot of every completed or cancelled run (ticker, mode, models, token usage, all findings including abstentions) and MUST build History and PDFs from that snapshot, so reopening a run never re-runs the analysis and always shows the same content.
- **FR-011**: Users MUST be able to view a History list of earlier runs (newest first) with date/time, ticker, mode, and models, and open any run to see full results.
- **FR-012**: Users MUST be able to save any run's results (new or from History) as a PDF containing the title, run details, token usage, and all changes.
- **FR-013**: A Streamlit front end and a NiceGUI front end MUST both be provided, with the same features and the same look and feel (colors, layout, naming).
- **FR-014**: Each front end MUST run in its own Docker container, on a different, documented port, and both MUST be startable together with a single command.
- **FR-023**: Both front ends MUST be reachable only from the local computer (localhost) and MUST NOT be exposed to other devices on the network.
- **FR-015**: Both front ends MUST read and write the same run history so a run is visible in either.
- **FR-016**: The GUI MUST NOT change or delete existing audit records, and MUST keep all processing local (no hosted or paid services).
- **FR-017**: The screens MUST be visually polished: consistent color theme, clear hierarchy, readable typography, sensible spacing, and legible on laptop-sized screens.
- **FR-018**: Errors (model service down, data fetch failure, invalid input) MUST be shown as friendly messages, never raw stack traces.

### Key Entities

- **Run**: One analysis execution, saved as an unchanging snapshot when it ends: id, time, ticker, mode, reasoning model, embedding model, status, token usage.
- **Change Finding**: One detected change in a run: label, explanation, evidence text, abstained flag.
- **Token Usage**: Input, output, and total tokens attached to a run.
- **Hardware Status**: The NVIDIA GPU(s) detected, with name and GPU memory used/total.
- **Model Option**: An available reasoning or embedding model that can be chosen, with its loaded/stopped state.
- **PDF Report**: A saved document for one run.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A first-time user can enter a ticker, pick a mode, and see results without instructions in under 1 minute of interaction (excluding model compute time).
- **SC-002**: 100% of past runs on record appear in History and each can be opened and saved as PDF.
- **SC-003**: A saved PDF opens in a standard viewer and contains every change shown on screen for that run.
- **SC-004**: After confirming "Stop model" or pressing "Unload from GPU", the screen shows the new state within 5 seconds, and the GPU memory figure reflects it.
- **SC-005**: Both front ends start from one command and are reachable on two different ports within 2 minutes on a fresh machine with prerequisites installed.
- **SC-006**: The two front ends offer the same feature set: every feature above works in both.
- **SC-007**: Token counts are shown for 100% of new runs.
- **SC-008**: In a review of both front ends, at least 4 of 5 reviewers rate the look "clean and professional".

## Assumptions

- The user is a single local user on their own machine; no login or multi-user access is needed because the app is not exposed to the network.
- Models are served by the existing local model service; models are installed outside the GUI, and the GUI does not download them.
- The embedding drop-down lists the embedding models the project already supports; changing it applies to the next run, and each model's index is kept separately (extra disk use is accepted).
- Ports are configurable; defaults are chosen to be distinct (for example 8501 for Streamlit and 8080 for NiceGUI).
- Snapshots are kept for new runs only; earlier runs are listed from the existing audit records with whatever details they hold, and missing details (such as token usage) show "not recorded".
- "Stop model" affects only the reasoning model; the embedding model is loaded per run.
- Existing pipeline code stays unchanged except for fixes; the GUI is added as new files (per project constitution).
- Light and dark themes are out of scope for v1; one polished theme is enough.
- GPU details are read from the host's NVIDIA driver; the containers need access to it for the hardware panel.
- The local model service runs on the host and is reachable from the containers.

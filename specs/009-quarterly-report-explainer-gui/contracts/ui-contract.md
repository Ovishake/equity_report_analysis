# Contract: screens and controls (identical in Streamlit and NiceGUI)

**Title everywhere**: "Quarterly Report Explainer" (page title, header, PDF, container names).

## Layout
Header bar (name + one-line subtitle) | left panel | main area with three tabs: **Analysis**, **History**, **Activity log**.

## Left panel (top to bottom)
| Control | Behavior | Spec |
|---|---|---|
| Equity textbox | placeholder "e.g. AAPL"; trimmed and upper-cased; inline error when empty or invalid | FR-002 |
| Mode drop-down | "Sequential (vs previous quarter)", "YoY (vs same quarter last year)"; default from config | FR-003 |
| Reasoning model drop-down | installed Ollama models; default pre-selected; empty state when none, Run disabled | FR-004 |
| Embedding model drop-down | configured list; note "first run with this model will be slower" when a new index is needed | FR-005, FR-021 |
| **Run analysis** button | disabled while a run is active or inputs are invalid | FR-008 |
| Token panel | input / output / total for the current run, live | FR-009 |
| Model status | loaded / stopped, VRAM used by the model | FR-010 |
| **Stop model** button | opens a confirmation ("Cancel the running analysis and stop the model?" Confirm / Keep running); on confirm cancels and unloads | FR-010 |
| **Unload from GPU** button | unloads only; disabled during a run or when no model is loaded | FR-019 |
| Hardware panel | GPU name and memory used / total, or "No NVIDIA GPU detected" | FR-020 |

## Analysis tab
Progress (stage name, `done / total`, spinner) while running. After a run: findings list, each with a label chip
(color by type and direction), section, explanation, evidence quote, OLD and NEW text. Abstained items carry an
"Abstained" chip and the reason. **Save as PDF** button on a finished run.

## History tab
Table, newest first: time, ticker, mode, reasoning model, embedding model, status chip, findings, tokens.
Row action **Open** shows the full snapshot in the Analysis layout with **Save as PDF**.
Empty state: "No saved runs yet." Missing details show "not recorded".

## Activity log tab
Live feed of what the app is doing (added at implementation, user request "write the logs for the GUI as
the things run"): the last `activity_lines` log records (IDs and counts only), refreshed every 1-2 s.
The same records go to stderr and to `gui_data/logs/gui-<frontend>.log` (JSON lines, rotated).

## States and messages
| Situation | Message |
|---|---|
| Ollama not reachable | "Model service unavailable. Start Ollama and retry." + Retry |
| Unknown ticker / no filings | "No 10-Q filings found for <TICKER> in this mode." |
| Another run active (other container) | "Another run is in progress." |
| Cancel requested | "Stopping..." then "Run cancelled" |
| Model unloaded | "Model stopped" / "Nothing was running" |
| Any error | friendly text, never a stack trace |

## Theme
One palette from `wcr/gui/theme.py`: navy `#0F2A4A` header, teal `#0D9488` accent, surface `#F4F6F8`,
status chips green / amber / red / grey. Same spacing, radius and font stack in both front ends.
Light theme only (spec Assumptions).

# Data Model: Quarterly Report Explainer GUI

Existing models (`Candidate`, `Assessment`, `FilingRef`) are reused unchanged. New types live in `wcr/gui/`.

## RunRequest (input, not stored on its own)
| Field | Rule |
|---|---|
| ticker | trimmed, upper-cased, 1-10 chars of A-Z, 0-9, `.` or `-`; empty is rejected (FR-002) |
| mode | `"yoy"` or `"sequential"` (FR-003) |
| llm_model | one of the installed Ollama models (FR-004) |
| embed_model | one of the configured embedding models (FR-005) |

## TokenUsage
`input_tokens: int`, `output_tokens: int`; `total = input + output`. `None` for old runs ("not recorded").

## RunView (live state, in memory)
| Field | Notes |
|---|---|
| status | `idle`, `starting`, `fetching`, `embedding`, `assessing`, `stopping`, `completed`, `cancelled`, `failed` |
| run_id | known after the pipeline logs "run started" |
| done / total | items assessed / candidates found (`total` unknown until comparing ends) |
| tokens | `TokenUsage` so far |
| results | `(Candidate, Assessment)` pairs so far |
| error | friendly message when `failed` |

Transitions: `idle -> starting -> fetching -> embedding -> assessing -> completed`; any active state
`-> stopping -> cancelled`; any active state `-> failed`. `completed`, `cancelled` and `failed` return to
`idle` when the next run starts.

## RunSnapshot (stored, immutable): table `run_snapshots` in `gui_data/runs.sqlite`
| Column | Type | Notes |
|---|---|---|
| run_id | TEXT PRIMARY KEY | same id as in `audit.sqlite` |
| started_at / ended_at | TEXT (UTC ISO) | |
| ticker | TEXT | |
| mode | TEXT | `yoy` / `sequential` |
| llm_model | TEXT | model that actually ran |
| embed_model | TEXT | |
| prompt_version | TEXT | from settings |
| new_accession / old_accession | TEXT | read from the audit rows of the run |
| status | TEXT | `completed` or `cancelled` |
| input_tokens / output_tokens | INTEGER | |
| findings | TEXT | JSON list of `{candidate, assessment}` (existing models) |

Triggers block UPDATE and DELETE. A row is written once, at the end of a completed or cancelled run.
The findings hold filing text, but only inside this local database; logs carry IDs and counts only.

## RunListItem (History row)
`run_id, started_at, ticker, mode | None, llm_model, embed_model | None, status, findings_count, tokens | None, source`
where `source` is `snapshot` or `audit` (audit-only runs are older runs with fewer details).

## ModelOption
`name`, `kind` (`llm` / `embed`), `installed: bool`, `loaded: bool` (llm only), `vram_bytes | None`, `is_default: bool`.

## GpuInfo
`gpus: list[{name, memory_used_mib, memory_total_mib}]`; an empty list means "No NVIDIA GPU detected".

## Collections (Qdrant)
`sentences` (default embedding model, existing data) and `sentences__<slug>` for every other model.

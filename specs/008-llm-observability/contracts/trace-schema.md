# Contract: What one run looks like in Langfuse

```text
wcr.run                       (trace; tags: wcr, <TICKER>, <mode>)
│  metadata: ticker, mode, model, prompt_version, run_id*, changes*, abstained*
│
├── wcr.assess                (span; candidate_id, section, flags, attempts)
│   │  output: abstain, change_type, direction, abstain_reason
│   ├── agent run             (pydantic-ai)
│   │   ├── chat qwen2.5:3b   (generation: tokens, latency)      attempt 1
│   │   └── chat qwen2.5:3b   (generation: tokens, latency)      attempt 2 (retry)
│
├── wcr.assess                (rewrite skip: no generation child, abstain_reason=rewrite)
└── ...
```

`*` is set when the run ends.

## Content rules

| Data | Content off (default) | Content on |
|------|-----------------------|------------|
| IDs, section name, flags, labels, counts, tokens, timing | sent | sent |
| Prompt messages (OLD/NEW text), model answer | **not sent** | sent |
| `rationale`, `evidence` | **not sent** | sent |
| Retry message (guardrail feedback) | **not sent** | sent |

## Stability

Span names `wcr.run` and `wcr.assess` and the metadata keys above are the contract. Dashboards and
the bake-off (spec 004) may rely on them. Spans named by pydantic-ai follow pydantic-ai's
own conventions and may change with its version.

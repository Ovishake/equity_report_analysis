# Contract: Tracing settings in `.env`

The settings are read by `wcr/tracing.py` at start-up. They are documented in the existing
`.env.example` (keys appended, no values). `.env` is already git-ignored.

**Where values come from, in order**: variables already set in the process (shell, CI), then `.env`.
`dotenv.load_dotenv()` never overrides a variable that is already set, and `uv run --env-file .env`
behaves the same way.

| Key | Required | Example | Effect |
|-----|----------|---------|--------|
| `LANGFUSE_PUBLIC_KEY` | for tracing | `pk-lf-...` | With the secret key, it turns tracing on |
| `LANGFUSE_SECRET_KEY` | for tracing | `sk-lf-...` | Secret. Never logged |
| `LANGFUSE_BASE_URL` | no | `http://localhost:3000` | The Langfuse server. Defaults to local self-hosted |
| `LANGFUSE_HOST` | no | `http://localhost:3000` | Older name for the same thing. Used only when `LANGFUSE_BASE_URL` is not set |
| `LANGFUSE_TRACING_ENVIRONMENT` | no | `dev` | Environment label on every trace |
| `LANGFUSE_TRACING_ENABLED` | no | `false` | The SDK's own switch. `false` also turns our tracing off (same as `WCR_TRACING=0`) |
| `WCR_TRACING` | no | `0` | Kill switch: `0` or `false` turns tracing off even when the keys are set |
| `WCR_TRACE_CONTENT` | no | `1` | Sends prompt and answer text. Off by default |

### Langfuse SDK variables passed through

The Langfuse SDK (5.2.0) reads these from the environment itself. They work from `.env` with no
code in `wcr/` and are not validated by us: `LANGFUSE_SAMPLE_RATE`, `LANGFUSE_TIMEOUT`,
`LANGFUSE_FLUSH_AT`, `LANGFUSE_FLUSH_INTERVAL`, `LANGFUSE_RELEASE`, `LANGFUSE_DEBUG`.
`LANGFUSE_DEBUG=true` makes the SDK log request details; do not use it with content capture on.

## Guarantees

- No keys present: no tracing calls, no instrumentation, and output identical to `wcr.main`.
- Keys present but the server is unreachable or the keys are bad: one JSON warning on stderr,
  `{"event": "tracing disabled", "reason": "<ExceptionType>"}`. The run continues untraced.
- Secrets are never printed, logged, or sent anywhere except the Langfuse server.

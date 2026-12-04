# Contract: Tracing settings in `.env`

The settings are read by `wcr/tracing.py` at start-up. They are documented in a new
`.env.example` that has the keys and no values. `.env` is already git-ignored.

| Key | Required | Example | Effect |
|-----|----------|---------|--------|
| `LANGFUSE_PUBLIC_KEY` | for tracing | `pk-lf-...` | With the secret key, it turns tracing on |
| `LANGFUSE_SECRET_KEY` | for tracing | `sk-lf-...` | Secret. Never logged |
| `LANGFUSE_BASE_URL` | no | `http://localhost:3000` | The Langfuse server. Defaults to local self-hosted |
| `WCR_TRACING` | no | `0` | Kill switch: `0` or `false` turns tracing off even when the keys are set |
| `WCR_TRACE_CONTENT` | no | `1` | Sends prompt and answer text. Off by default |

## Guarantees

- No keys present: no tracing calls, no instrumentation, and output identical to `wcr.main`.
- Keys present but the server is unreachable or the keys are bad: one JSON warning on stderr,
  `{"event": "tracing disabled", "reason": "<ExceptionType>"}`. The run continues untraced.
- Secrets are never printed, logged, or sent anywhere except the Langfuse server.

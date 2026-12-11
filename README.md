# Signal Lab — AI API Diagnostics & Reliability

An independent support-engineering portfolio project: a local diagnostic dashboard for the OpenAI Responses API. It uses a common asynchronous HTTP transport for simulated and optional live probes, classifies failures, controls retry behavior, and generates sanitized incident evidence. Not affiliated with or endorsed by OpenAI.

## Quick start (Windows PowerShell)

Install Python 3.12, extract this project, open its directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. No account, API key, or credits are needed for simulator mode.

Linux/WSL/macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Docker (simulation by default):

```bash
docker build -t signal-lab .
docker run --rm -p 127.0.0.1:8000:8000 signal-lab
```

Container history is ephemeral unless you mount a writable volume at /app/data.

## Optional live mode

Run only locally on a trusted machine. In PowerShell, set the process environment variables without hardcoding the secret in source or typing it into a committed file:

```powershell
$env:OPENAI_API_KEY = Read-Host "API key" -MaskInput
$env:ENABLE_LIVE = "1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use PowerShell 7+ for MaskInput; alternatively configure the environment through your IDE's secret settings. Select Live OpenAI API and an accessible model identifier. The default model is editable; availability depends on the project's permissions. The fixed test prompt is "Reply with the word OK." Each attempt may incur charges. Live mode is opt-in, with no arbitrary endpoint or prompt input; output tokens are capped at 64 and retries at 3. Do not expose this local demo on a public network: it has no user authentication or multi-user isolation. API keys stay in process environment variables; do not publish them. Stop the server and remove the environment variables after use.

## Architecture

```mermaid
flowchart TD
    UI[Browser dashboard] --> API[FastAPI probe endpoint]
    API --> Engine[Diagnostic engine]
    Engine --> Mock[HTTPX MockTransport]
    Engine --> Live[OpenAI Responses API]
    Mock --> Evidence[Failure classification and retry policy]
    Live --> Evidence
    Evidence --> DB[SQLite sanitized run history]
    DB --> UI
```

The simulator exercises the same HTTP decoding and retry logic as the live transport. It produces synthetic latency and IDs, not real provider performance measurements. A simulated timeout injects an exception rather than waiting for a real socket failure; streaming interruption is represented by a stream missing a terminal completion event.

| Scenario | Expected behavior |
|---|---|
| Healthy | Success, one attempt |
| 401 unauthorized | No retry; inspect credentials |
| 403 forbidden | No retry; inspect permissions |
| 429 transient | First two attempts fail, then recover with two retries |
| 429 insufficient quota | No retry; inspect billing |
| 503 server error | Bounded retries, then fail |
| Timeout | No automatic replay; outcome may be unknown |
| Incomplete SSE | Fail without replay; deltas recorded when available |
| 400 invalid request | No retry; validate payload |

## Reliability design

- Retry only transient rate limits and server failures, with exponential backoff and jitter when Retry-After is absent. Honor numeric or HTTP-date Retry-After; stop if the requested wait exceeds five seconds.
- Distinguish quota exhaustion from transient rate limiting.
- Enforce per-attempt timeout and bounded retries. No blind replay after partial streaming or ambiguous timeout. A retry can create additional billable work; this is not an exactly-once execution guarantee.
- Require a response.completed event for streaming success; a 200 HTTP status alone isn't enough.
- Record attempt latency, request IDs, selected rate limit headers, first-text latency, delta counts, and total probe duration.
- Keep at most 500 historical runs, show latest 100 in summary, export selected incident as JSON. No prompts, API keys, raw response bodies or model text are stored. Export may contain request IDs and model information; review before sharing.
- Time-to-first-text is measured from request start, not from the first generated token at the provider.
- Local host restrictions and origin checks reduce accidental exposure; they are not production-grade auth or network security.

## Tests

```bash
python -m unittest discover -s tests -v
```

The suite checks fault classification, retry bounds, recovery, streaming completion, input validation, history and local API protections. Tests use simulation and never call the public API. GitHub Actions runs the suite on push and pull request.

## API endpoints

- GET /api/config — scenarios and live availability
- POST /api/probe — mode, scenario, model, streaming, retries
- GET /api/runs — recent run summaries
- GET /api/runs/{id} — full diagnostic evidence
- GET /docs — generated OpenAPI interface

## Support-engineering demonstration

See RUNBOOK.md for a reproducible incident walkthrough. To prepare for interviews, explain why quota errors must not be retried, why partial stream failures are distinct from HTTP failures, what evidence request IDs provide, and how you would extend the simulator to actual socket-level fault injection.

## Next iterations

- OpenTelemetry traces and Prometheus/Grafana dashboards; replace the simple SQLite metrics with a real telemetry pipeline.
- Real local mock HTTP server and network fault injection (latency, connection resets, chunked responses).
- Structured outputs and tool-call diagnostics, richer error schema validation.
- Load tests, CI container build, authentication, rate limits and production deployment safeguards.
- Live integration verification with a scoped API key and explicit cost budget.

## References

- https://developers.openai.com/api/reference/overview
- https://developers.openai.com/api/docs/guides/rate-limits
- https://developers.openai.com/api/docs/guides/streaming-responses

The project uses direct HTTP via HTTPX rather than the OpenAI SDK so that transport-level diagnostics and retry decisions remain explicit.

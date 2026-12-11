[![Tests](https://github.com/FelipeGoldbach/Signal-Lab/actions/workflows/tests.yml/badge.svg)](https://github.com/FelipeGoldbach/Signal-Lab/actions/workflows/tests.yml)
# Signal Lab — AI API Diagnostics & Reliability Platform

Signal Lab is a lightweight diagnostic platform for investigating AI API failures, analyzing request behavior, and generating structured technical incident reports.

The application provides a local dashboard for reproducing common API failure scenarios, evaluating retry strategies, monitoring request latency, and collecting diagnostic evidence. It supports simulated API interactions through HTTPX and optional live integration with the OpenAI Responses API.

<img width="1185" height="1109" alt="image" src="https://github.com/user-attachments/assets/ac3a825e-2d0b-4fe6-b12d-84059a52ac55" />


## Motivation

Troubleshooting API integrations can be challenging when failures involve authentication, rate limits, network instability, server errors, or interrupted streaming responses.

Signal Lab provides a controlled environment for reproducing these issues, understanding their behavior, and evaluating appropriate recovery strategies without requiring live API access for every investigation.

The project focuses on practical API reliability, observability, fault isolation, and reproducible technical diagnostics.

## Features

- Interactive web-based diagnostic dashboard
- Simulated HTTP and API failure scenarios
- Automated error classification
- Bounded retries with exponential backoff and jitter
- Rate limit and quota exhaustion differentiation
- Streaming response validation
- Request ID and latency tracking
- Structured diagnostic reports and JSON export
- Persistent diagnostic history using SQLite
- Automated testing and GitHub Actions integration
- Docker support
- Optional live OpenAI API integration

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| HTTP Client | HTTPX |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| Testing | unittest |
| Containerization | Docker |
| CI | GitHub Actions |

## Architecture

```mermaid
flowchart TD
    UI[Browser Dashboard] --> API[FastAPI Backend]
    API --> Engine[Diagnostic Engine]
    Engine --> Mock[HTTPX MockTransport]
    Engine --> Live[OpenAI Responses API]
    Mock --> Evidence[Failure Classification and Retry Policy]
    Live --> Evidence
    Evidence --> DB[SQLite Diagnostic History]
    DB --> UI
```

Both simulated and live requests use a shared diagnostic workflow, allowing failure classification, retry policies, and evidence collection to be evaluated consistently.

## Getting Started

### Prerequisites

- Python 3.12
- Git
- Docker (optional)

### Clone the repository

```bash
git clone https://github.com/FelipeGoldbach/Signal-Lab.git
cd Signal-Lab
```

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Linux / macOS / WSL

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the dashboard at:

http://127.0.0.1:8000

Simulation mode requires no API key, external account, or API credits.

### Docker

```bash
docker build -t signal-lab .
docker run --rm -p 127.0.0.1:8000:8000 signal-lab
```

Container diagnostic history is temporary unless a persistent volume is mounted at `/app/data`.

## Supported Diagnostic Scenarios

| Scenario | Expected Behavior |
|---|---|
| Healthy response | Successful request |
| HTTP 400 — Bad Request | Identify invalid request parameters |
| HTTP 401 — Unauthorized | Identify authentication failure |
| HTTP 403 — Forbidden | Identify permission restrictions |
| HTTP 429 — Rate Limit | Attempt bounded recovery |
| HTTP 429 — Insufficient Quota | Stop retries and identify quota exhaustion |
| HTTP 503 — Service Unavailable | Apply bounded retry policy |
| Request Timeout | Identify timeout without automatic replay |
| Interrupted Streaming | Detect incomplete response without automatic replay |

Simulated scenarios generate synthetic request identifiers and latency measurements. These measurements do not represent actual API provider performance.

## Reliability and Error Handling

Signal Lab implements several defensive request-handling strategies:

- Exponential backoff with jitter for transient failures.
- Support for numeric and HTTP-date `Retry-After` headers.
- Bounded retry attempts and per-attempt request timeouts.
- Separation of transient rate limiting from quota exhaustion.
- Streaming completion verification using terminal response events.
- Prevention of automatic replay after ambiguous timeouts or incomplete streaming responses.
- Collection of request identifiers, response latency, and selected rate limit headers.

Diagnostic results are stored locally without retaining API keys, prompts, raw response bodies, or generated model text.

Retries may result in additional billable requests during live operation. Exactly-once execution is not guaranteed.

## Example Diagnostic Workflow

A transient HTTP 429 failure can be investigated by:

1. Selecting the simulated rate limit scenario.
2. Executing a diagnostic probe.
3. Inspecting the HTTP status codes and retry attempts.
4. Reviewing the failure classification and recovery behavior.
5. Exporting the diagnostic evidence as a JSON report.

This workflow can be compared against an insufficient quota scenario, where retrying the request would not resolve the underlying problem.

Additional reproducible troubleshooting workflows are available in [RUNBOOK.md](RUNBOOK.md).

## Optional Live API Integration

Live mode is disabled by default and must be explicitly enabled.

Using PowerShell 7 or later:

```powershell
$env:OPENAI_API_KEY = Read-Host "API key" -MaskInput
$env:ENABLE_LIVE = "1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Select Live OpenAI API in the dashboard and enter an accessible model identifier.

Live probes use a fixed test prompt, a maximum output token limit of 64, and a maximum of three retries. API usage may incur charges.

Never commit API credentials or expose the application to an untrusted network. The platform is designed for local diagnostic use and does not currently implement production-grade authentication or multi-user isolation.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/config` | Available scenarios and configuration |
| POST | `/api/probe` | Execute a diagnostic probe |
| GET | `/api/runs` | Retrieve recent diagnostic runs |
| GET | `/api/runs/{id}` | Retrieve detailed diagnostic evidence |
| GET | `/docs` | Interactive OpenAPI documentation |

## Testing

Run the automated test suite:

```bash
python -m unittest discover -s tests -v
```

The current suite contains 17 automated tests covering:

- HTTP failure classification
- Authentication and permission errors
- Retry limits and recovery behavior
- Rate limit and quota differentiation
- Streaming completion and interruption
- Input validation
- Diagnostic history
- Local API protections

Tests operate entirely in simulation mode and do not require external API access.

GitHub Actions is configured to execute the test suite on pushes and pull requests.

## Development Roadmap

- [x] Diagnostic engine and failure classification
- [x] API failure simulation
- [x] Retry and recovery policies
- [x] Interactive diagnostic dashboard
- [x] Persistent diagnostic history
- [x] Structured incident report export
- [x] Automated testing
- [ ] Live OpenAI API integration validation
- [ ] Socket-level network fault injection
- [ ] OpenTelemetry integration
- [ ] Prometheus and Grafana monitoring
- [ ] Structured output and tool-call diagnostics
- [ ] Load and performance testing
- [ ] Production deployment safeguards

## Project Status

Signal Lab is under active development. The core diagnostic functionality has been validated through simulated scenarios and automated tests. Live API integration is implemented but has not yet been independently validated against the public API.

The project uses direct HTTP communication through HTTPX rather than the OpenAI SDK to provide explicit control over request handling, transport behavior, and diagnostic instrumentation.

Development incorporates AI-assisted tooling alongside manual testing and iterative validation.

## References

- [OpenAI API Reference](https://developers.openai.com/api/reference/overview)
- [OpenAI Rate Limits](https://developers.openai.com/api/docs/guides/rate-limits)
- [OpenAI Streaming Responses](https://developers.openai.com/api/docs/guides/streaming-responses)

---

Signal Lab is an independent software project and is not affiliated with or endorsed by OpenAI.

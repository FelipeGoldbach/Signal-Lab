# Incident runbook: transient rate limit versus quota exhaustion

## Reproduce
1. Start the application in simulated mode.
2. Select **429 · Transient rate limit**, max retries 2. Run a probe.
3. Observe status codes 429 → 429 → 200, backoff of 200 ms, distinct simulated request IDs, and recovered outcome.
4. Select **429 · Insufficient quota**. Run another probe. Observe one attempt and a recommendation to inspect billing.
5. Export both diagnostic JSON files and compare attempt traces.

## Triage
- Determine scope: one model, project, customer or all requests.
- Collect UTC timestamp, status code, sanitized error category, model, request ID, latency, and available limit headers.
- For real rate limits, check request/token quota, concurrency and retry timing.
- For quota exhaustion, review billing/access with the account owner. Do not retry identical requests.
- If repeated 5xx persist, check official service status and escalate with request IDs. Never send credentials or sensitive prompt contents.

## Streaming incident
Select **Interrupted streaming response**. The response has HTTP 200 and text deltas, but no terminal completion event. The correct classification is incomplete stream, not success. Investigate the client and network path; avoid automatic replay of partially delivered output.

## Acceptance criteria
- Transient rate limit recovers with bounded retries.
- Quota, authentication, timeout and partial stream failures are not blindly replayed.
- Evidence remains sanitized and clearly marked simulated.
- The dashboard distinguishes live and synthetic metrics.

## Limitations
This is a controlled lab, not evidence of a real provider incident. Run live probes separately with a scoped API key, and record actual results before claiming live integration validation.

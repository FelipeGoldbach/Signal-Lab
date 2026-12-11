"""Transport-independent diagnostics. Never retain prompts, keys, or response text."""
import asyncio
import json
import random
import time
import uuid
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import math
import httpx

SCENARIOS = {
    "healthy": "Successful request",
    "auth": "401 · Invalid credentials",
    "permission": "403 · Access denied",
    "rate_limit": "429 · Transient rate limit",
    "quota": "429 · Insufficient quota",
    "server": "503 · Service unavailable",
    "timeout": "Read timeout",
    "stream_break": "Interrupted streaming response",
    "bad_request": "400 · Invalid request",
}
GUIDANCE = {
    "success": ("Request completed", "No corrective action required."),
    "auth": ("Authentication failure", "Verify the API key and project configuration; do not retry unchanged credentials."),
    "permission": ("Access denied", "Verify project permissions and model access."),
    "rate_limit": ("Rate limit", "Reduce request concurrency; inspect rate-limit headers and honor Retry-After."),
    "quota": ("Quota exhausted", "Check billing and project usage limits; retries will not restore quota."),
    "server": ("Upstream service error", "Check provider status, retry with bounded backoff, and escalate persistent failures."),
    "timeout": ("Request timed out", "Check network path, request complexity and timeout settings; outcome may be unknown."),
    "connection": ("Connection failure", "Check DNS, TLS, proxy and connectivity; never disable certificate verification."),
    "stream_break": ("Incomplete stream", "Inspect stream completion events and network stability. Avoid automatic replay of partial output."),
    "bad_request": ("Invalid request", "Validate the request body, model identifier and endpoint."),
    "unknown": ("Unexpected response", "Review status and request ID; escalate with sanitized evidence."),
}
RETRYABLE = {"rate_limit", "server"}
SAFE_HEADERS = ("x-request-id", "retry-after", "x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens", "openai-processing-ms")

def classify(status, code=""):
    if 200 <= status < 300: return "success"
    if status == 401: return "auth"
    if status == 403: return "permission"
    if status == 429: return "quota" if code == "insufficient_quota" else "rate_limit"
    if status >= 500: return "server"
    if status in (400, 404, 422): return "bad_request"
    return "unknown"

async def read_stream(response, started):
    """Require terminal completion; count deltas without retaining model output."""
    first = None
    count = 0
    completed = False
    event_lines = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            event_lines.append(line[5:].lstrip())
        elif not line and event_lines:
            data = "\n".join(event_lines)
            event_lines.clear()
            if data == "[DONE]": continue
            try: event = json.loads(data)
            except ValueError: return False, count, first
            kind = event.get("type")
            if kind == "response.output_text.delta":
                if first is None: first = round((time.perf_counter()-started)*1000)
                count += 1
            elif kind == "response.completed": completed = True
            elif kind in ("response.failed", "response.incomplete", "error"):
                return False, count, first
    return completed, count, first

async def attempt(client, payload, streaming):
    start = time.perf_counter()
    row = {"status": None, "headers": {}, "category": "unknown", "deltas": 0, "ttft_ms": None}
    try:
        async with client.stream("POST", "/v1/responses", json=payload) as response:
            row["status"] = response.status_code
            row["headers"] = {k: response.headers[k] for k in SAFE_HEADERS if k in response.headers}
            if response.is_success:
                if streaming:
                    row["category"] = "stream_break"
                    complete, row["deltas"], ttft = await read_stream(response, start)
                    row["ttft_ms"] = ttft 
                    row["category"] = "success" if complete else "stream_break"
                else:
                    try:
                        body = json.loads(await response.aread())
                        row["category"] = "success" if body.get("status") == "completed" else "unknown"
                    except (ValueError, AttributeError): row["category"] = "unknown"
            else:
                try: code = json.loads(await response.aread()).get("error", {}).get("code", "")
                except (ValueError, AttributeError, TypeError): code = ""
                row["category"] = classify(response.status_code, code)
    except httpx.TimeoutException:
        if row["category"] != "stream_break": row["category"] = "timeout"
    except httpx.TransportError:
        if row["category"] != "stream_break": row["category"] = "connection"
    row["latency_ms"] = round((time.perf_counter()-start)*1000)
    return row

def simulator(scenario):
    calls = 0
    async def handler(request):
        nonlocal calls
        calls += 1
        payload = json.loads(request.content)
        await asyncio.sleep(.08)
        headers = {"x-request-id": "sim_" + uuid.uuid4().hex[:12]}
        if scenario == "timeout": raise httpx.ReadTimeout("simulated timeout", request=request)
        if scenario in ("auth", "permission", "quota", "bad_request", "server") or (scenario == "rate_limit" and calls < 3):
            status = {"auth":401,"permission":403,"quota":429,"bad_request":400,"server":503,"rate_limit":429}[scenario]
            if scenario == "rate_limit":
                headers.update({"retry-after":"0.2","x-ratelimit-remaining-requests":"0"})
            return httpx.Response(status, headers=headers, json={"error":{"code":"insufficient_quota" if scenario=="quota" else scenario}})
        if payload.get("stream"):
            events = [{"type":"response.output_text.delta","delta":"Diagnostic"},
                      {"type":"response.output_text.delta","delta":" check"}]
            if scenario != "stream_break": events.append({"type":"response.completed"})
            return httpx.Response(200, headers=headers, text="".join("data: "+json.dumps(e)+"\n\n" for e in events))
        return httpx.Response(200, headers=headers, json={"status":"completed","output":[]})
    return httpx.MockTransport(handler)

def retry_delay(row, index):
    # Respect numeric Retry-After; if too long, stop rather than retry early.
    value = row["headers"].get("retry-after", "")
    try:
        delay = float(value)
    except ValueError:
        try:
            delay = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            delay = .3 * (2 ** index) + random.uniform(0,.1)
    return max(0, delay) if math.isfinite(delay) else 6

async def run(client, *, mode, scenario, model, streaming, retries=2, sleeper=asyncio.sleep):
    start = time.perf_counter()
    attempts = []
    payload = {"model":model,"input":"Reply with the word OK.","max_output_tokens":64,"store":False,"stream":streaming}
    for i in range(retries+1):
        try:
            async with asyncio.timeout(25):
                row = await attempt(client,payload,streaming)
        except TimeoutError:
            row = {"status":None,"headers":{},"category":"timeout","deltas":0,"ttft_ms":None,"latency_ms":25000}
        row["attempt"] = i+1
        attempts.append(row)
        if row["category"] not in RETRYABLE or i == retries: break
        delay = retry_delay(row,i)
        if delay > 5: break
        row["backoff_ms"] = round(delay*1000)
        await sleeper(delay)
    last = attempts[-1]
    title, action = GUIDANCE[last["category"]]
    return {"id":uuid.uuid4().hex[:12],"timestamp":datetime.now(timezone.utc).isoformat(),
            "mode":mode,"scenario":scenario if mode=="simulated" else "live",
            "model":model,"streaming":streaming,"category":last["category"],
            "title":title,"recommendation":action,"attempts":attempts,
            "duration_ms":round((time.perf_counter()-start)*1000),
            "recovered":len(attempts)>1 and last["category"]=="success"}

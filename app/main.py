import os
import sqlite3
import json
from pathlib import Path
from typing import Literal
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from contextlib import closing
from pydantic import BaseModel, Field
from .diagnostics import SCENARIOS, run, simulator

app = FastAPI(title="Signal Lab — AI API Diagnostics", version="0.1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", "[::1]"])
DB = Path(os.getenv("DIAGNOSTICS_DB", "data/runs.sqlite3"))
ROOT = Path(__file__).parent

class Probe(BaseModel):
    mode: Literal["simulated","live"] = "simulated"
    scenario: str = "healthy"
    model: str = Field(default="gpt-4.1-mini", min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9._:-]+$")
    streaming: bool = False
    retries: int = Field(default=2, ge=0, le=3)

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB)
    conn.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, timestamp TEXT, body TEXT)")
    return conn

@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")

@app.get("/api/config")
def config():
    return {"scenarios":SCENARIOS,"live_enabled":bool(os.getenv("OPENAI_API_KEY")) and os.getenv("ENABLE_LIVE")=="1"}

@app.post("/api/probe")
async def probe(p: Probe, request: Request):
    # Local-only, reject cross-origin browser probes. No CORS is enabled.
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Cross-origin probes are not permitted")
    if p.scenario not in SCENARIOS: raise HTTPException(400,"Unknown scenario")
    if p.mode == "live":
        if not config()["live_enabled"]: raise HTTPException(403,"Live mode is disabled. Configure ENABLE_LIVE and OPENAI_API_KEY locally.")
        # Explicit live probe, fixed endpoint and bounded output; no user content sent.
        client = httpx.AsyncClient(base_url="https://api.openai.com",headers={"Authorization":"Bearer "+os.environ["OPENAI_API_KEY"]},timeout=15,follow_redirects=False)
    else:
        client = httpx.AsyncClient(base_url="https://simulator.invalid",transport=simulator(p.scenario),timeout=5)
    async with client:
        result = await run(client,mode=p.mode,scenario=p.scenario,model=p.model,streaming=p.streaming or (p.mode=="simulated" and p.scenario=="stream_break"),retries=p.retries)
    with closing(connect()) as conn, conn:
        conn.execute("INSERT INTO runs VALUES (?,?,?)",(result["id"],result["timestamp"],json.dumps(result)))
        conn.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY timestamp DESC LIMIT 500)")
    return result

@app.get("/api/runs")
def history():
    with closing(connect()) as conn, conn:
        return [json.loads(row[0]) for row in conn.execute("SELECT body FROM runs ORDER BY timestamp DESC LIMIT 100")]

@app.get("/api/runs/{run_id}")
def detail(run_id: str):
    with closing(connect()) as conn, conn:
        row = conn.execute("SELECT body FROM runs WHERE id=?",(run_id,)).fetchone()
    if not row: raise HTTPException(404,"Run not found")
    return json.loads(row[0])

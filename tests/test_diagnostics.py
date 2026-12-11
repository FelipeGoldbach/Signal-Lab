import asyncio
import unittest
import tempfile
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from app.diagnostics import run, simulator, classify
from app import main

class DiagnosticTests(unittest.IsolatedAsyncioTestCase):
    async def probe(self, scenario, stream=False, retries=2):
        async with httpx.AsyncClient(base_url="https://simulator.invalid",transport=simulator(scenario)) as client:
            return await run(client,mode="simulated",scenario=scenario,model="test",streaming=stream,retries=retries,sleeper=lambda _: asyncio.sleep(0))
    async def test_healthy(self):
        r=await self.probe("healthy")
        self.assertEqual(r["category"],"success")
        self.assertEqual(len(r["attempts"]),1)
    async def test_auth_no_retry(self):
        r=await self.probe("auth")
        self.assertEqual(r["category"],"auth")
        self.assertEqual(len(r["attempts"]),1)
    async def test_quota_no_retry(self):
        r=await self.probe("quota")
        self.assertEqual(r["category"],"quota")
        self.assertEqual(len(r["attempts"]),1)
    async def test_rate_limit_recovery(self):
        r=await self.probe("rate_limit")
        self.assertTrue(r["recovered"])
        self.assertEqual([x["status"] for x in r["attempts"]],[429,429,200])
        self.assertEqual(r["attempts"][0]["backoff_ms"],200)
    async def test_server_bounded_retries(self):
        r=await self.probe("server")
        self.assertEqual(len(r["attempts"]),3)
        self.assertEqual(r["category"],"server")
    async def test_timeout_no_replay(self):
        r=await self.probe("timeout")
        self.assertEqual(r["category"],"timeout")
        self.assertEqual(len(r["attempts"]),1)
    async def test_stream_success(self):
        r=await self.probe("healthy",True)
        self.assertEqual(r["category"],"success")
        self.assertEqual(r["attempts"][0]["deltas"],2)
        self.assertIsNotNone(r["attempts"][0]["ttft_ms"])
    async def test_stream_incomplete(self):
        r=await self.probe("stream_break",True)
        self.assertEqual(r["category"],"stream_break")
        self.assertEqual(len(r["attempts"]),1)
    async def test_bad_request(self):
        self.assertEqual((await self.probe("bad_request"))["category"],"bad_request")
    async def test_permission(self):
        self.assertEqual((await self.probe("permission"))["category"],"permission")
    async def test_no_retry_budget(self):
        self.assertEqual((await self.probe("rate_limit",retries=0))["category"],"rate_limit")

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.original=main.DB
        main.DB=Path(self.temp.name)/"test.sqlite"
        self.client=TestClient(main.app)
    def tearDown(self):
        self.client.close()
        main.DB=self.original
        self.temp.cleanup()
    def test_probe_and_history(self):
        response=self.client.post("/api/probe",json={"scenario":"healthy"})
        self.assertEqual(response.status_code,200)
        r=response.json()
        self.assertEqual(self.client.get("/api/runs").json()[0]["id"],r["id"])
        self.assertEqual(self.client.get("/api/runs/"+r["id"]).json(),r)
    def test_invalid_input(self):
        self.assertEqual(self.client.post("/api/probe",json={"retries":99}).status_code,422)
        self.assertEqual(self.client.post("/api/probe",json={"scenario":"fake"}).status_code,400)
    def test_dashboard(self):
        self.assertEqual(self.client.get("/").status_code,200)

class PolicyTests(unittest.TestCase):
    def test_retry_after_long_wait(self):
        from app.diagnostics import retry_delay
        self.assertEqual(retry_delay({"headers":{"retry-after":"60"}},0),60)
    def test_live_disabled(self):
        from unittest.mock import patch
        with patch.dict("os.environ",{"ENABLE_LIVE":"0"}):
            with TestClient(main.app) as client:
                self.assertEqual(client.post("/api/probe",json={"mode":"live"}).status_code,403)
    def test_cross_origin(self):
        with TestClient(main.app) as client:
            self.assertEqual(client.post("/api/probe",json={},headers={"origin":"https://other.invalid"}).status_code,403)

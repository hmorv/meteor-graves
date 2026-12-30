"""Bounded read-only telemetry and opt-in HTTP endpoint tests."""
import contextlib
import datetime as dt
import importlib.util
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import live_telemetry as lt
from serve_reports import ReportServer

STAMP = "2026-12-23T23:52:26Z"
NOW = dt.datetime.fromisoformat("2026-12-23T23:52:30+00:00")


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "data"
        self.out = self.root / "telemetry"
        self.out.mkdir()
        self.session = self.data / "20261223T205849Z_e618b0"
        self.session.mkdir(parents=True)
        self.meta = self.session / "session.json"
        self.log = self.session / "health.jsonl"
        self.meta.write_text(json.dumps({"simulation": False, "version": "1.2.0-dev",
                                        "utc_created": "2026-12-23T20:58:49Z", "private": "do not export"}))
        self.archive = dict(type="archive", utc=STAMP, frames=500, events=56, gaps=0,
                            controller_reported_lost_samples=0, internal_discarded_samples=0,
                            unknown_loss_events=0, processing_realtime_ratio=.1628,
                            write_duration_s=.517, queue=dict(depth=0, peak_depth=2, capacity=512,
                                                              pending_samples=0, peak_pending_samples=4096),
                            private="do not export")
        self.log.write_bytes((json.dumps(self.archive)+"\n").encode())
        self.before = {p: p.read_bytes() for p in (self.meta, self.log)}

    def mock_probes(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(lt, "process_status", return_value={"active_state":"active", "main_pid":42, "restarts":0}))
        stack.enter_context(patch.object(lt, "hardware", return_value={"temperature_c":37.4,"filesystem_free_gib":86.94}))
        return stack

    def test_published_sample_preserves_sources_and_whitelists_fields(self):
        self.mock_probes()
        response = lt.publish(self.data,self.out)
        raw = (self.out/"live-status.json").read_bytes()
        self.assertEqual(json.loads(raw), response)
        self.assertNotIn(b"do not export",raw)
        self.assertEqual(response["service"]["restarts"],0)
        session = response["recorded_session"]
        self.assertEqual(session["archive"]["events"],56)
        self.assertEqual(session["iq_queue"]["peak_depth"],2)
        self.assertEqual(session["last_archive_utc"],STAMP)
        self.assertEqual({p:p.read_bytes() for p in self.before},self.before)
        self.assertFalse(any(p.name != "live-status.json" for p in self.out.iterdir()))

    def test_bounded_tail_and_partial_last_record(self):
        self.log.write_bytes(b"x"*(lt.TAIL_BYTES*2)+b"\n"+self.before[self.log]+b'{"utc":')
        records, invalid=lt.read_health_tail(self.log)
        self.assertEqual(records,[self.archive])
        self.assertEqual(invalid,0)
        result,warnings=lt.latest_session(self.data)
        self.assertEqual(result["last_health_utc"],STAMP)
        self.assertFalse(warnings)

    def test_missing_values_are_unknown_and_latest_record_separate(self):
        self.archive.pop("gaps")
        self.archive.pop("queue")
        self.log.write_text(json.dumps(self.archive)+"\n"+json.dumps({"utc":"2026-12-23T23:52:29Z","type":"event_archive"})+"\n")
        result,_=lt.latest_session(self.data)
        self.assertIsNone(result["archive"]["gaps"])
        self.assertIsNone(result["iq_queue"])
        self.assertEqual(result["last_health_type"],"event_archive")
        self.assertEqual(result["last_archive_utc"],STAMP)

    def test_invalid_complete_line_warning(self):
        self.log.write_bytes(self.before[self.log]+b'{"bad":true}\n')
        result,warnings=lt.latest_session(self.data)
        self.assertEqual(result["last_archive_utc"],STAMP)
        self.assertTrue(warnings)

    def test_latest_new_session_without_health_does_not_fall_back(self):
        newest=self.data/"20261223T235300Z_111111"
        newest.mkdir()
        (newest/"session.json").write_bytes(self.meta.read_bytes())
        result,warnings=lt.latest_session(self.data)
        self.assertEqual(result["session_id"],newest.name)
        self.assertIsNone(result["last_health_utc"])
        self.assertTrue(warnings)

    def test_simulation_and_linked_session_excluded(self):
        (self.data/"20261224T000000Z_111111_SIM").mkdir()
        result,_=lt.latest_session(self.data)
        self.assertEqual(result["session_id"], self.session.name)
        with patch.object(Path,"is_symlink",autospec=True,side_effect=lambda p:p==self.session):
            result,_=lt.latest_session(self.data)
        self.assertIsNone(result)

    def test_unavailable_probes_unknown(self):
        with patch.object(lt,"command",return_value=None):
            service=lt.process_status()
            hardware=lt.hardware(self.data)
        self.assertTrue(all(v is None for v in service.values()))
        self.assertIsNone(hardware["temperature_c"])
        self.assertIsNone(hardware["throttled_hex"])

    def test_probe_parse_and_timeout(self):
        with patch.object(lt,"command",return_value="ActiveState=active\nSubState=running\nMainPID=42\nNRestarts=0"):
            self.assertEqual(lt.process_status(),dict(active_state="active",sub_state="running",main_pid=42,restarts=0))
        with patch.object(lt,"command",side_effect=["temp=37.4'C","throttled=0x0"]):
            self.assertEqual(lt.hardware(self.data)["throttled_hex"],"0x0")
        with patch.object(lt.subprocess,"run",side_effect=lt.subprocess.TimeoutExpired("test",3)):
            self.assertIsNone(lt.command("systemctl"))

    def test_output_isolation_and_atomic_failure(self):
        self.mock_probes()
        with self.assertRaises(ValueError):lt.publish(self.data,self.data)
        with self.assertRaises(ValueError):lt.publish(self.data,self.root)
        lt.publish(self.data,self.out)
        path=self.out/"live-status.json"
        old=path.read_bytes()
        with patch("report_assets.os.replace",side_effect=OSError("failure")):
            with self.assertRaises(OSError):lt.publish(self.data,self.out)
        self.assertEqual(path.read_bytes(),old)
        self.assertEqual(list(self.out.iterdir()),[path])

    def request(self,server,path,method="GET"):
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            try:
                conn.request(method,path)
                response=conn.getresponse()
                return response.status,response.getheader("Cache-Control"),response.read()
            finally:conn.close()
        finally:server.shutdown();thread.join()

    def test_http_opt_in_and_no_raw_access(self):
        self.mock_probes()
        lt.publish(self.data,self.out)
        root=self.root/"reports"
        root.mkdir()
        path=self.out/"live-status.json"
        with ReportServer(("127.0.0.1",0),root) as server:
            self.assertEqual(self.request(server,"/live-status.json")[0],404)
        with ReportServer(("127.0.0.1",0),root,path) as server:
            code,cache,body=self.request(server,"/live-status.json")
            self.assertEqual((code,cache),(200,"no-store"))
            self.assertEqual(json.loads(body)["schema_version"],1)
            self.assertEqual(self.request(server,"/live-status.json","HEAD")[2],b"")
            self.assertIn(b"Station monitor",self.request(server,"/live.html")[2])
            self.assertEqual(self.request(server,"/session.json")[0],404)
            self.assertEqual(self.request(server,"/health.jsonl")[0],404)
            self.assertEqual(self.request(server,"/../telemetry/live-status.json")[0],404)
            path.write_bytes(b"{}")
            self.assertEqual(self.request(server,"/live-status.json")[0],404)
            path.write_bytes(b"x"*(16*1024+1))
            self.assertEqual(self.request(server,"/live-status.json")[0],404)

    @unittest.skipUnless(importlib.util.find_spec("playwright"), "optional Playwright is not installed")
    def test_browser_recent_stale_and_unavailable(self):
        from playwright.sync_api import sync_playwright
        self.mock_probes()
        lt.publish(self.data,self.out)
        root=self.root/"reports"
        root.mkdir()
        path=self.out/"live-status.json"
        with ReportServer(("127.0.0.1",0),root,path) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with sync_playwright() as pw:
                    try:
                        browser=pw.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"))
                    except Exception as error:
                        self.skipTest(f"Optional Chromium unavailable: {error}")
                    try:
                        page=browser.new_page(viewport={"width":390,"height":844})
                        url=f"http://127.0.0.1:{server.server_port}/live.html"
                        # Ensure the sample is recent according to the browser clock.
                        sample=json.loads(path.read_bytes())
                        sample["sample_utc"]=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(seconds=2)).isoformat()
                        path.write_text(json.dumps(sample))
                        page.goto(url)
                        page.get_by_text("Sample recent",exact=True).wait_for()
                        self.assertIn("56",page.locator("#archive").inner_text())
                        self.assertIn("512",page.locator("#queue").inner_text())
                        self.assertEqual(page.evaluate("document.documentElement.scrollWidth"),390)
                        sample["sample_utc"]="2000-01-01T00:00:00Z"
                        path.write_text(json.dumps(sample))
                        page.reload()
                        page.get_by_text("Sample stale — values are not current",exact=True).wait_for()
                        path.unlink()
                        page.reload()
                        page.get_by_text("Telemetry unavailable",exact=True).wait_for()
                        self.assertNotIn("56",page.locator("#archive").inner_text())
                    finally:browser.close()
            finally:server.shutdown();thread.join()

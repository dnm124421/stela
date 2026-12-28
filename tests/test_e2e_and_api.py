"""End-to-end Phase 1 tests: Windows UIA helper, real app launch/verify, FastAPI auth & E-Stop."""

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from stela.api.server import create_app
from stela.config import load_config
from stela.cortex.engine import StelaEngine


class TestEndToEndFoundation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = load_config()
        self.cfg.data_root = Path(self._tmp.name)
        self.cfg.paths.data_dir = "data"
        self.cfg.paths.db_path = "data/e2e.db"
        self.cfg.data_folder.mkdir(parents=True, exist_ok=True)
        self.engine = StelaEngine(self.cfg)

    def tearDown(self) -> None:
        self.engine.control.emergency_abort_spawned()
        self.engine.close()
        self._tmp.cleanup()

    def test_windows_uia_helper_and_real_e2e_command(self) -> None:
        if os.name == "nt":
            self.assertTrue(self.engine.uia.available)
            ping = self.engine.uia.ping()
            self.assertTrue(ping.get("ok"), f"UIA ping failed: {ping}")
            monitors = self.engine.uia.monitors()
            self.assertTrue(monitors.get("ok"))
            self.assertGreaterEqual(len(monitors.get("monitors", [])), 1)

            # Real E2E command: remember -> daily plan -> open notepad (verified) -> audit
            r_mem = self.engine.execute_command("remember: main_editor = DaVinci Resolve")
            self.assertTrue(r_mem["ok"])

            r_brief = self.engine.execute_command("what should i do today")
            self.assertTrue(r_brief["ok"])
            self.assertIn("visual_card", r_brief["output"])

            r_open = self.engine.execute_command("open notepad")
            self.assertTrue(r_open["ok"], f"open notepad failed: {r_open}")
            self.assertEqual(r_open["task"]["state"], "SUCCEEDED")
            self.assertIn("spawned_pid", r_open["output"])

            audit = self.engine.audit.recent(limit=10)
            self.assertGreaterEqual(len(audit), 3)

    def test_fastapi_local_ipc_auth_and_endpoints(self) -> None:
        app, token = create_app(engine=self.engine, ipc_token="test-ipc-local-token")
        client = TestClient(app)

        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/v1/status").status_code, 401)
        self.assertEqual(client.get("/v1/telemetry").status_code, 401)
        self.assertEqual(
            client.get("/v1/status", headers={"Authorization": "Bearer wrong"}).status_code,
            401,
        )

        headers = {"Authorization": f"Bearer {token}"}
        st = client.get("/v1/status", headers=headers)
        self.assertEqual(st.status_code, 200)
        self.assertTrue(st.json()["ok"])

        tel = client.get("/v1/telemetry", headers=headers)
        self.assertEqual(tel.status_code, 200)
        tel_data = tel.json()
        self.assertIn("system", tel_data)
        self.assertGreaterEqual(len(tel_data["system"]["cores"]), 1)

        upd = client.post("/v1/settings", json={"quiet_mode": True}, headers=headers)
        self.assertEqual(upd.status_code, 200)
        self.assertTrue(upd.json()["telemetry"]["settings"]["quiet_mode"])

        cmd = client.post("/v1/command", json={"command": "remember: editor = DaVinci"}, headers=headers)
        self.assertEqual(cmd.status_code, 200)
        self.assertTrue(cmd.json()["ok"])

        exp = client.get("/v1/memory/export", headers=headers)
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(len(exp.json()["records"]), 1)

        estop = client.post("/v1/emergency-stop", headers=headers)
        self.assertEqual(estop.status_code, 200)
        self.assertTrue(estop.json()["output"]["emergency_stop"])


if __name__ == "__main__":
    unittest.main()

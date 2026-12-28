"""AT-06 Routing & INR 0 budget guard + §30 Awakening eye mode isolation tests."""

import tempfile
import unittest
from pathlib import Path

from stela.config import load_config
from stela.contracts import AutonomyMode, RoutePath
from stela.cortex.engine import StelaEngine


class TestRouterBudgetAndAwakening(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = load_config()
        self.cfg.paths.data_dir = str(Path(self._tmp.name) / "data")
        self.cfg.paths.db_path = str(Path(self._tmp.name) / "data" / "rt.db")
        self.cfg.data_folder.mkdir(parents=True, exist_ok=True)
        self.engine = StelaEngine(self.cfg)

    def tearDown(self) -> None:
        self.engine.close()
        self._tmp.cleanup()

    def test_fast_vs_deep_routing_and_zero_cost_guard(self) -> None:
        fast = self.engine.router.classify("status")
        self.assertEqual(fast.route, RoutePath.FAST)

        deep = self.engine.router.classify("Analyze sponsorship profitability for next month")
        self.assertEqual(deep.route, RoutePath.DEEP)

        ok, msg = self.engine.router.check_and_record_provider_budget(
            correlation_id="cor_b1",
            provider="gemini",
            model="gemini-live-1",
            estimated_cost_inr=25.0,
        )
        self.assertFalse(ok)
        self.assertIn("Budget exhausted/blocked", msg)
        self.assertEqual(self.engine.store.total_spend_inr(), 0.0)

        res = self.engine.execute_command("Research best tech experiment ideas for YouTube")
        self.assertTrue(res["ok"])
        self.assertEqual(res["route"], "DEEP_PATH")
        self.assertTrue(res["output"]["degraded"])

    def test_awakening_modes_never_escalate_permissions(self) -> None:
        before_autonomy = self.engine.config.modes.autonomy
        r1 = self.engine.execute_command("Stela, awaken")
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["output"]["mode"], "nova")
        self.assertFalse(r1["output"]["grants_permissions"])

        r2 = self.engine.execute_command("Stela, awaken volt")
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["output"]["mode"], "volt")

        r3 = self.engine.execute_command("Stela, next eye")
        self.assertTrue(r3["ok"])
        self.assertEqual(r3["output"]["mode"], "eclipse")

        r_bad = self.engine.execute_command("Stela, awaken sharingan99")
        self.assertFalse(r_bad["ok"])

        r_rest = self.engine.execute_command("Stela, rest")
        self.assertTrue(r_rest["ok"])
        self.assertEqual(r_rest["output"]["mode"], "normal")
        self.assertEqual(self.engine.config.modes.autonomy, AutonomyMode(before_autonomy))


if __name__ == "__main__":
    unittest.main()

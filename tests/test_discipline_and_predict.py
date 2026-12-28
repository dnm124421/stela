"""AT-09 & AT-10 Discipline Protocol and RiskPredictor verification tests."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from stela.config import load_config
from stela.contracts import ConfirmationStatus, DisciplineMode, MemoryRecord
from stela.discipline.engine import DisciplineEngine
from stela.memory.store import StelaStore
from stela.predict.risk import RiskPredictor


class TestDisciplineAndPredict(unittest.TestCase):
    def test_discipline_focus_and_protections(self) -> None:
        cfg = load_config()
        cfg.owner.timezone = "UTC"
        cfg.owner.personal_time_start = "12:00"
        cfg.owner.personal_time_end = "12:45"
        cfg.owner.work_preparation_time = "08:50"
        cfg.owner.work_start = "09:00"
        cfg.owner.focus_review_time = "09:10"
        cfg.modes.discipline = DisciplineMode.AUTHORIZED_ENFORCEMENT
        disc = DisciplineEngine(cfg)
        tz = ZoneInfo("UTC")

        t_focus = datetime(2026, 6, 15, 9, 10, tzinfo=tz)
        # During work session with urgent work + distraction -> reversible intervention allowed
        res_enforce = disc.evaluate_focus(
            now=t_focus,
            foreground_title="YouTube Shorts - Funny Clips",
            foreground_process="chrome.exe",
            urgent_work_pending=True,
            recording_active_override=False,
        )
        self.assertEqual(res_enforce["action"], "reversible_intervention")
        self.assertTrue(res_enforce["reversible"])

        # Legitimate research -> no intervention
        res_research = disc.evaluate_focus(
            now=t_focus,
            foreground_title="GPU Architecture Benchmarks - YouTube",
            foreground_process="chrome.exe",
            urgent_work_pending=True,
            research_context_active=True,
            recording_active_override=False,
        )
        self.assertEqual(res_research["action"], "none")

        # Personal break window (12:30) -> protected
        t_break = datetime(2026, 6, 15, 12, 30, tzinfo=tz)
        res_personal = disc.evaluate_focus(
            now=t_break,
            foreground_title="Netflix",
            foreground_process="chrome.exe",
            urgent_work_pending=True,
            recording_active_override=False,
        )
        self.assertEqual(res_personal["action"], "none")
        self.assertEqual(res_personal["reason"], "personal_time_protected")

        # Recording active -> protected
        res_rec = disc.evaluate_focus(
            now=t_focus,
            foreground_title="YouTube Shorts",
            foreground_process="chrome.exe",
            urgent_work_pending=True,
            recording_active_override=True,
        )
        self.assertEqual(res_rec["action"], "defer")

        # Disabled -> no intervention
        cfg.modes.discipline = DisciplineMode.DISABLED
        res_disabled = disc.evaluate_focus(
            now=t_focus,
            foreground_title="YouTube Shorts",
            foreground_process="chrome.exe",
            urgent_work_pending=True,
            recording_active_override=False,
        )
        self.assertEqual(res_disabled["action"], "none")

    def test_risk_predictor_detects_overdue_and_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_config()
            store = StelaStore(Path(tmp) / "pred.db")
            try:
                now = cfg.owner_now()
                past_due = (now - timedelta(days=1)).date().isoformat()
                same_due = (now + timedelta(days=2)).date().isoformat()

                store.save_memory(
                    MemoryRecord(
                        kind="deliverable",
                        subject_key="deliv_1",
                        title="Sponsor Rough Cut",
                        content="Send rough cut to Acme",
                        source="contract",
                        confirmation_status=ConfirmationStatus.CONFIRMED,
                        metadata={"due_date": past_due, "status": "open"},
                    )
                )
                store.save_memory(
                    MemoryRecord(
                        kind="sponsor",
                        subject_key="sp_1",
                        title="Acme Brand Thread",
                        content="Awaiting reply on integration slot",
                        source="gmail",
                        confirmation_status=ConfirmationStatus.EXTRACTED_SUGGESTION,
                        metadata={"due_date": same_due, "status": "open", "pending_reply": True},
                    )
                )
                store.save_memory(
                    MemoryRecord(
                        kind="video",
                        subject_key="vid_2",
                        title="Local AI Benchmark Video",
                        content="Scheduled upload",
                        source="planner",
                        confirmation_status=ConfirmationStatus.CONFIRMED,
                        metadata={"due_date": same_due, "status": "open"},
                    )
                )

                risks = RiskPredictor(cfg, store).analyze(now=now, min_disk_gb=0.1)
                kinds = {r["kind"] for r in risks}
                self.assertIn("overdue_deliverable", kinds)
                self.assertIn("sponsor_pending_reply", kinds)
                self.assertIn("schedule_conflict", kinds)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()

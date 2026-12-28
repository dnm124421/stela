"""AT-08 Memory continuity tests: persistence across restart, contradictions, corrections, export, delete."""

import tempfile
import unittest
from pathlib import Path

from stela.contracts import ConfirmationStatus, MemoryRecord
from stela.memory.store import StelaStore


class TestMemoryContinuity(unittest.TestCase):
    def test_save_restart_contradict_correct_export_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "memory.db"
            store = StelaStore(db_path)

            # Entity linking: Sponsor -> Video -> Deliverable
            store.upsert_entity("sponsor_acme", "sponsor", "Acme Hardware")
            store.upsert_entity("video_alpha", "video", "Project Alpha Deep Dive")
            store.link_entities("sponsor_acme", "video_alpha", "sponsors_video")
            graph = store.get_entity_graph("sponsor_acme")
            self.assertIsNotNone(graph)
            assert graph is not None
            self.assertEqual(len(graph["links"]), 1)

            # Save confirmed decision
            rec1 = MemoryRecord(
                kind="decision",
                subject_key="upload_day",
                title="Upload Cadence",
                content="Publish weekly on Wednesday at 18:00 UTC",
                source="owner_setup",
                confirmation_status=ConfirmationStatus.CONFIRMED,
            )
            res1 = store.save_memory(rec1)
            self.assertEqual(res1["contradictions"], [])
            store.close()

            # Simulate restart by opening fresh StelaStore instance
            store2 = StelaStore(db_path)
            try:
                hits = store2.search_memory("Publish weekly")
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0].record_id, rec1.record_id)

                # Conflicting extracted suggestion must surface contradiction rather than silently overwriting
                rec_conflict = MemoryRecord(
                    kind="decision",
                    subject_key="upload_day",
                    title="Upload Cadence",
                    content="Publish monthly on Sunday",
                    source="email_extraction",
                    confirmation_status=ConfirmationStatus.EXTRACTED_SUGGESTION,
                )
                res_conflict = store2.save_memory(rec_conflict)
                self.assertEqual(len(res_conflict["contradictions"]), 1)

                # Explicit correction supersedes active records
                corr = store2.correct_memory(
                    subject_key="upload_day",
                    new_content="Publish every Friday at 17:00 UTC",
                    reason="Schedule cadence update",
                )
                new_rec = corr["new_record"]
                self.assertEqual(len(corr["superseded_ids"]), 2)

                active_hits = store2.search_memory("Publish")
                self.assertEqual([h.record_id for h in active_hits], [new_rec.record_id])

                history_hits = store2.search_memory("Publish", include_history=True)
                self.assertEqual(len(history_hits), 3)

                inspected = store2.inspect_memory(new_rec.record_id)
                self.assertIsNotNone(inspected)
                assert inspected is not None
                self.assertGreaterEqual(len(inspected["corrections"]), 1)

                exported = store2.export_memory()
                self.assertEqual(len(exported["records"]), 3)
                self.assertEqual(len(exported["entities"]), 2)

                self.assertTrue(store2.delete_memory(new_rec.record_id))
                self.assertEqual(store2.search_memory("17:00 UTC"), [])
            finally:
                store2.close()


if __name__ == "__main__":
    unittest.main()

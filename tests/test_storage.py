import tempfile
import unittest
from pathlib import Path

from nese.storage import SQLiteStore


class SQLiteStoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = Path(self.tempdir.name) / "nese.sqlite3"
        self.store = SQLiteStore(self.database)

    def tearDown(self):
        self.tempdir.cleanup()

    @staticmethod
    def scenario():
        return {"name": "storage test", "hours": [{"label": "h1", "load_mw": 12}]}

    @staticmethod
    def result():
        return {"summary": {"demand_mwh": 12, "reliability_pct": 100}, "hours": []}

    def test_scenarios_persist_across_store_instances(self):
        saved = self.store.save_scenario("Peak", "Stored sample", self.scenario())
        reopened = SQLiteStore(self.database)
        loaded = reopened.get_scenario(saved["id"])
        self.assertEqual(loaded["scenario"]["hours"][0]["load_mw"], 12)
        self.assertEqual(reopened.list_scenarios("stored")[0]["id"], saved["id"])

    def test_updates_and_deletes_scenario_without_deleting_runs(self):
        saved = self.store.save_scenario("Base", "", self.scenario())
        run = self.store.create_run("Base", self.scenario(), self.result(), saved["id"])
        self.store.update_scenario(saved["id"], "Updated", "Revision", self.scenario())
        self.store.delete_scenario(saved["id"])
        retained = self.store.get_run(run["id"])
        self.assertIsNotNone(retained)
        self.assertIsNone(retained["scenario_id"])
        self.assertEqual([e["event_type"] for e in self.store.list_audit_events(10)][0],
                         "scenario.deleted")

    def test_backup_is_openable_and_contains_records(self):
        saved = self.store.save_scenario("Backup source", "", self.scenario())
        destination = Path(self.tempdir.name) / "backups" / "snapshot.sqlite3"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("replace previous snapshot", encoding="utf-8")
        self.assertEqual(self.store.backup(destination), destination.resolve())
        copied = SQLiteStore(destination)
        self.assertEqual(copied.get_scenario(saved["id"])["name"], "Backup source")
        self.assertEqual(copied.health()["schema_version"], 1)

    def test_backup_cannot_replace_active_database(self):
        with self.assertRaisesRegex(ValueError, "differ"):
            self.store.backup(self.database)

    def test_health_exposes_schema_version(self):
        self.assertEqual(self.store.health()["schema_version"], 1)


if __name__ == "__main__":
    unittest.main()

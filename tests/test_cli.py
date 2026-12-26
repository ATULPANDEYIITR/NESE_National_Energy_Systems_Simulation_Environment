import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from nese.cli import main


class CliTests(unittest.TestCase):
    def test_validate_command(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scenario.json"
            path.write_text(
                json.dumps({"name": "cli test", "hours": [{"load_mw": 5}]}),
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(["validate", str(path)])
            self.assertEqual(code, 0)
            self.assertIn("Valid scenario: cli test", stdout.getvalue())

    def test_invalid_json_returns_error_code(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.json"
            path.write_text("{broken", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = main(["validate", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("invalid JSON", stderr.getvalue())

    def test_backup_command_creates_reopenable_database(self):
        from nese.storage import SQLiteStore

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "source.sqlite3"
            backup = Path(directory) / "backups" / "copy.sqlite3"
            SQLiteStore(database)
            code = main([
                "backup",
                "--database", str(database),
                "--output", str(backup),
            ])
            self.assertEqual(code, 0)
            self.assertTrue(backup.is_file())
            self.assertEqual(SQLiteStore(backup).health()["schema_version"], 1)

    def test_backup_command_refuses_missing_database(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "typo.sqlite3"
            backup = Path(directory) / "backups" / "empty.sqlite3"
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = main([
                    "backup",
                    "--database", str(database),
                    "--output", str(backup),
                ])
            self.assertEqual(code, 2)
            self.assertIn("database file not found", stderr.getvalue())
            self.assertFalse(database.exists())
            self.assertFalse(backup.exists())

    def test_validate_rejects_non_standard_json_constants(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nonstandard.json"
            path.write_text('{"hours":[{"load_mw":NaN}]}', encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = main(["validate", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("Non-standard JSON constant", stderr.getvalue())

    def test_demo_summary_includes_operational_diagnostics(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["demo"])
        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("Peak demand", output)
        self.assertIn("Peak unmet demand", output)
        self.assertIn("Hours with unmet load", output)
        self.assertIn("Grid share of served load", output)
        self.assertIn("Renewable curtailment rate", output)

    def test_demo_json_output(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["demo", "--format", "json"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["summary"]["intervals"], 24)

    def test_demo_csv_output_contains_every_interval(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["demo", "--format", "csv"])
        self.assertEqual(code, 0)
        rows = list(csv.DictReader(io.StringIO(stdout.getvalue())))
        self.assertEqual(len(rows), 24)
        self.assertEqual(rows[0]["label"], "00:00")


if __name__ == "__main__":
    unittest.main()

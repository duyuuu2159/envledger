from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from envledger.cli import run
from envledger.core import markdown_diff_report


class MarkdownCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.baseline = self.root / "baseline.json"
        self.current = self.root / "current.json"
        self.baseline_snapshot = {
            "schema": 1,
            "privacy": {"mode": "strict"},
            "fingerprint": "old",
            "x": "before|value\nsecond line",
        }
        self.current_snapshot = dict(self.baseline_snapshot, fingerprint="new", x="after")
        self.baseline.write_text(json.dumps(self.baseline_snapshot), encoding="utf-8")
        self.current.write_text(json.dumps(self.current_snapshot), encoding="utf-8")

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = run(list(map(str, args)))
        return status, stdout.getvalue(), stderr.getvalue()

    def test_diff_markdown_reports_drift_and_escapes_table_cells(self):
        status, stdout, stderr = self.invoke("diff", self.baseline, self.current, "--markdown")
        self.assertEqual((status, stderr), (1, ""))
        self.assertIn("**drift detected**", stdout)
        self.assertIn("| Field | Change | Baseline | Current |", stdout)
        self.assertIn(r"before\|value<br>second line", stdout)

    def test_matching_diff_markdown_reports_no_changes(self):
        self.current.write_text(self.baseline.read_text(encoding="utf-8"), encoding="utf-8")
        status, stdout, stderr = self.invoke("diff", self.baseline, self.current, "--markdown")
        self.assertEqual((status, stderr), (0, ""))
        self.assertIn("**compatible**", stdout)
        self.assertIn("No fingerprint-relevant fields differ.", stdout)

    def test_doctor_markdown_keeps_out_file_as_json(self):
        report = self.root / "report.json"
        with patch("envledger.cli.capture", return_value=self.current_snapshot):
            status, stdout, stderr = self.invoke("doctor", self.baseline, "--markdown", "--out", report)
        self.assertEqual((status, stderr), (1, ""))
        self.assertTrue(stdout.startswith("# EnvLedger environment comparison\n"))
        self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["change_count"], 1)

    def test_doctor_rejects_conflicting_output_formats(self):
        with self.assertRaises(SystemExit) as raised:
            self.invoke("doctor", self.baseline, "--json", "--markdown")
        self.assertEqual(raised.exception.code, 2)

    def test_markdown_escapes_html_and_distinguishes_missing_from_null(self):
        report = markdown_diff_report({
            "compatible": False,
            "changes": [{"path": "env<&|>", "kind": "added", "current": None}],
        })
        self.assertIn(r"env&lt;&amp;\|&gt;", report)
        self.assertIn("| added | — | null |", report)


if __name__ == "__main__":
    unittest.main()

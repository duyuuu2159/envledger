"""Snapshot fingerprints and report files must survive everyday failures."""
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from envledger.cli import run
from envledger.core import LedgerError, capture, load_snapshot


class IntegrityTests(unittest.TestCase):
    def test_fingerprint_does_not_depend_on_free_bytes(self):
        with patch("envledger.core._tool_specs", return_value=[]), patch(
            "envledger.core._disk_snapshot",
            side_effect=[[{"total_bytes": total, "free_bytes": free}]
                         for total, free in [(100, 12), (100, 23), (200, 23)]],
        ):
            left, right, bigger = [capture(privacy="strict") for _ in range(3)]
        self.assertNotEqual(left["disk"], right["disk"])
        self.assertEqual(left["fingerprint"], right["fingerprint"])
        self.assertNotEqual(right["fingerprint"], bigger["fingerprint"])

    def test_bad_snapshot_data_is_a_domain_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            for raw in (b"\xff", b'{"schema":true}', b'{"schema":1.0}', b'[]'):
                path.write_bytes(raw)
                with self.subTest(raw=raw), self.assertRaises(LedgerError):
                    load_snapshot(path)

    def test_report_failure_leaves_previous_report_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, report = Path(tmp) / "input.json", Path(tmp) / "report.json"
            source.write_text(json.dumps({"schema": 1}), encoding="utf-8")
            report.write_bytes(b"previous report")
            err = io.StringIO()
            with patch("envledger.cli.os.replace", side_effect=PermissionError("locked")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(err):
                code = run(["diff", str(source), str(source), "--out", str(report)])
            self.assertEqual(code, 2)
            self.assertIn("locked", err.getvalue())
            self.assertEqual(report.read_bytes(), b"previous report")
            self.assertEqual(set(Path(tmp).iterdir()), {source, report})

    def test_relative_command_arguments_are_also_redacted(self):
        with patch("envledger.core._tool_specs", return_value=[
            ("node", ["my-local-dir/bin/node", "--version"]),
        ]):
            snapshot = capture(privacy="strict",
                               runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "v2.1", ""))
        self.assertNotIn("my-local-dir", json.dumps(snapshot))
        self.assertEqual(snapshot["tools"][0]["version"], "2.1")

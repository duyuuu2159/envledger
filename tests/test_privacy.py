"""Regression tests for data crossing the snapshot and CLI boundaries."""
from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from envledger.cli import run
from envledger.core import capture, markdown_report


class SnapshotPrivacyTests(unittest.TestCase):
    def _capture(self, specs, runner, privacy="strict"):
        with (
            patch("envledger.core._tool_specs", return_value=specs),
            patch.dict(os.environ, {"PATH": os.pathsep.join(command[0] for _, command in specs)}),
        ):
            return capture(privacy=privacy, runner=runner)

    def test_strict_hides_install_paths_and_uses_version_allowlist(self):
        cases = [
            ("pip", r"C:\Users\Hidden Person\Python\python.exe",
             r"pip 25.3 from C:\Users\Hidden Person\site-packages\pip (python 3.14)", "25.3"),
            ("python", "C:/Users/Hidden Person/python.exe",
             "Python 3.14.0rc1 C:/Users/Hidden Person/python.exe", "3.14.0rc1"),
            ("git", r"\\private-server\home\Hidden Person\git.exe",
             r"git version 2.50.1.windows.1 \\private-server\home\Hidden Person", "2.50.1.windows.1"),
            ("node", "//private-server/share/Hidden Person/node.exe",
             "v22.10.0 //private-server/share/Hidden Person", "22.10.0"),
            ("npm", r"\\?\D:\Hidden Person\npm.cmd",
             "10.1.2 private-banner", "10.1.2"),
            ("uv", r"D:\Hidden Person\uv.exe",
             "uv 0.5.3 (private-banner 2024-11-22)", "0.5.3"),
        ]
        specs = [(name, [exe, "--version"]) for name, exe, _, _ in cases]
        banners = {exe: banner for _, exe, banner, _ in cases}

        def runner(command, **kwargs):
            return subprocess.CompletedProcess(command, 0, banners[command[0]], "")

        snapshot = self._capture(specs, runner)
        tools = {tool["name"]: tool for tool in snapshot["tools"]}
        for name, _, _, expected in cases:
            with self.subTest(tool=name):
                self.assertEqual(tools[name]["version"], expected)
                self.assertRegex(tools[name]["command"][0], r"^<path:[0-9a-f]{16}>$")
                self.assertEqual(tools[name]["command"][1:], ["--version"])
        for output in (json.dumps(snapshot), markdown_report(snapshot)):
            self.assertNotRegex(output, r"(?i)[a-z]:[\\/]|hidden person|private-server|private-banner|site-packages")

    def test_strict_does_not_guess_versions_from_unrecognized_text(self):
        for banner in ("private-banner 1.2.3", "2.3.4-private-banner", r"C:\Users\Hidden Person\3.4.5"):
            with self.subTest(banner=banner):
                runner = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, banner, "")
                tool = self._capture([("uv", ["uv", "--version"])], runner)["tools"][0]
                self.assertIsNone(tool["version"])
                self.assertTrue(tool["available"])

    def test_strict_hides_tool_stderr_os_errors_and_timeout_lookalikes(self):
        def runner(command, **kwargs):
            if command[0] == "git":
                raise PermissionError(r"C:\Users\Hidden Person\git.exe")
            if command[0] == "uv":
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            if command[0] == "npm":
                raise FileNotFoundError()
            return subprocess.CompletedProcess(
                command, 17, "", "timeout after 3s\n//private-server/share/Hidden Person",
            )

        specs = [(name, [name, "--version"]) for name in ("npm", "node", "uv", "git")]
        snapshot = self._capture(specs, runner)
        tools = {tool["name"]: tool for tool in snapshot["tools"]}
        self.assertEqual(tools["node"]["exit_code"], 17)
        self.assertEqual(tools["node"]["error"], "command failed")
        self.assertEqual(tools["git"]["error"], "command failed")
        self.assertEqual(tools["uv"]["error"], "timeout after 3s")
        self.assertEqual(tools["npm"]["error"], "not found")
        self.assertNotRegex(json.dumps(snapshot), r"Hidden Person|private-server")

    def test_default_keeps_tool_diagnostics(self):
        def runner(command, **kwargs):
            return subprocess.CompletedProcess(command, 1, "", "executable unavailable")

        snapshot = self._capture([("uv", ["uv", "--version"])], runner, privacy="default")
        self.assertEqual(snapshot["tools"][0]["error"], "executable unavailable")


class CliPrivacyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.first = self.root / "Hidden Person baseline.json"
        self.second = self.root / "current.json"
        self.snapshot = {"schema": 1, "privacy": {"mode": "strict"}, "fingerprint": "a"}
        self.first.write_text(json.dumps(self.snapshot), encoding="utf-8")
        self.second.write_text(json.dumps(dict(self.snapshot, x=2)), encoding="utf-8")

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = run(list(map(str, args)))
        return status, stdout.getvalue(), stderr.getvalue()

    def test_doctor_inherits_privacy_and_redacts_baseline_in_stdout_and_file(self):
        output = self.root / "reports" / "doctor.json"
        with patch("envledger.cli.capture", return_value=self.snapshot) as mocked:
            status, stdout, stderr = self.invoke("doctor", self.first, "--out", output)
        mocked.assert_called_once_with(privacy="strict")
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8")), result)
        self.assertRegex(result["baseline"], r"^<path:[0-9a-f]{16}>$")
        self.assertNotIn("Hidden Person", stdout)

    def test_doctor_markdown_stdout_keeps_json_report_file(self):
        output = self.root / "reports" / "doctor.json"
        with patch("envledger.cli.capture", return_value=self.snapshot):
            status, stdout, stderr = self.invoke("doctor", self.first, "--markdown", "--out", output)
        self.assertEqual((status, stderr), (0, ""))
        self.assertIn("# EnvLedger drift report", stdout)
        self.assertNotIn("Hidden Person", stdout)
        self.assertTrue(json.loads(output.read_text(encoding="utf-8"))["compatible"])

    def test_doctor_explicit_override_takes_priority_and_reports_drift(self):
        current = dict(self.snapshot, privacy={"mode": "default"})
        with patch("envledger.cli.capture", return_value=current) as mocked:
            status, stdout, stderr = self.invoke("doctor", self.first, "--privacy", "default")
        mocked.assert_called_once_with(privacy="default")
        self.assertEqual((status, stderr), (1, ""))
        self.assertEqual(json.loads(stdout)["changes"][0]["path"], "privacy.mode")

    def test_doctor_rejects_malformed_privacy_before_capture(self):
        for privacy in (None, [], {"mode": ["strict"]}, {"mode": "unknown"}):
            with self.subTest(privacy=privacy), patch("envledger.cli.capture") as mocked:
                self.first.write_text(json.dumps(dict(self.snapshot, privacy=privacy)), encoding="utf-8")
                status, stdout, stderr = self.invoke("doctor", self.first)
                self.assertEqual((status, stdout), (2, ""))
                self.assertIn("privacy mode", stderr)
                mocked.assert_not_called()

    def check_rejected_output(self, *args):
        originals = {path: path.read_bytes() for path in (self.first, self.second)}
        with patch("envledger.cli.capture") as mocked:
            status, stdout, stderr = self.invoke(*args)
        self.assertEqual((status, stdout), (2, ""))
        self.assertIn("--out", stderr)
        mocked.assert_not_called()
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

    def test_diff_and_doctor_cannot_overwrite_any_input(self):
        for output in (self.first, self.second):
            with self.subTest(output=output.name):
                self.check_rejected_output("diff", self.first, self.second, "--out", output)
        self.check_rejected_output("doctor", self.first, "--out", self.first)

    def test_hardlink_alias_cannot_overwrite_an_input(self):
        alias = self.root / "alias.json"
        try:
            alias.hardlink_to(self.first)
        except OSError as exc:
            self.skipTest(f"hard links unavailable: {exc}")
        self.check_rejected_output("diff", self.first, self.second, "--out", alias)
        self.check_rejected_output("doctor", self.first, "--out", alias)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from envledger.core import capture, canonical_json, diff_snapshots, markdown_diff_report, run_command
from envledger.cli import run

class FakeRunner:
    def __call__(self, command, **kwargs):
        name = str(command[-1])
        if command[0] == 'missing':
            raise FileNotFoundError()
        if command[0] == 'slow':
            raise subprocess.TimeoutExpired(command, kwargs['timeout'])
        return subprocess.CompletedProcess(command, 0, 'tool 1.2.3\n', '')

class CoreTests(unittest.TestCase):
    def test_timeout_and_missing_are_data(self):
        self.assertEqual(run_command('missing',['missing'],runner=FakeRunner()).error,'not found')
        self.assertIn('timeout', run_command('slow',['slow'],runner=FakeRunner()).error)
    def test_canonical_is_key_order_stable(self):
        self.assertEqual(canonical_json({'b':1,'a':2}), canonical_json({'a':2,'b':1}))
    def test_diff_exit_shape(self):
        a={'schema':1,'x':1}; b={'schema':1,'x':2}
        result=diff_snapshots(a,b)
        self.assertFalse(result['compatible']); self.assertEqual(result['change_count'],1)
        self.assertTrue(diff_snapshots({'schema':1,'fingerprint':'a','generated_utc':'1','x':1}, {'schema':1,'fingerprint':'b','generated_utc':'2','x':1})['compatible'])
    def test_capture_does_not_collect_values(self):
        with mock.patch.dict('os.environ', {'MY_TOKEN':'secret-value','PATH': 'C:\\A;C:\\A'}, clear=False):
            snap=capture(privacy='strict',runner=FakeRunner())
        self.assertNotIn('secret-value', json.dumps(snap))
        self.assertNotRegex(json.dumps(snap), r'[A-Z]:\\\\')
        self.assertIn('<redacted>', snap['path']['environment_names'])
        self.assertEqual(len(snap['path']['entries']),1)
    def test_markdown_diff_report_escapes_code_span_delimiters(self):
        baseline = {'schema': 1, 'label|`': 'old`value'}
        current = {'schema': 1, 'label|`': 'new\nvalue'}
        result = diff_snapshots(baseline, current)
        report = markdown_diff_report(result)
        self.assertIn('# EnvLedger drift report', report)
        self.assertIn('Baseline: ``"old`value"``', report)
        self.assertIn('Current: `"new\\nvalue"`', report)

    def test_markdown_diff_report_describes_clean_snapshots(self):
        report = markdown_diff_report(diff_snapshots({'schema': 1, 'x': 1}, {'schema': 1, 'x': 1}))
        self.assertIn('- Compatible: yes', report)
        self.assertIn('No snapshot differences found.', report)

    def test_cli_diff_markdown_keeps_drift_exit_code_and_json_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline = root / 'a.json'
            current = root / 'b.json'
            report = root / 'report.json'
            baseline.write_text(json.dumps({'schema': 1, 'x': 1}), encoding='utf-8')
            current.write_text(json.dumps({'schema': 1, 'x': 2}), encoding='utf-8')
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                status = run([
                    'diff', str(baseline), str(current), '--markdown', '--out', str(report)
                ])
            self.assertEqual(status, 1)
            self.assertIn('### Changed: `"x"`', stdout.getvalue())
            self.assertEqual(json.loads(report.read_text(encoding='utf-8'))['change_count'], 1)

            current.write_text(json.dumps({'schema': 1, 'x': 1}), encoding='utf-8')
            clean_stdout = io.StringIO()
            with redirect_stdout(clean_stdout):
                clean_status = run(['diff', str(baseline), str(current), '--markdown'])
            self.assertEqual(clean_status, 0)
            self.assertIn('No snapshot differences found.', clean_stdout.getvalue())

if __name__=='__main__': unittest.main()

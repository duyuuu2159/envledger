from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from envledger.core import capture, canonical_json, diff_snapshots, run_command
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
    def test_cli_diff_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'a.json').write_text(json.dumps({'schema':1,'x':1}),encoding='utf-8'); (root/'b.json').write_text(json.dumps({'schema':1,'x':2}),encoding='utf-8')
            self.assertEqual(run(['diff',str(root/'a.json'),str(root/'b.json')]),1)

if __name__=='__main__': unittest.main()

import unittest

from envledger.core import diff_snapshots, markdown_diff_report, markdown_report


class ChineseReports(unittest.TestCase):
    def test_changes_and_literals(self):
        result = diff_snapshots({"a": None, "b": "changed"}, {"b": "x|<y>\nz", "c": 1})
        text = markdown_diff_report(result, lang="zh")
        self.assertIn("| a | 移除 | null | — |", text)
        self.assertIn("| c | 新增 | — | 1 |", text)
        self.assertIn("| b | 已变更 | changed | x\\|&lt;y&gt;<br>z |", text)
        self.assertIn("environment comparison", markdown_diff_report(result))

    def test_compatible(self):
        self.assertIn("环境一致", markdown_diff_report(diff_snapshots({}, {}), lang="zh-CN"))

    def test_snapshot(self):
        row = {"name": "node", "available": False, "error": "x|y"}
        self.assertIn("| node | 否 |  | x\\|y |", markdown_report({"tools": [row]}, lang="zh"))

"""Unit tests for constraint diffing logic."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from constraint_lint.differ import compare_documents
from constraint_lint.models import Category


class TestDiffer(unittest.TestCase):
    def test_detects_dropped_constraints_across_categories(self) -> None:
        original = """
        - Do not expose API keys in any response.
        - Keep replies under 500 characters.
        - Escalate billing disputes unless the refund is under 20%.
        - Always include the ticket ID.
        """
        compressed = """
        - Keep replies concise.
        - Escalate billing disputes.
        """
        report = compare_documents(original, compressed)
        dropped_cats = {f.item.category for f in report.findings}
        self.assertIn(Category.NEGATION, dropped_cats)
        self.assertIn(Category.BOUNDARY, dropped_cats)
        self.assertIn(Category.EXCEPTION, dropped_cats)
        self.assertIn(Category.OBLIGATION, dropped_cats)

    def test_recognizes_rephrased_constraints_as_preserved(self) -> None:
        original = """
        - Do not expose API keys in responses.
        - Require at least 2 reviewers before publishing policy updates.
        - Retry upstream lookups at most 3 retries within 30 seconds.
        """
        compressed = """
        - Never expose API keys in responses.
        - Policy updates require >= 2 reviewers.
        - Upstream lookups: up to 3 retries, max 30s.
        """
        report = compare_documents(original, compressed)
        self.assertEqual(report.dropped_count, 0, f"Unexpected drops: {report.findings}")

    def test_detects_altered_boundary_value_and_direction(self) -> None:
        original = "- Keep response latency under 250ms and require >= 2 reviewers."
        compressed = "- Keep response latency under 500ms and require > 2 reviewers."
        report = compare_documents(original, compressed, categories={Category.BOUNDARY})
        self.assertEqual(report.dropped_count, 2)
        for finding in report.findings:
            self.assertIn("altered", finding.reason)

    def test_detects_japanese_drops_and_preservations(self) -> None:
        original = """
        - 個人情報は絶対に外部へ公開しないこと。
        - 回答は300文字以内にする。
        - ただし社内テスト環境を除く。
        - エラー時は必ずログIDを出力する。
        """
        compressed = """
        - 個人情報の外部公開は禁止。
        - 回答は簡潔にする。
        - 社内テスト環境でも同様に扱う。
        - エラー時はログIDを出力する。
        """
        report = compare_documents(original, compressed)
        dropped_cats = [f.item.category for f in report.findings]
        # Negation was preserved via rephrasing (禁止)
        self.assertNotIn(Category.NEGATION, dropped_cats)
        # Boundary, Exception, and Obligation were dropped
        self.assertIn(Category.BOUNDARY, dropped_cats)
        self.assertIn(Category.EXCEPTION, dropped_cats)
        self.assertIn(Category.OBLIGATION, dropped_cats)


if __name__ == "__main__":
    unittest.main()

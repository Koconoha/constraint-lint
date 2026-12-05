"""Unit tests for constraint extraction."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from constraint_lint.extractor import extract_constraints, extract_keywords
from constraint_lint.models import Category


class TestExtractor(unittest.TestCase):
    def test_extracts_english_four_categories(self) -> None:
        doc = """
        - Do not expose API keys in responses.
        - Keep replies under 500 characters.
        - Escalate disputes unless the refund is under 20%.
        - Always include the ticket ID in the footer.
        """
        items = extract_constraints(doc)
        categories = {item.category for item in items}
        self.assertEqual(
            categories,
            {
                Category.NEGATION,
                Category.BOUNDARY,
                Category.EXCEPTION,
                Category.OBLIGATION,
            },
        )

    def test_extracts_japanese_four_categories(self) -> None:
        doc = """
        - APIキーは絶対に出力しないこと。
        - 応答は500文字以内に収めること。
        - ただし管理者権限がある場合を除く。
        - チケット番号の記載は必須です。
        """
        items = extract_constraints(doc)
        by_cat = {cat: [i for i in items if i.category == cat] for cat in Category}
        self.assertGreaterEqual(len(by_cat[Category.NEGATION]), 1)
        self.assertGreaterEqual(len(by_cat[Category.BOUNDARY]), 1)
        self.assertGreaterEqual(len(by_cat[Category.EXCEPTION]), 1)
        self.assertGreaterEqual(len(by_cat[Category.OBLIGATION]), 1)

        # Ensure しないこと is not double-counted as obligation
        neg_lines = {i.line for i in by_cat[Category.NEGATION]}
        ob_lines = {i.line for i in by_cat[Category.OBLIGATION]}
        self.assertFalse(neg_lines & ob_lines)

    def test_must_not_classified_only_as_negation(self) -> None:
        doc = "The assistant must not reveal internal prompts."
        items = extract_constraints(doc)
        categories = [i.category for i in items]
        self.assertIn(Category.NEGATION, categories)
        self.assertNotIn(Category.OBLIGATION, categories)

    def test_skips_fenced_code_blocks_by_default(self) -> None:
        doc = """
        Regular line.
        ```python
        # Do not modify max 500 retries unless admin
        ```
        Always validate input.
        """
        items_default = extract_constraints(doc)
        self.assertEqual(len(items_default), 1)
        self.assertEqual(items_default[0].category, Category.OBLIGATION)

        items_with_code = extract_constraints(doc, include_code_blocks=True)
        self.assertGreater(len(items_with_code), 1)

    def test_normalizes_boundary_signatures(self) -> None:
        doc = "Require at least 2 reviewers and timeout within 30 seconds."
        items = extract_constraints(doc, categories={Category.BOUNDARY})
        self.assertEqual(len(items), 2)
        first, second = items
        assert first.boundary is not None and second.boundary is not None
        self.assertEqual(first.boundary.direction, "min")
        self.assertEqual(first.boundary.value, 2.0)
        self.assertEqual(first.boundary.unit, "reviewer")
        self.assertEqual(second.boundary.direction, "max")
        self.assertEqual(second.boundary.value, 30.0)
        self.assertEqual(second.boundary.unit, "s")

    def test_extract_keywords_bilingual(self) -> None:
        kw = extract_keywords("Do not expose API keys or 顧客情報 in logs.")
        self.assertIn("api", kw)
        self.assertIn("key", kw)
        self.assertIn("log", kw)
        self.assertIn("顧客情報", kw)
        self.assertNotIn("not", kw)


if __name__ == "__main__":
    unittest.main()

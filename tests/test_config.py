"""Unit tests for TOML configuration loading, ignore_patterns, and custom_patterns."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from constraint_lint.cli import main
from constraint_lint.config import load_config
from constraint_lint.differ import compare_documents
from constraint_lint.models import Category


class TestConfig(unittest.TestCase):
    def test_load_constraint_lint_toml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / ".constraint-lint.toml"
            cfg_path.write_text(
                """
categories = ["negation", "boundary", "custom"]
threshold = 0.6
include_code_blocks = true
ignore_patterns = ["demo placeholder", "^Note:"]

[[custom_patterns]]
name = "compliance"
pattern = "GDPR|SOC2"
""".strip(),
                encoding="utf-8",
            )
            cfg = load_config(cfg_path)
            self.assertEqual(
                cfg.categories, {Category.NEGATION, Category.BOUNDARY, Category.CUSTOM}
            )
            self.assertAlmostEqual(cfg.threshold, 0.6)
            self.assertTrue(cfg.include_code_blocks)
            self.assertEqual(cfg.ignore_patterns, ("demo placeholder", "^Note:"))
            self.assertEqual(len(cfg.custom_patterns), 1)
            self.assertEqual(cfg.custom_patterns[0].name, "compliance")

    def test_load_pyproject_toml_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pyproj = Path(tmp) / "pyproject.toml"
            pyproj.write_text(
                """
[tool.constraint-lint]
threshold = 0.55
ignore_patterns = ["internal draft"]
""".strip(),
                encoding="utf-8",
            )
            cfg = load_config(pyproj)
            self.assertAlmostEqual(cfg.threshold, 0.55)
            self.assertEqual(cfg.ignore_patterns, ("internal draft",))

    def test_ignore_patterns_and_custom_patterns_in_compare(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / ".constraint-lint.toml"
            cfg_path.write_text(
                """
ignore_patterns = ["legacy placeholder"]

[[custom_patterns]]
name = "compliance-tag"
pattern = "GDPR|SOC2"
""".strip(),
                encoding="utf-8",
            )
            cfg = load_config(cfg_path)
            original = """
            - Never remove the legacy placeholder banner.
            - All exports must comply with GDPR requirements.
            - Keep replies under 500 characters.
            """
            compressed = """
            - Keep replies under 500 characters.
            """
            report = compare_documents(
                original,
                compressed,
                ignore_patterns=cfg.ignore_patterns,
                custom_patterns=cfg.custom_patterns,
            )
            snippets = [f.item.snippet for f in report.findings]
            cats = [f.item.category for f in report.findings]
            self.assertFalse(any("legacy placeholder" in s for s in snippets))
            self.assertIn(Category.CUSTOM, cats)
            self.assertTrue(any("[compliance-tag] GDPR" in s for s in snippets))

    def test_cli_with_explicit_config_and_cli_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = tmp_dir / ".constraint-lint.toml"
            cfg_path.write_text(
                """
categories = ["negation"]
ignore_patterns = ["API keys"]
""".strip(),
                encoding="utf-8",
            )
            orig = tmp_dir / "orig.md"
            comp = tmp_dir / "comp.md"
            orig.write_text(
                "- Do not expose API keys.\n- Keep replies under 500 characters.\n",
                encoding="utf-8",
            )
            comp.write_text("- Keep replies concise.\n", encoding="utf-8")

            # Config limits to negation and ignores API keys -> 0 drops
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [str(orig), str(comp), "--config", str(cfg_path), "--format", "json"]
                )
            self.assertEqual(code, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["dropped_count"], 0)

            # CLI --categories overrides config -> boundary drop detected
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                code2 = main(
                    [
                        str(orig),
                        str(comp),
                        "--config",
                        str(cfg_path),
                        "--categories",
                        "boundary",
                        "--format",
                        "json",
                    ]
                )
            self.assertEqual(code2, 0)
            data2 = json.loads(buf2.getvalue())
            self.assertEqual(data2["dropped_count"], 1)


if __name__ == "__main__":
    unittest.main()

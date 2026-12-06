"""Tests for structured prompt linting: identifiers, locked lines, bullets-only, and sections."""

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
from constraint_lint.differ import compare_documents
from constraint_lint.models import Category


class TestStructuredLinting(unittest.TestCase):
    def test_detects_dropped_technical_identifiers(self) -> None:
        original = """
        - Run `pytest` with `--strict-markers` before committing.
        - Never print `OPENAI_API_KEY` or read `config/secrets.yaml`.
        """
        compressed = """
        - Run tests before committing.
        - Never print `OPENAI_API_KEY`.
        """
        report = compare_documents(
            original, compressed, categories={Category.IDENTIFIER}
        )
        dropped_triggers = {f.item.trigger for f in report.findings}
        self.assertIn("--strict-markers", dropped_triggers)
        self.assertIn("config/secrets.yaml", dropped_triggers)
        self.assertNotIn("OPENAI_API_KEY", dropped_triggers)

    def test_detects_dropped_flags_inside_multiword_backtick_commands(self) -> None:
        original = """
        - Always run `pytest --strict-markers` before opening a PR.
        - Never run `git push --force` against `main`.
        """
        compressed = """
        - Run `pytest` before opening a PR.
        - Never run `git push --force` on `main`.
        """
        report = compare_documents(
            original, compressed, categories={Category.IDENTIFIER}
        )
        dropped_triggers = {f.item.trigger for f in report.findings}
        self.assertIn("--strict-markers", dropped_triggers)
        self.assertNotIn("--force", dropped_triggers)

    def test_locked_lines_inline_and_preceding_comment(self) -> None:
        original = """
        ## Notes
        Background prose that always changes freely.
        <!-- must-keep -->
        Respond in canonical YAML format for deployment manifests.
        Keep audit trail intact for billing events. <!-- constraint-lint:lock -->
        """
        compressed = """
        ## Notes
        Keep audit trail intact for billing events.
        """
        report = compare_documents(
            original, compressed, bullets_only=True, categories={Category.LOCKED}
        )
        self.assertEqual(report.dropped_count, 1)
        self.assertEqual(report.findings[0].item.category, Category.LOCKED)
        self.assertIn("canonical YAML", report.findings[0].item.snippet)

    def test_bullets_only_ignores_prose_paragraphs(self) -> None:
        original = """
        This introductory paragraph must explain context and never skips details.

        - Do not expose `API_KEY` in logs.
        - Keep replies under 500 characters.
        """
        compressed = """
        Short intro.

        - Never expose `API_KEY` in logs.
        - Keep replies under 500 characters.
        """
        report = compare_documents(original, compressed, bullets_only=True)
        self.assertEqual(report.dropped_count, 0, f"Unexpected drops: {report.findings}")

    def test_sections_filter_checks_only_target_headings(self) -> None:
        original = """
        ## Background
        - Never forget our founding story.

        ## Safety Rules
        - Do not expose `API_KEY`.
        - Keep latency under 250ms.
        """
        compressed = """
        ## Safety Rules
        - Keep latency under 250ms.
        """
        report = compare_documents(
            original,
            compressed,
            sections=("Safety",),
            bullets_only=True,
        )
        # Background bullet is ignored; Safety Rules API_KEY drop is caught
        self.assertGreaterEqual(report.dropped_count, 1)
        for finding in report.findings:
            self.assertNotIn("founding story", finding.item.sentence)

    def test_cli_bullets_only_and_sections_with_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / ".constraint-lint.toml"
            cfg.write_text(
                """
bullets_only = true
sections = ["Rules"]
categories = ["identifier", "boundary", "locked"]
""".strip(),
                encoding="utf-8",
            )
            orig = root / "AGENTS_old.md"
            comp = root / "AGENTS_new.md"
            orig.write_text(
                """
## Overview
Always be nice in prose.

## Rules
- Pass `--dry-run` first.
- Retry at most 3 retries.
""".strip(),
                encoding="utf-8",
            )
            comp.write_text(
                """
## Rules
- Retry up to 3 retries.
""".strip(),
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [str(orig), str(comp), "--config", str(cfg), "--format", "json"]
                )
            self.assertEqual(code, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["dropped_count"], 1)
            self.assertEqual(data["findings"][0]["category"], "identifier")
            self.assertEqual(data["findings"][0]["trigger"], "--dry-run")


if __name__ == "__main__":
    unittest.main()

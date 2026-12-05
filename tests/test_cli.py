"""Unit tests for CLI interface and output formatters."""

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

ROOT = Path(__file__).resolve().parents[1]
ORIG_EXAMPLE = ROOT / "examples" / "original_prompt.md"
COMP_EXAMPLE = ROOT / "examples" / "compressed_prompt.md"
ORIG_JA_EXAMPLE = ROOT / "examples" / "original_prompt_ja.md"
COMP_JA_EXAMPLE = ROOT / "examples" / "compressed_prompt_ja.md"


class TestCLI(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_default_text_output_returns_zero(self) -> None:
        code, output = self._run_cli([str(ORIG_EXAMPLE), str(COMP_EXAMPLE)])
        self.assertEqual(code, 0)
        self.assertIn("[WARN] Missing", output)
        self.assertIn("Summary:", output)

    def test_fail_on_warn_returns_one_when_drops_exist(self) -> None:
        code, _ = self._run_cli(
            [str(ORIG_EXAMPLE), str(COMP_EXAMPLE), "--fail-on-warn"]
        )
        self.assertEqual(code, 1)

    def test_markdown_format(self) -> None:
        code, output = self._run_cli(
            [str(ORIG_EXAMPLE), str(COMP_EXAMPLE), "--format", "markdown"]
        )
        self.assertEqual(code, 0)
        self.assertIn("## constraint-lint Report", output)
        self.assertIn("| Line | Category | Snippet | Notes |", output)

    def test_json_format_and_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "report.json"
            code, stdout = self._run_cli(
                [
                    str(ORIG_EXAMPLE),
                    str(COMP_EXAMPLE),
                    "--format",
                    "json",
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(code, 0)
            self.assertEqual(stdout, "")
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertGreater(data["dropped_count"], 0)
            self.assertEqual(data["original"], "original_prompt.md")
            self.assertEqual(data["compressed"], "compressed_prompt.md")

    def test_github_annotation_format(self) -> None:
        code, output = self._run_cli(
            [str(ORIG_EXAMPLE), str(COMP_EXAMPLE), "--format", "github"]
        )
        self.assertEqual(code, 0)
        self.assertIn("::warning file=original_prompt.md,line=", output)

    def test_identical_files_have_zero_drops(self) -> None:
        code, output = self._run_cli(
            [str(ORIG_EXAMPLE), str(ORIG_EXAMPLE), "--fail-on-warn"]
        )
        self.assertEqual(code, 0)
        self.assertIn("0 potential constraint drops detected", output)

    def test_missing_file_returns_two(self) -> None:
        code, _ = self._run_cli(["nonexistent_a.md", str(COMP_EXAMPLE)])
        self.assertEqual(code, 2)

    def test_japanese_example_files(self) -> None:
        code, output = self._run_cli([str(ORIG_JA_EXAMPLE), str(COMP_JA_EXAMPLE)])
        self.assertEqual(code, 0)
        self.assertIn("[WARN] Missing", output)
        self.assertIn("original_prompt_ja.md", output)


if __name__ == "__main__":
    unittest.main()

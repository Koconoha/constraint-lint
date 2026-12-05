"""End-to-end tests for Git-based comparison (--base <git-ref>)."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from constraint_lint.cli import main


def _git(cwd: Path, *args: str) -> None:
    res = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {res.stderr}")


@unittest.skipUnless(shutil.which("git"), "git executable is required for Git diff tests")
class TestGitDiffMode(unittest.TestCase):
    def _init_repo(self, root: Path) -> None:
        _git(root, "init", "-b", "main")
        _git(root, "config", "user.name", "Test User")
        _git(root, "config", "user.email", "test@example.com")

    def test_base_ref_single_and_multiple_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)

            prompts = root / "prompts"
            prompts.mkdir()
            p1 = prompts / "support.md"
            p2 = prompts / "billing.md"
            p1.write_text(
                "- Do not expose API keys.\n- Keep replies under 500 characters.\n",
                encoding="utf-8",
            )
            p2.write_text(
                "- Escalate disputes unless the refund is under 20%.\n",
                encoding="utf-8",
            )
            _git(root, "add", ".")
            _git(root, "commit", "-m", "initial prompts")

            # Compress/edit both files and add a brand-new untracked file
            p1.write_text("- Keep replies concise.\n", encoding="utf-8")
            p2.write_text("- Escalate disputes.\n", encoding="utf-8")
            p3 = prompts / "new_prompt.md"
            p3.write_text("- Never fail silently.\n", encoding="utf-8")

            # Single file JSON check against HEAD
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    ["--no-config", "--base", "HEAD", str(p1), "--format", "json"]
                )
            self.assertEqual(code, 0)
            single = json.loads(buf.getvalue())
            self.assertEqual(single["dropped_count"], 2)
            self.assertEqual(single["original"], "HEAD:prompts/support.md")

            # Multi-file check via glob (new_prompt.md skipped cleanly)
            buf_multi = io.StringIO()
            with redirect_stdout(buf_multi):
                code_multi = main(
                    [
                        "--no-config",
                        "--base",
                        "HEAD",
                        str(prompts / "*.md"),
                        "--format",
                        "json",
                    ]
                )
            self.assertEqual(code_multi, 0)
            multi = json.loads(buf_multi.getvalue())
            self.assertEqual(multi["files_checked"], 2)
            self.assertGreaterEqual(multi["dropped_count"], 3)

            # Markdown multi-file formatting
            buf_md = io.StringIO()
            with redirect_stdout(buf_md):
                code_md = main(
                    [
                        "--no-config",
                        "--base",
                        "HEAD",
                        str(p1),
                        str(p2),
                        "--format",
                        "markdown",
                    ]
                )
            self.assertEqual(code_md, 0)
            md_out = buf_md.getvalue()
            self.assertIn("**Files checked**: 2", md_out)
            self.assertIn("prompts/support.md", md_out)
            self.assertIn("prompts/billing.md", md_out)

    def test_invalid_base_ref_returns_two(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            f = root / "prompt.md"
            f.write_text("- Never expose tokens.\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            code = main(["--no-config", "--base", "nonexistent-ref-xyz", str(f)])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()

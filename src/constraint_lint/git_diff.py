"""Git helpers for comparing working-tree files against a base Git revision."""

from __future__ import annotations

import glob
import subprocess
from pathlib import Path


class GitError(RuntimeError):
    """Raised when a Git repository operation fails."""


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError("git executable not found in PATH.") from exc


def find_repo_root(path: Path) -> Path:
    """Return the Git repository root containing the given path."""
    start = path if path.is_dir() else path.parent
    res = _run_git(["rev-parse", "--show-toplevel"], cwd=start.resolve())
    if res.returncode != 0:
        detail = res.stderr.strip() or "not a git repository"
        raise GitError(f"Unable to locate Git repository for {path}: {detail}")
    return Path(res.stdout.strip()).resolve()


def read_file_at_ref(repo_root: Path, base_ref: str, file_path: Path) -> str | None:
    """Read a file's contents at ``base_ref``. Returns None if the file did not exist."""
    try:
        rel = file_path.resolve().relative_to(repo_root)
    except ValueError as exc:
        raise GitError(
            f"File {file_path} is outside Git repository {repo_root}."
        ) from exc

    git_spec = f"{base_ref}:{rel.as_posix()}"
    res = _run_git(["show", git_spec], cwd=repo_root)
    if res.returncode == 0:
        return res.stdout

    # Distinguish "file not in base_ref" (new file) from invalid ref
    verify = _run_git(["rev-parse", "--verify", f"{base_ref}^{{commit}}"], cwd=repo_root)
    if verify.returncode != 0:
        raise GitError(f"Unknown Git ref '{base_ref}': {verify.stderr.strip()}")
    return None


def expand_target_paths(patterns: list[str]) -> list[Path]:
    """Expand file paths and glob patterns into a deduplicated list of existing files."""
    resolved: list[Path] = []
    seen: set[Path] = set()
    for raw in patterns:
        if any(ch in raw for ch in ("*", "?", "[")):
            matches = sorted(glob.glob(raw, recursive=True))
            candidates = [Path(m) for m in matches]
        else:
            candidates = [Path(raw)]
        for cand in candidates:
            if cand.is_file():
                key = cand.resolve()
                if key not in seen:
                    seen.add(key)
                    resolved.append(cand)
    return resolved

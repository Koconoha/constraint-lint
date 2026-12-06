"""Configuration loader for .constraint-lint.toml and pyproject.toml (stdlib tomllib)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import Category


@dataclass(frozen=True)
class CustomPattern:
    """User-defined regex rule for project-specific terms or constraints."""

    name: str
    pattern: str

    def compile(self) -> re.Pattern[str]:
        return re.compile(self.pattern, re.IGNORECASE)


@dataclass(frozen=True)
class LintConfig:
    """Runtime configuration resolved from TOML files and CLI overrides."""

    categories: set[Category] | None = None
    threshold: float = 0.45
    include_code_blocks: bool = False
    bullets_only: bool = False
    sections: tuple[str, ...] = field(default_factory=tuple)
    ignore_patterns: tuple[str, ...] = field(default_factory=tuple)
    custom_patterns: tuple[CustomPattern, ...] = field(default_factory=tuple)


def find_config_file(start_dir: Path | None = None) -> Path | None:
    """Walk upward from start_dir looking for .constraint-lint.toml or pyproject.toml."""
    current = (start_dir or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        candidate = directory / ".constraint-lint.toml"
        if candidate.is_file():
            return candidate
        pyproject = directory / "pyproject.toml"
        if pyproject.is_file():
            try:
                data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            except (OSError, tomllib.TOMLDecodeError):
                continue
            if "constraint-lint" in data.get("tool", {}):
                return pyproject
    return None


def _parse_category_list(raw: Any) -> set[Category]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("'categories' must be a non-empty list of category names.")
    valid = {cat.value: cat for cat in Category}
    result: set[Category] = set()
    for entry in raw:
        if not isinstance(entry, str) or entry.strip().lower() not in valid:
            choices = ", ".join(sorted(valid))
            raise ValueError(
                f"Unknown category {entry!r} in config. Valid categories: {choices}"
            )
        result.add(valid[entry.strip().lower()])
    return result


def _parse_custom_patterns(raw: Any) -> tuple[CustomPattern, ...]:
    if not isinstance(raw, list):
        raise ValueError("'custom_patterns' must be a list of {name, pattern} tables.")
    patterns: list[CustomPattern] = []
    for entry in raw:
        if not isinstance(entry, dict) or "name" not in entry or "pattern" not in entry:
            raise ValueError(
                "Each entry in 'custom_patterns' must contain 'name' and 'pattern'."
            )
        name = str(entry["name"]).strip()
        pattern = str(entry["pattern"])
        if not name or not pattern:
            raise ValueError("Custom pattern 'name' and 'pattern' must be non-empty.")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid regex in custom pattern '{name}': {exc}") from exc
        patterns.append(CustomPattern(name=name, pattern=pattern))
    return tuple(patterns)


def load_config(path: Path | None = None) -> LintConfig:
    """Load LintConfig from a TOML file, or return defaults if none is found."""
    config_path = path if path is not None else find_config_file()
    if config_path is None:
        return LintConfig()

    raw_data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    if config_path.name == "pyproject.toml":
        section = raw_data.get("tool", {}).get("constraint-lint", {})
    else:
        section = raw_data

    if not isinstance(section, dict):
        raise ValueError(f"Invalid configuration structure in {config_path}")

    categories = (
        _parse_category_list(section["categories"])
        if "categories" in section
        else None
    )

    threshold = float(section.get("threshold", 0.45))
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("'threshold' in config must be between 0.0 and 1.0.")

    include_code_blocks = bool(section.get("include_code_blocks", False))
    bullets_only = bool(section.get("bullets_only", False))

    raw_sections = section.get("sections", [])
    if not isinstance(raw_sections, list) or not all(isinstance(s, str) for s in raw_sections):
        raise ValueError("'sections' must be a list of heading name strings.")
    sections = tuple(s.strip() for s in raw_sections if s.strip())

    raw_ignores = section.get("ignore_patterns", [])
    if not isinstance(raw_ignores, list) or not all(isinstance(p, str) for p in raw_ignores):
        raise ValueError("'ignore_patterns' must be a list of regex strings.")
    for pat in raw_ignores:
        try:
            re.compile(pat)
        except re.error as exc:
            raise ValueError(f"Invalid regex in ignore_patterns '{pat}': {exc}") from exc

    custom_patterns = (
        _parse_custom_patterns(section["custom_patterns"])
        if "custom_patterns" in section
        else ()
    )

    return LintConfig(
        categories=categories,
        threshold=threshold,
        include_code_blocks=include_code_blocks,
        bullets_only=bullets_only,
        sections=sections,
        ignore_patterns=tuple(raw_ignores),
        custom_patterns=custom_patterns,
    )

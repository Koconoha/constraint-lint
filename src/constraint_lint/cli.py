"""Command-line interface for constraint-lint."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .config import LintConfig, load_config
from .differ import compare_documents, compare_files
from .formatters import format_reports
from .git_diff import GitError, expand_target_paths, find_repo_root, read_file_at_ref
from .models import Category, LintReport


def _parse_categories(raw: str | None) -> set[Category] | None:
    if not raw:
        return None
    parsed: set[Category] = set()
    valid = {cat.value: cat for cat in Category}
    for token in raw.split(","):
        name = token.strip().lower()
        if not name:
            continue
        if name not in valid:
            choices = ", ".join(sorted(valid))
            raise argparse.ArgumentTypeError(
                f"Unknown category '{name}'. Valid categories: {choices}"
            )
        parsed.add(valid[name])
    if not parsed:
        raise argparse.ArgumentTypeError("At least one category must be specified.")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="constraint-lint",
        description=(
            "Static linter that compares an original prompt or specification against "
            "a compressed or edited version and reports potentially dropped constraints."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help=(
            "Either two file paths (<original> <compressed>), or one or more file "
            "paths/globs when --base <git-ref> is provided."
        ),
    )
    parser.add_argument(
        "--base",
        default=None,
        metavar="GIT_REF",
        help=(
            "Compare working-tree file(s) against their version at GIT_REF "
            "(e.g. origin/main or HEAD~1)."
        ),
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a .constraint-lint.toml or pyproject.toml configuration file.",
    )
    parser.add_argument(
        "--no-config",
        action="store_true",
        help="Disable automatic discovery of .constraint-lint.toml / pyproject.toml.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "markdown", "json", "github"),
        default="text",
        dest="output_format",
        help="Output report format (default: text).",
    )
    parser.add_argument(
        "--categories",
        default=None,
        help=(
            "Comma-separated categories to check: "
            "negation,boundary,exception,obligation,identifier,locked,custom (default: all)."
        ),
    )
    parser.add_argument(
        "--bullets-only",
        action="store_true",
        default=None,
        help="Only check Markdown bullet/list items and explicitly locked lines (reduces prose noise).",
    )
    parser.add_argument(
        "--sections",
        default=None,
        help="Comma-separated Markdown section heading keywords to check (e.g. 'Rules,Safety').",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Minimum topic keyword overlap ratio in [0.0, 1.0] (default: 0.45).",
    )
    parser.add_argument(
        "--include-code-blocks",
        action="store_true",
        default=None,
        help="Also scan inside fenced Markdown code blocks.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional file path to write the rendered report.",
    )
    parser.add_argument(
        "--fail-on-warn",
        action="store_true",
        help="Exit with status code 1 if any potential drops are reported (default: exit 0).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _resolve_config(args: argparse.Namespace) -> LintConfig:
    if args.no_config:
        return LintConfig()
    if args.config is not None:
        if not args.config.is_file():
            raise FileNotFoundError(f"Config file not found: {args.config}")
        return load_config(args.config)
    return load_config()


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        cfg = _resolve_config(args)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    threshold = cfg.threshold if args.threshold is None else args.threshold
    if not 0.0 <= threshold <= 1.0:
        parser.error("--threshold must be between 0.0 and 1.0")

    try:
        cli_categories = _parse_categories(args.categories)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    categories = cli_categories if cli_categories is not None else cfg.categories
    include_code_blocks = (
        cfg.include_code_blocks
        if args.include_code_blocks is None
        else args.include_code_blocks
    )
    bullets_only = (
        cfg.bullets_only if args.bullets_only is None else args.bullets_only
    )
    sections = (
        tuple(s.strip() for s in args.sections.split(",") if s.strip())
        if args.sections is not None
        else cfg.sections
    )

    reports: list[LintReport] = []

    if args.base is not None:
        target_files = expand_target_paths(args.paths)
        if not target_files:
            print("Error: no matching files found for --base comparison.", file=sys.stderr)
            return 2
        try:
            repo_root = find_repo_root(target_files[0])
            for target in target_files:
                base_text = read_file_at_ref(repo_root, args.base, target)
                if base_text is None:
                    print(
                        f"Note: skipping '{target}' (not present at {args.base}).",
                        file=sys.stderr,
                    )
                    continue
                current_text = target.read_text(encoding="utf-8")
                rel_name = target.resolve().relative_to(repo_root).as_posix()
                reports.append(
                    compare_documents(
                        base_text,
                        current_text,
                        original_name=f"{args.base}:{rel_name}",
                        compressed_name=rel_name,
                        categories=categories,
                        threshold=threshold,
                        include_code_blocks=include_code_blocks,
                        bullets_only=bullets_only,
                        sections=sections,
                        ignore_patterns=cfg.ignore_patterns,
                        custom_patterns=cfg.custom_patterns,
                    )
                )
        except GitError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
    else:
        if len(args.paths) != 2:
            parser.error(
                "Expected exactly two file paths (<original> <compressed>), "
                "or pass --base <git-ref> for Git-based comparison."
            )
        orig_path = Path(args.paths[0])
        comp_path = Path(args.paths[1])
        for label, path in (("original", orig_path), ("compressed", comp_path)):
            if not path.is_file():
                print(f"Error: {label} file not found: {path}", file=sys.stderr)
                return 2
        reports.append(
            compare_files(
                orig_path,
                comp_path,
                categories=categories,
                threshold=threshold,
                include_code_blocks=include_code_blocks,
                bullets_only=bullets_only,
                sections=sections,
                ignore_patterns=cfg.ignore_patterns,
                custom_patterns=cfg.custom_patterns,
            )
        )

    rendered = format_reports(reports, fmt=args.output_format)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)

    total_dropped = sum(r.dropped_count for r in reports)
    if args.fail_on_warn and total_dropped > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

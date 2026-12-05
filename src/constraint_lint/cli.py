"""Command-line interface for constraint-lint."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .differ import compare_files
from .formatters import format_report
from .models import Category


def _parse_categories(raw: str | None) -> set[Category]:
    if not raw:
        return set(Category)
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
        "original",
        type=Path,
        help="Path to the original prompt or specification file.",
    )
    parser.add_argument(
        "compressed",
        type=Path,
        help="Path to the compressed or edited prompt/specification file.",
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
            "negation,boundary,exception,obligation (default: all)."
        ),
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.45,
        help="Minimum topic keyword overlap ratio in [0.0, 1.0] (default: 0.45).",
    )
    parser.add_argument(
        "--include-code-blocks",
        action="store_true",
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not 0.0 <= args.threshold <= 1.0:
        parser.error("--threshold must be between 0.0 and 1.0")

    try:
        categories = _parse_categories(args.categories)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    for label, path in (("original", args.original), ("compressed", args.compressed)):
        if not path.is_file():
            print(f"Error: {label} file not found: {path}", file=sys.stderr)
            return 2

    report = compare_files(
        args.original,
        args.compressed,
        categories=categories,
        threshold=args.threshold,
        include_code_blocks=args.include_code_blocks,
    )
    rendered = format_report(report, fmt=args.output_format)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)

    if args.fail_on_warn and report.dropped_count > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Output formatters for constraint-lint reports."""

from __future__ import annotations

import json
from typing import Sequence

from .models import LintReport


def _escape_md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def format_text(report: LintReport) -> str:
    """Format report as human-readable terminal text."""
    lines: list[str] = []
    for finding in report.findings:
        item = finding.item
        lines.append(
            f'[WARN] Missing {item.category.label}: "{item.snippet}" '
            f"({report.original_name}:L{item.line})"
        )
        lines.append(f"       Reason: {finding.reason}")

    if lines:
        lines.append("")

    if report.dropped_count == 0:
        lines.append(
            f"Summary: 0 potential constraint drops detected "
            f"({report.total_extracted} constraints checked)."
        )
    else:
        noun = "drop" if report.dropped_count == 1 else "drops"
        lines.append(
            f"Summary: {report.dropped_count} potential constraint {noun} detected "
            f"({report.total_extracted} constraints checked)."
        )
    return "\n".join(lines)


def format_markdown(report: LintReport) -> str:
    """Format report as Markdown suitable for PR comments or GitHub Step Summary."""
    lines: list[str] = [
        "## constraint-lint Report",
        "",
        f"- **Original**: `{report.original_name}`",
        f"- **Compressed**: `{report.compressed_name}`",
        f"- **Constraints checked**: {report.total_extracted}",
        f"- **Potential drops**: {report.dropped_count}",
        "",
    ]

    if report.dropped_count == 0:
        lines.append("No potential constraint drops detected.")
        return "\n".join(lines)

    lines.extend(
        [
            "| Line | Category | Snippet | Notes |",
            "| ---: | --- | --- | --- |",
        ]
    )
    for finding in report.findings:
        item = finding.item
        lines.append(
            f"| L{item.line} | {item.category.label} | "
            f"`{_escape_md_cell(item.snippet)}` | "
            f"{_escape_md_cell(finding.reason)} |"
        )

    return "\n".join(lines)


def format_json(report: LintReport) -> str:
    """Format report as pretty-printed JSON."""
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def format_github(report: LintReport) -> str:
    """Format report using GitHub Actions workflow warning annotations."""
    lines: list[str] = []
    for finding in report.findings:
        item = finding.item
        message = (
            f'Missing {item.category.label}: "{item.snippet}" — {finding.reason}'
        ).replace("\n", " ")
        lines.append(
            f"::warning file={report.original_name},line={item.line}::{message}"
        )
    lines.append(
        f"Summary: {report.dropped_count} potential constraint drops detected "
        f"({report.total_extracted} constraints checked)."
    )
    return "\n".join(lines)


def format_report(report: LintReport, fmt: str = "text") -> str:
    """Dispatch report rendering by format name."""
    formatters = {
        "text": format_text,
        "markdown": format_markdown,
        "json": format_json,
        "github": format_github,
    }
    if fmt not in formatters:
        supported = ", ".join(sorted(formatters))
        raise ValueError(f"Unsupported format '{fmt}'. Choose from: {supported}")
    return formatters[fmt](report)


def format_reports(reports: Sequence[LintReport], fmt: str = "text") -> str:
    """Render one or multiple LintReports into the requested output format."""
    if len(reports) == 1:
        return format_report(reports[0], fmt=fmt)

    total_extracted = sum(r.total_extracted for r in reports)
    total_dropped = sum(r.dropped_count for r in reports)

    if fmt == "json":
        payload = {
            "files_checked": len(reports),
            "total_extracted": total_extracted,
            "dropped_count": total_dropped,
            "files": [r.to_dict() for r in reports],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    if fmt == "markdown":
        lines = [
            "## constraint-lint Report",
            "",
            f"- **Files checked**: {len(reports)}",
            f"- **Constraints checked**: {total_extracted}",
            f"- **Total potential drops**: {total_dropped}",
            "",
        ]
        if not reports:
            lines.append("No files compared.")
            return "\n".join(lines)
        for rep in reports:
            lines.append(f"### `{rep.compressed_name}` (vs `{rep.original_name}`)")
            lines.append("")
            if rep.dropped_count == 0:
                lines.append("No potential constraint drops detected.")
                lines.append("")
                continue
            lines.extend(
                [
                    "| Line | Category | Snippet | Notes |",
                    "| ---: | --- | --- | --- |",
                ]
            )
            for finding in rep.findings:
                item = finding.item
                lines.append(
                    f"| L{item.line} | {item.category.label} | "
                    f"`{_escape_md_cell(item.snippet)}` | "
                    f"{_escape_md_cell(finding.reason)} |"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    if fmt == "github":
        lines = []
        for rep in reports:
            for finding in rep.findings:
                item = finding.item
                message = (
                    f'Missing {item.category.label}: "{item.snippet}" — {finding.reason}'
                ).replace("\n", " ")
                lines.append(
                    f"::warning file={rep.compressed_name},line={item.line}::{message}"
                )
        lines.append(
            f"Summary: {total_dropped} potential constraint drops detected across "
            f"{len(reports)} files ({total_extracted} constraints checked)."
        )
        return "\n".join(lines)

    if fmt == "text":
        blocks = []
        for rep in reports:
            blocks.append(f"=== {rep.compressed_name} (vs {rep.original_name}) ===")
            blocks.append(format_text(rep))
        blocks.append(
            f"Total: {total_dropped} potential constraint drops across "
            f"{len(reports)} files ({total_extracted} constraints checked)."
        )
        return "\n\n".join(blocks)

    raise ValueError(f"Unsupported format '{fmt}'. Choose from: github, json, markdown, text")

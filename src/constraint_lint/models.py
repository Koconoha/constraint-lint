"""Data models for constraint-lint."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Category(str, Enum):
    """Supported constraint categories."""

    NEGATION = "negation"
    BOUNDARY = "boundary"
    EXCEPTION = "exception"
    OBLIGATION = "obligation"
    IDENTIFIER = "identifier"
    LOCKED = "locked"
    CUSTOM = "custom"

    @property
    def label(self) -> str:
        return {
            Category.NEGATION: "Negation",
            Category.BOUNDARY: "Boundary",
            Category.EXCEPTION: "Exception",
            Category.OBLIGATION: "Obligation",
            Category.IDENTIFIER: "Identifier",
            Category.LOCKED: "Locked",
            Category.CUSTOM: "Custom",
        }[self]


@dataclass(frozen=True)
class BoundarySignature:
    """Normalized representation of a numeric boundary expression."""

    value: float
    raw_value: str
    direction: str  # "min", "max", "gt", "lt", "eq", "neq", "range", "unit"
    unit: str = ""
    upper_value: float | None = None


@dataclass(frozen=True)
class ConstraintItem:
    """A single constraint expression extracted from a document."""

    category: Category
    line: int
    snippet: str
    trigger: str
    sentence: str
    keywords: tuple[str, ...] = field(default_factory=tuple)
    boundary: BoundarySignature | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "category": self.category.value,
            "line": self.line,
            "snippet": self.snippet,
            "trigger": self.trigger,
            "sentence": self.sentence,
        }
        if self.boundary is not None:
            data["boundary"] = {
                "value": self.boundary.value,
                "raw_value": self.boundary.raw_value,
                "direction": self.boundary.direction,
                "unit": self.boundary.unit,
                "upper_value": self.boundary.upper_value,
            }
        return data


@dataclass(frozen=True)
class DropFinding:
    """A potential constraint drop found when comparing original and compressed text."""

    item: ConstraintItem
    reason: str
    best_overlap: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.item.category.value,
            "label": self.item.category.label,
            "line": self.item.line,
            "snippet": self.item.snippet,
            "trigger": self.item.trigger,
            "sentence": self.item.sentence,
            "reason": self.reason,
            "best_overlap": round(self.best_overlap, 3),
        }


@dataclass(frozen=True)
class LintReport:
    """Summary report produced by comparing two documents."""

    original_name: str
    compressed_name: str
    total_extracted: int
    findings: tuple[DropFinding, ...]

    @property
    def dropped_count(self) -> int:
        return len(self.findings)

    def to_dict(self) -> dict[str, Any]:
        counts_by_category: dict[str, int] = {}
        for finding in self.findings:
            key = finding.item.category.value
            counts_by_category[key] = counts_by_category.get(key, 0) + 1
        return {
            "original": self.original_name,
            "compressed": self.compressed_name,
            "total_extracted": self.total_extracted,
            "dropped_count": self.dropped_count,
            "counts_by_category": counts_by_category,
            "findings": [f.to_dict() for f in self.findings],
        }

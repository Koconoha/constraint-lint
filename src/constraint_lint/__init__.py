"""constraint-lint: Static linter for detecting dropped constraints in prompts and specs."""

from .differ import compare_documents, compare_files
from .extractor import extract_constraints
from .formatters import format_report
from .models import Category, ConstraintItem, DropFinding, LintReport

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Category",
    "ConstraintItem",
    "DropFinding",
    "LintReport",
    "extract_constraints",
    "compare_documents",
    "compare_files",
    "format_report",
]

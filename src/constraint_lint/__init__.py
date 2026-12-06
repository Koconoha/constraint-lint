"""constraint-lint: Static linter for detecting dropped constraints in prompts and specs."""

from .config import CustomPattern, LintConfig, load_config
from .differ import compare_documents, compare_files
from .extractor import extract_constraints
from .formatters import format_report, format_reports
from .models import Category, ConstraintItem, DropFinding, LintReport

__version__ = "0.3.1"

__all__ = [
    "__version__",
    "Category",
    "ConstraintItem",
    "CustomPattern",
    "DropFinding",
    "LintConfig",
    "LintReport",
    "load_config",
    "extract_constraints",
    "compare_documents",
    "compare_files",
    "format_report",
    "format_reports",
]

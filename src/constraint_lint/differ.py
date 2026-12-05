"""Comparison logic for detecting potential constraint drops between two documents."""

from __future__ import annotations

import math
from pathlib import Path

from .extractor import extract_constraints, extract_keywords, split_segments
from .models import BoundarySignature, Category, ConstraintItem, DropFinding, LintReport


def _is_cjk_token(token: str) -> bool:
    return any("\u3040" <= ch <= "\u9fff" for ch in token)


def _keyword_overlap(source_kw: tuple[str, ...], target_kw: tuple[str, ...]) -> float:
    """Return fraction of source keywords present in target keywords.

    For CJK (Japanese) tokens where compounds appear without spaces (e.g. '外部' + '公開'
    becoming '外部公開'), allow substring matching of length >= 2.
    """
    if not source_kw:
        return 1.0 if not target_kw else 0.0
    target_set = set(target_kw)
    target_cjk = [t for t in target_kw if _is_cjk_token(t)]
    hits = 0
    for kw in source_kw:
        if kw in target_set:
            hits += 1
        elif _is_cjk_token(kw) and len(kw) >= 2:
            if any(kw in t or (len(t) >= 2 and t in kw) for t in target_cjk):
                hits += 1
    return hits / len(source_kw)


def _boundaries_compatible(src: BoundarySignature, tgt: BoundarySignature) -> bool:
    """Check whether two normalized boundary signatures express the same limit."""
    if not math.isclose(src.value, tgt.value, rel_tol=1e-9, abs_tol=1e-9):
        return False

    if src.upper_value is not None or tgt.upper_value is not None:
        if src.upper_value is None or tgt.upper_value is None:
            return False
        if not math.isclose(src.upper_value, tgt.upper_value, rel_tol=1e-9, abs_tol=1e-9):
            return False

    # Unit compatibility: if both specify units, they must match
    if src.unit and tgt.unit and src.unit != tgt.unit:
        return False

    # Direction compatibility:
    # - Exact match is always compatible
    # - A bare "unit" mention matches any directional boundary only if source was bare "unit"
    if src.direction == tgt.direction:
        return True
    if src.direction == "unit":
        return True
    return False


def _check_boundary_preserved(
    item: ConstraintItem,
    compressed_boundaries: list[ConstraintItem],
    threshold: float,
) -> tuple[bool, float, str]:
    assert item.boundary is not None
    src_b = item.boundary

    compatible = [
        cand
        for cand in compressed_boundaries
        if cand.boundary is not None and _boundaries_compatible(src_b, cand.boundary)
    ]

    if compatible:
        # If there are no topic keywords, the exact numeric boundary match is sufficient.
        if not item.keywords:
            return True, 1.0, ""
        best = max(_keyword_overlap(item.keywords, c.keywords) for c in compatible)
        # Allow a slightly lower keyword overlap for boundaries since the numeric+unit
        # signature itself is already highly specific.
        boundary_kw_threshold = min(threshold, 0.25)
        if best >= boundary_kw_threshold or len(compatible) == 1 and src_b.unit:
            return True, best, ""

    # Check whether the same topic appears with a different numeric boundary
    topic_matches = [
        cand
        for cand in compressed_boundaries
        if cand.boundary is not None
        and (
            (src_b.unit and cand.boundary.unit == src_b.unit)
            or _keyword_overlap(item.keywords, cand.keywords) >= threshold
        )
    ]
    if topic_matches:
        closest = max(
            topic_matches,
            key=lambda c: _keyword_overlap(item.keywords, c.keywords),
        )
        overlap = _keyword_overlap(item.keywords, closest.keywords)
        return (
            False,
            overlap,
            f"Boundary value or direction appears altered (nearest in compressed: '{closest.snippet}').",
        )

    return False, 0.0, "Numeric boundary was not found in compressed text."


def _check_clause_preserved(
    item: ConstraintItem,
    same_category_items: list[ConstraintItem],
    all_compressed_kw: list[tuple[str, ...]],
    threshold: float,
) -> tuple[bool, float, str]:
    best_same_cat = 0.0
    for cand in same_category_items:
        if not item.keywords:
            if item.sentence.lower() == cand.sentence.lower():
                return True, 1.0, ""
            continue
        score = _keyword_overlap(item.keywords, cand.keywords)
        if score > best_same_cat:
            best_same_cat = score

    if item.keywords and best_same_cat >= threshold:
        return True, best_same_cat, ""

    # Check if topic keywords survive in compressed text without the constraint qualifier
    best_any = 0.0
    if item.keywords:
        for seg_kw in all_compressed_kw:
            score = _keyword_overlap(item.keywords, seg_kw)
            if score > best_any:
                best_any = score

    if best_any >= threshold:
        return (
            False,
            best_same_cat,
            f"Related topic appears in compressed text, but the {item.category.value} qualifier was not matched.",
        )

    return (
        False,
        best_same_cat,
        f"No matching {item.category.value} constraint found in compressed text.",
    )


def compare_documents(
    original_text: str,
    compressed_text: str,
    *,
    original_name: str = "original",
    compressed_name: str = "compressed",
    categories: set[Category] | None = None,
    threshold: float = 0.45,
    include_code_blocks: bool = False,
) -> LintReport:
    """Compare original and compressed texts and return potential constraint drops."""
    active = categories if categories is not None else set(Category)

    orig_items = extract_constraints(
        original_text,
        categories=active,
        include_code_blocks=include_code_blocks,
    )
    comp_items = extract_constraints(
        compressed_text,
        categories=active,
        include_code_blocks=include_code_blocks,
    )

    comp_by_category: dict[Category, list[ConstraintItem]] = {cat: [] for cat in Category}
    for cand in comp_items:
        comp_by_category[cand.category].append(cand)

    comp_segments = split_segments(
        compressed_text, include_code_blocks=include_code_blocks
    )
    all_comp_kw = [extract_keywords(seg.text) for seg in comp_segments]

    findings: list[DropFinding] = []
    for item in orig_items:
        if item.category == Category.BOUNDARY:
            preserved, overlap, reason = _check_boundary_preserved(
                item, comp_by_category[Category.BOUNDARY], threshold
            )
        else:
            preserved, overlap, reason = _check_clause_preserved(
                item, comp_by_category[item.category], all_comp_kw, threshold
            )

        if not preserved:
            findings.append(
                DropFinding(item=item, reason=reason, best_overlap=overlap)
            )

    return LintReport(
        original_name=original_name,
        compressed_name=compressed_name,
        total_extracted=len(orig_items),
        findings=tuple(findings),
    )


def compare_files(
    original_path: str | Path,
    compressed_path: str | Path,
    *,
    categories: set[Category] | None = None,
    threshold: float = 0.45,
    include_code_blocks: bool = False,
    encoding: str = "utf-8",
) -> LintReport:
    """Read two UTF-8 files from disk and compare their constraints."""
    orig = Path(original_path)
    comp = Path(compressed_path)
    return compare_documents(
        orig.read_text(encoding=encoding),
        comp.read_text(encoding=encoding),
        original_name=orig.name,
        compressed_name=comp.name,
        categories=categories,
        threshold=threshold,
        include_code_blocks=include_code_blocks,
    )

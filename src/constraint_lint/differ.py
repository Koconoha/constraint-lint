"""Comparison logic for detecting potential constraint drops between two documents."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Sequence

from .config import CustomPattern
from .extractor import extract_constraints, extract_keywords, split_segments
from .models import BoundarySignature, Category, ConstraintItem, DropFinding, LintReport

# Canonical unit conversion factors to a shared base unit per dimension
_UNIT_TO_BASE: dict[str, tuple[str, float]] = {
    "ms": ("time_ms", 1.0),
    "s": ("time_ms", 1_000.0),
    "min": ("time_ms", 60_000.0),
    "h": ("time_ms", 3_600_000.0),
    "day": ("time_ms", 86_400_000.0),
    "byte": ("size_byte", 1.0),
    "kb": ("size_byte", 1_024.0),
    "mb": ("size_byte", 1_048_576.0),
    "gb": ("size_byte", 1_073_741_824.0),
}

# Restrictive / implicit-negation terms that often preserve a prohibition when compressed
_IMPLICIT_NEGATION_RE = re.compile(
    r"\b(?:no\s+[a-z]|without\b|skip(?:ping)?|redact(?:ed|ing)?|omit(?:ted|ting)?|"
    r"exclud(?:e|ed|ing)|reject(?:ed|ing)?|den(?:y|ied|ying)|refus(?:e|ed|ing)|"
    r"block(?:ed|ing)?|strip(?:ped|ping)?|suppress(?:ed|ing)?|"
    r"keep\s+\S+(?:\s+\S+){0,3}\s+(?:private|secret|confidential|internal))\b|"
    r"(?:非公開|除外|拒否|遮断|隠蔽|秘匿|マスク|なし|不要|抜き|不使用)",
    re.IGNORECASE,
)

# Hedging / weakening expressions indicating an obligation was softened
_WEAKENING_RE = re.compile(
    r"\b(?:optional(?:ly)?|when helpful|if helpful|if needed|if possible|"
    r"when possible|try to|consider|recommended|prefer(?:ably)?|may|might)\b|"
    r"(?:必要に応じて|できれば|任意|可能であれば|なるべく|推奨)",
    re.IGNORECASE,
)


def _to_base_quantity(value: float, unit: str) -> tuple[str, float]:
    """Convert value+unit to a canonical (dimension, base_value) pair when possible."""
    if unit in _UNIT_TO_BASE:
        dim, factor = _UNIT_TO_BASE[unit]
        return dim, value * factor
    return unit, value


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
    # Unit compatibility & dimensional conversion (e.g., 1 minute == 60 seconds, 1000ms == 1s)
    if src.unit and tgt.unit:
        src_dim, src_val = _to_base_quantity(src.value, src.unit)
        tgt_dim, tgt_val = _to_base_quantity(tgt.value, tgt.unit)
        if src_dim != tgt_dim:
            return False
        if not math.isclose(src_val, tgt_val, rel_tol=1e-9, abs_tol=1e-9):
            return False
        if src.upper_value is not None or tgt.upper_value is not None:
            if src.upper_value is None or tgt.upper_value is None:
                return False
            _, src_hi = _to_base_quantity(src.upper_value, src.unit)
            _, tgt_hi = _to_base_quantity(tgt.upper_value, tgt.unit)
            if not math.isclose(src_hi, tgt_hi, rel_tol=1e-9, abs_tol=1e-9):
                return False
    else:
        if not math.isclose(src.value, tgt.value, rel_tol=1e-9, abs_tol=1e-9):
            return False
        if src.upper_value is not None or tgt.upper_value is not None:
            if src.upper_value is None or tgt.upper_value is None:
                return False
            if not math.isclose(src.upper_value, tgt.upper_value, rel_tol=1e-9, abs_tol=1e-9):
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
    all_compressed_segments: list[tuple[str, tuple[str, ...]]],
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

    # Check if topic keywords survive in compressed text without the explicit qualifier
    best_any = 0.0
    best_seg_text = ""
    if item.keywords:
        for seg_text, seg_kw in all_compressed_segments:
            score = _keyword_overlap(item.keywords, seg_kw)
            if score > best_any:
                best_any = score
                best_seg_text = seg_text

    if best_any >= threshold:
        # Implicit negation paraphrase (e.g., "Do not expose API keys" -> "Keep API keys private")
        if item.category == Category.NEGATION and _IMPLICIT_NEGATION_RE.search(best_seg_text):
            return True, best_any, ""

        # Obligation weakened by hedging words vs style-only shortening (e.g., Japanese 〜すること -> 〜する)
        if item.category == Category.OBLIGATION:
            if _WEAKENING_RE.search(best_seg_text):
                return (
                    False,
                    best_same_cat,
                    "Obligation appears weakened by hedging language in compressed text.",
                )
            if (
                item.trigger == "こと" or item.trigger.endswith("ください")
            ) and best_any >= max(threshold, 0.6):
                return True, best_any, ""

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


def _check_identifier_preserved(
    item: ConstraintItem,
    compressed_joined: str,
) -> tuple[bool, float, str]:
    token = item.trigger
    # Exact token match with identifier-safe boundaries
    pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(token)}(?![A-Za-z0-9_])")
    if pattern.search(compressed_joined):
        return True, 1.0, ""
    return (
        False,
        0.0,
        f"Technical identifier `{token}` was not found in compressed text.",
    )


def _check_locked_preserved(
    item: ConstraintItem,
    all_compressed_segments: list[tuple[str, tuple[str, ...]]],
    threshold: float,
) -> tuple[bool, float, str]:
    required_overlap = max(threshold, 0.5)
    best = 0.0
    for seg_text, seg_kw in all_compressed_segments:
        if item.sentence.lower() == seg_text.lower():
            return True, 1.0, ""
        if item.keywords:
            score = _keyword_overlap(item.keywords, seg_kw)
            if score > best:
                best = score
    if item.keywords and best >= required_overlap:
        return True, best, ""
    return (
        False,
        best,
        "Explicitly locked line (must-keep) appears missing or heavily altered in compressed text.",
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
    bullets_only: bool = False,
    sections: tuple[str, ...] = (),
    ignore_patterns: Sequence[str] = (),
    custom_patterns: Sequence[CustomPattern] = (),
) -> LintReport:
    """Compare original and compressed texts and return potential constraint drops."""
    active = categories if categories is not None else set(Category)
    compiled_ignores = [re.compile(p, re.IGNORECASE) for p in ignore_patterns]

    orig_items = extract_constraints(
        original_text,
        categories=active,
        include_code_blocks=include_code_blocks,
        bullets_only=bullets_only,
        sections=sections,
    )
    # Scan full compressed text so moved bullets/sections still count as preserved
    comp_items = extract_constraints(
        compressed_text,
        categories=active,
        include_code_blocks=include_code_blocks,
    )

    comp_by_category: dict[Category, list[ConstraintItem]] = {cat: [] for cat in Category}
    for cand in comp_items:
        comp_by_category[cand.category].append(cand)

    orig_segments = split_segments(
        original_text,
        include_code_blocks=include_code_blocks,
        bullets_only=bullets_only,
        sections=sections,
    )
    comp_segments = split_segments(
        compressed_text, include_code_blocks=include_code_blocks
    )
    all_comp_segments = [(seg.text, extract_keywords(seg.text)) for seg in comp_segments]
    comp_joined = "\n".join(seg.text for seg in comp_segments)

    def _is_ignored(sentence: str, snippet: str) -> bool:
        return any(
            pat.search(sentence) or pat.search(snippet) for pat in compiled_ignores
        )

    checked_count = 0
    findings: list[DropFinding] = []
    for item in orig_items:
        if _is_ignored(item.sentence, item.snippet):
            continue
        checked_count += 1
        if item.category == Category.IDENTIFIER:
            preserved, overlap, reason = _check_identifier_preserved(item, comp_joined)
        elif item.category == Category.LOCKED:
            preserved, overlap, reason = _check_locked_preserved(
                item, all_comp_segments, threshold
            )
        elif item.category == Category.BOUNDARY:
            preserved, overlap, reason = _check_boundary_preserved(
                item, comp_by_category[Category.BOUNDARY], threshold
            )
        else:
            preserved, overlap, reason = _check_clause_preserved(
                item, comp_by_category[item.category], all_comp_segments, threshold
            )

        if not preserved:
            findings.append(
                DropFinding(item=item, reason=reason, best_overlap=overlap)
            )

    if custom_patterns and Category.CUSTOM in active:
        for custom in custom_patterns:
            compiled = custom.compile()
            for seg in orig_segments:
                match = compiled.search(seg.text)
                if not match:
                    continue
                snippet = match.group(0).strip()
                if _is_ignored(seg.text, snippet):
                    continue
                checked_count += 1
                if not compiled.search(comp_joined):
                    custom_item = ConstraintItem(
                        category=Category.CUSTOM,
                        line=seg.line,
                        snippet=f"[{custom.name}] {snippet}",
                        trigger=custom.name,
                        sentence=seg.text,
                        keywords=extract_keywords(seg.text),
                    )
                    findings.append(
                        DropFinding(
                            item=custom_item,
                            reason=(
                                f"Custom pattern '{custom.name}' matched in original "
                                "but was not found in compressed text."
                            ),
                            best_overlap=0.0,
                        )
                    )

    return LintReport(
        original_name=original_name,
        compressed_name=compressed_name,
        total_extracted=checked_count,
        findings=tuple(findings),
    )


def compare_files(
    original_path: str | Path,
    compressed_path: str | Path,
    *,
    categories: set[Category] | None = None,
    threshold: float = 0.45,
    include_code_blocks: bool = False,
    bullets_only: bool = False,
    sections: tuple[str, ...] = (),
    ignore_patterns: Sequence[str] = (),
    custom_patterns: Sequence[CustomPattern] = (),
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
        bullets_only=bullets_only,
        sections=sections,
        ignore_patterns=ignore_patterns,
        custom_patterns=custom_patterns,
    )

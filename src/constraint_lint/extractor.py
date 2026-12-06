"""Rule-based constraint extractor for English and Japanese prompts and specs."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import BoundarySignature, Category, ConstraintItem

# Markdown structural prefixes to strip when analyzing a line
_MD_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.*)$")
_MD_BULLET_RE = re.compile(r"^\s*(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)")
_MD_PREFIX_RE = re.compile(
    r"^\s*(?:>{1,3}\s*|[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)"
)
_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")

# Explicit lock comment marker: <!-- must-keep --> or <!-- constraint-lint:lock -->
_LOCK_MARKER_RE = re.compile(
    r"<!--\s*(?:must-keep|constraint-lint:lock)\s*-->",
    re.IGNORECASE,
)

# Inline code identifier spans (commands, flags, env vars, file paths, tool/config keys)
_INLINE_CODE_RE = re.compile(r"`([^`\n]{2,64})`")
_IDENTIFIER_LIKE_RE = re.compile(
    r"^(?:--?[a-zA-Z0-9][a-zA-Z0-9._-]*|[A-Z][A-Z0-9_]{2,}|"
    r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)+|"
    r"[a-zA-Z0-9_.-]+\.[a-zA-Z0-9]{1,8}|"
    r"[a-zA-Z][a-zA-Z0-9_:-]{1,32})$"
)

# Unit aliases normalized to a canonical token for comparison
_UNIT_ALIASES: dict[str, str] = {
    "ms": "ms",
    "msec": "ms",
    "millisecond": "ms",
    "milliseconds": "ms",
    "ミリ秒": "ms",
    "s": "s",
    "sec": "s",
    "secs": "s",
    "second": "s",
    "seconds": "s",
    "秒": "s",
    "min": "min",
    "mins": "min",
    "minute": "min",
    "minutes": "min",
    "分": "min",
    "h": "h",
    "hr": "h",
    "hrs": "h",
    "hour": "h",
    "hours": "h",
    "時間": "h",
    "d": "day",
    "day": "day",
    "days": "day",
    "日": "day",
    "b": "byte",
    "byte": "byte",
    "bytes": "byte",
    "kb": "kb",
    "mb": "mb",
    "gb": "gb",
    "token": "token",
    "tokens": "token",
    "トークン": "token",
    "char": "char",
    "chars": "char",
    "character": "char",
    "characters": "char",
    "文字": "char",
    "word": "word",
    "words": "word",
    "語": "word",
    "line": "line",
    "lines": "line",
    "行": "line",
    "item": "item",
    "items": "item",
    "件": "item",
    "retry": "retry",
    "retries": "retry",
    "attempt": "attempt",
    "attempts": "attempt",
    "回": "count",
    "reviewer": "reviewer",
    "reviewers": "reviewer",
    "request": "request",
    "requests": "request",
    "rps": "rps",
    "req/s": "rps",
    "%": "%",
    "percent": "%",
    "％": "%",
}

_UNIT_PATTERN = (
    r"(?:milliseconds?|msec|ms|seconds?|secs?|minutes?|mins?|hours?|hrs?|"
    r"days?|bytes?|kb|mb|gb|tokens?|characters?|chars?|words?|lines?|items?|"
    r"retries?|attempts?|reviewers?|requests?|req/s|rps|percent|%|％|"
    r"ミリ秒|秒|分間?|時間|日間?|文字|件|回|語|行|つ|個|人分?|組|ステップ|トークン|[shd]\b)"
)

_KANJI_NUM_MAP: dict[str, int] = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15,
    "二十": 20, "三十": 30, "四十": 40, "五十": 50, "百": 100,
}
_KANJI_NUM_PATTERN = (
    r"(?P<num>(?:二十|三十|四十|五十|十一|十二|十三|十四|十五|[一二三四五六七八九十百]))"
)

_NUM = r"(?P<num>\d+(?:,\d{3})*(?:\.\d+)?)"
_NUM2 = r"(?P<num2>\d+(?:,\d{3})*(?:\.\d+)?)"
_UNIT = rf"(?P<unit>{_UNIT_PATTERN})"

# Ordered boundary patterns (more specific patterns first; bare unit-only numbers excluded)
_BOUNDARY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "range",
        re.compile(
            rf"\bbetween\s+{_NUM}\s+and\s+{_NUM2}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "range",
        re.compile(
            rf"\b{_NUM}\s*(?:[-–—]|to)\s*{_NUM2}\s*{_UNIT}",
            re.IGNORECASE,
        ),
    ),
    (
        "range",
        re.compile(
            rf"{_NUM}\s*[〜～~]\s*{_NUM2}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "op",
        re.compile(
            rf"(?P<op>>=|<=|!=|≧|≦|>|<)\s*{_NUM}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "min",
        re.compile(
            rf"\b(?:at least|minimum(?:\s+of)?|min\.?|no fewer than|no less than)\s+{_NUM}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "max",
        re.compile(
            rf"\b(?:at most|maximum(?:\s+of)?|max\.?|no more than|up to|within)\s+{_NUM}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "lt",
        re.compile(
            rf"\b(?:under|less than|fewer than|below)\s+{_NUM}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "gt",
        re.compile(
            rf"\b(?:more than|greater than|over|exceed(?:s|ing)?)\s+{_NUM}(?:\s*{_UNIT})?",
            re.IGNORECASE,
        ),
    ),
    (
        "jp_post",
        re.compile(
            rf"{_NUM}\s*(?:{_UNIT})?\s*(?P<jp_dir>以上|以下|未満|以内|を超える|超|まで)"
        ),
    ),
    (
        "jp_post",
        re.compile(
            rf"{_KANJI_NUM_PATTERN}\s*(?:{_UNIT})?\s*(?P<jp_dir>以上|以下|未満|以内|を超える|超|まで)"
        ),
    ),
    (
        "jp_pre",
        re.compile(
            rf"(?P<jp_dir>最大|最小|少なくとも|上限|下限)\s*{_NUM}(?:\s*{_UNIT})?"
        ),
    ),
)

_NEGATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:never|do not|don't|must not|mustn't|"
        r"should not|shouldn't|shall not|forbid(?:den|s)?|"
        r"prohibit(?:ed|s)?|disallow(?:ed|s)?|avoid|refrain from|no longer)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:厳禁|禁止|不可|してはならない|してはいけない|してはいけません|"
        r"しないこと|しないでください|しないでもらえると|しないで(?=[。、\sねよ]|$)|"
        r"ないよう(?:に)?(?:して|お願)|やめて|やめること|控えて|控えること|避けて|避けること|"
        r"決して|含めない|出力しない|公開しない|露出しない|共有しない|保存しない|"
        r"実行しない|送信しない|削除しない|変更しない)"
    ),
)

_EXCEPTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:unless|except(?:\s+when|\s+for|\s+if)?|if and only if|only if|"
        r"provided that|as long as|however|otherwise|in case of)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:ただし|但し|を除き|を除く|以外|場合に限り|ない限り|例外として|一方で|それ以外の場合)"
    ),
)

_OBLIGATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:must(?!\s+not\b)|always|required|mandatory|ensure|"
        r"shall(?!\s+not\b))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:必須|必ず|常に|厳守|義務|しなければならない|(?<!ない)こと(?=[。、\s]|$)|[てで]ください)"
    ),
)

# English personal/narrative prose patterns that should not be flagged as constraints
_EN_NARRATIVE_SUBJECT_RE = re.compile(
    r"\b(?:i|we|he|she|they|my|our|his|her|their|dad|mom|mum)\b"
    r"(?:\s+\w+){0,3}\s+(?:never|always|don't|do not|must)\b",
    re.IGNORECASE,
)
_EN_NARRATIVE_TENSE_RE = re.compile(
    r"\b(?:never|always)\s+(?:was|were|had|did|said|told|wanted|liked|used|went|came|saw|measured|ignored|\w+ed)\b",
    re.IGNORECASE,
)
_EN_THIRD_PERSON_ALWAYS_RE = re.compile(
    r"\balways\s+[a-z]{3,}s\b",
    re.IGNORECASE,
)

_EN_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
        "can", "could", "did", "do", "does", "for", "from", "had", "has",
        "have", "if", "in", "into", "is", "it", "its", "may", "might", "of",
        "on", "or", "our", "should", "so", "such", "than", "that", "the",
        "their", "them", "then", "there", "these", "they", "this", "to",
        "was", "we", "were", "when", "where", "which", "while", "who", "will",
        "with", "would", "you", "your",
        # Constraint trigger words themselves (excluded from topic keywords)
        "never", "not", "don", "doesn", "must", "mustn", "shouldn", "cannot",
        "shall", "forbid", "forbidden", "prohibit", "prohibited", "disallow",
        "disallowed", "avoid", "no", "longer", "without", "unless", "except",
        "only", "provided", "however", "otherwise", "case", "always",
        "required", "mandatory", "ensure", "need", "needs", "least", "most",
        "minimum", "maximum", "min", "max", "fewer", "less", "more", "greater",
        "over", "under", "within", "between", "up", "below", "exceed",
    }
)

_JP_STOPWORDS: frozenset[str] = frozenset(
    {
        "禁止", "厳禁", "不可", "必須", "必ず", "常に", "厳守", "義務",
        "絶対", "一切", "決し",
        "ただし", "但し", "以外", "例外", "一方", "場合", "以上", "以下",
        "未満", "以内", "最大", "最小", "上限", "下限", "こと", "ため",
        "とき", "もの", "よう", "それ", "これ", "あれ", "ここ", "そこ",
        "する", "して", "した", "ない", "ある", "いる", "なる", "れる",
    }
)

_EN_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{1,}")
_JP_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]{2,}|[\u30a0-\u30ff]{2,}")


@dataclass(frozen=True)
class SentenceSegment:
    """A single sentence or bullet clause tied to its 1-based line number."""

    line: int
    text: str
    is_bullet: bool = False
    is_locked: bool = False
    section: str = ""


def normalize_unit(raw_unit: str | None) -> str:
    """Normalize a raw unit token into a canonical unit identifier."""
    if not raw_unit:
        return ""
    cleaned = raw_unit.strip().lower()
    return _UNIT_ALIASES.get(cleaned, cleaned)


def _light_stem(word: str) -> str:
    """Apply a minimal, deterministic English suffix normalization."""
    if len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ing") and len(word) > 5:
        return word[:-3]
    if word.endswith("ed") and len(word) > 4:
        return word[:-2]
    if word.endswith("es") and len(word) > 4 and not word.endswith(("ses", "xes", "zes")):
        return word[:-1]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def extract_keywords(text: str) -> tuple[str, ...]:
    """Extract normalized topic keywords (English & Japanese) from a clause."""
    keywords: list[str] = []
    seen: set[str] = set()

    for match in _EN_TOKEN_RE.finditer(text):
        raw = match.group(0).lower().strip("_-")
        if not raw or raw in _EN_STOPWORDS:
            continue
        stemmed = _light_stem(raw)
        if stemmed in _EN_STOPWORDS:
            continue
        if stemmed not in seen:
            seen.add(stemmed)
            keywords.append(stemmed)

    for match in _JP_TOKEN_RE.finditer(text):
        token = match.group(0)
        if token in _JP_STOPWORDS:
            continue
        if token not in seen:
            seen.add(token)
            keywords.append(token)

    return tuple(keywords)


def _section_matches(current_section: str, target_sections: tuple[str, ...]) -> bool:
    if not target_sections:
        return True
    low = current_section.lower()
    return any(t.lower() in low for t in target_sections)


def split_segments(
    text: str,
    *,
    include_code_blocks: bool = False,
    bullets_only: bool = False,
    sections: tuple[str, ...] = (),
) -> list[SentenceSegment]:
    """Split a Markdown/text document into sentence segments with 1-based line numbers."""
    segments: list[SentenceSegment] = []
    in_code_block = False
    current_section = ""
    pending_lock = False

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        if _FENCE_RE.match(raw_line):
            in_code_block = not in_code_block
            continue
        if in_code_block and not include_code_blocks:
            continue

        stripped = raw_line.strip()
        if not stripped:
            continue

        # Track Markdown section headings outside code blocks
        if not in_code_block:
            heading_match = _MD_HEADING_RE.match(raw_line)
            if heading_match:
                current_section = heading_match.group(2).strip()
                pending_lock = False
                continue

        # Check for standalone or inline lock marker
        has_lock_marker = bool(_LOCK_MARKER_RE.search(stripped))
        without_marker = _LOCK_MARKER_RE.sub("", stripped).strip()
        if has_lock_marker and not without_marker:
            pending_lock = True
            continue

        is_locked = has_lock_marker or pending_lock
        pending_lock = False

        if not _section_matches(current_section, sections):
            continue

        is_bullet = bool(_MD_BULLET_RE.match(raw_line))
        if bullets_only and not (is_bullet or is_locked):
            continue

        cleaned = _MD_PREFIX_RE.sub("", without_marker).strip()
        if not cleaned:
            continue

        # Split by sentence boundaries while avoiding decimals like 99.9 or v1.2
        parts = re.split(r"(?<=。)|(?<!\d)(?<!\bv\d)\.(?:\s+|$)|;\s+", cleaned)
        for part in parts:
            clause = part.strip()
            if clause:
                segments.append(
                    SentenceSegment(
                        line=line_no,
                        text=clause,
                        is_bullet=is_bullet,
                        is_locked=is_locked,
                        section=current_section,
                    )
                )

    return segments


def _parse_number(raw: str) -> float:
    if raw in _KANJI_NUM_MAP:
        return float(_KANJI_NUM_MAP[raw])
    return float(raw.replace(",", ""))


def _direction_from_match(kind: str, match: re.Match[str]) -> str:
    if kind == "op":
        op = match.group("op")
        return {
            ">=": "min",
            "≧": "min",
            "<=": "max",
            "≦": "max",
            ">": "gt",
            "<": "lt",
            "!=": "neq",
        }[op]
    if kind == "jp_post":
        jp_dir = match.group("jp_dir")
        return {
            "以上": "min",
            "以下": "max",
            "以内": "max",
            "まで": "max",
            "未満": "lt",
            "超": "gt",
            "を超える": "gt",
        }[jp_dir]
    if kind == "jp_pre":
        jp_dir = match.group("jp_dir")
        return {
            "最大": "max",
            "上限": "max",
            "最小": "min",
            "下限": "min",
            "少なくとも": "min",
        }[jp_dir]
    return kind


def _extract_boundaries(segment: SentenceSegment) -> list[ConstraintItem]:
    items: list[ConstraintItem] = []
    used_spans: list[tuple[int, int]] = []

    for kind, pattern in _BOUNDARY_PATTERNS:
        for match in pattern.finditer(segment.text):
            start, end = match.span()
            if any(not (end <= s or start >= e) for s, e in used_spans):
                continue
            used_spans.append((start, end))

            raw_val = match.group("num")
            val = _parse_number(raw_val)
            upper: float | None = None
            if "num2" in match.groupdict() and match.group("num2"):
                upper = _parse_number(match.group("num2"))
            unit = normalize_unit(
                match.group("unit") if "unit" in match.groupdict() else ""
            )
            direction = _direction_from_match(kind, match)
            snippet = match.group(0).strip()

            items.append(
                ConstraintItem(
                    category=Category.BOUNDARY,
                    line=segment.line,
                    snippet=snippet,
                    trigger=snippet,
                    sentence=segment.text,
                    keywords=extract_keywords(segment.text),
                    boundary=BoundarySignature(
                        value=val,
                        raw_value=raw_val,
                        direction=direction,
                        unit=unit,
                        upper_value=upper,
                    ),
                )
            )

    return items


def _build_snippet(sentence: str, match: re.Match[str], max_len: int = 96) -> str:
    """Return a readable clause snippet around a matched trigger."""
    if len(sentence) <= max_len:
        return sentence
    start = max(0, match.start() - 16)
    if start > 0:
        next_space = sentence.find(" ", start)
        if next_space != -1 and next_space < match.start():
            start = next_space + 1
    end = min(len(sentence), start + max_len)
    if end < len(sentence):
        prev_space = sentence.rfind(" ", start, end)
        if prev_space > match.end():
            end = prev_space
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(sentence) else ""
    return f"{prefix}{sentence[start:end].strip()}{suffix}"


def _is_narrative_english(text: str, trigger: str) -> bool:
    """Return True if an English match is clearly descriptive prose rather than an instruction."""
    low = trigger.lower()
    if low in ("never", "always", "don't", "do not", "must"):
        if _EN_NARRATIVE_SUBJECT_RE.search(text):
            return True
    if low in ("never", "always"):
        if _EN_NARRATIVE_TENSE_RE.search(text):
            return True
    if low == "always" and _EN_THIRD_PERSON_ALWAYS_RE.search(text):
        return True
    return False


def _extract_by_patterns(
    segment: SentenceSegment,
    category: Category,
    patterns: tuple[re.Pattern[str], ...],
) -> list[ConstraintItem]:
    for pattern in patterns:
        match = pattern.search(segment.text)
        if match:
            trigger = match.group(0).strip()
            if _is_narrative_english(segment.text, trigger):
                continue
            return [
                ConstraintItem(
                    category=category,
                    line=segment.line,
                    snippet=_build_snippet(segment.text, match),
                    trigger=trigger,
                    sentence=segment.text,
                    keywords=extract_keywords(segment.text),
                )
            ]
    return []


def _is_technical_identifier(token: str) -> bool:
    if not token or not _IDENTIFIER_LIKE_RE.match(token):
        return False
    return (
        token.startswith("-")
        or "_" in token
        or "/" in token
        or "." in token
        or ":" in token
        or (token.isupper() and len(token) >= 3)
    )


def _extract_identifiers(segment: SentenceSegment) -> list[ConstraintItem]:
    """Extract backticked technical identifiers (flags, env vars, paths, commands).

    When a backticked command contains spaces (e.g. ``pytest --strict-markers``),
    inspect each sub-token so dropped flags, paths, and env vars are still caught.
    """
    items: list[ConstraintItem] = []
    seen: set[str] = set()
    for match in _INLINE_CODE_RE.finditer(segment.text):
        raw_span = match.group(1).strip()
        if not raw_span:
            continue
        candidates = raw_span.split() if any(ch.isspace() for ch in raw_span) else [raw_span]
        for raw_tok in candidates:
            token = raw_tok.strip("\"'`,;()[]{}")
            if "=" in token and not token.startswith("-"):
                token = token.split("=", 1)[0]
            if not token or token in seen:
                continue
            if not _is_technical_identifier(token):
                continue
            seen.add(token)
            items.append(
                ConstraintItem(
                    category=Category.IDENTIFIER,
                    line=segment.line,
                    snippet=f"`{token}`",
                    trigger=token,
                    sentence=segment.text,
                    keywords=extract_keywords(segment.text),
                )
            )
    return items


def extract_constraints(
    text: str,
    *,
    categories: set[Category] | None = None,
    include_code_blocks: bool = False,
    bullets_only: bool = False,
    sections: tuple[str, ...] = (),
) -> list[ConstraintItem]:
    """Extract constraint items from a document across enabled categories."""
    active = categories if categories is not None else set(Category)
    segments = split_segments(
        text,
        include_code_blocks=include_code_blocks,
        bullets_only=bullets_only,
        sections=sections,
    )
    items: list[ConstraintItem] = []

    for segment in segments:
        if segment.is_locked and Category.LOCKED in active:
            items.append(
                ConstraintItem(
                    category=Category.LOCKED,
                    line=segment.line,
                    snippet=segment.text[:96],
                    trigger="must-keep",
                    sentence=segment.text,
                    keywords=extract_keywords(segment.text),
                )
            )

        if Category.IDENTIFIER in active:
            items.extend(_extract_identifiers(segment))

        if Category.BOUNDARY in active:
            items.extend(_extract_boundaries(segment))

        neg_items: list[ConstraintItem] = []
        if Category.NEGATION in active:
            neg_items = _extract_by_patterns(
                segment, Category.NEGATION, _NEGATION_PATTERNS
            )
            items.extend(neg_items)

        if Category.EXCEPTION in active:
            items.extend(
                _extract_by_patterns(segment, Category.EXCEPTION, _EXCEPTION_PATTERNS)
            )

        if Category.OBLIGATION in active:
            # Avoid double-flagging Japanese negation clauses (しないこと / しないでください)
            if not (neg_items and re.search(r"(?:しないこと|しないでください)", segment.text)):
                items.extend(
                    _extract_by_patterns(
                        segment, Category.OBLIGATION, _OBLIGATION_PATTERNS
                    )
                )

    return items

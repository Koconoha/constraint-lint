# Changelog

All notable changes to this project will be documented in this file.

## [0.2.0] - 2026-12-06

### Added
- **Git base comparison mode**: `constraint-lint --base <git-ref> <file_or_glob...>` compares working-tree files against any Git revision (e.g. `origin/main` or `HEAD~1`), with multi-file report formatting across `text`, `markdown`, `json`, and `github` outputs.
- **TOML configuration support** (stdlib `tomllib`, zero dependencies): auto-discovers `.constraint-lint.toml` or `[tool.constraint-lint]` in `pyproject.toml`, supporting `categories`, `threshold`, `include_code_blocks`, `ignore_patterns`, and `[[custom_patterns]]`.
- **GitHub Action Git diff mode**: `action.yml` now accepts `base_ref`, `files`, and `config` inputs in addition to the two-file `original`/`compressed` mode.
- Equivalent unit conversion for numeric boundaries (time: `ms`/`s`/`min`/`h`/`day`; size: `byte`/`KB`/`MB`/`GB`), hyphen/`to` range syntax (`2-5 items`, `10 to 20 words`), and Japanese Kanji numeric boundaries (`三つまで`, `十五組まで`, etc.).
- Expanded Japanese prohibition and polite-request patterns (`やめて`, `控えて`, `避けて`, `しないで`, `〜てください`).
- Detection of weakened obligations when hedging language (`when helpful`, `optional`, `必要に応じて`, etc.) replaces mandatory phrasing.

### Changed
- Minimum supported Python is now 3.11. Python 3.10 is end-of-life and did not receive the October 2026 security releases (CVE-2026-115557 and others).
- CI now tests Python 3.11 through 3.15; the GitHub Action runs on Python 3.14.
- Skip Markdown section headings (`# ...`) outside code blocks, bare unit-only numbers without bounds, and English personal/narrative prose to reduce false alarms.
- Recognize implicit negation paraphrases (`no <noun>`, `redact`, `keep ... private`, `非公開`, `なし`, etc.) and Japanese style-only shortening (`〜すること`/`〜てください` to plain form) to reduce false alarms without losing recall.

## [0.1.0] - 2026-12-05

### Added
- Initial release of `constraint-lint` CLI and Python API.
- Rule-based extraction for four constraint categories (`negation`, `boundary`, `exception`, `obligation`) in English and Japanese.
- Comparison engine with normalized numeric boundary matching and topic keyword overlap detection.
- Output formatters for `text`, `markdown`, `json`, and `github` workflow annotations.
- Reusable GitHub Composite Action (`action.yml`) and CI test workflow.

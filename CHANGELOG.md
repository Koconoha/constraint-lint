# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Changed
- Minimum supported Python is now 3.11. Python 3.10 is end-of-life and did not receive the October 2026 security releases (CVE-2026-115557 and others).
- CI now tests Python 3.11 through 3.15; the GitHub Action runs on Python 3.14.

## [0.1.0] - 2026-12-05

### Added
- Initial release of `constraint-lint` CLI and Python API.
- Rule-based extraction for four constraint categories (`negation`, `boundary`, `exception`, `obligation`) in English and Japanese.
- Comparison engine with normalized numeric boundary matching and topic keyword overlap detection.
- Output formatters for `text`, `markdown`, `json`, and `github` workflow annotations.
- Reusable GitHub Composite Action (`action.yml`) and CI test workflow.

# constraint-lint

[![CI](https://github.com/Koconoha/constraint-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/Koconoha/constraint-lint/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](pyproject.toml)

**Static linter for detecting potentially dropped constraints when compressing, summarizing, or refactoring prompts and technical specifications.**

[日本語 README](README.ja.md)

## Why `constraint-lint`?

When shortening long system prompts, agent instructions, or Markdown specs to save tokens, critical rules quietly disappear:

- A **negation** (`do not expose API keys`) gets dropped during summarization.
- A **numeric boundary** (`under 500 characters`, `>= 2 reviewers`, `within 30 seconds`) turns into vague wording ("keep it short").
- An **exception clause** (`unless the refund amount is under 20%`) disappears.
- An **obligation** (`always include the ticket ID`) gets softened or omitted.

`constraint-lint` compares an **original** document against a **compressed / edited** version offline, deterministically, and with **zero third-party dependencies** (Python standard library only). It outputs a human-readable lint report for local development and PR review.

## Scope & Non-Goals

`constraint-lint` is intentionally a **read-only static linter for structured prompts and agent instruction files** (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, system prompts, and Markdown specs):

- **Offline & deterministic**: Zero third-party dependencies (Python 3.11+ standard library only), no LLM API calls, no network access.
- **High-signal structured checks**: Best used with `--bullets-only`, `--sections`, backticked identifiers (`` `--dry-run` ``, `` `API_KEY` ``, `` `src/config.py` ``), numeric boundaries, and explicit `<!-- must-keep -->` locks.
- **Report-only by default**: Outputs warnings for human review (exits `0` unless `--fail-on-warn` is passed) and never modifies files.
- **Bilingual**: Supports both **English** and **Japanese**.

**Non-goals**: `constraint-lint` is **not** a semantic paraphrase checker for free-form prose or long narrative summaries. Pure lexical matching cannot reliably judge free-form paraphrasing in prose; use `--bullets-only` and `--sections` to keep signal-to-noise high.

## Detected Constraint Categories

| Category | Flag | Examples (EN / JA) |
| --- | --- | --- |
| **Identifier** | `identifier` | Backticked flags, env vars, paths, commands: `` `--dry-run` ``, `` `API_KEY` ``, `` `config/secrets.yaml` `` |
| **Locked** | `locked` | Any line marked with `<!-- must-keep -->` or `<!-- constraint-lint:lock -->` |
| **Boundary** | `boundary` | `>= 2`, `under 500 chars`, `within 1 minute` ↔ `60s`, `2-5 items` / `三つまで`, `500文字以内` |
| **Negation** | `negation` | `never`, `do not`, `must not`, `forbid`, `avoid` / `禁止`, `しないこと`, `やめて`, `控えて` |
| **Exception** | `exception` | `unless`, `except when`, `only if`, `however`, `otherwise` / `ただし`, `を除く`, `場合に限り` |
| **Obligation** | `obligation` | `must`, `always`, `required`, `mandatory`, `ensure` / `必須`, `必ず`, `常に`, `〜てください` |
| **Custom** | `custom` | Project-specific regex rules defined in `[[custom_patterns]]` in `.constraint-lint.toml` |

## Installation

Requires Python 3.11 or newer.

```bash
# Install from a local checkout
pip install -e .

# Or run directly without installation
PYTHONPATH=src python -m constraint_lint examples/original_prompt.md examples/compressed_prompt.md
```

## Quick Start (CLI)

```bash
# 1. Compare two files directly
constraint-lint examples/original_prompt.md examples/compressed_prompt.md

# 2. Compare edited prompt(s) directly against a Git base ref (ideal for PRs)
constraint-lint --base origin/main prompts/system.md
constraint-lint --base HEAD~1 "prompts/*.md" --format markdown

# 3. Structured JSON or GitHub Actions annotations
constraint-lint original.md compressed.md --format json --output report.json
constraint-lint original.md compressed.md --format github

# 4. Check only specific categories
constraint-lint original.md compressed.md --categories negation,boundary
```

### Example Output

```text
[WARN] Missing Negation: "Do not expose API keys or access tokens in any response" (original_prompt.md:L4)
       Reason: No matching negation constraint found in compressed text.
[WARN] Missing Obligation: "Always mask credit card numbers before logging" (original_prompt.md:L6)
       Reason: Related topic appears in compressed text, but the obligation qualifier was not matched.
[WARN] Missing Boundary: "under 500 characters" (original_prompt.md:L9)
       Reason: Numeric boundary was not found in compressed text.
[WARN] Missing Boundary: "under 20%" (original_prompt.md:L14)
       Reason: Numeric boundary was not found in compressed text.
[WARN] Missing Exception: "Escalate billing disputes to tier-2 support unless the refund amount is under 20%" (original_prompt.md:L14)
       Reason: Related topic appears in compressed text, but the exception qualifier was not matched.
[WARN] Missing Obligation: "Required: include the support ticket ID in every closing message" (original_prompt.md:L15)
       Reason: Related topic appears in compressed text, but the obligation qualifier was not matched.

Summary: 6 potential constraint drops detected (10 constraints checked).
```

## Configuration (`.constraint-lint.toml`)

`constraint-lint` automatically discovers `.constraint-lint.toml` (or `[tool.constraint-lint]` in `pyproject.toml`) using Python 3.11's built-in `tomllib` — still zero external dependencies:

```toml
categories = ["identifier", "locked", "boundary", "negation", "exception", "obligation", "custom"]
threshold = 0.45
include_code_blocks = false
bullets_only = true
sections = ["Rules", "Safety", "Constraints"]

# Suppress known benign phrases / false positives (regex)
ignore_patterns = [
  "example placeholder",
  "^Note:",
]

# Project-specific terms or rules that must not disappear when editing
[[custom_patterns]]
name = "compliance"
pattern = "GDPR|SOC2|PII"
```

Pass `--config path/to/config.toml` to load a specific file, or `--no-config` to ignore local config files.

## GitHub Action Usage

### Option A: Git Diff Mode (recommended for PRs)

Check modified prompt files directly against your PR base branch — no need to keep separate `original` and `compressed` files:

```yaml
name: Prompt Constraint Lint

on:
  pull_request:
    paths:
      - "prompts/**"

jobs:
  lint-prompts:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Check edited prompts against base branch
        id: lint
        uses: Koconoha/constraint-lint@v0.3.0
        with:
          base_ref: origin/${{ github.base_ref }}
          files: "AGENTS.md prompts/*.md"
          bullets_only: "true"
          sections: "Rules,Safety"
          format: markdown
          write_summary: "true"
          fail_on_warn: "false"
```

### Option B: Two-File Comparison Mode

```yaml
      - name: Check compressed prompt for dropped constraints
        id: lint
        uses: Koconoha/constraint-lint@v0.3.0
        with:
          original: prompts/system_prompt_full.md
          compressed: prompts/system_prompt_compact.md
          format: markdown
          write_summary: "true"
          fail_on_warn: "false"
```

### Posting Results as a Pull Request Comment

You can combine `outputs.report_path` with `actions/github-script` to post the Markdown table directly onto pull requests:

```yaml
      - name: Comment report on PR
        if: github.event_name == 'pull_request' && steps.lint.outputs.dropped_count != '0'
        uses: actions/github-script@v7
        with:
          script: |
            const fs = require('fs');
            const body = fs.readFileSync('${{ steps.lint.outputs.report_path }}', 'utf8');
            await github.rest.issues.createComment({
              owner: context.repo.owner,
              repo: context.repo.repo,
              issue_number: context.issue.number,
              body,
            });
```

## Bilingual Support (English & Japanese)

Both English and Japanese prompts are supported out of the box, including compound terms and localized units (`文字`, `秒`, `回`, `以上`, `以内`, `未満`, `ただし`, `禁止`, `必須`, etc.):

```bash
constraint-lint examples/original_prompt_ja.md examples/compressed_prompt_ja.md
```

## CLI Options

| Option | Default | Description |
| --- | --- | --- |
| `--base GIT_REF` | — | Compare working-tree file(s) / globs against `GIT_REF` (e.g. `origin/main`, `HEAD~1`). |
| `--bullets-only` | `false` | Check only Markdown bullet items and explicitly locked (`<!-- must-keep -->`) lines. |
| `--sections LIST` | all | Comma-separated Markdown heading keywords to scan (e.g. `Rules,Safety`). |
| `--config PATH` | auto | Path to `.constraint-lint.toml` or `pyproject.toml`. |
| `--no-config` | `false` | Disable automatic config file discovery. |
| `--format` | `text` | Output format: `text`, `markdown`, `json`, or `github`. |
| `--categories` | all | Comma-separated subset of `negation,boundary,exception,obligation,identifier,locked,custom`. |
| `--threshold` | `0.45` | Minimum topic keyword overlap ratio (`0.0` to `1.0`). |
| `--include-code-blocks` | `false` | Scan inside fenced Markdown code blocks as well. |
| `--output` | stdout | Write report to a file path instead of stdout. |
| `--fail-on-warn` | `false` | Exit with status code `1` when potential drops are detected. |
| `--version` | — | Print package version and exit. |

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## Roadmap

Planned directions while keeping the core CLI offline and zero-dependency:

- Further precision improvements for rule-based matching (compound clauses, cross-sentence alignment, and additional EN/JA constraint idioms).
- Optional, opt-in lightweight semantic verification (e.g. a small distilled offline NLI model as an optional extra) for paraphrased constraints that pure lexical rules cannot catch, without changing the zero-dependency default install.

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Released under the [MIT License](LICENSE).

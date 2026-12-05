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

## Scope & Design Philosophy

`constraint-lint` is intentionally a **read-only static linter**:

- **Offline & deterministic**: No LLM API calls, no network access, no external packages.
- **Report-only by default**: Outputs warnings for human review (exits with status `0` unless `--fail-on-warn` is explicitly passed).
- **Non-mutating**: Never edits or rewrites your prompt files.
- **Bilingual**: Supports both **English** and **Japanese** constraint patterns out of the box.

## Detected Constraint Categories

| Category | Flag | Examples (EN / JA) |
| --- | --- | --- |
| **Negation** | `negation` | `never`, `do not`, `must not`, `forbid`, `avoid` / `禁止`, `しないこと`, `してはならない` |
| **Boundary** | `boundary` | `>= 2`, `under 500 chars`, `within 30 seconds`, `up to 3 retries` / `3回以上`, `500文字以内`, `30秒未満` |
| **Exception** | `exception` | `unless`, `except when`, `only if`, `however`, `otherwise` / `ただし`, `を除く`, `場合に限り` |
| **Obligation** | `obligation` | `must`, `always`, `required`, `mandatory`, `ensure` / `必須`, `必ず`, `常に`, `しなければならない` |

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
# Default terminal text output
constraint-lint examples/original_prompt.md examples/compressed_prompt.md

# Markdown table (ideal for GitHub PR comments & Step Summaries)
constraint-lint original.md compressed.md --format markdown

# Structured JSON output
constraint-lint original.md compressed.md --format json --output report.json

# Check only boundaries and negations
constraint-lint original.md compressed.md --categories negation,boundary

# GitHub Actions warning annotations
constraint-lint original.md compressed.md --format github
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

## GitHub Action Usage

Add a workflow step to automatically report potential constraint drops in your GitHub Actions job summary:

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

      - name: Check compressed prompt for dropped constraints
        id: lint
        uses: Koconoha/constraint-lint@v0.1.0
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
| `--format` | `text` | Output format: `text`, `markdown`, `json`, or `github`. |
| `--categories` | all | Comma-separated subset of `negation,boundary,exception,obligation`. |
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

# Contributing to constraint-lint

Thank you for your interest in contributing to `constraint-lint`!

## Development Setup

`constraint-lint` has zero runtime dependencies and uses Python's standard `unittest` framework.

```bash
python -m pip install --no-build-isolation --no-deps -e .
python -m unittest discover -s tests -v
```

## Scope Guidelines

To keep `constraint-lint` fast, portable, and easy to adopt in CI:

- Keep runtime dependencies at zero (Python 3.10+ standard library only).
- Keep the tool deterministic and offline (no network calls or LLM API calls).
- Keep the tool focused on static linting and human-readable reporting.

## Submitting Pull Requests

1. Add or update unit tests in `tests/` covering your change.
2. Run `python -m unittest discover -s tests -v` and verify all tests pass.
3. Keep pull requests focused and concise.

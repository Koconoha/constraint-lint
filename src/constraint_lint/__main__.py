"""Allow running the package via `python -m constraint_lint`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

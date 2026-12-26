"""Allow running the CLI via `python -m semantic_layer`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

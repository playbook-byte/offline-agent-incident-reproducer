"""Run the same validated command used by the installed console entry point."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

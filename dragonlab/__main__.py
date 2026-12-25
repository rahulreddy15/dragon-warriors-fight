"""Allow running the launcher via `python3 -m dragonlab`."""
from dragonlab.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

"""Run the command line with ``python -m learnyourcode``."""

import sys

if not sys.flags.safe_path:
    # `python -m` looks for modules in the current folder first. If that is the project being read, a file
    # there named like one of Python's own modules would run, so stop looking there before importing more.
    del sys.path[0]

from learnyourcode.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

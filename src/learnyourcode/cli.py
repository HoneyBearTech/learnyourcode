"""Command-line entry point."""

import argparse
from collections.abc import Sequence

from learnyourcode import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="learnyourcode",
        description="Guided tours and hands-on repair drills using your own Python project.",
        epilog="Early development: tours and drills are not built yet.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments and return the exit status."""
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0

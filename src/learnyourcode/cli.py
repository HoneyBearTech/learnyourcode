"""Command-line entry point."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from learnyourcode import __version__
from learnyourcode.python_reader import read_project
from learnyourcode.reading import FolderError, show
from learnyourcode.tour import write_tour

NOT_A_FOLDER = 3


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        """An error can repeat what was typed, so it is made fit to print like everything else."""
        super().error(show(message))


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="learnyourcode",
        description="Guided tours and hands-on repair drills using your own Python project.",
        epilog="Early development: the repair drills are not built yet.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(title="commands", dest="command", metavar="<command>")
    tour = commands.add_parser(
        "map",
        help="print a guided tour of a Python project",
        description="Print a guided tour of a Python project in plain English. "
        "The project is only read: nothing in it is run or changed.",
    )
    tour.add_argument("folder", help="the project's folder, for example . for the current one")
    return parser


def _print(text: str) -> None:
    """Print text even if the terminal can't show some of its characters."""
    encoding = sys.stdout.encoding or "utf-8"
    sys.stdout.write(text.encode(encoding, "backslashreplace").decode(encoding))


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments, run the command and return the exit status."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command is None:
        parser.print_help()
        return 0
    if not arguments.folder:  # would otherwise mean the current folder
        print("learnyourcode: the folder's name is empty; use . for the current folder", file=sys.stderr)
        return NOT_A_FOLDER
    try:
        project = read_project(Path(arguments.folder))
    except FolderError:
        print(f"learnyourcode: can't open a folder at: {show(arguments.folder)}", file=sys.stderr)
        return NOT_A_FOLDER
    _print(write_tour(project))
    return 0

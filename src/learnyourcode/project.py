"""What is known about a project, in terms that fit any programming language.

A language's own module fills this in; the tour reads it. Nothing here depends on Python.
"""

from dataclasses import dataclass, field

from learnyourcode.reading import Listing, Skipped

# Ways a program touches the outside world.
FILES = "files"
NETWORK = "the network"
ENVIRONMENT = "environment variables"
DATABASE = "a database"
COMMANDS = "other programs"

# Why something couldn't be told.
THROUGH_OBJECT = "calls through an object"
UNKNOWN_NAME = "calls to a name with no single clear meaning"
SEVERAL_DEFINITIONS = "calls to a name that is defined more than once"
CHOSEN_AT_RUN_TIME = "code chosen while the program runs"
LOADED_AT_RUN_TIME = "code loaded while the program runs"
STAR_IMPORT = "imports of everything at once"
DECORATED = "functions handed to a decorator"
MAYBE_FILES = "possible file access"
MAYBE_CONTACT = "possible contact with the outside world"

# Kinds of definitions.
FUNCTION = "function"
METHOD = "method"
CLASS = "class"
UNNAMED = "unnamed function"

# How a program can be started.
INSTALLED = "installed"  # a command that exists once the project is installed
TYPED = "typed"  # a command to type in one of the project's folders
UNCLEAR = "unclear"  # it starts a program, but the exact command isn't certain


@dataclass(frozen=True, slots=True)
class Place:
    """A definition in a file. An empty name stands for the file's own main code.

    `number` tells definitions with the same name in one file apart, in the order they are written.
    """

    path: str
    name: str = ""
    number: int = 1


@dataclass(frozen=True, slots=True)
class Definition:
    name: str  # unique in its file together with a number
    kind: str
    line: int
    length: int
    summary: str
    short: str  # the name as the author wrote it
    inside: str = ""  # the function or method it is written in, if any


@dataclass(frozen=True, slots=True)
class Contact:
    kind: str
    what: str
    place: Place
    line: int


@dataclass(frozen=True, slots=True)
class Start:
    """A place where the program starts, with the command if that is certain."""

    place: Place
    how: str
    command: str = ""
    folder: str = ""  # where to type the command; empty for the project's top folder
    line: int = 0


@dataclass(slots=True)
class FileFacts:
    path: str
    summary: str = ""
    is_test: bool = False
    definitions: dict[tuple[str, int], Definition] = field(default_factory=dict)
    # For a file that only offers what other files define: each name, and what it stands for.
    passed_on: list[tuple[str, Place]] = field(default_factory=list)


@dataclass(slots=True)
class Project:
    listing: Listing
    language: str
    files: dict[str, FileFacts] = field(default_factory=dict)
    skipped: list[Skipped] = field(default_factory=list)
    limits: list[str] = field(default_factory=list)
    starts: list[Start] = field(default_factory=list)
    unknown_commands: list[tuple[str, str]] = field(default_factory=list)
    start_notes: list[str] = field(default_factory=list)
    # Who uses whom, with the first line where that happens.
    calls: dict[tuple[Place, Place], int] = field(default_factory=dict)
    # Outside package -> file -> whether every import there happens only in some cases.
    packages: dict[str, dict[str, bool]] = field(default_factory=dict)
    unclear_packages: dict[str, dict[str, bool]] = field(default_factory=dict)
    contacts: list[Contact] = field(default_factory=list)
    unsure: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    secrets: list[tuple[str, int]] = field(default_factory=list)

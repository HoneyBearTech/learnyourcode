"""Safe reading of a project folder that is not trusted.

This part knows nothing about any programming language: the caller says which files count, and parses them.
Nothing here runs, imports or changes the project. Links are never followed, only ordinary files are
opened, and every limit below is documented in docs/interfaces.md.
"""

import itertools
import os
import re
import stat
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 20_000_000
MAX_FILES = 2_000
MAX_ENTRIES = 100_000
MAX_DEPTH = 25
MAX_TEXT = 200

# Folders that never hold the project's own code, whatever the language.
LEFT_OUT_FOLDERS = frozenset({".git", ".hg", ".svn", "build", "dist", "node_modules"})

HIDDEN = "[hidden: it looks like a secret]"

# Every repeat has an upper bound, so a hostile file can't make the search extremely slow.
_TELLTALE_NAME = (
    r"(?:passw(?:or)?d|passphrase|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential)"
)
_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY"),
    re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}"),  # AWS key ID
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),  # Google API key
    re.compile(r"gh[pousr]_[0-9A-Za-z]{20}|github_pat_[0-9A-Za-z_]{20}"),
    re.compile(r"glpat-[0-9A-Za-z_-]{20}"),
    re.compile(r"xox[abeoprs]-[0-9A-Za-z-]{10}"),  # Slack
    re.compile(r"(?:sk|rk)_live_[0-9A-Za-z]{16}|\bsk-[0-9A-Za-z_-]{20}"),
    re.compile(r"\beyJ[0-9A-Za-z_-]{10,2000}\.eyJ[0-9A-Za-z_-]{10}"),  # JSON web token
    # A web address with a password in it. A placeholder such as {password} is fine.
    re.compile(r"[a-z][a-z0-9+.-]{1,20}://[^\s/:@\"']{0,100}:(?![{<$%])[^\s/@\"']{1,200}@", re.IGNORECASE),
    # A quoted value given to a name such as password, secret, token or api_key.
    re.compile(
        _TELLTALE_NAME + r"[\w-]{0,40}[\"']?\]?\s{0,10}(?::[^=\"'\n]{1,60})?[=:]\s{0,10}[rbu]{0,2}"
        r"(?P<quote>\"\"\"|'''|\"|')(?:(?!(?P=quote))[^\n]){3}",
        re.IGNORECASE,
    ),
)
# In text we are about to show, an unquoted value counts too.
_SPOKEN_SECRET = re.compile(
    _TELLTALE_NAME + r"[\w-]{0,40}[\"']?\s{0,10}(?:[=:]|\bis\b)\s{0,10}\S", re.IGNORECASE
)

_ESCAPE_SEQUENCE = re.compile(
    r"(?:\x1b\[|\x9b)[0-?]{0,100}[ -/]{0,100}[@-~]"  # colours, cursor movement
    r"|(?:\x1b[\]PX^_]|[\x9d\x90\x98\x9e\x9f])[^\x07\x1b\x9c]{0,1000}(?:\x07|\x1b\\|\x9c)?"  # titles, links
    r"|\x1b[ -/]{0,10}[0-~]?"
)


class FolderError(Exception):
    """The folder to read is missing, is not a folder or can't be opened."""


@dataclass(frozen=True)
class Skipped:
    path: str
    reason: str


@dataclass(frozen=True)
class Selection:
    """Which files a language is interested in."""

    suffixes: tuple[str, ...]
    left_out: frozenset[str] = frozenset()  # more folders to leave out
    left_out_marker: str = ""  # a folder with a file of this name is left out too


@dataclass
class Listing:
    """What a walk of the project found. Paths are relative to the root and use forward slashes."""

    root: Path
    files: list[str] = field(default_factory=list)
    left_out: list[str] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)
    limits: list[str] = field(default_factory=list)


class CannotRead(Exception):
    """One file can't be read; the message says why, in plain words."""


def _printable(text: str) -> str:
    """Remove everything that could control a terminal or disguise the text."""
    kept = []
    for char in _ESCAPE_SEQUENCE.sub("", text[: MAX_TEXT * 20]):
        category = unicodedata.category(char)
        if char.isspace():
            kept.append(" ")
        elif category == "Cs":  # a byte in a file name that isn't valid text
            kept.append("?")
        elif not category.startswith("C"):
            kept.append(char)
    return "".join(kept).strip()


def _shortened(text: str) -> str:
    """Cut a long text, between words if possible."""
    if len(text) <= MAX_TEXT:
        return text
    cut = text[: MAX_TEXT - 3]
    return cut[: cut.rfind(" ") if " " in cut[MAX_TEXT // 2 :] else None].rstrip() + "..."


def show(text: str) -> str:
    """Make text from the project fit to print: cleaned, shortened, and hidden if it looks like a secret."""
    cleaned = _printable(text)
    # Checked before it is shortened, so that a secret can't slip through with its end cut off.
    for candidate in (text[: MAX_TEXT * 20], cleaned):
        if _SPOKEN_SECRET.search(candidate) or any(p.search(candidate) for p in _SECRET_PATTERNS):
            return HIDDEN
    return _shortened(cleaned)


def summarize(description: str) -> str:
    """The first sentence of an author's description, fit to print."""
    paragraph = re.split(r"\n[ \t]*\n", description.strip()[: MAX_TEXT * 20], maxsplit=1)[0]
    # Lines such as "~~~~~" only underline a title.
    paragraph = "\n".join(line for line in paragraph.split("\n") if re.search(r"\w", line))
    # A sentence ends at . ! or ? before a space, unless a small letter follows or it is "e.g." or "i.e.".
    end = re.search(r"(?<!\be\.g)(?<!\bi\.e)[.!?](?=\s+[^a-z\s]|\s*$)", paragraph)
    return show(" ".join((paragraph[: end.end()] if end else paragraph).split()))


def secret_lines(text: str) -> list[int]:
    """The numbers of the lines that seem to hold a secret. The values are never returned."""
    return [
        number
        for number, line in enumerate(text.split("\n"), start=1)
        if any(pattern.search(line) for pattern in _SECRET_PATTERNS)
    ]


def _resolved(path: Path) -> Path | None:
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError):  # RuntimeError: a loop of links, before Python 3.13
        return None


def _is_inside(path: Path, root: Path) -> bool:
    target = _resolved(path)
    return target is not None and target.is_relative_to(root)


def _entries(folder: Path, limit: int) -> list[os.DirEntry[str]]:
    with os.scandir(folder) as found:
        return sorted(itertools.islice(found, limit), key=lambda entry: entry.name)


def list_project(folder: Path, selection: Selection) -> Listing:
    """Find a project's files of code, nearest the top first."""
    root = _resolved(folder)
    try:
        if root is None or not root.is_dir():
            raise FolderError
        _entries(root, 1)
    except (OSError, ValueError) as error:
        raise FolderError from error

    listing = Listing(root)
    waiting = deque([("", 0)])
    budget = MAX_ENTRIES
    while waiting:
        prefix, depth = waiting.popleft()
        try:
            entries = _entries(root / prefix, budget + 1)
        except OSError:
            listing.skipped.append(Skipped(prefix, "the folder can't be opened"))
            continue
        if len(entries) > budget:
            listing.limits.append(f"I stopped after looking at {MAX_ENTRIES:,} files and folders.")
            return listing
        budget -= len(entries)
        if prefix and any(entry.name == selection.left_out_marker for entry in entries):
            listing.left_out.append(prefix)
            continue
        for entry in entries:
            path = prefix + entry.name
            is_link, is_folder = entry.is_symlink(), entry.is_dir(follow_symlinks=False)
            if (is_link or is_folder) and not _is_inside(root / path, root):
                listing.skipped.append(Skipped(path, "a link that leads outside the project"))
            elif is_link:
                pass  # it leads to something inside the project, which the walk meets anyway
            elif is_folder:
                if entry.name in LEFT_OUT_FOLDERS or entry.name in selection.left_out:
                    listing.left_out.append(path + "/")
                elif depth >= MAX_DEPTH:
                    listing.skipped.append(Skipped(path + "/", f"more than {MAX_DEPTH} folders deep"))
                else:
                    waiting.append((path + "/", depth + 1))
            elif entry.name.lower().endswith(selection.suffixes):
                if len(listing.files) >= MAX_FILES:
                    listing.limits.append(f"I stopped after {MAX_FILES:,} files of code.")
                    return listing
                listing.files.append(path)
    return listing


def read_bytes(root: Path, path: str) -> bytes:
    """Read one ordinary file inside the root, or say why not."""
    full = root / path
    if not _is_inside(full, root):
        raise CannotRead("it leads outside the project")
    # No link is followed and a pipe can't make us wait, even if the file changed since the walk.
    flags = os.O_RDONLY
    for name in ("O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC", "O_BINARY"):
        flags |= getattr(os, name, 0)
    try:
        if not stat.S_ISREG(os.lstat(full).st_mode):
            raise CannotRead("not an ordinary file")
        with open(os.open(full, flags), "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise CannotRead("not an ordinary file")
            data = file.read(MAX_FILE_BYTES + 1)
    except OSError as error:
        raise CannotRead("the file can't be opened") from error
    if len(data) > MAX_FILE_BYTES:
        raise CannotRead(f"bigger than {MAX_FILE_BYTES:,} bytes")
    return data

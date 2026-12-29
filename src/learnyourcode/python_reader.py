"""What a Python project contains, worked out from its text alone.

This and `python_contacts.py` are the only parts that know about Python as a language. Files are parsed
with the standard library and never imported or run. Whatever can't be known for certain is recorded as
unsure, never guessed.
"""

import ast
import builtins
import codecs
import contextlib
import functools
import io
import itertools
import keyword
import os
import re
import sys
import tokenize
import tomllib
import unicodedata
import warnings
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from learnyourcode.project import (
    CHOSEN_AT_RUN_TIME,
    CLASS,
    DECORATED,
    ENVIRONMENT,
    FUNCTION,
    INSTALLED,
    LOADED_AT_RUN_TIME,
    MAYBE_CONTACT,
    MAYBE_FILES,
    METHOD,
    SEVERAL_DEFINITIONS,
    STAR_IMPORT,
    THROUGH_OBJECT,
    TYPED,
    UNCLEAR,
    UNKNOWN_NAME,
    UNNAMED,
    Contact,
    Definition,
    FileFacts,
    Place,
    Project,
    Start,
)
from learnyourcode.python_contacts import CONTACT_MODULES, CONTACTS, FILE_METHODS, HARMLESS, NEEDED_TARGETS
from learnyourcode.reading import (
    MAX_TOTAL_BYTES,
    CannotRead,
    Selection,
    Skipped,
    list_project,
    read_bytes,
    secret_lines,
    summarize,
)

SELECTION = Selection(
    suffixes=(".py", ".pyw"),
    left_out=frozenset(
        {
            ".eggs",
            ".mypy_cache",
            ".nox",
            ".pytest_cache",
            ".ruff_cache",
            ".tox",
            ".venv",
            "__pycache__",
            "site-packages",
            "venv",
        }
    ),
    left_out_marker="pyvenv.cfg",  # a virtual environment, whatever its name
)
# How complicated one file, and all files together, may be. A "part" is a piece of Python's syntax tree.
MAX_PARTS = 200_000
MAX_TOTAL_PARTS = 4_000_000
MAX_NAME = 250
MAX_KEY_PARTS = 1_000  # in a line of pyproject.toml
# How many imports may be followed, in all, to find out which commands surely start the program.
MAX_START_STEPS = 200_000

# Only encodings known to decode quickly. Some others take extremely long on a file built for that.
_ENCODINGS = re.compile(
    r"utf-8(-sig)?|ascii|iso8859-\d+|cp\d+|koi8-[a-z]|mac-[a-z]+|gb\w+|big5\w*|euc_\w+|shift_jis\w*"
)
_TOKEN = re.compile(r"\w+|[^\w \t]")
# As Python splits code: any character above ASCII can be part of a name until it is checked, much later.
_IMPORT = re.compile(r"(?<![0-9A-Za-z_\x80-\U0010ffff])(?:import|from)(?![0-9A-Za-z_\x80-\U0010ffff])")
_IMPORTED = re.compile(
    r"(?:[ \t\f]|\\\n)*+"
    r"(?:(?P<sign>[.,])|(?!(?:import|from)(?![0-9A-Za-z_\x80-\U0010ffff]))(?P<name>[0-9A-Za-z_\x80-\U0010ffff]++))"
)
# The fields of the syntax tree that hold names; other texts, such as strings, may be long.
_NAME_FIELDS = ("name", "id", "attr", "arg", "asname", "module", "names", "rest")
_TOO_LONG = "_name_that_is_too_long_"
_ENVIRONMENTS = ("os.environ", "os.environb")
_CHOSEN = frozenset({"builtins.getattr"})
_PLAIN_PATH = re.compile(r"\w[\w./-]*", re.ASCII)
_ADDRESS = re.compile(r"\w[\w+.-]*://.")
_NETWORK_ADDRESS = re.compile(r"(?:https?|ftp)://.", re.IGNORECASE)
# Decorators that only adjust a function; anything else might hand it to a framework that calls it.
_PLAIN_DECORATORS = frozenset(
    {
        "builtins.property",
        "builtins.staticmethod",
        "builtins.classmethod",
        "abc.abstractmethod",
        "contextlib.contextmanager",
        "contextlib.asynccontextmanager",
        "dataclasses.dataclass",
        "enum.unique",
        "functools.cache",
        "functools.cached_property",
        "functools.lru_cache",
        "functools.total_ordering",
        "functools.wraps",
        "typing.final",
        "typing.overload",
        "typing.override",
        "typing.runtime_checkable",
    }
)
_BUILTINS = frozenset(dir(builtins))
_LITERALS = (ast.Constant, ast.JoinedStr, ast.List, ast.Dict, ast.Set, ast.Tuple, ast.ListComp, ast.DictComp)
# Code in these may never run, or run only sometimes.
_SOMETIMES = (ast.If, ast.Try, ast.TryStar, ast.Match, ast.While, ast.For, ast.AsyncFor)
_LOCALS = ".<locals>."  # as in Python's own names for functions inside functions

_Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True, slots=True)
class Reference:
    """A dotted name that came from an import.

    `module` can only be files and folders; a part of `rest` can also be a name written inside one. One
    import statement shares its `module` between all its names. `base` is the folder a relative import
    starts from.
    """

    module: tuple[str, ...]
    rest: tuple[str, ...] = ()
    base: str | None = None

    @property
    def parts(self) -> tuple[str, ...]:
        return self.module + self.rest

    def extended(self, more: Iterable[str]) -> "Reference":
        return Reference(self.module, (*self.rest, *more), self.base)

    def __str__(self) -> str:
        return ".".join(self.parts)


@dataclass(frozen=True, slots=True)
class Local:
    """A function or class defined in the same file."""

    name: str


# What a name stands for; None means it can't be told from the text.
Meaning = Reference | Local | None


def _loads_code(meaning: Meaning) -> bool:
    """Whether a name gives access to loading more code, or to running text as code."""
    if not isinstance(meaning, Reference) or meaning.base is not None:
        return False
    name = str(meaning)
    return name in {"builtins", "builtins.__import__", "builtins.eval", "builtins.exec", "importlib"} or (
        name.startswith(("importlib.", "runpy.", "pkgutil."))
        and not name.startswith(("importlib.metadata", "importlib.resources"))
    )


@dataclass(slots=True)
class _Parsed:
    """One file: the facts for the tour, and the loose ends that need the other files."""

    facts: FileFacts
    exports: dict[str, Meaning] = field(default_factory=dict)
    how_many: Counter[str] = field(default_factory=Counter)  # definitions with the same name
    main_line: int = 0
    only_imports: bool = False
    loads_code: bool = False
    imports: dict[Reference, bool] = field(default_factory=dict)  # and whether it is always conditional
    # The last item says what the first argument is; see `_FileReader.first_argument`.
    calls: list[tuple[Place, Reference | Local, int, str]] = field(default_factory=list)
    uses: list[tuple[Place, Reference, int]] = field(default_factory=list)  # maybe of environment variables
    unsure: list[tuple[str, int]] = field(default_factory=list)


# --- One file -----------------------------------------------------------------------------------------


class _Scope:
    """The names one block of code can see, and the place its calls belong to."""

    def __init__(
        self, names: dict[str, Meaning], parent: "_Scope | None", owner: Place, is_class: bool = False
    ) -> None:
        self.names = names
        self.parent = parent
        self.owner = owner
        self.is_class = is_class

    def for_functions(self) -> "_Scope":
        """The scope a function defined here looks names up in: it can't see a class's own names."""
        return self.parent if self.is_class and self.parent else self


def _full_name(owner: str, owner_is_class: bool, name: str) -> tuple[str, str]:
    """The name of something defined in `owner`, and the function or method it is hidden inside, if any.

    Deeper levels are left out, so that a name can't grow with each level.
    """
    if not owner:
        return name, ""
    if owner_is_class and "." not in owner:
        return f"{owner}.{name}", ""
    outer = owner.partition(_LOCALS)[0]
    return f"{outer}{_LOCALS}{name}", outer


@functools.lru_cache(maxsize=64)
def _import_base(folder: str, level: int) -> str:
    """The folder a relative import starts from. Cached, so that many imports share one text."""
    levels = PurePosixPath(folder).parts
    # Python refuses an import that climbs above the top; such a name simply leads nowhere.
    return "/".join(levels[: len(levels) - level + 1]) if level <= len(levels) + 1 else "\0"


def _import_references(
    node: ast.Import | ast.ImportFrom, folder: str
) -> Iterator[tuple[str, Reference, Reference]]:
    """Each name an import creates, what the name stands for, and what was imported."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            whole = Reference(tuple(alias.name.split(".")))
            yield (
                alias.asname or whole.module[0],
                whole if alias.asname else Reference(whole.module[:1]),
                whole,
            )
        return
    base = _import_base(folder, node.level) if node.level else None
    module = tuple(node.module.split(".")) if node.module else ()
    for alias in node.names:
        reference = Reference(module, (alias.name,), base)
        yield alias.asname or alias.name, reference, reference


def _names_in(body: Iterable[ast.AST], folder: str, owner: str, is_class: bool) -> dict[str, Meaning]:
    """What each name assigned in one scope stands for. Two different meanings make it None."""
    names: dict[str, Meaning] = {}

    def add(name: str, meaning: Meaning) -> None:
        names[name] = meaning if names.get(name, meaning) == meaning else None

    waiting = list(body)
    while waiting:
        node = waiting.pop()
        if isinstance(node, _Function | ast.ClassDef):
            add(node.name, Local(_full_name(owner, is_class, node.name)[0]))
            continue
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, ast.Import | ast.ImportFrom):
            for name, meaning, _ in _import_references(node, folder):
                if name != "*":
                    add(name, meaning)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            add(node.id, None)
        elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and node.name:
            add(node.name, None)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            add(node.rest, None)
        waiting.extend(ast.iter_child_nodes(node))
    return names


def _is_main_check(node: ast.stmt) -> bool:
    if not (isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and len(node.test.ops) == 1):
        return False
    sides = (node.test.left, node.test.comparators[0])
    return (
        isinstance(node.test.ops[0], ast.Eq)
        and any(isinstance(side, ast.Name) and side.id == "__name__" for side in sides)
        and any(isinstance(side, ast.Constant) and side.value == "__main__" for side in sides)
    )


def _is_test(path: str) -> bool:
    pure = PurePosixPath(path)
    return (
        pure.stem.startswith("test_")
        or pure.stem.endswith("_test")
        or pure.stem == "conftest"
        or not {"test", "tests"}.isdisjoint(pure.parts[:-1])
    )


def _is_import_or_label(node: ast.stmt) -> bool:
    """An import, a description, or a line such as `__all__ = [...]`."""
    if isinstance(node, ast.Assign):
        return all(isinstance(name, ast.Name) and name.id.startswith("__") for name in node.targets)
    is_text = isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    return is_text or isinstance(node, ast.Import | ast.ImportFrom)


class _FileReader:
    """Collects the facts of one file. It keeps its own to-do list, so deep nesting can't exhaust it."""

    def __init__(self, path: str, tree: ast.Module) -> None:
        self.path = path
        self.folder = path.rpartition("/")[0]
        self.facts = FileFacts(path, summarize(ast.get_docstring(tree) or ""), _is_test(path))
        self.parsed = _Parsed(self.facts)
        self.parsed.main_line = next((node.lineno for node in tree.body if _is_main_check(node)), 0)
        self.parsed.only_imports = all(_is_import_or_label(node) for node in tree.body)
        self.has_star = False
        # Names that some function gives a new meaning from the inside, or that belong to a type.
        self.rebound: set[str] = set()
        self.rebound_by_inner: set[str] = set()
        module = _Scope(_names_in(tree.body, self.folder, "", False), None, Place(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                module.names.update(dict.fromkeys(node.names))
                self.rebound.update(node.names)
            elif isinstance(node, ast.Nonlocal):
                self.rebound_by_inner.update(node.names)
            elif isinstance(node, _Function | ast.ClassDef):
                self.rebound.update(parameter.name for parameter in getattr(node, "type_params", ()))
            elif isinstance(node, ast.ImportFrom) and node.names[0].name == "*":
                self.has_star = True
        self.parsed.exports = module.names
        # Each item: a node, the scope it is in, and whether it runs only in some cases.
        self.waiting: list[tuple[ast.AST, _Scope, bool]] = [(tree, module, False)]
        while self.waiting:
            self.visit(*self.waiting.pop())

    def later(self, nodes: Iterable[ast.AST], scope: _Scope, sometimes: bool) -> None:
        self.waiting.extend((node, scope, sometimes) for node in reversed(list(nodes)))

    def unsure(self, reason: str, node: ast.expr | ast.stmt) -> None:
        self.parsed.unsure.append((reason, node.lineno))

    def visit(self, node: ast.AST, scope: _Scope, sometimes: bool) -> None:
        if isinstance(node, _Function | ast.Lambda):
            self.visit_function(node, scope, sometimes)
            return
        if isinstance(node, ast.ClassDef):
            self.visit_class(node, scope, sometimes)
            return
        if isinstance(node, ast.Import | ast.ImportFrom):
            for _, _, imported in _import_references(node, self.folder):
                self.parsed.imports[imported] = self.parsed.imports.get(imported, True) and sometimes
                if imported != Reference(("importlib",)):
                    self.note_loading(imported, node)
            if isinstance(node, ast.ImportFrom) and node.names[0].name == "*":
                self.unsure(STAR_IMPORT, node)
        elif isinstance(node, ast.Call):
            self.visit_call(node, scope)
        elif isinstance(node, ast.Attribute | ast.Name):
            # A chain such as a.b.c is looked at once, as a whole, and then left behind.
            meaning = self.meaning(node, scope)
            self.note_loading(meaning, node)
            if isinstance(meaning, Reference) and ".".join(meaning.parts[:2]) in _ENVIRONMENTS:
                self.parsed.uses.append((scope.owner, meaning, node.lineno))
            start: ast.expr = node
            while isinstance(start, ast.Attribute):
                start = start.value
            if not isinstance(start, ast.Name):
                self.later([start], scope, sometimes)
            return
        elif isinstance(node, ast.AnnAssign):
            # Annotations are descriptions, and often never run. Here and below they are left out.
            self.later([node.target, *([node.value] if node.value else [])], scope, sometimes)
            return
        elif type(node).__name__ == "TypeAlias":  # new in Python 3.12
            return
        self.later(ast.iter_child_nodes(node), scope, sometimes or isinstance(node, _SOMETIMES))

    def note_loading(self, meaning: Meaning, node: ast.expr | ast.stmt) -> None:
        if _loads_code(meaning):
            self.parsed.loads_code = True
            self.unsure(LOADED_AT_RUN_TIME, node)

    def visit_function(self, node: _Function | ast.Lambda, scope: _Scope, sometimes: bool) -> None:
        arguments = node.args
        every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
        every += [extra for extra in (arguments.vararg, arguments.kwarg) if extra]
        body: list[ast.AST]
        if isinstance(node, ast.Lambda):
            body = [node.body]
            owner = self.define(node, "<lambda>", UNNAMED, scope)
        else:
            body = list(node.body)
            self.later(node.decorator_list, scope, sometimes)
            decorators = self.check_decorators(node, scope)
            if "typing.overload" in decorators:  # only a description; the real function comes after it
                owner = scope.owner
            else:
                owner = self.define(node, node.name, METHOD if scope.is_class else FUNCTION, scope)
        defaults = [*arguments.defaults, *(value for value in arguments.kw_defaults if value)]
        self.later(defaults, scope, sometimes)  # they belong to the outer code
        names = _names_in(body, self.folder, owner.name, False)
        names.update({argument.arg: None for argument in every})
        self.later(body, _Scope(names, scope.for_functions(), owner), sometimes)

    def visit_class(self, node: ast.ClassDef, scope: _Scope, sometimes: bool) -> None:
        self.later([*node.decorator_list, *node.bases, *node.keywords], scope, sometimes)
        self.check_decorators(node, scope)
        owner = self.define(node, node.name, CLASS, scope)
        names = _names_in(node.body, self.folder, owner.name, True)
        self.later(node.body, _Scope(names, scope.for_functions(), owner, is_class=True), sometimes)

    def define(
        self, node: _Function | ast.ClassDef | ast.Lambda, short: str, kind: str, scope: _Scope
    ) -> Place:
        name, inside = _full_name(scope.owner.name, scope.is_class, short)
        self.parsed.how_many[name] += 1
        number = self.parsed.how_many[name]
        summary = "" if isinstance(node, ast.Lambda) else summarize(ast.get_docstring(node) or "")
        length = (node.end_lineno or node.lineno) - node.lineno + 1
        self.facts.definitions[name, number] = Definition(
            name, kind, node.lineno, length, summary, name if not inside else short, inside
        )
        return Place(self.path, name, number)

    def check_decorators(self, node: _Function | ast.ClassDef, scope: _Scope) -> set[str]:
        """The full names of the decorators. One that isn't plain is noted."""
        names = set()
        is_plain = True
        for decorator in node.decorator_list:
            called = decorator.func if isinstance(decorator, ast.Call) else decorator
            meaning = self.meaning(called, scope)
            name = str(meaning) if isinstance(meaning, Reference) and meaning.base is None else ""
            names.add(name)
            is_property_part = isinstance(called, ast.Attribute) and called.attr in {
                "setter",
                "getter",
                "deleter",
            }
            is_plain = is_plain and (name in _PLAIN_DECORATORS or is_property_part)
        if not is_plain:
            self.unsure(DECORATED, node)
        return names

    def visit_call(self, node: ast.Call, scope: _Scope) -> None:
        meaning = self.meaning(node.func, scope)
        if meaning is not None:
            self.parsed.calls.append((scope.owner, meaning, node.lineno, self.first_argument(node, scope)))
        elif not isinstance(node.func, ast.Attribute):
            self.unsure(UNKNOWN_NAME, node)
        elif not isinstance(node.func.value, _LITERALS):  # "a".join(...) needs no explaining
            self.unsure(MAYBE_FILES if node.func.attr in FILE_METHODS else THROUGH_OBJECT, node)

    def first_argument(self, node: ast.Call, scope: _Scope) -> str:
        """What a call surely works on: "url", "address" or "text" (such as a file name). Empty if unsure."""
        names = ("file", "filename", "name", "url", "database")
        given = [*node.args, *(keyword.value for keyword in node.keywords if keyword.arg in names)]
        is_plain = not any(isinstance(argument, ast.Starred) for argument in node.args)
        # A third argument, or one called `fileobj`, can be an object to use in place of the file.
        if not given or not is_plain or len(node.args) > 2:
            return ""
        if any(keyword.arg in {None, "fileobj"} for keyword in node.keywords):
            return ""
        first = given[0]
        if isinstance(first, ast.JoinedStr) and first.values:
            first = first.values[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            text = first.value
            if _NETWORK_ADDRESS.match(text):
                return "url"
            if not text or ":memory:" in text or text.startswith(("file:", "data:")):
                return ""
            return "address" if _ADDRESS.match(text) else "text" if "://" not in text else ""
        if isinstance(first, ast.Call):
            meaning = self.meaning(first.func, scope)
            if meaning == Reference(("os",), ("path", "join")):
                return "text"
        return "text" if self.is_path(first, scope) else ""

    def meaning(self, node: ast.expr, scope: _Scope) -> Meaning:
        """What an expression such as `name` or `name.part.part` stands for."""
        attributes: list[str] = []
        while isinstance(node, ast.Attribute):
            attributes.append(node.attr)
            node = node.value
        attributes.reverse()
        if not isinstance(node, ast.Name):
            is_path = len(attributes) == 1 and self.is_path(node, scope)
            return Reference(("pathlib", "Path"), (attributes[0],)) if is_path else None
        found = self.look_up(node.id, scope)
        if not attributes or found is None:
            return found
        if isinstance(found, Reference):
            return found.extended(attributes)
        return Local(f"{found.name}.{attributes[0]}") if len(attributes) == 1 else None

    def is_path(self, node: ast.expr, scope: _Scope) -> bool:
        """Whether this is surely a pathlib path, such as `Path(...)` or `Path.home() / "name"`."""
        for _ in range(10):  # enough for real code, and long chains can't take long
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                node = node.left
            elif isinstance(node, ast.Attribute) and node.attr == "parent":
                node = node.value
            elif isinstance(node, ast.Call):
                function = node.func
                if isinstance(function, ast.Name | ast.Attribute) and self.is_path_class(function, scope):
                    return True
                if not isinstance(function, ast.Attribute):
                    return False
                if function.attr in {"cwd", "home"}:
                    return self.is_path_class(function.value, scope)
                if function.attr not in {"absolute", "expanduser", "joinpath", "resolve", "with_name"}:
                    return False
                node = function.value
            else:
                return False
        return False

    def is_path_class(self, node: ast.expr, scope: _Scope) -> bool:
        names: list[str] = []
        while isinstance(node, ast.Attribute) and len(names) < 2:
            names.insert(0, node.attr)
            node = node.value
        found = self.look_up(node.id, scope) if isinstance(node, ast.Name) else None
        return (
            isinstance(found, Reference)
            and found.base is None
            and (*found.parts, *names) == ("pathlib", "Path")
        )

    def look_up(self, name: str, scope: _Scope) -> Meaning:
        if name in self.rebound:
            return None
        here: _Scope | None = scope
        while here:
            if name in here.names:
                # Seen from a class's own code, a name can still mean something outside the class.
                changes = here.is_class or (name in self.rebound_by_inner and here.parent is not None)
                return None if changes else here.names[name]
            here = here.parent
        # A star import could have replaced a built-in name, so then it isn't certain.
        return Reference(("builtins",), (name,)) if name in _BUILTINS and not self.has_star else None


def decode_python(data: bytes) -> str:
    """Decode Python source the way Python does, including a "coding" line (PEP 263)."""
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        # Compared by its official name: "PunyCode_" and many other spellings mean the same encoding.
        if not _ENCODINGS.fullmatch(codecs.lookup(encoding).name):
            raise CannotRead("its text encoding is not supported")
        text = data.decode(encoding)
    except (SyntaxError, ValueError, LookupError) as error:  # UnicodeDecodeError is a ValueError
        raise CannotRead("its text can't be decoded") from error
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _count_words(text: str) -> int:
    """How many words and signs a file has, but no more than one above the limit."""
    return sum(1 for _ in itertools.islice(_TOKEN.finditer(text), MAX_PARTS + 1))


def _shorten_imported_names(text: str) -> str:
    """Replace every very long name such as a.b.c.d after `import` or `from` by `_TOO_LONG`.

    For each part of an imported name, Python's parser makes a new copy of the name so far, so this has to
    happen before the file is parsed. A comment or a string can hold the same text. That is harmless there,
    and only the parser can surely tell the difference: if it finds `_TOO_LONG` as a name, the file is
    refused.
    """
    pieces: list[str] = []
    copied = position = 0
    while found := _IMPORT.search(text, position):
        position = start = found.end()
        length = 0
        after_name = False
        while True:
            part = _IMPORTED.match(text, position)
            name = part["name"] if part else None
            if part is None or part["sign"] == "," or (name and after_name):  # the end of one name
                if length > MAX_NAME:
                    pieces += [text[copied:start], f" {_TOO_LONG} "]
                    copied = position
                if part is None:
                    break
                start, length = part.end() if part["sign"] else part.start(), 0
            if part["sign"] != ",":
                length += len(_as_python_reads(name)) if name else 1
            position = part.end()
            after_name = name is not None
    return "".join([*pieces, text[copied:]])


def _as_python_reads(name: str) -> str:
    """Python replaces some characters in names by plainer ones, which can be many more."""
    return name if name.isascii() or len(name) > MAX_NAME else unicodedata.normalize("NFKC", name)


def _count_parts(tree: ast.Module) -> int:
    """How many parts the tree has, but no more than one above the limit. An enormous name is refused."""
    count = 0
    waiting: list[ast.AST] = [tree]
    while waiting and count <= MAX_PARTS:
        node = waiting.pop()
        count += 1
        for field_name, value in ast.iter_fields(node):
            if isinstance(value, ast.AST):
                waiting.append(value)
                continue
            if isinstance(value, list):
                waiting.extend(item for item in value if isinstance(item, ast.AST))
            if field_name in _NAME_FIELDS:
                names = value if isinstance(value, list) else [value]
                if any(
                    isinstance(name, str) and (len(name) > MAX_NAME or _TOO_LONG in name) for name in names
                ):
                    raise CannotRead("it has a name that is too long")
    return count


@dataclass(frozen=True, slots=True)
class _Position:
    """What surrounds a piece of code, for `_check_positions`."""

    function: str = ""  # "sync", "async", "lambda" or "comprehension"; empty in a file's or class's own code
    in_loop: bool = False
    functions_around: int = 0


def _check_positions(tree: ast.Module) -> None:
    """Find the common mistakes that Python only reports when it compiles code.

    The code isn't compiled here, because a small file can make that take gigabytes. A few rarer mistakes are
    not found.
    """
    waiting: list[tuple[ast.AST, _Position]] = [(tree, _Position())]
    while waiting:
        node, position = waiting.pop()
        _check_position(node, position)
        function, around = position.function, position.functions_around
        outer: list[ast.AST] = []
        inner: list[ast.AST] = []
        inside = position
        if isinstance(node, _Function):
            outer = [*node.decorator_list, node.args]
            inner = list(node.body)
            inside = _Position(
                "async" if isinstance(node, ast.AsyncFunctionDef) else "sync", False, around + 1
            )
        elif isinstance(node, ast.Lambda):
            outer, inner = [node.args], [node.body]
            inside = _Position("lambda", False, around + 1)
        elif isinstance(node, ast.ClassDef):
            outer, inner = [*node.decorator_list, *node.bases, *node.keywords], list(node.body)
            inside = _Position("", False, around)
        elif isinstance(node, ast.While | ast.For | ast.AsyncFor):
            inner = list(node.body)
            outer = [node.test] if isinstance(node, ast.While) else [node.target, node.iter]
            outer += node.orelse
            inside = _Position(function, True, around)
        elif isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
            first = node.generators[0].iter  # this one part belongs to the code around it
            outer = [first]
            inner = [child for child in ast.iter_child_nodes(node) if child is not node.generators[0]]
            inner += [child for child in ast.iter_child_nodes(node.generators[0]) if child is not first]
            inside = _Position("comprehension", False, around)
        else:
            outer = list(ast.iter_child_nodes(node))
        waiting += [(child, position) for child in outer]
        waiting += [(child, inside) for child in inner]


def _check_position(node: ast.AST, position: _Position) -> None:
    function = position.function
    is_wrong = False
    if isinstance(node, ast.Return):
        is_wrong = function not in {"sync", "async"}
    elif isinstance(node, ast.Yield | ast.YieldFrom):
        is_wrong = function in {"", "comprehension"} or (
            function == "async" and isinstance(node, ast.YieldFrom)
        )
    elif isinstance(node, ast.Await | ast.AsyncFor | ast.AsyncWith):
        is_wrong = function not in {"async", "comprehension"}
    elif isinstance(node, ast.Break | ast.Continue):
        is_wrong = not position.in_loop
    elif isinstance(node, ast.Nonlocal):
        # In a function, the name has to belong to another function around it.
        is_wrong = position.functions_around < (2 if function else 1)
    elif isinstance(node, ast.arguments):
        names = [argument.arg for argument in (*node.posonlyargs, *node.args, *node.kwonlyargs)]
        names += [extra.arg for extra in (node.vararg, node.kwarg) if extra]
        is_wrong = len(names) != len(set(names))
    if is_wrong:
        raise SyntaxError


def _parse_file(path: str, text: str, spend: Callable[[int], None]) -> _Parsed:
    """Parse one file and collect its facts, or say why it can't be read.

    `spend` is told how many parts the file has as soon as that is known, so that a file that can't be read
    counts too.
    """
    # Counted first, because the parser itself needs a lot of memory for a file with very many parts.
    words = _count_words(text)
    spend(words)
    if words > MAX_PARTS:
        raise CannotRead("its code is too complex")
    text = _shorten_imported_names(text)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # a warning would print a line of the project's code
            tree = ast.parse(text)
        parts = _count_parts(tree)
        spend(max(0, parts - words))
        if parts > MAX_PARTS:
            raise CannotRead("its code is too complex")
        _check_positions(tree)
        return _FileReader(path, tree).parsed
    except (SyntaxError, ValueError) as error:
        raise CannotRead("it isn't valid Python (for this version of Python)") from error
    except (RecursionError, MemoryError) as error:
        raise CannotRead("its code is nested too deeply") from error


# --- The whole project --------------------------------------------------------------------------------


class _Unclear(Exception):
    """The name can't be traced to one definition."""


class _Several(_Unclear):
    """The name is defined more than once in one file."""


class _Linker:
    """Connects names across files, following the folders Python would look in."""

    def __init__(self, project: Project, parsed: dict[str, _Parsed]) -> None:
        self.project = project
        self.parsed = parsed
        self.contacts: dict[Contact, None] = {}  # in order, each once
        self.steps_left = MAX_START_STEPS
        # Unreadable files still count: an import of one is not an outside package.
        self.paths = set(project.listing.files)
        self.folders = {""}
        for path in self.paths:
            parts = PurePosixPath(path).parts
            self.folders.update("/".join(parts[:n]) for n in range(1, len(parts)))
        self.top_names = {PurePosixPath(path).stem for path in self.paths}
        self.top_names |= {folder.rpartition("/")[2] for folder in self.folders}

    def top_folder(self, path: str) -> str:
        """The first folder above a file that isn't a package: where its full name starts."""
        folder = path.rpartition("/")[0]
        while folder and f"{folder}/__init__.py" in self.paths:
            folder = folder.rpartition("/")[0]
        return folder

    def import_folders(self, path: str) -> Iterator[str]:
        """Folders that `path` can import from: its own top folder, those above, and a `src` in each."""
        folder = self.top_folder(path)
        while True:
            yield folder
            yield f"{folder}/src".lstrip("/")
            if not folder:
                return
            folder = folder.rpartition("/")[0]

    def walk(self, base: str, reference: Reference) -> tuple[str, tuple[str, ...]] | None:
        """The file a reference leads to from a folder, and the names left to find inside that file."""
        parts = reference.parts
        folder = base
        module = f"{base}/__init__.py".lstrip("/") if reference.base is not None else ""
        if module not in self.paths:
            module = ""
        for index, part in enumerate(parts):
            if module and index >= len(reference.module) and self.defines(module, part, folder):
                return module, parts[index:]
            inner = f"{folder}/{part}".lstrip("/")
            if f"{inner}/__init__.py" in self.paths:
                module = f"{inner}/__init__.py"
            elif f"{inner}.py" in self.paths:
                return f"{inner}.py", parts[index + 1 :]
            elif inner in self.folders:
                module = ""
            else:
                return (module, parts[index:]) if module else None
            folder = inner
        return (module, ()) if module else None

    def defines(self, module: str, name: str, folder: str) -> bool:
        """Whether a package's own code gives `name` a meaning other than the file of that name."""
        parsed = self.parsed.get(module)
        if parsed is None or name not in parsed.exports:
            return False
        meaning = parsed.exports[name]
        if not isinstance(meaning, Reference):
            return True
        if meaning.base is not None:
            return (meaning.base, meaning.parts) != (folder, (name,))
        return meaning.parts[-2:] != (folder.rpartition("/")[2], name)

    def locate(self, reference: Reference, importer: str) -> tuple[str, tuple[str, ...]] | None:
        """The project file a reference leads to, or None if it leads outside the project."""
        if reference.base is not None:
            found = self.walk(reference.base, reference)
            if found is None:
                raise _Unclear
            return found
        top = reference.module[0]
        for index, folder in enumerate(self.import_folders(importer)):
            if index and top in sys.stdlib_module_names:
                return None
            found = self.walk(folder, reference)
            if found:
                return found
        if top not in sys.stdlib_module_names and top in self.top_names:
            raise _Unclear  # something here has that name, but not where Python would surely find it
        return None

    def target(self, meaning: Reference | Local, importer: str) -> Place | str:
        """The definition a name leads to, or the full dotted name if it is outside the project."""
        for _ in range(10):  # a chain of re-exports; ten is plenty, and a circle must end
            if isinstance(meaning, Local):
                how_many = self.parsed[importer].how_many[meaning.name] if importer in self.parsed else 0
                if how_many != 1:
                    raise _Several if how_many else _Unclear
                return Place(importer, meaning.name)
            found = self.locate(meaning, importer)
            if found is None:
                return str(meaning)
            path, rest = found
            parsed = self.parsed.get(path)
            is_missing = len(rest) > len(meaning.rest)  # a part that has to be a file isn't one
            if parsed is None or is_missing or (rest and rest[0] not in parsed.exports):
                raise _Unclear
            if not rest:
                return Place(path)
            following = parsed.exports[rest[0]]
            if following is None:
                raise _Unclear
            if isinstance(following, Local):
                meaning = Local(".".join((following.name, *rest[1:])))
            else:
                meaning = following.extended(rest[1:])
            importer = path
        raise _Unclear

    def link(self) -> None:
        for path, parsed in self.parsed.items():
            self.link_imports(path, parsed)
            for reason, line in parsed.unsure:
                self.unsure(reason, path, line)
            for owner, meaning, line, argument in parsed.calls:
                self.link_call(owner, meaning, line, argument)
            for owner, reference, line in parsed.uses:
                try:
                    used = self.target(reference, path)
                except _Unclear:
                    self.unsure(MAYBE_CONTACT, path, line)
                else:
                    if isinstance(used, str):
                        self.link_environment(owner, used, line)
            if parsed.only_imports:
                self.link_passed_on(path, parsed)
        self.project.contacts = list(self.contacts)

    def unsure(self, reason: str, path: str, line: int) -> None:
        self.project.unsure.setdefault(reason, []).append((path, line))

    def link_imports(self, path: str, parsed: _Parsed) -> None:
        for reference, sometimes in parsed.imports.items():
            if reference.base is not None or reference.module[0] in sys.stdlib_module_names:
                continue
            try:
                if self.locate(reference, path) is not None:
                    continue
                packages = self.project.packages
            except _Unclear:
                packages = self.project.unclear_packages
            users = packages.setdefault(reference.module[0], {})
            users[path] = users.get(path, True) and sometimes

    def link_passed_on(self, path: str, parsed: _Parsed) -> None:
        """The names a file takes from other files only to offer them itself."""
        for name, meaning in sorted(parsed.exports.items(), key=lambda item: item[0]):
            with contextlib.suppress(_Unclear):
                target = self.target(meaning, path) if isinstance(meaning, Reference) else None
                if isinstance(target, Place) and target.name and target.path != path:
                    parsed.facts.passed_on.append((name, target))

    def link_environment(self, place: Place, name: str, line: int) -> bool:
        what = ".".join(name.split(".", 2)[:2])
        if what in _ENVIRONMENTS:
            self.contacts[Contact(ENVIRONMENT, what, place, line)] = None
        return what in _ENVIRONMENTS

    def link_call(self, caller: Place, meaning: Reference | Local, line: int, argument: str) -> None:
        try:
            called = self.target(meaning, caller.path)
        except _Several:
            self.unsure(SEVERAL_DEFINITIONS, caller.path, line)
        except _Unclear:
            # `name.part()` where `part` isn't written in a class here, such as `@app.route()`.
            is_object = isinstance(meaning, Local) and "." in meaning.name.rpartition(_LOCALS)[2]
            self.unsure(THROUGH_OBJECT if is_object else UNKNOWN_NAME, caller.path, line)
        else:
            if isinstance(called, str):
                self.link_outside_call(caller, called, line, argument)
            elif called.name:
                self.project.calls.setdefault((caller, called), line)

    def link_outside_call(self, caller: Place, name: str, line: int, argument: str) -> None:
        if self.link_environment(caller, name, line) or name in HARMLESS:
            return
        if name in CONTACTS and argument in NEEDED_TARGETS.get(name, (argument,)):
            self.contacts[Contact(CONTACTS[name], name.removeprefix("builtins."), caller, line)] = None
        elif name in _CHOSEN:
            self.unsure(CHOSEN_AT_RUN_TIME, caller.path, line)
        elif name in CONTACTS or name.rpartition(".")[0] in CONTACT_MODULES:
            self.unsure(MAYBE_CONTACT, caller.path, line)

    # --- Where the program starts ---

    def find_starts(self, scripts: dict[str, str]) -> None:
        for command, target in scripts.items():
            module, _, function = target.partition(":")
            parts = tuple(part.strip() for part in module.split("."))
            names = tuple(part.strip() for part in function.split(".")) if function.strip() else ()
            place: Place | str | None = None
            with contextlib.suppress(_Unclear):
                place = self.target(Reference(parts, names), "") if names else None
            if isinstance(place, Place):
                self.project.starts.append(Start(place, INSTALLED, command))
            else:
                self.project.unknown_commands.append((command, target))
        for path, parsed in self.parsed.items():
            if path.rpartition("/")[2] == "__main__.py" or parsed.main_line:
                command, folder = self.start_command(path)
                how = TYPED if command else UNCLEAR
                self.project.starts.append(Start(Place(path), how, command, folder, parsed.main_line))

    def start_command(self, path: str) -> tuple[str, str]:
        """The command that surely starts a file and the folder to type it in, or two empty texts."""
        file_folder, _, name = path.rpartition("/")
        is_main_file = name == "__main__.py"
        if not _PLAIN_PATH.fullmatch(path):
            return "", ""
        if not is_main_file and self.finds_everything(path, file_folder, is_module=False):
            return f"python {path}", ""
        folder = self.top_folder(path)
        steps = PurePosixPath(path).relative_to(folder).with_suffix("").parts
        if len(steps) < 2:  # not in a package
            return "", ""
        if is_main_file:
            steps = steps[:-1]
        certain = (
            all(step.isidentifier() and not keyword.iskeyword(step) for step in steps)
            and steps[0] not in sys.stdlib_module_names
            and self.finds_everything(path, folder, is_module=True)
        )
        return (f"python -m {'.'.join(steps)}", folder) if certain else ("", "")

    def finds_everything(self, start: str, folder: str, is_module: bool) -> bool:
        """Whether Python surely finds every project file that is needed when it looks in `folder` first.

        That covers the files `start` imports, the files those import, and so on. With `is_module`, `start`
        is run as part of its package; otherwise it is on its own and can't use relative imports.
        """
        if not is_module and any(reference.base is not None for reference in self.parsed[start].imports):
            return False
        waiting = [start, *(self.packages_above(start, folder) if is_module else ())]
        seen = set(waiting)
        while waiting:
            parsed = self.parsed.get(waiting.pop())
            if parsed is None or parsed.loads_code:
                return False
            for reference in parsed.imports:
                self.steps_left -= 1
                needed = self.files_needed(reference, folder) if self.steps_left >= 0 else None
                if needed is None:
                    return False
                waiting += [path for path in needed if path not in seen]
                seen.update(needed)
        return True

    def packages_above(self, path: str, folder: str) -> list[str]:
        """The `__init__.py` files that run before a file does, up to the folder Python looks in."""
        steps = PurePosixPath(path).relative_to(folder).parts[:-1]
        above = ["/".join((folder, *steps[: n + 1], "__init__.py")).lstrip("/") for n in range(len(steps))]
        return [package for package in above if package in self.paths]

    def files_needed(self, reference: Reference, folder: str) -> list[str] | None:
        """The project files one import runs when Python looks in `folder` first, or None if unsure."""
        if reference.base is not None:
            if not reference.base.startswith(f"{folder}/" if folder else "") or reference.base == folder:
                return None
            found = self.walk(reference.base, reference)
        else:
            top = reference.module[0]
            found = self.walk(folder, reference)
            if found is None and (top in sys.stdlib_module_names or top not in self.top_names):
                return []
            if top in sys.stdlib_module_names:
                return None  # a file with the name of one of Python's own: which one wins isn't certain
        if found is None:
            return None
        path, rest = found
        parsed = self.parsed.get(path)
        if parsed is None or len(rest) > len(reference.rest):
            return None
        if rest and rest[0] != "*" and rest[0] not in parsed.exports:
            return None
        return [path, *self.packages_above(path, folder)]


def _declared_commands(root: Path) -> dict[str, str]:
    """The commands pyproject.toml says the project installs."""
    try:
        text = read_bytes(root, "pyproject.toml").decode("utf-8")
        # A key is on one line. One with very many parts takes the TOML reader of older Pythons very long.
        if any(line.count(".") > MAX_KEY_PARTS for line in text.split("\n")):
            raise CannotRead("a line in it is too complex")
        data = tomllib.loads(text)
    except (ValueError, RecursionError, MemoryError) as error:  # TOML and text errors are ValueErrors
        raise CannotRead("it isn't valid TOML, the format this file should have") from error
    commands: dict[str, str] = {}
    project = data.get("project")
    if isinstance(project, dict):
        for table in ("scripts", "gui-scripts"):
            entries = project.get(table)
            if isinstance(entries, dict):
                commands.update({name: target for name, target in entries.items() if isinstance(target, str)})
    return commands


def read_project(folder: Path) -> Project:
    """Read every Python file in a project and connect what was found."""
    listing = list_project(folder, SELECTION)
    project = Project(listing, "Python", skipped=list(listing.skipped), limits=list(listing.limits))
    parsed: dict[str, _Parsed] = {}
    bytes_left = MAX_TOTAL_BYTES
    parts_left = MAX_TOTAL_PARTS

    def spend(parts: int) -> None:
        nonlocal parts_left
        parts_left -= parts

    for path in listing.files:
        if parts_left <= 0:
            project.limits.append(f"I stopped after {MAX_TOTAL_PARTS:,} parts of code.")
            break
        try:
            data = read_bytes(listing.root, path)
            bytes_left -= len(data)
            if bytes_left < 0:
                project.limits.append(f"I stopped after reading {MAX_TOTAL_BYTES:,} bytes of code.")
                break
            text = decode_python(data)
            # Looked for first, so a file that isn't valid Python is still searched.
            project.secrets.extend((path, line) for line in secret_lines(text))
            parsed[path] = _parse_file(path, text, spend)
            project.files[path] = parsed[path].facts
        except CannotRead as error:
            project.skipped.append(Skipped(path, str(error)))
    scripts: dict[str, str] = {}
    already_listed = any(skipped.path == "pyproject.toml" for skipped in project.skipped)
    if os.path.lexists(listing.root / "pyproject.toml") and not already_listed:
        try:
            scripts = _declared_commands(listing.root)
        except CannotRead as error:
            project.skipped.append(Skipped("pyproject.toml", str(error)))
    if "setup.py" in listing.files:
        project.start_notes.append(
            "There is also a setup.py file, which can create commands when the project is installed. "
            "I couldn't tell whether it does, because finding out would mean running it."
        )
    linker = _Linker(project, parsed)
    linker.link()
    linker.find_starts(scripts)
    return project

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
import keyword
import os
import re
import sys
import tokenize
import tomllib
import warnings
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TypeVar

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
from learnyourcode.python_contacts import CONTACT_MODULES, CONTACTS, FILE_METHODS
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

# Only encodings known to decode quickly. Some others take extremely long on a file built for that.
_ENCODINGS = re.compile(
    r"utf-8(-sig)?|ascii|iso8859-\d+|cp\d+|koi8-[a-z]|mac-[a-z]+|gb\w+|big5\w*|euc_\w+|shift_jis\w*"
)
_TOKEN = re.compile(r"\w+|[^\w \t]")
_ENVIRONMENTS = ("os.environ", "os.environb")
_CHOSEN = frozenset({"builtins.getattr"})
_LOADED = frozenset(
    {
        "builtins.__import__",
        "builtins.eval",
        "builtins.exec",
        "importlib.__import__",
        "importlib.import_module",
        "importlib.reload",
        "importlib.util.module_from_spec",
        "importlib.util.spec_from_file_location",
        "runpy.run_module",
        "runpy.run_path",
    }
)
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


@dataclass(slots=True)
class _Parsed:
    """One file: the facts for the tour, and the loose ends that need the other files."""

    facts: FileFacts
    parts: int = 0
    exports: dict[str, Meaning] = field(default_factory=dict)
    how_many: Counter[str] = field(default_factory=Counter)  # definitions with the same name
    main_line: int = 0
    imports: list[tuple[Reference, bool]] = field(default_factory=list)  # and whether it is conditional
    calls: list[tuple[Place, Reference | Local, int]] = field(default_factory=list)
    uses: list[tuple[Place, int]] = field(default_factory=list)  # of environment variables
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


class _FileReader:
    """Collects the facts of one file. It keeps its own to-do list, so deep nesting can't exhaust it."""

    def __init__(self, path: str, tree: ast.Module, parts: int) -> None:
        self.path = path
        self.folder = path.rpartition("/")[0]
        self.facts = FileFacts(path, summarize(ast.get_docstring(tree) or ""), _is_test(path))
        self.parsed = _Parsed(self.facts, parts)
        self.parsed.main_line = next((node.lineno for node in tree.body if _is_main_check(node)), 0)
        self.has_star = False
        module = _Scope(_names_in(tree.body, self.folder, "", False), None, Place(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                module.names.update(dict.fromkeys(node.names))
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
            self.parsed.imports.extend(
                (imported, sometimes) for _, _, imported in _import_references(node, self.folder)
            )
            if isinstance(node, ast.ImportFrom) and node.names[0].name == "*":
                self.unsure(STAR_IMPORT, node)
        elif isinstance(node, ast.Call):
            self.visit_call(node, scope)
        elif isinstance(node, ast.Attribute | ast.Name):
            # A chain such as a.b.c is looked at once, as a whole, and then left behind.
            meaning = self.meaning(node, scope)
            if isinstance(meaning, Reference) and ".".join(meaning.parts[:2]) in _ENVIRONMENTS:
                self.parsed.uses.append((scope.owner, node.lineno))
            start: ast.expr = node
            while isinstance(start, ast.Attribute):
                start = start.value
            if not isinstance(start, ast.Name):
                self.later([start], scope, sometimes)
            return
        self.later(ast.iter_child_nodes(node), scope, sometimes or isinstance(node, _SOMETIMES))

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
        self.later([arguments], scope, sometimes)  # default values belong to the outer code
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
            name = str(meaning) if isinstance(meaning, Reference) else ""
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
            self.parsed.calls.append((scope.owner, meaning, node.lineno))
        elif not isinstance(node.func, ast.Attribute):
            self.unsure(UNKNOWN_NAME, node)
        elif not isinstance(node.func.value, _LITERALS):  # "a".join(...) needs no explaining
            self.unsure(MAYBE_FILES if node.func.attr in FILE_METHODS else THROUGH_OBJECT, node)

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
        return isinstance(found, Reference) and (*found.parts, *names) == ("pathlib", "Path")

    def look_up(self, name: str, scope: _Scope) -> Meaning:
        here: _Scope | None = scope
        while here:
            if name in here.names:
                return here.names[name]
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


def _check_size(text: str) -> None:
    """Refuse a file that would make the parser itself need a lot of memory.

    That is one with very many words and signs, or with a very long name such as a.b.c.d (an import copies
    the first half of the name again for every part).
    """
    chain = 0
    was_dot = False
    for count, match in enumerate(_TOKEN.finditer(text)):
        piece = match.group()
        if piece == ".":
            was_dot = True
        elif piece not in "\\\n":
            chain = chain + 1 if was_dot else 0
            was_dot = False
        if count >= MAX_PARTS or chain > MAX_NAME:
            raise CannotRead("its code is too complex")


def _count_parts(tree: ast.Module) -> int:
    """How many parts the tree has. A tree with too many, or with an enormous name, is refused."""
    count = 0
    waiting: list[ast.AST] = [tree]
    while waiting:
        node = waiting.pop()
        count += 1
        if count > MAX_PARTS:
            raise CannotRead("its code is too complex")
        for _, value in ast.iter_fields(node):
            if isinstance(value, ast.AST):
                waiting.append(value)
            elif isinstance(value, list):
                waiting.extend(item for item in value if isinstance(item, ast.AST))
                if any(isinstance(item, str) and len(item) > MAX_NAME for item in value):
                    raise CannotRead("it has a name that is too long")
            elif isinstance(value, str) and len(value) > MAX_NAME and not isinstance(node, ast.Constant):
                raise CannotRead("it has a name that is too long")
    return count


_Added = TypeVar("_Added", bound=ast.AST)
_ADDED = "<added>"  # a name no project can use


def _check_it_compiles(tree: ast.Module) -> None:
    """Find the mistakes that only show when Python compiles code, such as a `return` outside a function.

    Compiling runs nothing, but a small file can be built to make it take minutes or fill the memory. So the
    tree is changed first, in ways that change what the code means but not whether it is valid:

    - Python copies a `finally` block to every way out of its `try`: the block is moved next to the `try`.
    - It works out sums of constants, however big: those operators are replaced.
    - It compares all functions that look alike with each other: each gets a number that makes it different.

    The tree must not be used afterwards.
    """
    # The innermost first, so that no `finally` is missed.
    for number, node in enumerate(reversed(list(ast.walk(tree)))):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult | ast.Pow | ast.LShift | ast.Mod):
            node.op = ast.BitAnd()
        for _, body in ast.iter_fields(node):
            if isinstance(body, list) and any(isinstance(item, ast.Try | ast.TryStar) for item in body):
                body[:] = _without_finally(body)
        if isinstance(node, _Function | ast.ClassDef):
            call = ast.Call(ast.Name(_ADDED, ast.Load()), [ast.Constant(number)], [])
            node.body.insert(0, _at(node, ast.Expr(call)))
        elif isinstance(node, ast.Lambda):
            node.body = _at(node.body, ast.Tuple([node.body, ast.Constant(number)], ast.Load()))
        elif isinstance(node, ast.ListComp | ast.SetComp | ast.GeneratorExp):
            node.elt = _at(node.elt, ast.Tuple([node.elt, ast.Constant(number)], ast.Load()))
        elif isinstance(node, ast.DictComp):
            node.key = _at(node.key, ast.Tuple([node.key, ast.Constant(number)], ast.Load()))
    compile(tree, "<project>", "exec", dont_inherit=True)


def _at(old: ast.AST, new: _Added) -> _Added:
    """Give an added part, and what it is made of, the position of an existing one."""
    children: list[ast.AST] = list(ast.iter_child_nodes(new))
    parts: list[ast.AST] = [new, *children]
    parts += [below for child in children for below in ast.iter_child_nodes(child)]
    for part in parts:
        if "lineno" in part._attributes and not hasattr(part, "lineno"):
            ast.copy_location(part, old)
    return new


def _without_finally(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    for statement in body:
        if isinstance(statement, ast.Try | ast.TryStar) and statement.finalbody:
            moved = ast.If(ast.Name(_ADDED, ast.Load()), statement.finalbody, [])
            statement.finalbody = []
            if not statement.handlers:
                statement.handlers = [_at(statement, ast.ExceptHandler(None, None, [ast.Pass()]))]
            yield statement
            yield _at(statement, moved)
        else:
            yield statement


def _parse_file(path: str, text: str) -> _Parsed:
    """Parse one file and collect its facts, or say why it can't be read."""
    _check_size(text)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # a warning would print a line of the project's code
            tree = ast.parse(text)
            parsed = _FileReader(path, tree, _count_parts(tree)).parsed
            _check_it_compiles(tree)
        return parsed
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
            if parsed is None or (rest and rest[0] not in parsed.exports):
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
            for owner, meaning, line in parsed.calls:
                self.link_call(owner, meaning, line)
            for owner, line in parsed.uses:
                self.contacts[Contact(ENVIRONMENT, "os.environ", owner, line)] = None
        self.project.contacts = list(self.contacts)

    def unsure(self, reason: str, path: str, line: int) -> None:
        self.project.unsure.setdefault(reason, []).append((path, line))

    def link_imports(self, path: str, parsed: _Parsed) -> None:
        for reference, sometimes in parsed.imports:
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

    def link_call(self, caller: Place, meaning: Reference | Local, line: int) -> None:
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
                self.link_outside_call(caller, called, line)
            elif called.name:
                self.project.calls.setdefault((caller, called), line)

    def link_outside_call(self, caller: Place, name: str, line: int) -> None:
        if name in CONTACTS:
            self.contacts[Contact(CONTACTS[name], name.removeprefix("builtins."), caller, line)] = None
        elif name in _CHOSEN:
            self.unsure(CHOSEN_AT_RUN_TIME, caller.path, line)
        elif name in _LOADED:
            self.unsure(LOADED_AT_RUN_TIME, caller.path, line)
        elif name.rpartition(".")[0] in CONTACT_MODULES:
            self.unsure(MAYBE_CONTACT, caller.path, line)

    # --- Where the program starts ---

    def find_starts(self, scripts: dict[str, str]) -> None:
        for command, target in scripts.items():
            module, _, function = target.partition(":")
            parts = tuple(f"{module}.{function}".strip(". ").replace(" ", "").split("."))
            place: Place | str | None = None
            with contextlib.suppress(_Unclear):
                place = self.target(Reference(parts[:1], parts[1:]), "")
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
        is_main_file = path.rpartition("/")[2] == "__main__.py"
        if not is_main_file and re.fullmatch(r"\w[\w./-]*", path, re.ASCII) and self.runs_alone(path):
            return f"python {path}", ""
        folder = self.top_folder(path)
        steps = PurePosixPath(path).relative_to(folder).with_suffix("").parts
        if len(steps) < 2:  # not in a package
            return "", ""
        if is_main_file:
            steps = steps[:-1]
        packages = ["/".join((folder, *steps[:n])).lstrip("/") for n in range(1, len(steps) + is_main_file)]
        certain = (
            all(step.isidentifier() and step.isascii() and not keyword.iskeyword(step) for step in steps)
            and steps[0] not in sys.stdlib_module_names
            and all(f"{package}/__init__.py" in self.parsed for package in packages)
        )
        return (f"python -m {'.'.join(steps)}", folder) if certain else ("", "")

    def runs_alone(self, path: str) -> bool:
        """Whether every project file this one imports is found when Python is given just this file."""
        folder = path.rpartition("/")[0]
        for reference, _ in self.parsed[path].imports:
            if reference.base is not None:
                return False
            try:
                found = self.locate(reference, path)
            except _Unclear:
                return False
            beside = self.walk(folder, reference)
            if found != beside:
                return False
            # A file beside it that uses relative imports needs its package, which would be missing.
            if beside and beside[0].rpartition("/")[0] == folder:
                friend = self.parsed.get(beside[0])
                if friend is None or any(used.base is not None for used, _ in friend.imports):
                    return False
        return True


def _declared_commands(root: Path) -> dict[str, str]:
    """The commands pyproject.toml says the project installs."""
    try:
        data = tomllib.loads(read_bytes(root, "pyproject.toml").decode("utf-8"))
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
    for path in listing.files:
        try:
            data = read_bytes(listing.root, path)
            bytes_left -= len(data)
            if bytes_left < 0:
                project.limits.append(f"I stopped after reading {MAX_TOTAL_BYTES:,} bytes of code.")
                break
            text = decode_python(data)
            # Looked for first, so a file that isn't valid Python is still searched.
            project.secrets.extend((path, line) for line in secret_lines(text))
            found = _parse_file(path, text)
        except CannotRead as error:
            project.skipped.append(Skipped(path, str(error)))
            continue
        parts_left -= found.parts
        if parts_left < 0:
            project.limits.append(f"I stopped after {MAX_TOTAL_PARTS:,} parts of code.")
            break
        parsed[path] = found
        project.files[path] = found.facts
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

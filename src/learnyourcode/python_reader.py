"""What a Python project contains, worked out from its text alone.

This is the only part that knows about Python as a language. It parses files with the standard library
and never imports or runs them. Whatever can't be known for certain is recorded as unsure, never guessed.
"""

import ast
import builtins
import contextlib
import os
import sys
import tomllib
import warnings
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from learnyourcode.reading import (
    MAX_TOTAL_BYTES,
    CannotRead,
    Listing,
    Skipped,
    decode_python,
    list_project,
    read_bytes,
    secret_lines,
)

FILES = "files"
NETWORK = "the network"
ENVIRONMENT = "environment variables"
DATABASE = "a database"
COMMANDS = "other programs"

THROUGH_OBJECT = "calls through an object"
UNKNOWN_NAME = "calls to a name with no single clear meaning"
CHOSEN_AT_RUN_TIME = "code chosen while the program runs"
STAR_IMPORT = "star imports"
DECORATED = "functions handed to a decorator"
MAYBE_FILES = "possible file access"

_OS_FILE_CALLS = (
    "open listdir scandir walk mkdir makedirs remove unlink rmdir removedirs rename renames replace link "
    "symlink chmod chown truncate"
)
_PATH_FILE_CALLS = (
    "open read_text read_bytes write_text write_bytes touch mkdir unlink rmdir rename replace iterdir glob "
    "rglob walk chmod symlink_to hardlink_to copy copy_into move move_into"
)
# Names from outside the project that touch the outside world. The longest match wins.
_CONTACTS = {
    "builtins.open": FILES,
    "io.open": FILES,
    "codecs.open": FILES,
    "shutil": FILES,
    "tempfile": FILES,
    "glob.glob": FILES,
    "glob.iglob": FILES,
    "gzip.open": FILES,
    "bz2.open": FILES,
    "lzma.open": FILES,
    "zipfile.ZipFile": FILES,
    "tarfile.open": FILES,
    **{f"os.{name}": FILES for name in _OS_FILE_CALLS.split()},
    **{f"pathlib.Path.{name}": FILES for name in _PATH_FILE_CALLS.split()},
    "socket": NETWORK,
    "urllib.request": NETWORK,
    "http.client": NETWORK,
    "requests": NETWORK,
    "httpx": NETWORK,
    "aiohttp": NETWORK,
    "urllib3": NETWORK,
    "smtplib": NETWORK,
    "ftplib": NETWORK,
    "asyncio.open_connection": NETWORK,
    "asyncio.start_server": NETWORK,
    "os.environ": ENVIRONMENT,
    "os.environb": ENVIRONMENT,
    "os.getenv": ENVIRONMENT,
    "os.getenvb": ENVIRONMENT,
    "os.putenv": ENVIRONMENT,
    "os.unsetenv": ENVIRONMENT,
    "sqlite3": DATABASE,
    "aiosqlite": DATABASE,
    "psycopg": DATABASE,
    "psycopg2": DATABASE,
    "asyncpg": DATABASE,
    "pymysql": DATABASE,
    "MySQLdb": DATABASE,
    "mysql.connector": DATABASE,
    "pyodbc": DATABASE,
    "oracledb": DATABASE,
    "duckdb": DATABASE,
    "pymongo": DATABASE,
    "redis": DATABASE,
    "sqlalchemy.create_engine": DATABASE,
    "sqlalchemy.ext.asyncio.create_async_engine": DATABASE,
    "subprocess": COMMANDS,
    "os.system": COMMANDS,
    "os.popen": COMMANDS,
    "os.startfile": COMMANDS,
    "os.posix_spawn": COMMANDS,
    "os.posix_spawnp": COMMANDS,
    **{f"os.exec{end}": COMMANDS for end in ("l", "le", "lp", "lpe", "v", "ve", "vp", "vpe")},
    **{f"os.spawn{end}": COMMANDS for end in ("l", "le", "lp", "lpe", "v", "ve", "vp", "vpe")},
    "pty.spawn": COMMANDS,
    "asyncio.create_subprocess_exec": COMMANDS,
    "asyncio.create_subprocess_shell": COMMANDS,
}
_LONGEST_CONTACT = max(name.count(".") + 1 for name in _CONTACTS)
_ENVIRONMENTS = ("environ", "environb")
_FILE_METHODS = frozenset({"read_text", "read_bytes", "write_text", "write_bytes"})
_CHOSEN_AT_RUN_TIME = frozenset(
    {
        "builtins.__import__",
        "builtins.eval",
        "builtins.exec",
        "builtins.getattr",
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


@dataclass(frozen=True)
class Reference:
    """A dotted name that came from an import.

    `base` is the folder a relative import starts from. The first `modules` parts can only be files or
    folders; a later part can also be a name written inside one.
    """

    parts: tuple[str, ...]
    base: str | None = None
    modules: int = 1

    def extended(self, more: Iterable[str]) -> "Reference":
        return Reference((*self.parts, *more), self.base, self.modules)

    def __str__(self) -> str:
        return ".".join(self.parts)


@dataclass(frozen=True)
class Local:
    """A function or class defined in the same file."""

    name: str


# What a name stands for; None means it can't be told from the text.
Meaning = Reference | Local | None


@dataclass(frozen=True)
class Definition:
    name: str  # "function", "Class" or "Class.method"
    kind: str  # "function", "class" or "method"
    line: int
    length: int
    summary: str


@dataclass(frozen=True)
class Place:
    """A definition in a file. An empty name stands for the file's own top-level code."""

    path: str
    name: str = ""


@dataclass(frozen=True)
class Contact:
    kind: str
    what: str
    place: Place
    line: int


@dataclass(frozen=True)
class Start:
    """A place where the program starts. `command` is set for a command the project installs."""

    place: Place
    how: str  # "command", "main block" or "package"
    command: str = ""


@dataclass
class FileFacts:
    path: str
    summary: str = ""
    definitions: dict[str, Definition] = field(default_factory=dict)
    exports: dict[str, Meaning] = field(default_factory=dict)
    main_line: int | None = None
    imports: list[Reference] = field(default_factory=list)
    calls: list[tuple[str, Reference | Local, int]] = field(default_factory=list)
    uses: list[tuple[str, Reference, int]] = field(default_factory=list)
    unsure: list[tuple[str, int]] = field(default_factory=list)

    @property
    def is_test(self) -> bool:
        path = PurePosixPath(self.path)
        return (
            path.stem.startswith("test_")
            or path.stem.endswith("_test")
            or path.stem == "conftest"
            or not {"test", "tests"}.isdisjoint(path.parts[:-1])
        )


@dataclass
class Project:
    listing: Listing
    files: dict[str, FileFacts] = field(default_factory=dict)
    skipped: list[Skipped] = field(default_factory=list)
    limits: list[str] = field(default_factory=list)
    starts: list[Start] = field(default_factory=list)
    unknown_commands: list[tuple[str, str]] = field(default_factory=list)
    has_setup_script: bool = False
    calls: list[tuple[Place, Place, int]] = field(default_factory=list)  # caller, called, line
    packages: dict[str, list[str]] = field(default_factory=dict)  # import name -> files
    unclear_packages: dict[str, list[str]] = field(default_factory=dict)
    contacts: list[Contact] = field(default_factory=list)
    unsure: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    secrets: list[tuple[str, int]] = field(default_factory=list)


# --- One file -----------------------------------------------------------------------------------------


class _Scope:
    """The names one block of code can see. In a class, `class_name` is set (empty if it is a nested one)."""

    def __init__(
        self, names: dict[str, Meaning], parent: "_Scope | None", class_name: str | None = None
    ) -> None:
        self.names = names
        self.parent = parent
        self.class_name = class_name

    def for_functions(self) -> "_Scope":
        """The scope a function defined here looks names up in: it can't see a class's own names."""
        return self.parent if self.class_name is not None and self.parent else self


def _first_line(node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    text = (ast.get_docstring(node) or "").strip()
    return text.split("\n", 1)[0]


def _import_references(
    node: ast.Import | ast.ImportFrom, folder: str
) -> Iterator[tuple[str, Reference, Reference]]:
    """Each name an import creates, what the name stands for, and what was imported."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            parts = tuple(alias.name.split("."))
            whole = Reference(parts, modules=len(parts))
            yield alias.asname or parts[0], whole if alias.asname else Reference(parts[:1]), whole
        return
    base = None
    if node.level:
        levels = PurePosixPath(folder).parts
        up = node.level - 1
        # Python refuses an import that climbs above the top; such a name simply leads nowhere.
        base = "/".join(levels[: len(levels) - up]) if up <= len(levels) else "\0"
    module = tuple(node.module.split(".")) if node.module else ()
    for alias in node.names:
        reference = Reference((*module, alias.name), base, len(module))
        yield alias.asname or alias.name, reference, reference


def _names_in(body: Iterable[ast.AST], folder: str, prefix: str) -> dict[str, Meaning]:
    """What each name assigned in one scope stands for. Two different meanings make it None."""
    names: dict[str, Meaning] = {}

    def add(name: str, meaning: Meaning) -> None:
        names[name] = meaning if names.get(name, meaning) == meaning else None

    waiting = list(body)
    while waiting:
        node = waiting.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            add(node.name, Local(prefix + node.name))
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


class _FileReader:
    """Collects the facts of one file. It keeps its own to-do list, so deep nesting can't exhaust it."""

    def __init__(self, path: str, tree: ast.Module) -> None:
        self.folder = path.rpartition("/")[0]
        self.facts = FileFacts(path, summary=_first_line(tree))
        self.facts.main_line = next((node.lineno for node in tree.body if _is_main_check(node)), None)
        self.has_star = False
        module = _Scope(_names_in(tree.body, self.folder, ""), None)
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                module.names.update(dict.fromkeys(node.names))
            elif isinstance(node, ast.ImportFrom) and node.names[0].name == "*":
                self.has_star = True
        self.facts.exports = module.names
        # Each item: a node, the scope it is in, and the definition whose code it belongs to.
        self.waiting: list[tuple[ast.AST, _Scope, str]] = [(tree, module, "")]
        while self.waiting:
            self.visit(*self.waiting.pop())

    def later(self, nodes: Iterable[ast.AST], scope: _Scope, owner: str) -> None:
        self.waiting.extend((node, scope, owner) for node in reversed(list(nodes)))

    def visit(self, node: ast.AST, scope: _Scope, owner: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            self.visit_function(node, scope, owner)
            return
        if isinstance(node, ast.ClassDef):
            self.visit_class(node, scope, owner)
            return
        if isinstance(node, ast.Import | ast.ImportFrom):
            self.facts.imports.extend(imported for _, _, imported in _import_references(node, self.folder))
            if isinstance(node, ast.ImportFrom) and node.names[0].name == "*":
                self.facts.unsure.append((STAR_IMPORT, node.lineno))
        elif isinstance(node, ast.Call):
            self.visit_call(node, scope, owner)
        elif isinstance(node, ast.Name) or (isinstance(node, ast.Attribute) and node.attr in _ENVIRONMENTS):
            meaning = self.meaning(node, scope)
            if isinstance(meaning, Reference) and str(meaning) in {f"os.{name}" for name in _ENVIRONMENTS}:
                self.facts.uses.append((owner, meaning, node.lineno))
        self.later(ast.iter_child_nodes(node), scope, owner)

    def visit_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, scope: _Scope, owner: str
    ) -> None:
        arguments = node.args
        every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
        every += [extra for extra in (arguments.vararg, arguments.kwarg) if extra]
        body: list[ast.AST]
        inside = owner
        prefix = f"{owner}.<inside>."
        if isinstance(node, ast.Lambda):
            body = [node.body]
        else:
            body = list(node.body)
            self.later(node.decorator_list, scope, owner)
            self.check_decorators(node, scope)
            if not owner or scope.class_name:
                inside = f"{owner}.{node.name}" if owner else node.name
                self.define(inside, "method" if owner else "function", node)
                prefix = f"{inside}.<inside>."
        self.later([arguments], scope, owner)  # default values and annotations belong to the outer code
        names = _names_in(body, self.folder, prefix)
        names.update({argument.arg: None for argument in every})
        self.later(body, _Scope(names, scope.for_functions()), inside)

    def visit_class(self, node: ast.ClassDef, scope: _Scope, owner: str) -> None:
        self.later([*node.decorator_list, *node.bases, *node.keywords], scope, owner)
        self.check_decorators(node, scope)
        inside = owner
        prefix = f"{owner}.<inside>."
        if not owner:
            inside = node.name
            prefix = f"{inside}."
            self.define(inside, "class", node)
        names = _names_in(node.body, self.folder, prefix)
        class_name = "" if owner else node.name
        self.later(node.body, _Scope(names, scope.for_functions(), class_name), inside)

    def define(
        self, name: str, kind: str, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    ) -> None:
        length = (node.end_lineno or node.lineno) - node.lineno + 1
        self.facts.definitions[name] = Definition(name, kind, node.lineno, length, _first_line(node))

    def check_decorators(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, scope: _Scope
    ) -> None:
        for decorator in node.decorator_list:
            called = decorator.func if isinstance(decorator, ast.Call) else decorator
            meaning = self.meaning(called, scope)
            name = str(meaning) if isinstance(meaning, Reference) else ""
            is_property_part = isinstance(called, ast.Attribute) and called.attr in {
                "setter",
                "getter",
                "deleter",
            }
            if name not in _PLAIN_DECORATORS and not is_property_part:
                self.facts.unsure.append((DECORATED, node.lineno))
                return

    def visit_call(self, node: ast.Call, scope: _Scope, owner: str) -> None:
        meaning = self.meaning(node.func, scope)
        if meaning is not None:
            self.facts.calls.append((owner, meaning, node.lineno))
            if isinstance(meaning, Reference) and str(meaning) in _CHOSEN_AT_RUN_TIME:
                self.facts.unsure.append((CHOSEN_AT_RUN_TIME, node.lineno))
        elif not isinstance(node.func, ast.Attribute):
            self.facts.unsure.append((UNKNOWN_NAME, node.lineno))
        elif not isinstance(node.func.value, _LITERALS):  # "a".join(...) needs no explaining
            self.facts.unsure.append((THROUGH_OBJECT, node.lineno))
            if node.func.attr in _FILE_METHODS:
                self.facts.unsure.append((MAYBE_FILES, node.lineno))

    def meaning(self, node: ast.expr, scope: _Scope) -> Meaning:
        """What an expression such as `name` or `name.part.part` stands for."""
        attributes: list[str] = []
        while isinstance(node, ast.Attribute):
            attributes.append(node.attr)
            node = node.value
        attributes.reverse()
        if attributes and not isinstance(node, ast.Name):
            return self.path_method(node, attributes, scope)
        if not isinstance(node, ast.Name):
            return None
        found = self.look_up(node.id, scope)
        if not attributes or found is None:
            return found
        if isinstance(found, Reference):
            return found.extended(attributes)
        method = f"{found.name}.{attributes[0]}"
        return Local(method) if len(attributes) == 1 else None

    def path_method(self, node: ast.expr, attributes: list[str], scope: _Scope) -> Meaning:
        """`Path(...).read_text()` and `(Path(...) / "name").read_text()` are certain enough."""
        while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            node = node.left
        if isinstance(node, ast.Call) and len(attributes) == 1:
            function = node.func
            if isinstance(function, ast.Attribute) and function.attr in {"cwd", "home"}:
                function = function.value
            if isinstance(function, ast.Name | ast.Attribute):
                names: list[str] = []
                while isinstance(function, ast.Attribute):
                    names.insert(0, function.attr)
                    function = function.value
                found = self.look_up(function.id, scope) if isinstance(function, ast.Name) else None
                if isinstance(found, Reference) and (*found.parts, *names) == ("pathlib", "Path"):
                    return Reference(("pathlib", "Path", attributes[0]))
        return None

    def look_up(self, name: str, scope: _Scope) -> Meaning:
        here: _Scope | None = scope
        while here:
            if name in here.names:
                return here.names[name]
            here = here.parent
        # A star import could have replaced a built-in name, so then it isn't certain.
        return Reference(("builtins", name)) if name in _BUILTINS and not self.has_star else None


def read_file(path: str, text: str) -> FileFacts:
    """Parse one file and collect its facts, or say why it can't be read."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # a warning would print a line of the project's code
            tree = ast.parse(text)
        return _FileReader(path, tree).facts
    except (SyntaxError, ValueError) as error:
        raise CannotRead("it isn't valid Python (for this version of Python)") from error
    except (RecursionError, MemoryError) as error:
        raise CannotRead("its code is nested too deeply") from error


# --- The whole project --------------------------------------------------------------------------------


class _Unclear(Exception):
    """The name can't be traced to one definition."""


class _Linker:
    """Connects names across files, following the folders Python would look in."""

    def __init__(self, project: Project) -> None:
        self.project = project
        self.files = project.files
        self.contacts: dict[Contact, None] = {}  # in order, each once
        # Unreadable files still count: an import of one is not an outside package.
        self.paths = set(project.listing.files)
        self.folders = {""}
        for path in self.paths:
            self.folders.update(
                "/".join(PurePosixPath(path).parts[:n]) for n in range(1, path.count("/") + 1)
            )
        self.top_names = {PurePosixPath(path).stem for path in self.paths}
        self.top_names |= {folder.rpartition("/")[2] for folder in self.folders}

    def import_folders(self, path: str) -> Iterator[str]:
        """Folders that `path` can import from: its own top folder, those above, and a `src` in each."""
        folder = path.rpartition("/")[0]
        while folder and f"{folder}/__init__.py" in self.paths:
            folder = folder.rpartition("/")[0]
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
            if module and index >= reference.modules and self.defines(module, part, folder):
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
        facts = self.files.get(module)
        if facts is None or name not in facts.exports:
            return False
        meaning = facts.exports[name]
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
        top = reference.parts[0]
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
                if importer not in self.files or meaning.name not in self.files[importer].definitions:
                    raise _Unclear
                return Place(importer, meaning.name)
            found = self.locate(meaning, importer)
            if found is None:
                return str(meaning)
            path, rest = found
            facts = self.files.get(path)
            if facts is None or (rest and rest[0] not in facts.exports):
                raise _Unclear
            if not rest:
                return Place(path)
            following = facts.exports[rest[0]]
            if following is None:
                raise _Unclear
            if isinstance(following, Local):
                meaning = Local(".".join((following.name, *rest[1:])))
            else:
                meaning = following.extended(rest[1:])
            importer = path
        raise _Unclear

    def link(self) -> None:
        for path, facts in self.files.items():
            self.link_imports(path, facts)
            for reason, line in facts.unsure:
                self.unsure(reason, path, line)
            for owner, meaning, line in facts.calls:
                self.link_call(Place(path, owner), meaning, line)
            for owner, meaning, line in facts.uses:
                self.link_contact(Place(path, owner), str(meaning), line)
        self.project.contacts = list(self.contacts)

    def unsure(self, reason: str, path: str, line: int) -> None:
        self.project.unsure.setdefault(reason, []).append((path, line))

    def link_imports(self, path: str, facts: FileFacts) -> None:
        for reference in facts.imports:
            top = reference.parts[0]
            if reference.base is not None or top in sys.stdlib_module_names:
                continue
            try:
                if self.locate(reference, path) is not None:
                    continue
                packages = self.project.packages
            except _Unclear:
                packages = self.project.unclear_packages
            users = packages.setdefault(top, [])
            if path not in users:
                users.append(path)

    def link_call(self, caller: Place, meaning: Reference | Local, line: int) -> None:
        if isinstance(meaning, Local) and "<inside>" in meaning.name:
            return  # a helper defined inside the function that uses it
        try:
            called = self.target(meaning, caller.path)
        except _Unclear:
            # `name.part()` where `part` isn't written in a class here, such as `@app.route()`.
            is_object = isinstance(meaning, Local) and "." in meaning.name
            self.unsure(THROUGH_OBJECT if is_object else UNKNOWN_NAME, caller.path, line)
            return
        if isinstance(called, str):
            self.link_contact(caller, called, line)
        elif called.name:
            self.project.calls.append((caller, called, line))

    def link_contact(self, place: Place, name: str, line: int) -> None:
        parts = name.split(".")
        for size in range(min(len(parts), _LONGEST_CONTACT), 0, -1):
            known = ".".join(parts[:size])
            if known in _CONTACTS:
                what = known if _CONTACTS[known] == ENVIRONMENT else name
                self.contacts[Contact(_CONTACTS[known], what.removeprefix("builtins."), place, line)] = None
                return

    def find_starts(self, scripts: dict[str, str]) -> None:
        for command, target in scripts.items():
            module, _, function = target.partition(":")
            parts = tuple(f"{module}.{function}".strip(". ").replace(" ", "").split("."))
            place: Place | str | None = None
            with contextlib.suppress(_Unclear):
                place = self.target(Reference(parts), "")
            if isinstance(place, Place):
                self.project.starts.append(Start(place, "command", command))
            else:
                self.project.unknown_commands.append((command, target))
        for path, facts in self.files.items():
            if path.rpartition("/")[2] == "__main__.py":
                self.project.starts.append(Start(Place(path), "package"))
            elif facts.main_line is not None:
                self.project.starts.append(Start(Place(path), "main block"))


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
    listing = list_project(folder)
    project = Project(listing, skipped=list(listing.skipped), limits=list(listing.limits))
    budget = MAX_TOTAL_BYTES
    for path in listing.files:
        try:
            data = read_bytes(listing.root, path)
            budget -= len(data)
            if budget < 0:
                project.limits.append(f"I stopped after reading {MAX_TOTAL_BYTES:,} bytes of code.")
                break
            text = decode_python(data)
            # Looked for first, so a file that isn't valid Python is still searched.
            project.secrets.extend((path, line) for line in secret_lines(text))
            project.files[path] = read_file(path, text)
        except CannotRead as error:
            project.skipped.append(Skipped(path, str(error)))
    scripts: dict[str, str] = {}
    if os.path.lexists(listing.root / "pyproject.toml"):
        try:
            scripts = _declared_commands(listing.root)
        except CannotRead as error:
            project.skipped.append(Skipped("pyproject.toml", str(error)))
    project.has_setup_script = "setup.py" in listing.files
    linker = _Linker(project)
    linker.link()
    linker.find_starts(scripts)
    return project

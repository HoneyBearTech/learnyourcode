"""Small projects with known answers."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import MakeProject

from learnyourcode import python_reader
from learnyourcode.project import (
    CHOSEN_AT_RUN_TIME,
    COMMANDS,
    DATABASE,
    DECORATED,
    ENVIRONMENT,
    FILES,
    LOADED_AT_RUN_TIME,
    MAYBE_CONTACT,
    MAYBE_FILES,
    NETWORK,
    SEVERAL_DEFINITIONS,
    STAR_IMPORT,
    THROUGH_OBJECT,
    UNKNOWN_NAME,
    Contact,
    Place,
    Project,
)
from learnyourcode.python_reader import read_project


def call_names(project: Project) -> set[tuple[str, str]]:
    return {
        (f"{caller.path}:{caller.name}", f"{called.path}:{called.name}") for caller, called in project.calls
    }


def test_what_a_file_contains(make_project: MakeProject) -> None:
    code = '''"""First line.

More text."""


def top():
    """Does a job."""

    def inner(): ...


async def later(): ...


class Thing:
    """Holds data."""

    def method(self): ...

    class Nested:
        def hidden(self): ...


if True:
    def conditional(): ...
'''
    facts = read_project(make_project({"app.py": code})).files["app.py"]
    assert facts.summary == "First line."
    assert {(item.name, item.kind) for item in facts.definitions.values()} == {
        ("top", "function"),
        ("later", "function"),
        ("conditional", "function"),
        ("top.<locals>.inner", "function"),
        ("Thing", "class"),
        ("Thing.method", "method"),
        ("Thing.Nested", "class"),
        ("Thing.Nested.<locals>.hidden", "method"),
    }
    top = facts.definitions["top", 1]
    assert top.summary == "Does a job."
    assert (top.line, top.length) == (6, 4)


def test_where_the_program_starts(make_project: MakeProject) -> None:
    root = make_project(
        {
            "pyproject.toml": '[project.scripts]\ntool = "pkg.cli:run"\nlost = "gone:main"\n'
            '[project.gui-scripts]\nwindow = "pkg:show"\n',
            "src/pkg/__init__.py": "from .cli import run as show\n",
            "src/pkg/__main__.py": "",
            "src/pkg/cli.py": "def run(): ...\n",
            "script.py": "if '__main__' == __name__:\n    pass\n",
            "other.py": "if __name__ != '__main__':\n    pass\n",
        }
    )
    project = read_project(root)
    assert {(start.how, start.command, start.place) for start in project.starts} == {
        ("installed", "tool", Place("src/pkg/cli.py", "run")),
        ("installed", "window", Place("src/pkg/cli.py", "run")),
        ("typed", "python -m pkg", Place("src/pkg/__main__.py")),
        ("typed", "python script.py", Place("script.py")),
    }
    assert project.unknown_commands == [("lost", "gone:main")]


@pytest.mark.parametrize(
    ("target", "place"),
    [
        ("tinycli.cli:run", Place("tinycli/cli.py", "run")),  # not the method of the class named `cli`
        ("tinycli:cli.run", Place("tinycli/__init__.py", "cli.run")),
        ("tinycli.gone:run", None),
        ("tinycli.cli.run", None),
        ("tinycli.cli:", None),
        ("tinycli.cli:gone", None),
    ],
)
def test_an_installed_command_is_a_file_and_a_name_in_it(
    make_project: MakeProject, target: str, place: Place | None
) -> None:
    files = {
        "pyproject.toml": f'[project.scripts]\ntool = "{target}"\n',
        "tinycli/__init__.py": "class cli:\n    def run(): ...\n",
        "tinycli/cli.py": "def run(): ...\n",
    }
    project = read_project(make_project(files))
    assert [start.place for start in project.starts] == ([place] if place else [])
    assert project.unknown_commands == ([] if place else [("tool", target)])


@pytest.mark.parametrize(
    "text",
    [
        "not toml",
        "x = " + "[" * 50_000,
        "[project]\nscripts = 3\n",
        "project = 1\n",
        "[project.scripts]\na = 1\n",
    ],
    ids=["invalid", "nested", "wrong table", "wrong project", "wrong value"],
)
def test_an_odd_settings_file_is_no_problem(make_project: MakeProject, text: str) -> None:
    project = read_project(make_project({"pyproject.toml": text, "app.py": ""}))
    assert list(project.files) == ["app.py"]
    assert project.starts == []


def test_calls_are_followed_through_imports(make_project: MakeProject) -> None:
    root = make_project(
        {
            "src/pkg/__init__.py": "from pkg._work import job\nfrom .same import same\n",
            "src/pkg/_work.py": "def job(): helper()\ndef helper(): ...\nclass Box:\n    def make(): ...\n",
            "src/pkg/same.py": "def same(): ...\n",
            "src/pkg/sub/__init__.py": "",
            "src/pkg/sub/deep.py": "from .. import _work as w\nfrom ..same import same\n"
            "def go():\n    w.job()\n    same()\n",
            "tests/test_it.py": "import pkg\nimport pkg._work as short\nfrom pkg import job as j\n"
            "def test():\n    pkg.job()\n    short.helper()\n    j()\n    pkg.same()\n    short.Box.make()\n",
        }
    )
    project = read_project(root)
    assert call_names(project) == {
        ("src/pkg/_work.py:job", "src/pkg/_work.py:helper"),
        ("src/pkg/sub/deep.py:go", "src/pkg/_work.py:job"),
        ("src/pkg/sub/deep.py:go", "src/pkg/same.py:same"),
        ("tests/test_it.py:test", "src/pkg/_work.py:job"),
        ("tests/test_it.py:test", "src/pkg/_work.py:helper"),
        ("tests/test_it.py:test", "src/pkg/same.py:same"),
        ("tests/test_it.py:test", "src/pkg/_work.py:Box.make"),
    }
    assert project.unsure == {}
    assert project.packages == {}


def test_scopes_are_respected(make_project: MakeProject) -> None:
    code = """
def work(): ...
def hidden_by_argument(work): work()
def hidden_by_assignment():
    work = input
    work()
def uses_inner():
    def inner(): work()
    inner()
class Thing:
    def work(self): ...
    def call(self): work()
    made = work()
(lambda work: work())(1)
work()
"""
    project = read_project(make_project({"app.py": code}))
    assert call_names(project) == {
        ("app.py:uses_inner", "app.py:uses_inner.<locals>.inner"),
        ("app.py:uses_inner.<locals>.inner", "app.py:work"),
        ("app.py:Thing.call", "app.py:work"),
        ("app.py:", "app.py:work"),
    }
    assert [line for _, line in project.unsure[UNKNOWN_NAME]] == [3, 6, 13, 14, 14]


@pytest.mark.parametrize(
    "change",
    [
        "job = print",
        "for job in []: ...",
        "with x as job: ...",
        "try: ...\nexcept Exception as job: ...",
        "match 1:\n    case job: ...",
        "match 1:\n    case [*job]: ...",
        "match 1:\n    case {**job}: ...",
        "from other import job",
        "def change():\n    global job\n    job = 1",
    ],
)
def test_a_name_with_two_meanings_is_not_guessed(make_project: MakeProject, change: str) -> None:
    project = read_project(make_project({"app.py": f"def job(): ...\n{change}\njob()\n", "other.py": ""}))
    assert project.calls == {}
    assert len(project.unsure[UNKNOWN_NAME]) == 1


def test_what_cannot_be_told(make_project: MakeProject) -> None:
    code = """
import importlib, functools
from other import *
import app_framework
def f(thing):
    thing.save()
    thing.read_text()
    "a".join([])
    getattr(thing, "x")()
    importlib.import_module("m")
    importlib.metadata.version("m")
@app_framework.route("/")
def page(): ...
@functools.cache
def plain(): ...
class C:
    @property
    def p(self): ...
    @p.setter
    def p(self, v): ...
"""
    unsure = read_project(make_project({"app.py": code, "other.py": ""})).unsure
    lines = {reason: [line for _, line in spots] for reason, spots in unsure.items()}
    assert lines[STAR_IMPORT] == [3]
    assert lines[THROUGH_OBJECT] == [6]
    assert lines[MAYBE_FILES] == [7]
    assert lines[LOADED_AT_RUN_TIME] == [10]
    assert 13 in lines[DECORATED] and 15 not in lines[DECORATED]
    # The star import could have replaced `getattr`, so even that name isn't certain.
    assert 9 in lines[UNKNOWN_NAME]


def test_code_chosen_at_run_time(make_project: MakeProject) -> None:
    code = "getattr(x, 'y')()\n__import__('m')\nexec('1')\neval('1')\n"
    unsure = read_project(make_project({"app.py": code})).unsure
    assert [line for _, line in unsure[CHOSEN_AT_RUN_TIME]] == [1]
    assert [line for _, line in unsure[LOADED_AT_RUN_TIME]] == [2, 3, 4]


@pytest.mark.parametrize(
    ("code", "kind", "what"),
    [
        ("open('x')", FILES, "open"),
        ("import shutil\nshutil.copy('a', 'b')", FILES, "shutil.copy"),
        ("from pathlib import Path\nPath('x').read_text()", FILES, "pathlib.Path.read_text"),
        ("import pathlib as p\n(p.Path.home() / 'a' / 'b').write_text('')", FILES, "pathlib.Path.write_text"),
        ("import socket\nsocket.socket()", NETWORK, "socket.socket"),
        ("import urllib.request\nurllib.request.urlopen('https://x')", NETWORK, "urllib.request.urlopen"),
        ("from http import client\nclient.HTTPConnection('x')", NETWORK, "http.client.HTTPConnection"),
        ("import requests as r\nr.get('x')", NETWORK, "requests.get"),
        ("def f():\n    import httpx\n    httpx.get('x')", NETWORK, "httpx.get"),
        ("import aiohttp\naiohttp.ClientSession()", NETWORK, "aiohttp.ClientSession"),
        ("import os\nos.environ['x']", ENVIRONMENT, "os.environ"),
        ("from os import environ as e\ne.get('x')", ENVIRONMENT, "os.environ"),
        ("import os\nos.getenv('x')", ENVIRONMENT, "os.getenv"),
        ("import sqlite3\nsqlite3.connect('x')", DATABASE, "sqlite3.connect"),
        ("import subprocess\nsubprocess.run(['x'])", COMMANDS, "subprocess.run"),
        ("import os\nos.system('x')", COMMANDS, "os.system"),
        ("from os import popen\npopen('x')", COMMANDS, "os.popen"),
        ("import os\nos.path.exists('x')", FILES, "os.path.exists"),
        ("from os.path import getsize\ngetsize('x')", FILES, "os.path.getsize"),
        ("import os\nos.stat('x')", FILES, "os.stat"),
        ("import os\nos.chdir('x')", FILES, "os.chdir"),
        ("import os\nos.getcwd()", FILES, "os.getcwd"),
        ("import os\nos.fstat(3)", FILES, "os.fstat"),
        ("import os\nos.environb['x']", ENVIRONMENT, "os.environb"),
        ("import zipfile\nzipfile.ZipFile('x.zip')", FILES, "zipfile.ZipFile"),
        ("import zipfile\nzipfile.ZipFile(file='x.zip')", FILES, "zipfile.ZipFile"),
        ("import gzip, os\ngzip.open(os.path.join(a, b))", FILES, "gzip.open"),
        ("import gzip\nfrom pathlib import Path\ngzip.open(Path('x') / 'y')", FILES, "gzip.open"),
        ("import sqlite3\nsqlite3.connect(f'x-{a}.db')", DATABASE, "sqlite3.connect"),
        ("import sqlalchemy\nsqlalchemy.create_engine('sqlite:///x')", DATABASE, "sqlalchemy.create_engine"),
        ("import os\nos.listdir('x')", FILES, "os.listdir"),
        ("import os\nos.scandir('x')", FILES, "os.scandir"),
        ("from pathlib import Path\nPath('x').exists()", FILES, "pathlib.Path.exists"),
        ("from pathlib import Path\nPath('x').is_file()", FILES, "pathlib.Path.is_file"),
        ("from pathlib import Path\nPath('x').stat()", FILES, "pathlib.Path.stat"),
        ("from pathlib import Path\nPath('x').iterdir()", FILES, "pathlib.Path.iterdir"),
        ("from pathlib import Path\n(Path(__file__).parent / 'x').glob('*')", FILES, "pathlib.Path.glob"),
    ],
)
def test_contact_with_the_outside_world(make_project: MakeProject, code: str, kind: str, what: str) -> None:
    contacts = read_project(make_project({"app.py": code + "\n"})).contacts
    assert [(contact.kind, contact.what) for contact in contacts] == [(kind, what)]


@pytest.mark.parametrize(
    "code",
    [
        "from urllib.parse import quote\nquote('x')",
        "import os\nos.path.join('a')",
        "def open(x): ...\nopen('x')",
        "import os\nos.fspath(x)",
        "from pathlib import Path\nPath('x').with_suffix('')",
    ],
)
def test_harmless_code_is_not_called_contact(make_project: MakeProject, code: str) -> None:
    project = read_project(make_project({"app.py": code + "\n"}))
    assert project.contacts == []
    assert MAYBE_CONTACT not in project.unsure


@pytest.mark.parametrize(
    "code",
    [
        "import socket\nsocket.htons(1)",
        "import sqlite3\nsqlite3.complete_statement('x')",
        "from subprocess import list2cmdline\nlist2cmdline([])",
        "import requests\nrequests.new_thing()",
        "import os\nos.new_thing()",
        "import os\nos.path.new_thing()",
        "import tempfile\ntempfile.SpooledTemporaryFile()",
        "import zipfile, io\nzipfile.ZipFile(io.BytesIO())",
        "import zipfile\nzipfile.ZipFile(*x)",
        "import gzip, io\ngzip.GzipFile(fileobj=io.BytesIO())",
        "import gzip\ngzip.GzipFile('name', fileobj=x)",
        "import tarfile\ntarfile.open('name', 'r', x)",
        "import urllib.request\nurllib.request.urlopen('data:,hello')",
        "import urllib.request\nurllib.request.urlopen('file:///x')",
        "import urllib.request\nurllib.request.urlopen(x)",
        "import sqlite3\nsqlite3.connect(':memory:')",
        "import sqlite3\nsqlite3.connect('')",
        "import sqlalchemy\nsqlalchemy.create_engine('sqlite:///:memory:')",
        "import sqlalchemy\nsqlalchemy.create_engine('sqlite://')",
    ],
)
def test_other_functions_of_those_modules_are_unsure(make_project: MakeProject, code: str) -> None:
    project = read_project(make_project({"app.py": code + "\n"}))
    assert project.contacts == []
    assert project.unsure == {MAYBE_CONTACT: [("app.py", 2)]}


def test_a_projects_own_environ_is_not_python_s(make_project: MakeProject) -> None:
    own = {"pkg/__init__.py": "", "pkg/os.py": "environ = {}\n"}
    use = "environ['x']\nenviron.get('x')\n"
    project = read_project(make_project({**own, "pkg/app.py": "from .os import environ\n" + use}))
    assert project.contacts == []
    project = read_project(make_project({"pkg/lost.py": "from .gone.os import environ\n" + use}))
    assert project.contacts == []


@pytest.mark.parametrize(
    "code",
    [
        "def work(): ...\nclass C:\n    value = work()\n    def work(self): ...",
        "def f():\n    def work(): ...\n    def g():\n        nonlocal work\n        work = 1\n    work()",
        "def work(): ...\ndef f():\n    global work\n    work = print\nwork()",
        "def work(): ...\nwork = print\nwork()",
    ],
)
def test_a_name_that_changes_is_not_guessed(make_project: MakeProject, code: str) -> None:
    project = read_project(make_project({"app.py": code + "\n"}))
    assert not [called for _, called in call_names(project) if called.endswith("work")]
    assert UNKNOWN_NAME in project.unsure


@pytest.mark.parametrize("future", ["from __future__ import annotations\n", ""])
def test_annotations_are_not_running_code(make_project: MakeProject, future: str) -> None:
    code = (
        "import os\ndef work(): ...\nx: work() = 1\ny: os.environ['a']\n"
        "def f(a: work(), *b: open('x')) -> work(): ...\nclass C:\n    z: open('x')\n"
    )
    project = read_project(make_project({"app.py": future + code}))
    assert project.files and project.calls == {} and project.contacts == []


def test_default_values_are_running_code(make_project: MakeProject) -> None:
    code = "def work(): ...\ndef f(a=work(), *, b, c=work()): ...\nx: int = work()\n"
    project = read_project(make_project({"app.py": code}))
    assert call_names(project) == {("app.py:", "app.py:work")}


@pytest.mark.skipif(sys.version_info < (3, 12), reason="this way of writing types is new in 3.12")
def test_names_of_types_hide_other_names(make_project: MakeProject) -> None:
    code = "def work(): ...\ntype X = work()\ndef f[work: open('x')](): work()\n"
    project = read_project(make_project({"app.py": code}))
    assert project.calls == {} and project.contacts == []


@pytest.mark.parametrize(
    ("code", "loads"),
    [
        ("import importlib\nload = importlib.import_module\nload('requests')", True),
        ("from importlib import import_module", True),
        ("import importlib as i\nf(i)", True),
        ("import importlib.util", True),
        ("x = __import__", True),
        ("x = [exec]", True),
        ("from builtins import eval as e", True),
        ("import importlib.metadata\nimportlib.metadata.version('x')", False),
        ("from importlib import resources", False),
        ("import json", False),
    ],
)
def test_any_way_to_load_code_is_noted(make_project: MakeProject, code: str, loads: bool) -> None:
    project = read_project(make_project({"app.py": code + "\n"}))
    assert (LOADED_AT_RUN_TIME in project.unsure) == loads


def test_outside_packages(make_project: MakeProject) -> None:
    root = make_project(
        {
            "app.py": "import os, json.decoder\nimport numpy.linalg\nfrom yaml import load\nimport helper\n"
            "import broken\nimport migrations\nimport far\nfrom . import nothing\nfrom ... import too_high\n",
            "helper.py": "import json\njson.mine()\n",
            "broken.py": "def (",
            "migrations/env.py": "",
            "tools/far.py": "",
            "tools/json.py": "def mine(): ...\n",
            "tools/near.py": "import json\njson.mine()\n",
        }
    )
    project = read_project(root)
    assert project.packages == {"numpy": {"app.py": False}, "yaml": {"app.py": False}}
    # A folder or a distant file with the same name proves nothing either way.
    assert set(project.unclear_packages) == {"migrations", "far"}
    # Beside its own json.py, `json` is that file. Elsewhere it is Python's.
    assert call_names(project) == {("tools/near.py:", "tools/json.py:mine")}


def test_imports_that_go_in_circles_end(make_project: MakeProject) -> None:
    root = make_project({"a.py": "from b import x\nx()\n", "b.py": "from a import x\n"})
    assert len(read_project(root).unsure[UNKNOWN_NAME]) == 1


@pytest.mark.parametrize(
    "path", ["test_a.py", "a_test.py", "conftest.py", "tests/helper.py", "pkg/test/data.py"]
)
def test_test_files_are_recognised(make_project: MakeProject, path: str) -> None:
    assert read_project(make_project({path: ""})).files[path].is_test


def test_ordinary_files_are_not_called_tests(make_project: MakeProject) -> None:
    assert not read_project(make_project({"testing.py": ""})).files["testing.py"].is_test


def test_inner_functions_have_their_own_place(make_project: MakeProject) -> None:
    code = """
def work(): ...
def outer():
    def inner():
        def innermost(): work()
        work()
        open('x')
    return [lambda: work()]
class C:
    def m(self):
        def inner(): work()
class D:
    class E:
        def n(self): work()
"""
    project = read_project(make_project({"app.py": code}))
    assert call_names(project) == {
        ("app.py:outer.<locals>.innermost", "app.py:work"),
        ("app.py:outer.<locals>.inner", "app.py:work"),
        ("app.py:outer.<locals>.<lambda>", "app.py:work"),
        ("app.py:C.m.<locals>.inner", "app.py:work"),
        ("app.py:D.E.<locals>.n", "app.py:work"),
    }
    assert project.contacts == [Contact(FILES, "open", Place("app.py", "outer.<locals>.inner"), 7)]


def test_several_definitions_of_one_name_are_kept_apart(make_project: MakeProject) -> None:
    code = """
if x:
    def entry(): one()
else:
    def entry(): two()
def one(): ...
def two(): ...
entry()
"""
    project = read_project(make_project({"app.py": code, "other.py": "from app import entry\nentry()\n"}))
    definitions = project.files["app.py"].definitions
    assert (definitions["entry", 1].line, definitions["entry", 2].line) == (3, 5)
    assert set(project.calls) == {
        (Place("app.py", "entry", 1), Place("app.py", "one")),
        (Place("app.py", "entry", 2), Place("app.py", "two")),
    }
    assert project.unsure == {SEVERAL_DEFINITIONS: [("app.py", 8), ("other.py", 2)]}


def test_overload_descriptions_are_not_definitions(make_project: MakeProject) -> None:
    code = "from typing import overload\n@overload\ndef f(a: int): ...\n@overload\ndef f(a: str): ...\n"
    project = read_project(make_project({"app.py": code + "def f(a): ...\nf(1)\n"}))
    assert project.files["app.py"].definitions["f", 1].line == 6
    assert call_names(project) == {("app.py:", "app.py:f")}


@pytest.mark.parametrize(
    ("files", "path", "command", "folder"),
    [
        ({"__main__.py": ""}, "__main__.py", "", ""),
        ({"tool/__main__.py": ""}, "tool/__main__.py", "", ""),
        ({"pkg/__init__.py": "", "pkg/__main__.py": ""}, "pkg/__main__.py", "python -m pkg", ""),
        (
            {"src/pkg/__init__.py": "", "src/pkg/tools/__init__.py": "", "src/pkg/tools/__main__.py": ""},
            "src/pkg/tools/__main__.py",
            "python -m pkg.tools",
            "src",
        ),
        ({"json/__init__.py": "", "json/__main__.py": ""}, "json/__main__.py", "", ""),
        ({"a-b/__init__.py": "", "a-b/__main__.py": ""}, "a-b/__main__.py", "", ""),
        ({"pkg/__init__.py": "def (", "pkg/__main__.py": ""}, "pkg/__main__.py", "", ""),
        ({"run.py": "import helper\nMAIN", "helper.py": ""}, "run.py", "python run.py", ""),
        ({"run.py": "import helper\nMAIN", "helper.py": "from . import x"}, "run.py", "", ""),
        ({"run.py": "import helper\nMAIN", "helper.py": "def ("}, "run.py", "", ""),
        ({"run.py": "from . import x\nMAIN"}, "run.py", "", ""),
        # The same goes for what those files import in turn.
        ({"run.py": "import a\nMAIN", "a.py": "import b", "b.py": "from . import c"}, "run.py", "", ""),
        ({"run.py": "import a.b\nMAIN", "a/b.py": "from .. import c", "c.py": ""}, "run.py", "", ""),
        (
            {"run.py": "import a.b\nMAIN", "a/__init__.py": "", "a/b.py": "from . import c", "a/c.py": ""},
            "run.py",
            "python run.py",
            "",
        ),
        ({"run.py": "from a import gone\nMAIN", "a.py": ""}, "run.py", "", ""),
        (
            {"run.py": "import a\nMAIN", "a.py": "import importlib\nimportlib.import_module(x)"},
            "run.py",
            "",
            "",
        ),
        ({"run.py": "import json\nMAIN", "json.py": ""}, "run.py", "", ""),
        (
            {"pkg/__init__.py": "", "pkg/__main__.py": "import myhelper", "pkg/myhelper.py": ""},
            "pkg/__main__.py",
            "",
            "",
        ),
        ({"pkg/__init__.py": "import x", "pkg/__main__.py": "", "pkg/x.py": ""}, "pkg/__main__.py", "", ""),
        ({"odd name.py": "MAIN"}, "odd name.py", "", ""),
        ({"tools/run.py": "import helper\nMAIN", "helper.py": ""}, "tools/run.py", "", ""),
        ({"tools/run.py": "import far\nMAIN", "lib/far.py": ""}, "tools/run.py", "", ""),
        (
            {"src/pkg/__init__.py": "", "src/pkg/run.py": "from . import x\nMAIN", "src/pkg/x.py": ""},
            "src/pkg/run.py",
            "python -m pkg.run",
            "src",
        ),
        (
            {"pkg/__init__.py": "", "pkg/run.py": "import pkg.x\nMAIN", "pkg/x.py": ""},
            "pkg/run.py",
            "python -m pkg.run",
            "",
        ),
    ],
)
def test_a_start_command_is_only_given_when_certain(
    make_project: MakeProject, files: dict[str, str], path: str, command: str, folder: str
) -> None:
    main_block = "if __name__ == '__main__': ...\n"
    project = read_project(
        make_project({name: text.replace("MAIN", main_block) for name, text in files.items()})
    )
    (start,) = project.starts
    assert (start.place, start.command, start.folder) == (Place(path), command, folder)
    assert start.how == ("typed" if command else "unclear")


def test_conditional_imports_are_marked(make_project: MakeProject) -> None:
    code = """
if x: import one
try: import two
except ImportError: import three
import four
if x: import four
def f(): import five
"""
    packages = read_project(make_project({"app.py": code})).packages
    assert {name: users["app.py"] for name, users in packages.items()} == {
        "one": True,
        "two": True,
        "three": True,
        "four": False,
        "five": False,
    }


@pytest.mark.parametrize(
    "code",
    [
        "return 1",
        "break",
        "def f(a, a): ...",
        "def f():\n    try: ...\n    finally:\n        try: ...\n        finally: break",
        "class C:\n    return 1",
        "def f():\n    class C:\n        yield",
        "yield 1",
        "x = [(yield) for a in b]",
        "async def f(): yield from x",
        "await x",
        "def f(): await x",
        "async def f(): lambda: await x",
        "def f():\n    async with x: ...",
        "def f():\n    async for x in y: ...",
        "continue",
        "for x in y: ...\nelse: break",
        "while x:\n    def f(): break",
        "while x:\n    class C: continue",
        "lambda a, *a: 1",
        "nonlocal x",
        "def f(): nonlocal x",
        "class C: nonlocal x",
    ],
)
def test_code_that_does_not_compile_is_not_read(make_project: MakeProject, code: str) -> None:
    project = read_project(make_project({"app.py": code + "\n"}))
    assert [skipped.reason for skipped in project.skipped] == [
        "it isn't valid Python (for this version of Python)"
    ]


def test_valid_code_is_not_refused(make_project: MakeProject) -> None:
    code = """
from __future__ import annotations
def f():
    for x in y:
        try:
            return 2 ** 3 * "a" % 4
        except A: ...
        else: continue
        finally:
            with a, b: break
    else:
        while x:
            if x: break
    try: ...
    except* B: ...
    match z:
        case 1 + 2j: ...
        case {"a": 1, **rest}: return
    lambda: (yield)
    yield from [x for x in (yield)]
    def g(x=(yield)): nonlocal z
    class C: nonlocal z
async def h():
    async for x in y: continue
    async with x: await y
    yield [await x async for x in y]
"""
    assert list(read_project(make_project({"app.py": code})).files) == ["app.py"]


HOSTILE = {
    # Each of these once took minutes or gigabytes.
    "environ chain": "x" + ".environ" * 30_000,
    "environ chains": ("x" + ".environ" * 240 + "\n") * 400,
    "long class name": "class " + "C" * 120_000 + ":\n" + " def a():0\n" * 11_000,
    "allowed class name": "class " + "C" * 250 + ":\n" + " def a():0\n" * 15_000,
    "long module name": f"from {'.'.join('a' * 14_000)} import " + ",".join(f"x{n}" for n in range(5_000)),
    "allowed module name": f"from {'.'.join('a' * 125)} import " + ",".join(f"x{n}" for n in range(50_000)),
    "deep long names": "".join(" " * n + f"def {'f' * 240}{n}():\n" for n in range(97))
    + (" " * 97 + "def g():0\n") * 7_000,
    "many parts": "a\n" * 499_000,
    # Compiling these took gigabytes or minutes, which is why nothing is compiled.
    "functions that look alike": "lambda:0\n" * 45_000,
    "names in a match": f"match x:\n case [{','.join(f'a{n}' for n in range(8_000))}]: ...\n",
    "constant sums": "x=" + "+".join(["'" + "a" * 100 + "'"] * 9_000),
    # The parser copies the first half of an imported name again for every part.
    "dots and spaces": "import a" + " . a" * 99_000,
    "dots and form feeds": "import a" + ".\fa" * 99_000,
    "dots and new lines": "import a" + ".\\\na" * 65_000,
    "dots and combining marks": "import a" + ".a\u0301" * 66_000,
    "dots after a string": '"""\n# """;import a' + ".\fa" * 90_000,
    "characters that grow": ("import a" + ".\ufdfa" * 13 + "\n") * 7_000,
    "long names in a row": "import x" + (",a" + ".\fa" * 45_000) * 2,
    "names before a long one": "import a as " + "b," * 50_000 + "a" + ".a" * 40_000,
    "import in every word": "import " * 140_000,
    "loops": "while 1:\n" + " a\n" * 60_000,
}


MEASURE = """
import resource, sys
from pathlib import Path
from learnyourcode.python_reader import read_project
read_project(Path(sys.argv[1]))
used = resource.getrusage(resource.RUSAGE_SELF)
print(used.ru_utime + used.ru_stime, used.ru_maxrss * (1 if sys.platform == "darwin" else 1024))
"""


@pytest.mark.parametrize("name", HOSTILE)
def test_a_crafted_file_needs_little_time_and_memory(make_project: MakeProject, name: str) -> None:
    """Measured in a process of its own, so that nothing else counts and the peak is the real one."""
    pytest.importorskip("resource", reason="this system can't measure a process this way")
    seconds, peak = measure(make_project({"app.py": HOSTILE[name]}))
    assert seconds < 20  # normally under 8; the rest is room for a slow, busy machine
    assert peak < 500_000_000


def measure(root: Path) -> tuple[float, float]:
    """The seconds and bytes needed to read a project, in a process of its own."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("COV")}
    done = subprocess.run(  # noqa: S603 - our own code, on a folder this test made
        [sys.executable, "-c", MEASURE, str(root)],
        capture_output=True,
        text=True,
        check=True,
        env=environment,
    )
    seconds, peak = map(float, done.stdout.split())
    return seconds, peak


def test_many_imports_of_large_files_need_little_time(make_project: MakeProject) -> None:
    pytest.importorskip("resource", reason="this system can't measure a process this way")
    main = "import " + ",".join(["friend"] * 10_000) + "\nif __name__ == '__main__': ...\n"
    distinct = (
        "".join(f"from friend import x{n}\n" for n in range(20_000)) + "if __name__ == '__main__': ...\n"
    )
    files = {f"app{n}.py": main for n in range(4)} | {f"more{n}.py": distinct for n in range(4)}
    files["friend.py"] = "import " + ",".join(f"x{n}" for n in range(50_000))
    seconds, _ = measure(make_project(files))
    assert seconds < 30  # four such files once took two minutes; normally under 10


def test_code_that_is_too_complex_is_listed(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(python_reader, "MAX_PARTS", 40)
    root = make_project({"few.py": "a\n", "many_words.py": "a\n" * 30, "many_parts.py": "a\n" * 20})
    project = read_project(root)
    assert list(project.files) == ["few.py"]
    assert {skipped.reason for skipped in project.skipped} == {"its code is too complex"}


def test_names_that_are_too_long_are_listed(make_project: MakeProject) -> None:
    name = "a" * 251
    codes = [f"{name} = 1", f"def f():\n    global {name}", f"import {name}", f"x.{name}", f"f({name}=1)"]
    root = make_project(
        {f"{n}.py": code + "\n" for n, code in enumerate(codes)} | {"ok.py": f"x = '{name}'\n"}
    )
    project = read_project(root)
    assert list(project.files) == ["ok.py"]
    assert {skipped.reason for skipped in project.skipped} == {"it has a name that is too long"}


def test_the_total_number_of_parts_is_limited(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(python_reader, "MAX_TOTAL_PARTS", 10)
    project = read_project(make_project({"a.py": "a\n", "b.py": "a\n" * 3}))
    assert list(project.files) == ["a.py", "b.py"]
    assert project.limits == []
    # Files that can't be read count too, whether that shows before or after they are parsed.
    for text in ("a )\n" * 5, "return\n" * 5):
        project = read_project(make_project({"a.py": text, "b.py": "a\n"}))
        assert project.files == {}
        assert project.limits == ["I stopped after 10 parts of code."]


@pytest.mark.parametrize(
    "code",
    [
        "# " + "abc." * 260,
        "x = 1  # from " + "abc." * 260,
        "x = '" + "1." * 260 + "'",
        "x = 'import " + "abc." * 260 + "'",
        '"""\nimport ' + "abc." * 260 + '\n"""',
        "x" + ".a" * 200 + ".b" * 100,
        "import " + ", ".join(f"a{n}.b as c{n}" for n in range(200)),
        "from a import (" + ", ".join(f"b{n}" for n in range(200)) + ")",
        pytest.param(
            "x = t'{" + " + ".join(f"abc{n}" for n in range(90)) + "}'",
            marks=pytest.mark.skipif(sys.version_info < (3, 14), reason="template strings are new in 3.14"),
        ),
    ],
)
def test_long_text_is_not_mistaken_for_a_long_name(make_project: MakeProject, code: str) -> None:
    project = read_project(make_project({"app.py": code + "\n"}))
    assert project.skipped == []


@pytest.mark.parametrize("between", [".", " . ", ".\t", "\f.\f", ".\\\n", "\u0301."])
@pytest.mark.parametrize(
    "start", ["import x, ", "from ", '"""\n# """; import ', "import x as y, ", f"import {'a.' * 200}a, "]
)
def test_a_long_imported_name_is_found_before_parsing(
    make_project: MakeProject, start: str, between: str
) -> None:
    end = " import x" if start == "from " else ""
    code = start + between.join("a" * 200) + end + "\n"
    project = read_project(make_project({"app.py": code}))
    assert [skipped.reason for skipped in project.skipped] == ["it has a name that is too long"]
    assert len(python_reader._shorten_imported_names(code)) < 100


def test_a_settings_line_that_is_too_complex_is_listed(make_project: MakeProject) -> None:
    project = read_project(make_project({"pyproject.toml": "a" + ".a" * 1_001 + " = 1\n", "app.py": ""}))
    assert [skipped.reason for skipped in project.skipped] == ["a line in it is too complex"]


def test_a_settings_file_that_leads_outside_is_listed_once(make_project: MakeProject) -> None:
    root = make_project({"app.py": ""})
    (root.parent / "outside.toml").write_text("")
    (root / "pyproject.toml").symlink_to(root.parent / "outside.toml")
    assert [skipped.path for skipped in read_project(root).skipped] == ["pyproject.toml"]

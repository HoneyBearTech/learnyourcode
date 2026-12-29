"""Small projects with known answers."""

import pytest
from conftest import MakeProject

from learnyourcode.python_reader import (
    CHOSEN_AT_RUN_TIME,
    COMMANDS,
    DATABASE,
    DECORATED,
    ENVIRONMENT,
    FILES,
    MAYBE_FILES,
    NETWORK,
    STAR_IMPORT,
    THROUGH_OBJECT,
    UNKNOWN_NAME,
    Place,
    Project,
    read_project,
)


def call_names(project: Project) -> set[tuple[str, str]]:
    return {
        (f"{caller.path}:{caller.name}", f"{called.path}:{called.name}")
        for caller, called, _ in project.calls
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
        ("Thing", "class"),
        ("Thing.method", "method"),
    }
    assert facts.definitions["top"].summary == "Does a job."
    assert (facts.definitions["top"].line, facts.definitions["top"].length) == (6, 4)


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
        ("command", "tool", Place("src/pkg/cli.py", "run")),
        ("command", "window", Place("src/pkg/cli.py", "run")),
        ("package", "", Place("src/pkg/__main__.py")),
        ("main block", "", Place("script.py")),
    }
    assert project.unknown_commands == [("lost", "gone:main")]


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
        ("app.py:uses_inner", "app.py:work"),
        ("app.py:Thing.call", "app.py:work"),
        ("app.py:Thing", "app.py:Thing.work"),
        ("app.py:", "app.py:work"),
    }
    assert [line for _, line in project.unsure[UNKNOWN_NAME]] == [3, 6, 14, 14]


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
    assert project.calls == []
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
    assert lines[THROUGH_OBJECT] == [6, 7]
    assert lines[MAYBE_FILES] == [7]
    assert 10 in lines[CHOSEN_AT_RUN_TIME] and 11 not in lines[CHOSEN_AT_RUN_TIME]
    assert 13 in lines[DECORATED] and 15 not in lines[DECORATED]
    # The star import could have replaced `getattr`, so even that name isn't certain.
    assert 9 in lines[UNKNOWN_NAME]


def test_code_chosen_at_run_time(make_project: MakeProject) -> None:
    code = "getattr(x, 'y')()\n__import__('m')\nexec('1')\neval('1')\n"
    unsure = read_project(make_project({"app.py": code})).unsure
    assert {line for _, line in unsure[CHOSEN_AT_RUN_TIME]} == {1, 2, 3, 4}


@pytest.mark.parametrize(
    ("code", "kind", "what"),
    [
        ("open('x')", FILES, "open"),
        ("import shutil\nshutil.copy('a', 'b')", FILES, "shutil.copy"),
        ("from pathlib import Path\nPath('x').read_text()", FILES, "pathlib.Path.read_text"),
        ("import pathlib as p\n(p.Path.home() / 'a' / 'b').write_text('')", FILES, "pathlib.Path.write_text"),
        ("import socket\nsocket.socket()", NETWORK, "socket.socket"),
        ("import urllib.request\nurllib.request.urlopen('x')", NETWORK, "urllib.request.urlopen"),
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
        "from pathlib import Path\nPath('x').with_suffix('')",
    ],
)
def test_harmless_code_is_not_called_contact(make_project: MakeProject, code: str) -> None:
    assert read_project(make_project({"app.py": code + "\n"})).contacts == []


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
    assert project.packages == {"numpy": ["app.py"], "yaml": ["app.py"]}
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

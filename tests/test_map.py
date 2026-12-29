"""The `map` command from start to finish."""

import hashlib
import io
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import MakeProject

from learnyourcode import tour
from learnyourcode.cli import main
from learnyourcode.python_reader import read_project
from learnyourcode.reading import HIDDEN
from learnyourcode.tour import MEANINGS

REPOSITORY = Path(__file__).parent.parent
SAMPLES = Path(__file__).parent / "fixtures"
needs_samples = pytest.mark.skipif(
    not SAMPLES.is_dir(), reason="the sample projects are in the repository but not in the source package"
)


def run_map(folder: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """The tour as one line of text per paragraph, so that line breaks don't matter."""
    assert main(["map", str(folder)]) == 0
    out, err = capsys.readouterr()
    assert err == ""
    return out


def flat(text: str) -> str:
    return " ".join(text.split())


def fingerprint(folder: Path) -> dict[str, tuple[int, int, str]]:
    """Every file and folder with its mode, change time and content hash."""
    result = {}
    for path in sorted(folder.rglob("*")):
        info = path.lstat()
        content = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        result[str(path.relative_to(folder))] = (info.st_mode, info.st_mtime_ns, content)
    return result


@pytest.mark.parametrize("start", ["command", "module", "safe module"])
def test_project_code_is_never_run(make_project: MakeProject, tmp_path: Path, start: str) -> None:
    """In a real process, started inside the project, as a learner would."""
    marker = tmp_path / "marker"
    trap = f"open({str(marker)!r}, 'w').close()\n"
    names = [
        "__init__",
        "__main__",
        "setup",
        "conftest",
        "ast",
        "json",
        "tomllib",
        "argparse",
        "sitecustomize",
    ]
    if start != "module":
        names += ["runpy", "importlib", "pkgutil"]  # `python -m` itself loads these before our code starts
    root = make_project({f"{name}.py": trap for name in names} | {"pkg/__init__.py": trap})
    (root / "pyproject.toml").write_text('[project.scripts]\nrun = "pkg:main"\n')
    command = {
        "command": [str(Path(sys.executable).with_name("learnyourcode"))],
        "module": [sys.executable, "-m", "learnyourcode"],
        "safe module": [sys.executable, "-P", "-m", "learnyourcode"],
    }[start]
    done = subprocess.run(  # noqa: S603 - our own command, on a folder this test made
        [*command, "map", "."], cwd=root, capture_output=True, text=True, check=True
    )
    assert f"I read {len(names) + 1} Python files" in done.stdout
    assert not marker.exists()


@needs_samples
@pytest.mark.parametrize("name", ["inflection", "tomli-w", "weather_cli"])
def test_the_project_is_unchanged(name: str, capsys: pytest.CaptureFixture[str]) -> None:
    before = fingerprint(SAMPLES / name)
    assert before
    run_map(SAMPLES / name, capsys)
    assert fingerprint(SAMPLES / name) == before


def test_no_network_connection_is_opened(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object, **__: object) -> None:
        pytest.fail("map tried to use the network")

    for name in ("socket", "create_connection", "create_server", "getaddrinfo"):
        monkeypatch.setattr(socket, name, refuse)
    run_map(REPOSITORY, capsys)  # which includes the sample projects


def test_it_works_on_this_repository(capsys: pytest.CaptureFixture[str]) -> None:
    text = flat(run_map(REPOSITORY, capsys))
    assert "Typing `learnyourcode` in a terminal" in text
    assert "starts main() in src/learnyourcode/cli.py." in text
    assert "1. main(), a function" in text


def test_a_fake_secret_is_never_shown(
    make_project: MakeProject, fake_secret: str, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_project(
        {
            "app.py": f'"""Uses {fake_secret} to log in."""\nKEY = "{fake_secret}"\n'
            f'def f():\n    """Token {fake_secret}"""\ndef {fake_secret}(): ...\nf()\nf()\n{fake_secret}()\n',
            "broken.py": f'KEY = "{fake_secret}"\ndef (\n',
            f"{fake_secret}.py": f"import {fake_secret}_package\nopen('x')\n",
            f"{fake_secret}/__main__.py": "",
            "warns.py": f'KEY = "\\d{fake_secret}"\n',
            "pyproject.toml": f'[project.scripts]\n{fake_secret} = "{fake_secret}:main"\n',
        }
    )
    (root / f"{fake_secret}-link").symlink_to("..")
    out = run_map(root, capsys)
    assert fake_secret not in re.sub(r"\s", "", out)
    for line in ("app.py, line 2", "broken.py, line 1", "warns.py, line 1"):
        assert line in out


def test_hostile_names_cannot_control_the_terminal(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    code = '"""Clears \x1b[2J the screen\u202e."""\n'
    root = make_project(
        {"caf\u00e9.py": code, "pyproject.toml": '[project.scripts]\n"a\\u001b[2J" = "b\\u0007"\n'}
    )
    (root / "bad\nStart here\x1b[2J.py").write_text(code, encoding="utf-8")
    (root / "folder\x1b]0;title\x07").mkdir()
    (root / "folder\x1b]0;title\x07" / "x.py").write_text("def (", encoding="utf-8")
    out = run_map(root, capsys)
    assert all(char == "\n" or char.isprintable() for char in out)
    assert out.count("\nStart here") == 1
    assert "caf\u00e9.py" in out
    assert "bad Start here.py" in out


def test_a_terminal_without_accents_still_works(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="ascii"))
    assert main(["map", str(make_project({"caf\u00e9.py": ""}))]) == 0
    sys.stdout.flush()
    assert b"caf\\xe9.py" in raw.getvalue()


@pytest.mark.parametrize("name", ["missing", "file.txt"])
def test_a_wrong_folder_has_its_own_exit_status(
    tmp_path: Path, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "file.txt").write_text("")
    assert main(["map", str(tmp_path / f"{name}")]) == 3
    out, err = capsys.readouterr()
    assert out == ""
    assert "can't open a folder at" in err


@pytest.mark.parametrize("arguments", [["map"], ["map", ".", "extra"], ["no-such-command"]])
def test_wrong_arguments_are_a_usage_error(arguments: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(arguments)
    assert stop.value.code == 2
    assert "usage: learnyourcode" in capsys.readouterr().err


def test_a_folder_without_python(make_project: MakeProject, capsys: pytest.CaptureFixture[str]) -> None:
    text = run_map(make_project({"notes.txt": ""}), capsys)
    assert "I found no Python files" in text
    assert "Start here" not in text


@needs_samples
def test_the_tour_of_a_small_program(capsys: pytest.CaptureFixture[str]) -> None:
    text = run_map(SAMPLES / "weather_cli", capsys)
    headings = [
        "Start here",
        "The most important places",
        "The rest of the code",
        "Code from outside the project",
        "Contact with the outside world",
        "What I couldn't tell",
    ]
    positions = [text.index(f"\n{heading}\n") for heading in headings]
    assert positions == sorted(positions)
    text = flat(text)
    assert "Typing `python cli.py` in a terminal" in text
    assert "requests.get in cli.py, line 49" in text
    assert "os.path.exists in cli.py, line 83" in text
    assert "- click, used in cli.py - requests, used in cli.py" in text


@needs_samples
def test_the_tour_of_a_library(capsys: pytest.CaptureFixture[str]) -> None:
    text = flat(run_map(SAMPLES / "inflection", capsys))
    # _irregular() is called eleven times, but only by the file's main code, so it isn't widely used.
    assert "11 places" not in text
    assert "I found 2 places that use it." in text
    assert "camelize() calls itself" in text
    assert "I couldn't tell where this program starts" in text
    assert "It may be a library" in text
    assert "1. underscore(), a function" in text


def test_each_technical_word_is_explained_once_at_its_first_use(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    code = """
import os, sqlite3, web
from os.path import *
KEY = os.environ
class Shop:
    def buy(self):
        sqlite3.connect("x")
        pay()
        pay()
def pay(): ...
@web.page
def page(): pay().check()
"""
    root = make_project(
        {
            "app.py": code + "pass" + "word = 'made up'\n",
            "tests/test_app.py": "open('x')\n",
            "pyproject.toml": '[project.scripts]\nshop = "app:page"\n',
        }
    )
    texts = [flat(run_map(root, capsys)), flat(run_map(make_project({"tests/test_app.py": ""}), capsys))]
    root = make_project({"tests/test_app.py": ""})
    for name in ("app.py", "pyproject.toml"):
        (root / name).unlink()
    texts.append(flat(run_map(root, capsys)))
    for text in texts:
        assert all(text.count(f"({meaning})") <= 1 for meaning in MEANINGS.values())
    for word, meaning in MEANINGS.items():
        text = next((text for text in texts if f"({meaning})" in text), "")
        assert text, f"never explained: {word}"
    assert "calls (makes that code run, then carries on)" in texts[0]


def test_three_to_five_places(make_project: MakeProject, capsys: pytest.CaptureFixture[str]) -> None:
    busy = "def one(): ...\ndef two(): ...\ndef five(): one(), two()\none()\ntwo()\n"
    busy += "def three():\n    open('x')\ndef four():\n    open('x')\n"
    main_block = "if __name__ == '__main__':\n    pass\n"
    text = run_map(make_project({"a.py": busy + main_block, "b.py": main_block, "c.py": main_block}), capsys)
    assert re.findall(r"^\d\.", text, re.MULTILINE) == ["1.", "2.", "3.", "4.", "5."]

    quiet = make_project({"a.py": "def f(): ...\ndef g(): ...\ndef h(): ...\ndef i(): ...\n"})
    for name in ("b.py", "c.py"):
        (quiet / name).unlink()
    text = run_map(quiet, capsys)
    assert re.findall(r"^\d\.", text, re.MULTILINE) == ["1.", "2.", "3."]


def test_nothing_stands_out(make_project: MakeProject, capsys: pytest.CaptureFixture[str]) -> None:
    assert "I found nothing that stands out." in run_map(make_project({"a.py": "x = 1\n"}), capsys)


def test_long_lists_are_cut_and_say_so(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("MAX_REST", "MAX_LISTED", "MAX_NAMES"):
        monkeypatch.setattr(tour, name, 1)
    code = (
        "import {0}x, {0}y\nopen('x')\nopen('x')\npass" + "word = 'made up'\nif __name__ == '__main__': ...\n"
    )
    files = {f"{name}.py": code.replace("{0}", name) for name in "ab"}
    text = flat(run_map(make_project(files | {"c.py": "def (", "d.py": "def ("}), capsys))
    assert "and 1 more files, not shown" in text or "and 1 more file, not shown" in text
    assert text.count("- and 1 more.") == 3  # starts, secrets, unreadable files
    assert "- and 3 more." in text  # packages
    assert "and 3 more " in text  # contacts


def test_a_huge_project_says_it_is_incomplete(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("learnyourcode.reading.MAX_FILES", 1)
    text = flat(run_map(make_project({"a.py": "", "b.py": ""}), capsys))
    assert "I stopped after 1 files of code. The tour is incomplete." in text


def test_a_setup_script_is_mentioned_not_run(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    text = flat(run_map(make_project({"setup.py": "import setuptools, app\n", "lib/app.py": ""}), capsys))
    assert "There is also a setup.py file" in text
    assert "I couldn't tell whether these are part of the project or come from outside: app." in text


def test_a_secret_in_what_was_typed_is_not_repeated(
    fake_secret: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["map", f"/no/such/{fake_secret}"]) == 3
    for arguments in ([fake_secret], ["map", ".", fake_secret]):
        with pytest.raises(SystemExit):
            main(arguments)
    out, err = capsys.readouterr()
    assert err.count(HIDDEN) == 3
    assert fake_secret not in out + err


def test_an_empty_folder_name_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["map", ""]) == 3
    out, err = capsys.readouterr()
    assert out == ""
    assert "the folder's name is empty" in err


def test_the_number_of_places_matches_the_names(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ten calls from one place count once, and a function that calls itself doesn't count."""
    code = "def often(): often()\n" + "often()\n" * 10
    code += "def shared(): ...\ndef a(): shared()\ndef b(): shared()\n"
    text = flat(run_map(make_project({"app.py": code}), capsys))
    assert "1. shared(), a function" in text
    assert "I found 2 places that use it. It is used by a(), b()." in text
    assert text.count("places that use it") == 1
    assert "often() calls itself" in text


def test_cut_call_lists_say_how_many_are_missing(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    code = "def every():\n" + "".join(f"    f{n}()\n" for n in range(12))
    code += "".join(f"def f{n}(): ...\ndef user{n}(): f0()\n" for n in range(12))
    text = flat(run_map(make_project({"app.py": code}), capsys))
    first = ", ".join(["every()", *(f"user{n}()" for n in range(7))])
    assert f"I found 13 places that use it. It is used by {first} and 5 more." in text
    assert "every() calls f0(), f1(), f2(), f3(), f4(), f5(), f6(), f7() and 4 more" in text
    assert "and 5 more that call other code" in text


def test_names_that_could_be_confused_are_told_apart(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_project(
        {
            "a.py": "import b\ndef run(): b.run()\ndef only(): ...\n",
            "b.py": "def run():\n    def helper(): only_b()\n    helper()\ndef only_b(): ...\n"
            "later = lambda: only_b()\nif x:\n    def twice(): run()\nelse:\n    def twice(): run()\n",
        }
    )
    text = flat(run_map(root, capsys))
    assert "run() calls run() in b.py" in text
    assert "helper() inside run() calls only_b()" in text
    assert "an unnamed function at line 5 calls only_b()" in text
    assert "twice() at line 7 calls run() in b.py" in text
    assert "twice() at line 9 calls run() in b.py" in text


def test_an_unnamed_function_can_be_an_important_place(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    text = flat(run_map(make_project({"app.py": "f = lambda: open('x')\n"}), capsys))
    assert f"1. An unnamed function ({MEANINGS['function']}) in app.py, line 1" in text


def test_commands_are_only_shown_when_certain(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    names = ["__main__.py", "src/pkg/__init__.py", "src/pkg/tools/__init__.py", "src/pkg/tools/__main__.py"]
    text = flat(run_map(make_project(dict.fromkeys(names, "")), capsys))
    assert "- __main__.py is made to be started, but I couldn't tell exactly how to start it." in text
    assert "Typing `python -m pkg.tools` in a terminal" in text
    assert "in the folder src, starts" in text
    assert "this folder" not in text


@pytest.mark.parametrize(
    ("files", "certain"),
    [
        ({"app.py": "import os\n"}, True),
        ({"app.py": "import far\n", "lib/far.py": ""}, False),
        ({"app.py": "import importlib\nimportlib.import_module(x)\n"}, False),
        ({"app.py": "import importlib\nload = importlib.import_module\nload('requests')\n"}, False),
        ({"app.py": "from os import *\n"}, False),
        ({"app.py": "", "broken.py": "def ("}, False),
    ],
)
def test_no_outside_packages_is_only_claimed_when_certain(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str], files: dict[str, str], certain: bool
) -> None:
    text = flat(run_map(make_project(files), capsys))
    section = text.partition("Code from outside the project")[2].partition("Contact with")[0]
    assert ("it uses only what comes with Python" in section) == certain
    assert ("I found none that I could be sure of." in section) != certain


@pytest.mark.parametrize(
    ("command", "is_plain"),
    [
        ("demo", True),
        ("Demo-tool_2.x", True),
        ("demo --help", False),
        ("--demo", False),
        ("demo;ls", False),
        ("$(demo)", False),
        ("a/demo", False),
        ("d\u0435mo", False),  # a Cyrillic letter that looks like an e
    ],
)
def test_only_plain_command_names_are_suggested(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str], command: str, is_plain: bool
) -> None:
    settings = f'[project.scripts]\n"{command}" = "app:run"\n'
    text = flat(run_map(make_project({"pyproject.toml": settings, "app.py": "def run(): ...\n"}), capsys))
    assert (f"Typing `{command}`" in text) == is_plain
    warning = f"The project lists a command with an unusual name, `{command}`. Don't type it without checking"
    assert (warning in text) != is_plain


def test_unknown_commands_are_cut_and_say_so(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = "[project.scripts]\n" + "".join(f'c{n} = "gone:run"\n' for n in range(23))
    text = flat(run_map(make_project({"pyproject.toml": settings, "app.py": ""}), capsys))
    assert "a command named `c19` for `gone:run`. I couldn't tell where that is." in text
    assert "`c20`" not in text
    assert "- and 3 more like that." in text


def test_calls_from_main_code_are_shown(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {"app.py": "import helper\nhelper.f()\n", "helper.py": "def f(): ...\n"}
    rest = flat(run_map(make_project(files), capsys)).partition("The rest of the code")[2]
    assert re.search(r"\* app\.py .*Its main code calls \([^)]*\) f\(\) .*\* helper\.py", rest)


def test_files_that_only_pass_names_on_say_so(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {
        "pkg/__init__.py": "from .a import f, g as h\nfrom .b import x\nimport os\n__all__ = ['f']\n",
        "pkg/a.py": "def f(): ...\ndef g(): ...\n",
        "pkg/b.py": "def x(): ...\n",
        "user.py": "from pkg import f\nf()\n",
    }
    root = make_project(files)
    text = flat(run_map(root, capsys))
    assert (
        "* pkg/__init__.py It makes f, h from pkg/a.py available. It makes x from pkg/b.py available." in text
    )
    assert text.count("available.") == 2  # user.py has code of its own
    monkeypatch.setattr(tour, "MAX_NAMES", 1)
    assert "and names from 1 more files" in flat(run_map(root, capsys))


def test_conditional_imports_are_described(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_project({"a.py": "import one\nif x: import two\n", "b.py": "if x: import one\n"})
    text = flat(run_map(root, capsys))
    assert "- one, used in a.py, and used only in some cases in b.py" in text
    assert "- two, used only in some cases in a.py" in text


def test_a_plural_is_explained_too(make_project: MakeProject) -> None:
    """The first place to mention classes may well mention two of them."""
    writer = tour._Tour(read_project(make_project({"app.py": "class A: ...\nclass B: ...\n"})))
    writer.the_rest()
    assert f"2 classes ({MEANINGS['class']}): A, B" in flat(" ".join(writer.lines))


def test_files_are_opened_only_for_reading(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real_open = os.open
    writing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def watch(path: Path, flags: int) -> int:
        assert not flags & writing
        return real_open(path, flags)

    monkeypatch.setattr(os, "open", watch)
    run_map(make_project({"a.py": ""}), capsys)

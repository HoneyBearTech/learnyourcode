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
from learnyourcode.tour import MEANINGS

REPOSITORY = Path(__file__).parent.parent
SAMPLES = Path(__file__).parent / "fixtures"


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
    run_map(SAMPLES / "weather_cli", capsys)
    run_map(REPOSITORY, capsys)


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
    assert "cli.py can be started directly. Its starting point is line 234." in text
    assert (
        "current_weather(), a function in cli.py, line 36 It reaches outside the program: the network."
        in text
    )
    assert "requests.get in cli.py, line 49" in text
    assert "- click, used in cli.py - requests, used in cli.py" in text


def test_the_tour_of_a_library(capsys: pytest.CaptureFixture[str]) -> None:
    text = flat(run_map(SAMPLES / "inflection", capsys))
    assert "I couldn't tell where this program starts" in text
    assert "It may be a library" in text
    assert "underscore(), a function in inflection/__init__.py, line 408" in text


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
def page(): pay()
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
    busy = "def one(): ...\ndef two(): ...\n" + "one()\ntwo()\n" * 2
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
    assert "I stopped after 1 Python files. The tour is incomplete." in text


def test_a_setup_script_is_mentioned_not_run(
    make_project: MakeProject, capsys: pytest.CaptureFixture[str]
) -> None:
    text = flat(run_map(make_project({"setup.py": "import setuptools, app\n", "lib/app.py": ""}), capsys))
    assert "There is also a setup.py file" in text
    assert "I couldn't tell whether these are part of the project or come from outside: app." in text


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

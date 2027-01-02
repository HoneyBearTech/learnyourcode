"""Reading a project that may be hostile."""

import os
from pathlib import Path

import pytest
from conftest import MakeProject

from learnyourcode import python_reader, reading
from learnyourcode.python_reader import SELECTION, decode_python, read_project
from learnyourcode.reading import (
    HIDDEN,
    CannotRead,
    FolderError,
    Selection,
    list_project,
    read_bytes,
    secret_lines,
    show,
    summarize,
)


def reasons(root: Path) -> dict[str, str]:
    return {skipped.path: skipped.reason for skipped in read_project(root).skipped}


def test_links_leaving_the_project_are_not_followed(make_project: MakeProject, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.py").write_text("def private(): pass\n")
    root = make_project({"app.py": "x = 1\n"})
    (root / "file.py").symlink_to(outside / "private.py")
    (root / "folder").symlink_to(outside, target_is_directory=True)
    (root / "up").symlink_to("..", target_is_directory=True)

    project = read_project(root)

    assert list(project.files) == ["app.py"]
    assert {skipped.path for skipped in project.skipped} == {"file.py", "folder", "up"}
    assert {skipped.reason for skipped in project.skipped} == {"a link that leads outside the project"}


def test_a_link_leaving_the_project_is_refused_even_if_asked_for(
    make_project: MakeProject, tmp_path: Path
) -> None:
    """The check is repeated when a file is opened, in case it was swapped after the walk."""
    (tmp_path / "private.py").write_text("x = 1\n")
    root = make_project({"app.py": "x = 1\n"})
    (root / "file.py").symlink_to(tmp_path / "private.py")
    with pytest.raises(CannotRead, match="outside the project"):
        read_bytes(root.resolve(), "file.py")


def test_links_inside_the_project_and_loops_end(make_project: MakeProject) -> None:
    root = make_project({"package/app.py": "x = 1\n"})
    (root / "again").symlink_to("package", target_is_directory=True)
    (root / "package" / "self").symlink_to(".", target_is_directory=True)
    (root / "loop.py").symlink_to("loop.py")
    assert list(read_project(root).files) == ["package/app.py"]


def test_the_project_may_be_reached_through_a_link(make_project: MakeProject, tmp_path: Path) -> None:
    make_project({"app.py": "x = 1\n"})
    (tmp_path / "link").symlink_to("project", target_is_directory=True)
    assert list(read_project(tmp_path / "link").files) == ["app.py"]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="this system has no named pipes")
def test_a_pipe_is_skipped_without_waiting(make_project: MakeProject) -> None:
    root = make_project({"app.py": "x = 1\n"})
    os.mkfifo(root / "pipe.py")
    os.mkfifo(root / "pyproject.toml")
    assert reasons(root) == {"pipe.py": "not an ordinary file", "pyproject.toml": "not an ordinary file"}


def test_a_huge_file_is_skipped(make_project: MakeProject) -> None:
    root = make_project({"app.py": "x = 1\n", "huge.py": "#" * (reading.MAX_FILE_BYTES + 1)})
    assert reasons(root) == {"huge.py": "bigger than 1,000,000 bytes"}


def test_the_number_of_files_is_limited(make_project: MakeProject, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading, "MAX_FILES", 2)
    project = read_project(make_project({f"{name}.py": "" for name in "abc"}))
    assert list(project.files) == ["a.py", "b.py"]
    assert project.limits == ["I stopped after 2 files of code."]


def test_the_number_of_entries_is_limited(make_project: MakeProject, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading, "MAX_ENTRIES", 3)
    project = read_project(make_project({"a.py": "", "b/c.txt": "", "b/d.txt": ""}))
    assert list(project.files) == ["a.py"]
    assert project.limits == ["I stopped after looking at 3 files and folders."]


def test_the_total_size_is_limited(make_project: MakeProject, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(python_reader, "MAX_TOTAL_BYTES", 10)
    project = read_project(make_project({"a.py": "x = 1\n", "b.py": "x = 1\n"}))
    assert list(project.files) == ["a.py"]
    assert project.limits == ["I stopped after reading 10 bytes of code."]


def test_the_depth_is_limited(make_project: MakeProject) -> None:
    deepest = "/".join(["d"] * reading.MAX_DEPTH)
    root = make_project({f"{deepest}/kept.py": "", f"{deepest}/d/lost.py": ""})
    project = read_project(root)
    assert list(project.files) == [f"{deepest}/kept.py"]
    assert reasons(root) == {f"{deepest}/d/": "more than 25 folders deep"}


def test_the_walker_works_for_any_language(make_project: MakeProject) -> None:
    root = make_project({"a.js": "", "b.py": "", "vendor/c.js": "", "odd/marker": "", "odd/d.js": ""})
    listing = list_project(root, Selection((".js",), frozenset({"vendor"}), "marker"))
    assert listing.files == ["a.js"]
    assert listing.left_out == ["vendor/", "odd/"]


def test_installed_packages_and_caches_are_left_out(make_project: MakeProject) -> None:
    root = make_project(
        {"app.py": "", ".venv/a.py": "", "node_modules/b.py": "", "my-env/pyvenv.cfg": "", "my-env/c.py": ""}
    )
    listing = list_project(root, SELECTION)
    assert listing.files == ["app.py"]
    assert sorted(listing.left_out) == [".venv/", "my-env/", "node_modules/"]


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs an ordinary user")
def test_what_cannot_be_opened_is_listed(make_project: MakeProject) -> None:
    root = make_project({"app.py": "", "locked.py": "", "closed/a.py": ""})
    (root / "locked.py").chmod(0)
    (root / "closed").chmod(0)
    try:
        assert reasons(root) == {
            "closed/": "the folder can't be opened",
            "locked.py": "the file can't be opened",
        }
    finally:
        (root / "closed").chmod(0o700)


def test_a_missing_folder_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    for path in (tmp_path / "missing", tmp_path / "file", Path("nul\0byte")):
        with pytest.raises(FolderError):
            list_project(path, SELECTION)


@pytest.mark.parametrize(
    "code",
    [
        "def broken(:\n",
        "(" * 100_000,
        "-" * 100_000 + "1",
        "a" + ".b" * 100_000,
        "f" + "()" * 100_000,
        "1" + "+1" * 100_000,
        "x = 'nul\0byte'",
    ],
    ids=["syntax", "brackets", "minus signs", "attributes", "calls", "sums", "nul byte"],
)
def test_code_that_breaks_the_parser_is_listed(make_project: MakeProject, code: str) -> None:
    root = make_project({"app.py": "x = 1\n", "bad.py": code})
    project = read_project(root)
    assert list(project.files) == ["app.py"]
    assert [skipped.path for skipped in project.skipped] == ["bad.py"]


@pytest.mark.parametrize("error", [MemoryError, RecursionError, ValueError])
def test_any_parser_failure_is_listed(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    def fail(*_: object) -> None:
        raise error

    monkeypatch.setattr("ast.parse", fail)
    assert list(reasons(make_project({"app.py": "x = 1\n"}))) == ["app.py"]


def test_deep_but_valid_code_is_read(make_project: MakeProject) -> None:
    """A long sum is ordinary in real code and must not count as unreadable."""
    root = make_project({"app.py": "x = " + " + ".join(["'a'"] * 900) + "\n"})
    assert list(read_project(root).files) == ["app.py"]


def test_text_encodings(make_project: MakeProject) -> None:
    root = make_project({"app.py": ""})
    (root / "latin.py").write_bytes(b"# coding: latin-1\n'''Caf\xe9.'''\n")
    (root / "bytes.py").write_bytes(b"x = '\xff\xfe'\n")
    (root / "unknown.py").write_bytes(b"# coding: no-such-encoding\n")
    (root / "not_text.py").write_bytes(b"# coding: rot13\n")
    (root / "slow.py").write_bytes(b"# coding: punycode\n")
    project = read_project(root)
    assert project.files["latin.py"].summary == "Caf\u00e9."
    assert {skipped.path for skipped in project.skipped} == {
        "bytes.py",
        "unknown.py",
        "not_text.py",
        "slow.py",
    }


@pytest.mark.parametrize(
    "name", ["punycode", "punycode_", "PunyCode__", "-punycode", "puny-code_", "idna", "utf-7"]
)
def test_slow_encodings_are_refused_however_they_are_spelled(name: str) -> None:
    with pytest.raises(CannotRead):
        decode_python(f"# coding: {name}\nx = 1\n".encode())


@pytest.mark.parametrize(
    "name", ["utf-8", "UTF8", "latin-1", "Latin_1", "cp1252", "ascii", "gbk", "shift_jis", "euc-jp"]
)
def test_common_encodings_are_read(name: str) -> None:
    assert "x = 1" in decode_python(f"# coding: {name}\nx = 1\n".encode())


def test_line_endings_become_one_kind() -> None:
    assert decode_python(b"a\r\nb\rc\n") == "a\nb\nc\n"


@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        ("plain name.py", "plain name.py"),
        ("caf\u00e9.py", "caf\u00e9.py"),
        ("two\nlines\r.py", "two lines .py"),
        ("\x1b[31mred\x1b[0m.py", "red.py"),
        ("\x1b]0;new title\x07x.py", "x.py"),
        ("\x1b]8;;https://example.org\x1b\\link", "link"),
        ("\x9b2Jx\x07\x08\x7f.py", "x.py"),
        ("\x1bcreset", "reset"),
        ("a\u202eyp.exe", "ayp.exe"),
        ("bad\udcffbyte", "bad?byte"),
    ],
)
def test_control_characters_are_removed(raw: str, cleaned: str) -> None:
    assert show(raw) == cleaned


def test_long_text_is_shortened() -> None:
    assert len(show("a" * 100_000)) == reading.MAX_TEXT
    assert show("word " * 100).endswith("word...")


def secret_examples() -> list[str]:
    """Lines with made-up secrets, put together here so the repository holds no such text."""
    return [
        "-----BEGIN " + "RSA PRIVATE KEY-----",
        "x = '" + "AK" + "IA" + "Q7" * 8 + "'",
        "x = '" + "AI" + "za" + "b" * 35 + "'",
        "x = '" + "gh" + "p_" + "c" * 36 + "'",
        "x = '" + "gl" + "pat-" + "d" * 20 + "'",
        "x = '" + "xo" + "xb-" + "1" * 12 + "'",
        "x = '" + "sk_" + "live_" + "e" * 24 + "'",
        "x = '" + "ey" + "J" + "f" * 20 + ".ey" + "J" + "g" * 20 + "'",
        "pass" + "word = 'made up'",
        "DB_PASS" + 'WORD: str = "made up"',
        "connect(api_" + "key='made up')",
        "settings = {'client_sec" + "ret': 'made up'}",
        "settings['tok" + "en'] = b'made up'",
        "sec" + 'ret = """made up',
        "x = 'postgres://ann:" + "made-up@db.example/shop'",
        "# see HTTPS://:" + "made-up@example.org",
    ]


@pytest.mark.parametrize("line", secret_examples())
def test_lines_that_look_like_secrets_are_found(line: str) -> None:
    assert secret_lines(f"import os\n{line}\n") == [2]
    assert show(line) == HIDDEN


@pytest.mark.parametrize(
    "line",
    [
        "password = os.environ['DB_LOGIN']",
        "password = ''",
        "if password == 'made up':",
        "token = tokens[0]",
        "def get_token(name): ...",
        "x = 'an ordinary sentence'",
        "x = 'https://example.org:8080/a@b'",
        "x = f'postgres://{user}:{word}@{host}/shop'",
        "x = 'https://ann@example.org'",
    ],
)
def test_ordinary_lines_are_not_called_secrets(line: str) -> None:
    assert secret_lines(line) == []


def test_unquoted_secrets_in_text_are_hidden() -> None:
    assert show("Log in with password: made-up") == HIDDEN
    assert show("The pass\x1b[0mword is made-up") == HIDDEN
    assert show("Read the password from the user.") == "Read the password from the user."


def test_a_secret_is_hidden_before_text_is_shortened(fake_secret: str) -> None:
    """Otherwise the first part of a secret that is cut in two would be shown."""
    text = "a " * ((reading.MAX_TEXT - 10) // 2) + fake_secret
    assert show(text) == HIDDEN
    assert summarize(text) == HIDDEN


@pytest.mark.parametrize(
    ("text", "first"),
    [
        ("One. Two.", "One."),
        ("Wrapped over\n    two lines. More.", "Wrapped over two lines."),
        ("No full stop\n\nSecond paragraph.", "No full stop"),
        ("Uses e.g. Python 3.11 or newer. More.", "Uses e.g. Python 3.11 or newer."),
        ("Title\n~~~~~\n\nMore.", "Title"),
        ("Really? Yes.", "Really?"),
        ("", ""),
    ],
)
def test_a_description_is_cut_after_its_first_sentence(text: str, first: str) -> None:
    assert summarize(text) == first


def test_a_long_first_sentence_ends_with_dots() -> None:
    summary = summarize("word " * 200)
    assert summary.endswith("word...") and len(summary) <= reading.MAX_TEXT

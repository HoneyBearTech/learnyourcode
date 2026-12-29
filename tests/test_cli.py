import subprocess
import sys

import pytest

from learnyourcode import __version__
from learnyourcode.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"learnyourcode {__version__}\n"


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: learnyourcode" in capsys.readouterr().out


def test_unknown_argument_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--no-such-option"])
    assert stop.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


def test_runs_as_a_module() -> None:
    """End to end: a real process, as a user would start it."""
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "learnyourcode", "--version"], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == f"learnyourcode {__version__}"

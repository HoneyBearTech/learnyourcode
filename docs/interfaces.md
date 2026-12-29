# Interfaces

The only external interface is the command line. There is no network API, configuration file or environment variable, and the Python modules are not a public API.

`learnyourcode [-h] [--version] <command>`, also available as `python -m learnyourcode` (see [starting it safely](security.md#starting-it-safely)).

| Arguments | Output | Exit status |
| --- | --- | --- |
| none, `-h` or `--help` | help on standard output | 0 |
| `--version` | `learnyourcode <version>` on standard output | 0 |
| `map <folder>` | a guided tour on standard output | 0 |
| `map <folder>`, if the folder is missing, is not a folder or can't be opened | an error on standard error | 3 |
| `map -h` or `map --help` | help for `map` on standard output | 0 |
| anything else | usage error on standard error | 2 |

Unambiguous abbreviations of the options (such as `--ver`) are accepted. `-h`, `--help` and `--version` print and exit with status 0 as soon as they are read, even if other arguments are wrong; without them, any other argument is a usage error.

## `map <folder>`

Prints a tour of the Python project in the folder, in plain English. It has no options of its own besides help. The wording may change between versions, so don't parse it. The exit status is 0 even if some files couldn't be read; the tour lists them.

### What it reads

- Files ending in `.py` or `.pyw`, and the commands listed in the top folder's `pyproject.toml`. Other files are not opened.
- Links are never followed. One that leads outside the project is listed as not read.
- Left out, and named at the end: `.git`, `.hg`, `.svn`, `.venv`, `venv`, any other virtual environment, `node_modules`, `site-packages`, `__pycache__`, `.eggs`, `.tox`, `.nox`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `build` and `dist`.

### Limits

| Limit | Value | Beyond it |
| --- | --- | --- |
| Size of one file | 1,000,000 bytes | The file is listed as not read |
| Depth of folders | 25 | The folder is listed as not read |
| Python files | 2,000 | Reading stops, and the tour says it is incomplete |
| Files and folders looked at | 100,000 | Reading stops, and the tour says it is incomplete |
| Python code in total | 20,000,000 bytes | Reading stops, and the tour says it is incomplete |

Long lists in the tour are cut, with the number of items left off. A text from the project longer than 200 characters is shortened.

A file is listed as not read, with the reason, if it is not an ordinary file, its text can't be decoded, or it isn't valid code for the Python version that runs learnyourcode.

### How the most important places are picked

In this order, up to five, each place once:

1. Up to two places where the program starts: commands in `pyproject.toml`, `__main__.py` files and `if __name__ == "__main__"` blocks.
2. The two functions or classes used from the most places, if that is at least two places. Uses in tests don't count.
3. The two places that touch the outside world in the most ways.
4. If that gives fewer than three: the longest functions and classes, until there are three.

Tests are never picked. A file counts as a test if it is in a folder named `test` or `tests`, or is named `test_*.py`, `*_test.py` or `conftest.py`.

### What "couldn't tell" means

A connection is only shown if the text of the code settles it. These are counted as "couldn't tell": calls through an object (`thing.save()`), names with more than one possible meaning, `getattr`, `eval`, `exec` and imports made while the program runs, `import *`, and functions handed to a decorator that may register them with a framework.

### Possible secrets

A line is listed if it holds a private key header, a well-known kind of key or token, or a quoted value given to a name such as `password`, `secret`, `token` or `api_key`. Only the file and line are shown. Text from the project that looks like a secret is replaced by `[hidden: it looks like a secret]`. This is a small set of patterns: it misses some secrets and flags some harmless lines.

**Planned:** a command for drills.

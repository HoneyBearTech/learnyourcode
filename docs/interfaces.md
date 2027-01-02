# Interfaces

The only external interface is the command line. There is no network API, configuration file or environment variable, and the Python modules are not a public API.

`learnyourcode [-h] [--version] <command>`, also available as `python -m learnyourcode` (see [starting it safely](security.md#starting-it-safely)).

| Arguments | Output | Exit status |
| --- | --- | --- |
| none, `-h` or `--help` | help on standard output | 0 |
| `--version` | `learnyourcode <version>` on standard output | 0 |
| `map <folder>` | a guided tour on standard output | 0 |
| `map <folder>`, if the folder is missing, is not a folder, can't be opened or is an empty text | an error on standard error | 3 |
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
| Complexity of one file | 200,000 parts (words and signs, or pieces of Python's syntax tree) | The file is listed as not read |
| Length of one name in the code | 250 characters; for a name after `import` or `from`, with its dots and parts | The file is listed as not read |
| Depth of folders | 25 | The folder is listed as not read |
| Files of code | 2,000 | Reading stops, and the tour says it is incomplete |
| Files and folders looked at | 100,000 | Reading stops, and the tour says it is incomplete |
| Code in total | 20,000,000 bytes, or 4,000,000 parts of the syntax tree | Reading stops, and the tour says it is incomplete |

Long lists in the tour are cut, with the number of items left off. A text from the project longer than 200 characters is shortened.

A file is listed as not read, with the reason, if it is not an ordinary file, its text can't be decoded, it uses an uncommon text encoding, or it isn't valid code for the Python version that runs learnyourcode. That includes the common mistakes Python only reports when it compiles code: `return`, `yield` or `await` outside a function, `break` or `continue` outside a loop, two arguments with the same name, and `nonlocal` without a function around it. The code is never compiled, because a small file can make that take gigabytes. So a few rarer mistakes are not caught, such as a `global` line after the name was used, and such a file is still read.

A file that can't be read still counts towards the limits for the whole project, except a file over the size limit: it is listed as not read but does not count towards the total. This is a known gap.

The limits are there to keep memory use down and to stop a single file from holding up the tour for long. The tests check that for a list of files built to be slow or to fill the memory, not for every possible file. A project built to be slow, right up to every limit, can still take several minutes; stopping the program with Ctrl+C is safe.

### How the most important places are picked

In this order, up to five, each place once:

1. Up to two places where the program starts: commands in `pyproject.toml`, `__main__.py` files and `if __name__ == "__main__"` blocks. A command to type is only shown when it is certain: every project file that is needed has to be found the way that command would look for it. A command from `pyproject.toml` is only suggested if its name is made of plain letters, digits, `.`, `_` and `-`, and doesn't start with `.` or `-`.
2. The two functions or classes used from the most places, if that is at least two places. A place is another function, a class or the main code of a file, and counts once however often it makes the call. Uses in tests and in the function itself don't count.
3. The two places that touch the outside world in the most ways.
4. If that gives fewer than three: the longest functions and classes, until there are three.

Tests are never picked. A file counts as a test if it is in a folder named `test` or `tests`, or is named `test_*.py`, `*_test.py` or `conftest.py`.

### What "couldn't tell" means

A connection is only shown if the text of the code settles it. These are counted as "couldn't tell": calls through an object (`thing.save()`), names with more than one possible meaning or definition, names that a function changes from the inside with `global` or `nonlocal`, names a class's own code takes from that class, calls to `getattr`, any use of `eval`, `exec` or Python's tools for loading code by name (even without a call), `import *`, and functions handed to a decorator that may register them with a framework.

Type annotations (`x: this_part`) are descriptions, and Python often doesn't run them. Calls inside them are left out.

### What counts as contact with the outside world

Only calls to functions known to make contact, such as `open`, `os.path.exists`, `os.getcwd`, `requests.get` and `subprocess.run`, and any use of `os.environ` or `os.environb`. Creating a connection, a client or a session counts.

Some functions can also work on something in memory, such as `zipfile.ZipFile`, `gzip.open`, `sqlite3.connect` and `urllib.request.urlopen`. They count only if the call itself shows a file name, a path or a web address. Otherwise they are "couldn't tell".

The lists are in [`python_contacts.py`](../src/learnyourcode/python_contacts.py). Other functions of the main modules for contact, `os` included, are "couldn't tell", except a few in `os` that only work with text or ask about the running program, such as `os.path.join`. Functions of modules that aren't in the lists are not mentioned.

### Possible secrets

A line is listed if it holds a private key header, a well-known kind of key or token, a web address with a password in it, or a quoted value given to a name such as `password`, `secret`, `token` or `api_key`. Only the file and line are shown. Text from the project that looks like a secret is replaced by `[hidden: it looks like a secret]`, and so are error messages that would repeat such a text. This is a small set of patterns: it misses some secrets and flags some harmless lines.

**Planned:** a command for drills.

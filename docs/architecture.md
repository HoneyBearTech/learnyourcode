# Architecture

learnyourcode is a Python command-line program that runs on your own computer. It has no server, no database and no runtime dependencies.

## Today

| Part | Role |
| --- | --- |
| `src/learnyourcode/cli.py` | Parses the arguments, runs the command, returns the exit status |
| `src/learnyourcode/__main__.py` | Lets `python -m learnyourcode` start the same program |
| `src/learnyourcode/reading.py` | Reads an untrusted folder safely: finds the files, enforces the limits, cleans text before it is shown, spots possible secrets |
| `src/learnyourcode/python_reader.py` | The only part that knows Python: parses the files with the standard library and works out starts, calls, packages and outside contact, without importing or running anything |
| `src/learnyourcode/tour.py` | Turns those facts into the tour's text |

`map` goes through them in that order: `cli.py` asks `python_reader.py` for the facts, which reads every file through `reading.py`, and hands them to `tour.py`. The language-specific part is kept in one module so that another language could be added beside it.

## Actors and actions

| Actor | Action |
| --- | --- |
| User | Runs the command in a terminal |
| Contributor | Opens a pull request, which the CI workflows check |
| Maintainer | Merges pull requests and pushes a version tag |
| Release workflow | Builds, signs and publishes the release for that tag |

## Planned

- **Repair drills** that give you something to fix in a copy of your project.

They will work offline and need no API key, like the tours. The constraints they must meet are in [security.md](security.md).

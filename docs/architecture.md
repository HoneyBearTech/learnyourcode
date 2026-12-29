# Architecture

learnyourcode is a Python command-line program that runs on your own computer. It has no server, no database and no runtime dependencies.

## Today

| Part | Role |
| --- | --- |
| `src/learnyourcode/cli.py` | Parses the arguments, runs the command, returns the exit status |
| `src/learnyourcode/__main__.py` | Lets `python -m learnyourcode` start the same program |
| `src/learnyourcode/reading.py` | Reads an untrusted folder safely, for any language: finds the files with the endings it is given, enforces the limits on size, count and depth, cleans text before it is shown, spots possible secrets |
| `src/learnyourcode/project.py` | The facts about a project in terms that fit any language: places, definitions, calls, contacts, starts, and what couldn't be told |
| `src/learnyourcode/python_reader.py` | Knows Python: says which files count, parses them with the standard library and fills in those facts, without importing or running anything |
| `src/learnyourcode/python_contacts.py` | The Python functions that touch the outside world |
| `src/learnyourcode/tour.py` | Turns the facts into the tour's text. It doesn't depend on the Python modules |

For `map`, `cli.py` asks `python_reader.py` for the facts, which finds and reads every file through `reading.py`. Then it hands the facts to `tour.py`. Another language would need its own reader that fills in the same facts; the walker and the tour can be reused. A few of the tour's explanations, such as the one for `import *`, are worded with Python in mind.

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

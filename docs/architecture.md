# Architecture

learnyourcode is a Python command-line program that runs on your own computer. It has no server, no database and no runtime dependencies.

## Today

| Part | Role |
| --- | --- |
| `src/learnyourcode/cli.py` | Parses the arguments, prints the version or the help, returns the exit status |
| `src/learnyourcode/__main__.py` | Lets `python -m learnyourcode` start the same program |

## Actors and actions

| Actor | Action |
| --- | --- |
| User | Runs the command in a terminal |
| Contributor | Opens a pull request, which the CI workflows check |
| Maintainer | Merges pull requests and pushes a version tag |
| Release workflow | Builds, signs and publishes the release for that tag |

## Planned

- **Guided tours** that explain a Python project you point the program at.
- **Repair drills** that give you something to fix in that project.

Both work offline and need no API key. How they are built is not decided yet; the constraints they must meet are in [security.md](security.md).

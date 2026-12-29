# learnyourcode

[![CI](https://github.com/HoneyBearTech/learnyourcode/actions/workflows/ci.yml/badge.svg)](https://github.com/HoneyBearTech/learnyourcode/actions/workflows/ci.yml)
[![CodeQL](https://github.com/HoneyBearTech/learnyourcode/actions/workflows/codeql.yml/badge.svg)](https://github.com/HoneyBearTech/learnyourcode/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/HoneyBearTech/learnyourcode/badge)](https://scorecard.dev/viewer/?uri=github.com/HoneyBearTech/learnyourcode)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/19006/badge)](https://www.bestpractices.dev/projects/19006)
[![OpenSSF Baseline](https://www.bestpractices.dev/projects/19006/baseline)](https://www.bestpractices.dev/projects/19006)

Understand, fix and secure the code your AI agent wrote. Guided tours and hands-on repair drills using your own Python project. Runs offline, no API key. Works alongside Claude, Codex and other coding agents.

> [!NOTE]
> Early development. The guided tour, `learnyourcode map`, works; the repair drills are not built yet. See the [roadmap](docs/roadmap.md).

## Documentation

- [Quick start](docs/quick-start.md), [installing](docs/installing.md) and [upgrading](docs/upgrading.md)
- [Architecture](docs/architecture.md) and [interfaces](docs/interfaces.md)
- [Security requirements](docs/security.md), [assurance case](docs/assurance-case.md) and [dependencies](docs/dependencies.md)
- [Verifying releases](docs/verifying-releases.md)
- [Roadmap](docs/roadmap.md) and [changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md), [governance](GOVERNANCE.md), [support](SUPPORT.md), [security policy](SECURITY.md) and [code of conduct](CODE_OF_CONDUCT.md)

## Getting started

There is no release yet. To run it from source you need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/HoneyBearTech/learnyourcode.git
cd learnyourcode
uv run learnyourcode map path/to/your/project
```

## The guided tour

`learnyourcode map` is for people who have a Python project they didn't write line by line, for example because an AI coding agent wrote most of it, and who want to know their way around. You don't need much coding background: technical words are explained the first time they appear.

It shows where the program starts, the three to five most important places, what each file contains, which outside packages it uses, and where it touches files, the network, environment variables, databases or other programs. It also lists lines that may hold a password or key, without showing the value.

What it can't do:

- It only reads the code, so it can't see what happens while the program runs. Where it isn't sure, it says "couldn't tell".
- It reads Python files only.
- It doesn't judge the code. A finished tour does not mean the code is correct or secure.

## Usage

| Command | What it does |
| --- | --- |
| `learnyourcode` or `learnyourcode --help` | Print the help |
| `learnyourcode --version` | Print the version |
| `learnyourcode map <folder>` | Print a guided tour of the Python project in that folder |

## Configuration

None. There are no settings, environment variables or API keys.

## Running it securely

`learnyourcode map` reads your project's files. It doesn't run or change them, and it opens no network connection. If you don't trust the project, don't start the program from inside its folder with `python -m learnyourcode`; use the `learnyourcode` command ([why](docs/security.md#starting-it-safely)). The rules the tours follow, and the drills will have to follow, are in the [security requirements](docs/security.md). Report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

This repository is the whole project; there are no subprojects or companion repositories.

## License

[GNU Affero General Public License v3.0](LICENSE)

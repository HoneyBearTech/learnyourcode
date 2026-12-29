# Contributing

## Reporting bugs and asking for features

Use [GitHub Issues](https://github.com/HoneyBearTech/learnyourcode/issues) with the bug or feature template. Security problems go through [SECURITY.md](SECURITY.md), never a public issue. Changes are discussed in issues and pull requests.

## Building from source

You need Python 3.11 or newer, git and [uv](https://docs.astral.sh/uv/). There are no other SDKs or system libraries.

```bash
git clone https://github.com/HoneyBearTech/learnyourcode.git
cd learnyourcode
uv sync                              # environment with the locked tools
uv run learnyourcode --version       # run it
uv build                             # wheel and sdist into dist/
```

## Checks

CI runs the same commands on Python 3.11 to 3.14:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov --cov-fail-under=80
```

## What a pull request must have

1. **Tests.** New functionality ships with automated tests, and a bug fix with a test that failed before it. Coverage stays at 80% or more. Warnings are errors in the tests.
2. **Green checks.** Lint, format, types, tests, build, secret scan, CodeQL, dependency review and DCO.
3. **DCO sign-off** on every commit (`git commit -s`), certifying the [Developer Certificate of Origin](https://developercertificate.org/): that you have the right to submit the work under this project's license.
4. **One change**, with an imperative subject line.
5. **Docs and changelog.** Update `docs/` and the "Unreleased" part of [CHANGELOG.md](CHANGELOG.md) when behavior changes.
6. **No secrets, generated files or binaries.**

## Coding standards

[PEP 8](https://peps.python.org/pep-0008/) as formatted by `ruff format`, with a line length of 110; the lint rules are in [pyproject.toml](pyproject.toml), including the security rules. Code is fully typed and checked by mypy in strict mode. Prefer the standard library; a new runtime dependency needs a reason (see [docs/dependencies.md](docs/dependencies.md)).

## Conduct

The [Code of Conduct](CODE_OF_CONDUCT.md) applies. Decisions follow [GOVERNANCE.md](GOVERNANCE.md).

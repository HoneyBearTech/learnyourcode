# Dependencies

## Selection

There are no runtime dependencies. Adding one needs a reason in the pull request, active maintenance and a license compatible with AGPL-3.0; prefer the standard library. The development tools (ruff, mypy, pytest, pytest-cov) and the build backend (hatchling) are listed in [`pyproject.toml`](../pyproject.toml).

## Obtaining and pinning

[uv](https://docs.astral.sh/uv/) installs packages from PyPI over HTTPS. [`uv.lock`](../uv.lock) pins every development package to a version and hash, and CI refuses a lockfile that doesn't match `pyproject.toml`. The build backend is pinned to an exact version. GitHub Actions are pinned to commit SHAs. Nothing is vendored into the program. `tests/fixtures` holds copies of three small open-source projects that the tests read as examples; they are not installed or shipped ([sources and licenses](../tests/fixtures/README.md)).

## Tracking and updating

- **Renovate** ([`renovate.json`](../renovate.json)) proposes updates to packages, the lockfile and GitHub Actions weekly.
- **Dependabot alerts** report known vulnerabilities, and Renovate opens the fix. Dependabot's own update pull requests are not used.
- **Dependency review** blocks a pull request that adds a dependency with a known moderate-or-higher vulnerability or a license outside the allowlist.
- Each release carries an SBOM.

## Remediation targets

| Severity | Fix or mitigate within |
| --- | --- |
| Critical or high | 14 days |
| Medium | 60 days |
| Low | the next regular release |

The same targets apply to findings from CodeQL. If no fix exists upstream, the dependency is replaced or the mitigation documented.

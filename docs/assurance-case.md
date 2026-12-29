# Assurance case

**Claim:** learnyourcode does what [its security requirements](security.md) say, and a release can be traced to this repository. Rows marked Planned cover features that do not exist yet and must be backed by tests when they do.

## Threat model

Assets: the user's source code and files, the user's account, and the integrity of releases.

| Threat | Counter | State |
| --- | --- | --- |
| A malicious pull request changes the code or steals credentials | Pull request workflows get no secrets and read-only tokens, except CodeQL's permission to upload its results; no `pull_request_target`; maintainer review | In place |
| A compromised action or dependency | Actions pinned to commit SHAs, hashes in `uv.lock`, dependency review, no runtime dependencies | In place |
| A tampered release | Checksums, keyless signatures, SBOM and build provenance | Workflow in place, no release yet |
| A hostile project makes the program run code or read outside it | Parse without importing; stay inside the project folder | Planned |
| A drill damages the user's work | Leave originals unchanged unless asked; make changes reversible | Planned |
| Source code leaks over the network | No network code | In place; a test is planned |

## Trust boundaries

1. The user's terminal and the program: arguments are parsed by `argparse`, and unknown ones are refused; help and version, which only print text, take effect first.
2. The program and the project it reads (Planned): everything in the project is untrusted.
3. Contributors and the repository: changes arrive as pull requests and go through the checks.
4. The release workflow and users: signed, verifiable files.

## Secure design principles

- **Economy of mechanism:** one local program, no server, no runtime dependencies.
- **Least privilege:** it runs as the user; every workflow starts with read-only permissions.
- **Fail-safe defaults:** unknown arguments are errors (help and version print and exit first).
- **Open design:** everything, including the build, is public.

## Common weaknesses

| Weakness | Counter |
| --- | --- |
| Injection and unsafe deserialization | Ruff's security rules and CodeQL on every pull request |
| Known-vulnerable components | Renovate, Dependabot alerts and dependency review ([targets](dependencies.md)) |
| Leaked secrets | Secret scan of the full history in CI; key files and `.env` ignored |
| Memory safety | Pure Python, no native code |
| Weak cryptography | The program uses none; releases are signed with Sigstore |

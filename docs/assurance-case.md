# Assurance case

**Claim:** learnyourcode does what [its security requirements](security.md) say, and a release can be traced to this repository. Rows marked Planned cover features that do not exist yet and must be backed by tests when they do.

## Threat model

Assets: the user's source code and files, the user's account, and the integrity of releases.

| Threat | Counter | State |
| --- | --- | --- |
| A malicious pull request changes the code or steals credentials | Pull request workflows get no secrets and read-only tokens, except CodeQL's permission to upload its results; no `pull_request_target`; maintainer review | In place |
| A compromised action or dependency | Actions pinned to commit SHAs, hashes in `uv.lock`, dependency review, no runtime dependencies | In place |
| A tampered release | Checksums, keyless signatures, SBOM and build provenance | Workflow in place, no release yet |
| A hostile project makes the tour run code or read outside the project | Parse without importing; follow no links | In place, tested. One exception: [`python -m` inside the project](security.md#starting-it-safely) |
| A hostile project crashes the tour, or one file fills the memory or stalls it | Limits on size, count, depth, complexity and name length; code is parsed but never compiled; only ordinary files are opened; a file that can't be parsed is listed and skipped | In place, tested with a list of crafted files, which can't prove that no other file is slow. A whole project built to be slow can still take several minutes |
| A name or text in the project controls the terminal | Control characters and escape sequences are removed before printing | In place, tested |
| The tour shows a secret found in the code | Only the file and line are shown; text that looks like a secret is hidden. Patterns can miss some | In place, tested |
| The tour damages the user's work | Files are opened only for reading | In place, tested |
| A drill damages the user's work | Never change the original project; work on a copy | Planned |
| learnyourcode sends source code over the network | No network code | In place, tested |
| The project's own tests, run by a drill, use the network or other files | Say so and ask first; the copy is not a sandbox | Planned |

## Requirements and their tests

The [security requirements](security.md) as they apply to the tours. The drills will add theirs.

| Requirement | Proved by |
| --- | --- |
| 1. Offline | `tests/test_map.py::test_no_network_connection_is_opened` |
| 2. No credentials | No test: there is no code that asks for or stores one, and no setting to put one in |
| 3. Project code is not run | `tests/test_map.py::test_project_code_is_never_run` |
| 3. Malformed files don't crash it | `tests/test_reading.py::test_code_that_breaks_the_parser_is_listed`, `::test_any_parser_failure_is_listed`, `::test_text_encodings`; `tests/test_python_reader.py::test_an_odd_settings_file_is_no_problem` |
| 3. Files built to be slow or to fill the memory don't stall it | `tests/test_python_reader.py::test_a_crafted_file_needs_little_time_and_memory` (only for the files listed there: under 20 seconds and 500 MB each), `::test_many_imports_of_large_files_need_little_time`, `::test_a_long_imported_name_is_found_before_parsing`, `::test_a_settings_line_that_is_too_complex_is_listed`, `::test_code_that_is_too_complex_is_listed`, `::test_names_that_are_too_long_are_listed`; `tests/test_reading.py::test_slow_encodings_are_refused_however_they_are_spelled` |
| 3. Huge projects and special files don't stall it | `tests/test_python_reader.py::test_the_total_number_of_parts_is_limited`; `tests/test_reading.py::test_a_huge_file_is_skipped`, `::test_the_number_of_files_is_limited`, `::test_the_number_of_entries_is_limited`, `::test_the_total_size_is_limited`, `::test_the_depth_is_limited`, `::test_a_pipe_is_skipped_without_waiting` |
| 3. Links out of the project are not followed | `tests/test_reading.py::test_links_leaving_the_project_are_not_followed`, `::test_a_link_leaving_the_project_is_refused_even_if_asked_for` |
| 3. Names and text can't control the terminal | `tests/test_map.py::test_hostile_names_cannot_control_the_terminal`, `::test_only_plain_command_names_are_suggested`; `tests/test_reading.py::test_control_characters_are_removed` |
| 3. Values that look like secrets are not shown | `tests/test_map.py::test_a_fake_secret_is_never_shown`; `::test_a_secret_in_what_was_typed_is_not_repeated`; `tests/test_reading.py::test_lines_that_look_like_secrets_are_found`, `::test_a_secret_is_hidden_before_text_is_shortened` |
| 4. The project is never changed | `tests/test_map.py::test_the_project_is_unchanged`, `::test_files_are_opened_only_for_reading` |
| 5. Running your code is explicit | Does not apply: a tour never runs the project's code (see 3) |

## Trust boundaries

1. The user's terminal and the program: arguments are parsed by `argparse`, and unknown ones are refused; help and version, which only print text, take effect first.
2. The program and the project it reads: everything in the project is untrusted.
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

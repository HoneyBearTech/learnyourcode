# Pass map

What each job shipped, and in which pull request.

| Date | Job | What shipped | Pull request |
| --- | --- | --- | --- |
| 2026-12-29 | docs-current-badge | Removed out-of-date lines from `docs/dependencies.md` and `docs/roadmap.md` (finished work moved to "Done"); corrected the assurance case on workflow token permissions and the interfaces page and assurance case on how arguments are handled (abbreviations accepted; help and version act before argument errors); added the OpenSSF Baseline badge to the README; started this pass map and the decisions log | [#22](https://github.com/HoneyBearTech/learnyourcode/pull/22) |
| 2026-12-29 | map-and-drill, part 1 | The guided tour, `learnyourcode map`: reads a Python project without importing or running it, and shows where it starts, the most important places, what each file contains, which functions call which, outside packages and contact with files, the network, environment variables, databases and other programs, saying "couldn't tell" where unsure; limits and tests for hostile files; three sample projects under `tests/fixtures/`; the security requirements and assurance case updated (the original project is never changed) | [#23](https://github.com/HoneyBearTech/learnyourcode/pull/23) |

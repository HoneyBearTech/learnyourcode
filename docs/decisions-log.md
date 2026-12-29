# Decisions log

What was decided, why, and which alternatives were rejected.

| Date | Decision | Why | Alternatives rejected |
| --- | --- | --- | --- |
| 2026-12-29 | Fix the two documentation errors that review found (workflow token permissions; option abbreviations and help/version acting before argument errors) in this pull request, as documentation only | The OpenSSF Silver criterion `documentation_current` requires known documentation errors to be fixed, and these were found while making the docs current | Changing the argument parsing in the code: a behavior change, out of scope for a docs job. Leaving them for a later pull request: the docs would stay inconsistent |
| 2026-12-29 | Keep job notes in `docs/pass-map.md` and `docs/decisions-log.md` | The project's working rules keep each job's notes in the repository | Keeping them only in a private place: contributors could not see them |
| 2026-12-29 | Show the Baseline badge now, before Baseline level 1 is complete | It reports the real state and needs no later README change | Waiting for the first release: the placeholder would stay |

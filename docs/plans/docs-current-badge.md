# Plan: bring the docs up to date and add the Baseline badge

## What was asked

"ok do those": fix the two stale docs lines that keep the Silver criterion `documentation_current` unmet, and paste the OpenSSF Baseline badge into the README.

## What we found

- `docs/dependencies.md` still says "Renovate still has to be installed on the repository". Renovate is installed: its Dependency Dashboard is issue 19.
- `docs/roadmap.md` lists "Protect `main` and require the checks" and "Turn on Renovate and private vulnerability reporting" as plans. Both are done: the `main` ruleset requires a pull request and 10 checks, Renovate runs, and private vulnerability reporting is on. "Now: project foundation" is also done (PR 1).
- `README.md` has a placeholder comment where the Baseline badge goes. The project page's Markdown embed for it is `[![OpenSSF Baseline](https://www.bestpractices.dev/projects/19006/baseline)](https://www.bestpractices.dev/projects/19006)`.
- The project has no `docs/pass-map.md` or `docs/decisions-log.md` for job notes yet.

## What we'll change

1. **`docs/dependencies.md`**: delete the sentence saying Renovate still has to be installed. Check: the file no longer mentions installing Renovate, and its links still resolve.
2. **`docs/roadmap.md`**: move the finished items out of the plans. "Now" becomes reaching OpenSSF Baseline 1 and 2 and Best Practices Passing, then Silver, which needs the first release. A short "Done" section lists the project foundation, the `main` protection with required checks, Renovate, and private vulnerability reporting. Check: no finished item is listed as a plan, and nothing planned is listed as done.
3. **`README.md`**: replace the placeholder comment with the Baseline badge embed above, next to the existing badges. Check: the image URL answers 200, and the link opens project 19006.
4. **Job notes**: add `docs/pass-map.md` (what each job shipped, with its pull request) and `docs/decisions-log.md` (decisions and why), starting with this job, and link both from `docs/README.md`. Check: both are linked and hold no private details.

Every commit is signed off. The required checks must pass.

## Who's on it

The engineer makes the changes. The security officer and the auditor review them. The CEO records the notes and asks for approval.

## Risks

- The Baseline badge will show "in progress" until Baseline 1 reaches 100%, which needs the first release. That is accurate, not an error.
- After this merges, the Silver answer `documentation_current` still says Unmet until it is changed to Met on bestpractices.dev; the note in the vault has the wording.

## Out of scope

- The first release, and the post-release answer links.
- Any change to code, workflows or repository settings.

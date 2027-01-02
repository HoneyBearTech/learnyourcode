# Plan: the first working version (`map`, then `drill`)

## What was asked

Build the first working version of learnyourcode: `learnyourcode map <folder>`, a guided tour of a Python project, and `learnyourcode drill <folder>`, a repair exercise on a copy of it. It must be offline, never change the learner's project, and treat the project as untrusted. This is a security-sensitive job, because `drill` copies files and runs the project's tests.

## Short answers to the two questions

**Split the work?** Yes: two pull requests, `map` first, then `drill`. Together they come to roughly 3,500 to 5,000 lines, including tests and the three sample projects. That is too much to review well in one go, and nearly all the safety risk is in `drill`. You approve this plan once. Each part then gets its own review and its own final approval. `drill` starts only after the `map` pull request is merged.

**How does `drill` run the project's tests without its virtual environment?** (A *virtual environment* is the folder, usually `.venv`, that holds the Python packages a project needs.) Use the learner's own `.venv` or `venv`, where it already is, and run it against the copy. Nothing is installed or downloaded, so it works offline. A `--python` option lets the learner point at a different Python, for example a Poetry or conda one. Details and the other options are in "How `drill` runs the tests" below.

## What we found

- **Nobody quite does this yet.** About fifteen similar tools exist. Most are multiple-choice quizzes or generated tours that need a paid AI service, and some send your code to it. The closest, cdebt, quizzes offline but needs Docker. We found none that plants a fault in your own project and checks your fix by running your tests, offline and without a key. The search was wide, not exhaustive.
- **We should create the faults ourselves.** The established "mutation testing" libraries (tools that make small changes to code to see whether tests notice) are either stale or pull in many other packages. They also mostly change files in place and run the tests themselves. A small set of our own changes, using Python's built-in code parser, is simpler and safer: flip a comparison, shift a number by one, remove a check, swap `and`/`or`, drop a `not`.
- **The tour needs no extra package either.** Python's built-in parser reads the code without running it. Several analysis libraries can import (and so run) the code they look at, which `map` must never do.
- **A real trap in running tests.** If the project was installed in "editable" mode, which uv does by default, Python may load the code from the *original* folder instead of the copy. The planted fault would then not show, and the tests could touch the original. We reproduced this. The design below detects it and stops.
- **The study you pointed to** (Shen and Tamkin, 2026, arXiv 2601.20245, version 3) is a randomized experiment with 52 programmers learning one unfamiliar Python library. Those using an AI assistant scored lower on a quiz taken right afterwards, and the biggest gap was on debugging questions. That debugging result came from an extra analysis the authors hadn't planned in advance. The docs will cite it as one small, short-term study and nothing more.

## How `drill` runs the tests

| Option | Works offline? | Problem |
|---|---|---|
| **The learner's own `.venv`/`venv`, run against the copy (recommended)** | Yes | The editable-install trap above. Handled by the checks below |
| `uv run --offline` in the copy | Only if every package is already in uv's local cache | Failed in our test with an empty cache. Builds and writes files, and may pick a different Python |
| learnyourcode's own Python | Yes | Usually lacks pytest and the project's packages |
| Always ask which Python | Yes | Hard for beginners. Kept as the `--python` override |

How the recommended option works:

1. Ask first, every time, *before* using the project's environment at all. Even starting that environment's Python can run code the project put there. The question says plainly: this runs your project's code with your permissions; the temporary copy is **not a sandbox**; only use it on code you trust. Anything but "y" means no, and so does running without a keyboard (for example inside a script).
2. Start the tests through a small helper of ours, kept outside the copy. It puts the copy first on Python's search path (the list of folders Python looks in for code). If the project keeps its code in a `src` folder, `src` goes first too. It also removes the original folder from that list, and sets the same order for any programs the tests start. At the end it lists any code that was still loaded from anywhere inside the original folder. If anything was, the drill stops with: "Stopped: part of your project was loaded from your original folder, not the copy, so this drill would be misleading."
3. Use pytest if that Python has it. Otherwise use unittest, which comes with Python. Read which tests passed from the runner's own results. Run the starting check twice and use only tests that passed both times, so flaky tests don't count.
4. Limit the damage, without claiming safety:
   - give the tests a clean set of environment variables, with no secrets passed through;
   - point the home and temporary folders into a throwaway folder;
   - cap the run time and the output;
   - fingerprint every file in the original before and after, and warn if anything changed.
   Tests can still reach other files by full path, and can use the network. The docs say so.
5. A planted fault counts only if at least one test that passed now fails. That also proves the fault is really visible from the copy.

What the learner sees when the tests can't start, in plain words:
- "I couldn't find a `.venv` or `venv` in this project. Run me again with `--python` and the path to your project's Python."
- "Your tests need pytest, and that Python doesn't have it. I don't install anything. You can do the reading drill instead." (Only for projects whose tests need pytest; unittest tests run without it.)
- "Your tests couldn't start in the copy:" followed by the first error, with anything that looks like a secret removed.
- "Your tests ran longer than N seconds, so I stopped them."
- "I couldn't make a fair fault here, so here is the reading drill instead. Nothing will be run."

## What we'll change

### Part 1: `map`, its pull request first

1. **Safe file reading** (`src/learnyourcode/`, shared by both commands):
   - Walk the project without following links that point outside it.
   - Read only ordinary files, with limits on file size, file count and folder depth.
   - Skip files that aren't valid Python, can't be decoded, or are built to crash Python's code reader (for example, thousands of nested brackets), and list them as "couldn't read". None of these may crash the program.
   - Strip control characters from file names before printing, so a hostile name can't mess with the terminal.
   - Find values that look like secrets with a few patterns, and show only the file and line.
   Checked by tests for links leaving the folder, special files, huge files, bad syntax, odd file names, and a planted fake secret that must never appear in any output. The fake secret is built at test time, so none is ever committed.
2. **The Python reader**, kept in its own module so another language can be added later. From the code alone it finds:
   - where the program starts;
   - what each file contains;
   - which functions call which;
   - outside packages;
   - contact with the outside world: files, network, environment variables, databases, shell commands.
   Anything it can't be sure of is reported as "couldn't tell". Examples: calls made through objects, code that is chosen while the program runs, and functions that a framework calls for you (such as web page handlers marked with `@`). Checked by tests on small examples with known answers.
3. **`learnyourcode map <folder>`** prints the tour in plain English: start here, then the 3 to 5 most important places, then the rest. Technical words are explained the first time they appear. Checked by:
   - a test on a project whose code would create a marker file if it were ever imported or run (the file must never appear);
   - a test that the project folder is unchanged afterwards;
   - a test that `map` works on this repository itself;
   - a test that `map` opens no network connection.
4. **Three sample projects** in `tests/fixtures/`, each with its licence file and a note of where it came from:
   - **inflection** (MIT): has tests, simple layout.
   - **tomli-w** (MIT): has tests, and keeps its code in a `src` folder. If its test data proves too heavy to include, the engineer swaps in another small MIT project and says so.
   - **weather_cli** (MIT): no tests.
   `pyproject.toml` is changed so that this repo's own checks leave them alone: the style check (ruff), the type check (mypy), automatic test discovery (pytest), and the downloadable source archive. They keep only the settings their tests need. No lists of packages to install are included, so dependency tools don't mistake them for ours. The team will run their tests on its own computer during the build, to confirm they pass.
5. **macOS in CI.** Add separate jobs named "Test (macOS, Python 3.11)" and "Test (macOS, Python 3.14)", next to the existing Linux ones, in `.github/workflows/ci.yml`. The existing check names don't change, so your merge rules keep working. The new checks are not required until you add them to the `main` ruleset. We recommend doing that after the first green run.
6. **Docs:**
   - `README.md`: what `map` does, who it's for, what it can't do; the "early development" note and the usage table updated. The opening description line stays exactly as it is.
   - The program's own help text, which still says tours and drills aren't built yet.
   - `docs/quick-start.md`, `docs/interfaces.md` (the new command, its options and exit codes), `docs/architecture.md` and `CHANGELOG.md`.
   - `docs/security.md` and `docs/assurance-case.md`:
     - the original project is **never** changed. This replaces "unless you ask for it" and the lines about undoing changes, which no longer apply;
     - the "Today" section says `map` reads project files, and the tour's protections move from Planned to In place;
     - learnyourcode itself sends nothing anywhere, but `drill` runs your tests, which can. Drill protections stay Planned until part 2.

### Part 2: `drill`, its own pull request after part 1 is merged

7. **Copy:** copy the project into a temporary folder, leaving out:
   - `.git`, `.env` files and key files;
   - settings and data files that look like they hold secrets. Python files are always copied, because leaving one out would break the project; any secret in them is never printed;
   - virtual environments, caches;
   - links leaving the folder.
   Before the drill starts, the learner sees the list of what was left out. If a test needs a left-out file, the learner is told why it failed.
8. **Running tests:** as described above, with the consent question, the helper, and the leak check that stops the drill. `--python` is the override.
9. **Faults:** our own small set, applied to one spot by changing only those characters in the file. Each fault is kept only if it breaks a test that passed before.
10. **The exercise:**
    - Show the symptom: which test fails and its message, never the location. File names, line numbers and code lines in the failure output that would point to the fault are removed, and so is anything that looks like a secret.
    - Up to three hints, from vague to specific.
    - The program shows where the copy is, so the learner knows which files to open. The learner edits the copy and types `check`. It passes when every test that passed at the start passes again, and no test or test-settings file was changed, added or deleted.
    - When the drill ends or the learner quits, the copy is deleted. A `--keep` option keeps it for a look afterwards.
    - Then show the original code, the fault, and a short explanation of that kind of mistake and how to spot it.
11. **The reading drill** for projects without usable tests. Show the changed function beside a plain description of the kind of fault, and ask which line is wrong. Explain why the full drill isn't available. Nothing is run.
12. **Tests** prove that:
    - the original is unchanged after a drill;
    - the planted fault really breaks a test that passed;
    - a correct fix passes;
    - editing a test to cheat fails;
    - an editable install that would load the original is caught;
    - there is no consent without a "y";
    - no secret value is printed;
    - learnyourcode itself makes no network connection.
    All of this runs on Linux and macOS in CI, using the sample projects. The sample projects have no environment of their own in the repo, so these tests give `drill` the test run's own Python through `--python`.
13. **Docs:** a README section "Your first drill in about ten minutes", plus `docs/quick-start.md`, `docs/interfaces.md` and `CHANGELOG.md`. A table in `docs/assurance-case.md` links each requirement in `docs/security.md` to its test, or says why it has none.
14. **Roadmap**, in this order:
    1. Security lessons: secrets in code, shell command injection, database query injection (SQL injection), unsafe file paths, unsafe loading of data. Never tell a learner their code is "secure".
    2. Progress tracking and a "can I maintain this?" checklist.
    3. An optional instructions file that makes any coding agent act as a tutor.
    4. A second language, probably JavaScript/TypeScript.

Every commit is signed off. No new runtime dependency is added. Every required check must pass. The project notes (`docs/roadmap.md`, `docs/pass-map.md`, `docs/decisions-log.md`) are updated at the end of each part.

## Who's on it

- Research (done).
- A plan review before this reaches you.
- An engineer per part.
- On each part: testing, a security review, a second independent security review, and an independent code review.
- A plain-English read of what you'll be asked to approve.

## Risks

- **Running tests is never safe.** The consent question and the docs say so plainly. We reduce the damage, but we can't contain it.
- **Projects whose environment lives elsewhere** (Poetry, conda) or that need a newer Python than yours will need `--python`, or will fall back to the reading drill.
- **Some faults will be too easy or too hard.** Your own trial at the end of part 2 is the real test of the approach.
- **New macOS checks don't block merges** until you add them to the ruleset.
- **Not tested here:** the sample projects' tests weren't run during research, and macOS behaviour wasn't tried. Both are checked during the build.

## Out of scope

- Security lessons, progress tracking, the tutor instructions file and other languages (these go on the roadmap).
- A web interface, accounts, certificates, scores, and blocking commits or merges.
- Publishing a package or making a release.
- The OpenSSF forms job.

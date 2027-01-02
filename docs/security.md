# Security requirements

## Today

The program prints its version, its help or, with `map`, a guided tour. `map` reads the project's Python files and its `pyproject.toml`. It does not run or import them. The program writes no files, runs no other program and opens no network connection.

### Starting it safely

Use the `learnyourcode` command. `python -m learnyourcode` makes Python look for its own modules in the current folder first, so inside a hostile project a file with the right name could run. The program stops that as soon as it starts, but Python loads a few modules before then. A file or folder named `learnyourcode` in the project even replaces the whole program. So on a project you don't trust, use the installed `learnyourcode` command. If you need the other form there, use `python -P -m learnyourcode`, which leaves the current folder out.

## Requirements for the tours and drills

They are in place for the tours; the [assurance case](assurance-case.md#requirements-and-their-tests) names the test for each. For the drills they are **Planned** and bind the design before the feature exists.

1. **Offline.** No network connection, telemetry or update check. learnyourcode itself sends nothing anywhere. A drill (Planned) will run your project's tests, and those can use the network.
2. **No credentials.** No API key or account is asked for or stored.
3. **Your project is untrusted input.** Reading a project must not run its code. Files that are malformed, huge or linked from outside the project must not crash the program or be followed. Names and text from the project must not control the terminal, and values that look like secrets are not shown.
4. **Your work is safe.** The original project is never changed. A drill (Planned) works on a copy.
5. **Running your code is explicit.** If a drill has to run the project's code or tests, it says so first. That code runs with your own permissions.

## What it does not protect against

- Code you choose to run. The program is not a sandbox.
- Another program or user already in control of your account.
- Vulnerabilities in your project. Finishing a tour or a drill does not mean the code is secure.

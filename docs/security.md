# Security requirements

## Today

The program prints its version or its help. It reads no project files, writes nothing, runs no other program and opens no network connection.

## Requirements for the tours and drills (Planned)

These bind the design before the features exist:

1. **Offline.** No network connection, telemetry or update check. Your code never leaves your computer.
2. **No credentials.** No API key or account is asked for or stored.
3. **Your project is untrusted input.** Reading a project must not run its code. Files that are malformed, huge or linked from outside the project must not crash the program or be followed.
4. **Your work is safe.** The original files are not changed unless you ask for it, and a change can be undone.
5. **Running your code is explicit.** If a drill has to run the project's code or tests, it says so first. That code runs with your own permissions.

## What it does not protect against

- Code you choose to run. The program is not a sandbox.
- Another program or user already in control of your account.
- Vulnerabilities in your project. Finishing a tour or a drill does not mean the code is secure.

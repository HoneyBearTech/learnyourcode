# Interfaces

The only external interface is the command line. There is no network API, configuration file or environment variable, and the Python modules are not a public API.

`learnyourcode [-h] [--version]`, also available as `python -m learnyourcode`.

| Arguments | Output | Exit status |
| --- | --- | --- |
| none, `-h` or `--help` | help on standard output | 0 |
| `--version` | `learnyourcode <version>` on standard output | 0 |
| anything else | usage error on standard error | 2 |

Unambiguous abbreviations of the options (such as `--ver`) are accepted. `-h`, `--help` and `--version` print and exit with status 0 as soon as they are read, even if other arguments are wrong; without them, any other argument is a usage error.

**Planned:** commands for tours and drills.

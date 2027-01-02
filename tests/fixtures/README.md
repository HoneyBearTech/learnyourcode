# Sample projects

Small open-source projects that the tests use as examples of code to read. They are data: they are not part of learnyourcode, not installed, not in its packages, and this repository's own lint, type and test runs leave them out. Each keeps its own license.

| Folder | Source | Commit | License |
| --- | --- | --- | --- |
| `inflection` | <https://github.com/jpvanhal/inflection> | `53f306e850b2bf3e580dd40c0a4141d9f18ebb93` | [MIT](inflection/LICENSE) |
| `tomli-w` | <https://github.com/hukkin/tomli-w> | `1210bb6f5708a4dc084cc3deb4a3a3e3939f4d6d` | [MIT](tomli-w/LICENSE) |
| `weather_cli` | <https://github.com/ncdulo/weather_cli> | `075121ca5d3f58e8714dee703506adea229c73a7` | [MIT](weather_cli/LICENSE) |

## What was changed

The copied files are unchanged, but not everything was copied:

- **All three:** no documentation, workflows, dependency lists or install scripts.
- **inflection, tomli-w:** `pyproject.toml` is cut down to the name, version, license and pytest settings.
- **tomli-w:** the large TOML test files (`tests/data/toml-lang-compliance` and `tests/data/extras/valid/burntsushi-repo`) are left out, so `tests/test_valid.py` checks fewer examples. `benchmark/data.toml` is kept because a test reads it.
- **weather_cli:** `setup.py` is left out because it lists dependencies. The project has no tests.

## Running their tests

In an environment that has only pytest, with the sample project as the current folder:

```bash
PYTHONPATH=. python -m pytest      # inflection
PYTHONPATH=src python -m pytest    # tomli-w
```

# Installing

There is no release yet, so installing means building from source. You need Python 3.11 or newer, git and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/HoneyBearTech/learnyourcode.git
cd learnyourcode
uv tool install .
learnyourcode --version
```

To remove it: `uv tool uninstall learnyourcode`.

**Planned:** installing a signed wheel from the [releases page](https://github.com/HoneyBearTech/learnyourcode/releases), after [verifying it](verifying-releases.md).

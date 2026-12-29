# Upgrading

Read the [changelog](../CHANGELOG.md) first, then, in your clone:

```bash
git pull
uv tool install --reinstall .
```

The program keeps no data or settings, so there is nothing to back up or migrate. To go back, check out the earlier commit and install again.

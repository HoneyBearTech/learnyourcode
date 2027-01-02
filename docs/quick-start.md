# Quick start

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/HoneyBearTech/learnyourcode.git
cd learnyourcode
uv run learnyourcode --version
```

## Take a guided tour

Give `map` the folder of a Python project. To try it on a small sample first:

```bash
uv run learnyourcode map tests/fixtures/weather_cli
```

Then use your own:

```bash
uv run learnyourcode map path/to/your/project
```

Read it from the top:

1. **Start here** says where the program begins.
2. **The most important places** lists three to five places to open first. Open each one in your editor while you read.
3. **The rest of the code** goes through the files one by one, followed by outside packages and contact with the outside world.
4. **What I couldn't tell** lists what can't be known from reading the code alone.

The tour is long for a big project. To keep it, send it to a file outside the project: `uv run learnyourcode map path/to/your/project > tour.txt`.

Your project is only read. Nothing in it is run or changed.

**Planned:** working through a repair drill on your project. The steps will be written here when they exist.

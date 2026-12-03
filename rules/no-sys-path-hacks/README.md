# no-sys-path-hacks (Python and shell `LNT002`)

**Why.** `sys.path.insert(0, ...)` and `PYTHONPATH=...` make a script work from exactly one directory or launcher.
Background training launches kept failing because `PYTHONPATH` wasn't inherited. One training repo had 309
`sys.path` edits.

**Flags.** `sys.path.insert/append/extend`, `sys.path += ...`, `os.environ["PYTHONPATH"] = ...`, and `PYTHONPATH=`
in `.sh` files (comment lines ignored).

**Instead.** Make the project an installed package (`[project]` + `src/` layout in `pyproject.toml`), install it
editable (`uv sync` / `uv pip install -e .`), and run entry points as modules: `uv run python -m pkg.train ...`.
A script that needs a sibling module is a sign that module belongs in the package.

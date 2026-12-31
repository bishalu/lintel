# no-sys-path-hacks (Ruff `TID251` on `sys.path`, ast-grep `no-sys-path-hacks` and `no-sys-path-hacks-python`)

**Why.** A diagnostics script began with `sys.path.insert(0, str(Path(__file__).parents[2]))` and its launcher
exported `PYTHONPATH`. Both only work from one directory and one launcher, so a background run started another way
failed at import.

**Flags.** Any use of `sys.path` in Python (Ruff banned-api); `os.environ["PYTHONPATH"] = ...`,
`os.environ.update({"PYTHONPATH": ...})` and an `env={"PYTHONPATH": ...}` argument; `PYTHONPATH=...`
assignments and `env PYTHONPATH=...` in shell scripts. Comments are ignored.

**Instead.** Make the project an installed package (`[project]` and a `src/` layout in `pyproject.toml`), install it
(`uv sync` or `uv pip install -e .`), and run entry points as modules: `uv run python -m pkg.train`. A script that
needs a sibling module is a sign that module belongs in the package.

**Known limits.** A dict built first and passed later (`env = {**os.environ, "PYTHONPATH": "."}`,
`env["PYTHONPATH"] = "."`, `dict(os.environ, PYTHONPATH=".")`) is not flagged.

#!/usr/bin/env python3
"""owner_paths: paths only the repo owner may change (LINTEL_OWNER=1), judged per commit and merge-aware.

The owner paths are lintel's built-ins, which no repo can drop, plus the `owner_paths` a repo's lintel.toml adds
(read from the commit and from each parent, so adding or removing one is judged too; lintel.toml itself is lint
config, which baseline_guard owner-gates). An entry names a file, or a directory and everything under it.

Each COMMIT is judged against its own parents: a plain commit on every path it changed, a merge only on what it changed
itself (judged.py), so a clean merge of main needs no owner while taking back a stale copy, deleting a gate file
through unrelated history, or putting a directory where main changed a gate file does.

Usage: python3 -I .lint-config/python/owner_paths.py COMMIT...
Exit 0: nothing owner-gated changed, or LINTEL_OWNER=1 allowed it (each allowed path is printed). Exit 1: an
owner-gated path changed without the owner. Exit 2: git or lintel.toml could not be read (fails closed).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType

BUILT_IN = ("scripts/gate/", ".lintel-baseline.json", ".shellcheckrc", ".gitleaks.toml", ".gitleaksignore")


def sibling(name: str) -> ModuleType:
    """A module beside this file: lintel's scripts run with python3 -I, which keeps their directory off sys.path."""
    spec = importlib.util.spec_from_file_location(f"lintel_{name}", Path(__file__).resolve().with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"lintel's {name}.py is missing")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


judged = sibling("judged")
gate_config = sibling("gate_config")


def matches(path: str, entries: tuple[str, ...]) -> bool:
    return any(path == entry.rstrip("/") or path.startswith(entry.rstrip("/") + "/") for entry in entries)


def owner_entries(revs: list[str]) -> tuple[str, ...]:
    configured = (p for rev in revs for p in gate_config.owner_paths(gate_config.git_show(rev, gate_config.CONFIG)))
    return tuple(dict.fromkeys([*BUILT_IN, *configured]))


def changed(commit: str) -> list[str]:
    """The owner paths commit changed itself."""
    line = judged.git("rev-list", "--parents", "-n1", commit).decode().split()
    parents = line[1:]
    ref = parents[0] if parents else judged.empty_tree()
    entries = owner_entries([commit, *parents])
    return sorted(path for path in judged.own(commit, parents, ref) if matches(path, entries))


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write(__doc__ or "")
        return 2
    try:
        found = list(dict.fromkeys(path for commit in argv for path in changed(commit)))
    except (judged.JudgeError, gate_config.ConfigError) as error:
        sys.stdout.write(f"owner_paths: {error}\nThe gate could not judge the change, so it fails closed.\n")
        return 2
    if not found:
        return 0
    if "LINTEL_OWNER" in os.environ and os.environ["LINTEL_OWNER"] == "1":
        sys.stdout.write("".join(f"LINTEL_OWNER=1 allowed: {path} changed\n" for path in found))
        return 0
    sys.stdout.write("These owner paths changed, and they decide what the gate accepts, so they need the owner "
                     f"(LINTEL_OWNER=1): {' '.join(found)}\nRestore each one: git checkout HEAD -- <path>\n")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

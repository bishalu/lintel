#!/usr/bin/env python3
"""baseline-guard: fail if any baseline grew compared to a git ref (default HEAD).

Baselines may only shrink. This checks, against the ref:
  - eslint-suppressions.json  (per file + rule count)
  - lintel-baseline.json      (per file + rule count)
  - suppression comments added in changed files (noqa, type: ignore, pyright: ignore, eslint-disable, @ts-ignore,
    @ts-expect-error, @ts-nocheck), counted per file, so moving an existing one is fine.
It also fails when lint config is loosened (config_loosening.py: more ignores or excludes, fewer selected rules,
lower severities, raised caps, strict type flags turned off), unless the repo owner sets LINTEL_LOOSEN=1.
Deleting a baseline that exists at the ref fails. Creating one is allowed only in the one-time adoption commit,
run with LINTEL_ADOPT=1 by the repo owner; that commit may also add the `ruff --add-noqa` comments.

Usage: [LINTEL_ADOPT=1] [LINTEL_LOOSEN=1] python3 .lint-config/python/baseline_guard.py [--base REF]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

SOURCE_SUFFIXES = (".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".astro", ".vue",
                   ".svelte", ".sh", ".bash")
SUPPRESSION = re.compile(r"#\s*noqa\b|#\s*type:\s*ignore|#\s*pyright:\s*ignore|eslint-disable|@ts-(?:ignore|expect-error|nocheck)")


def _load_sibling(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"{name}.py not found next to baseline_guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = _load_sibling("lintel_common")
config_loosening = _load_sibling("config_loosening")


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True)


def at_ref(ref: str, path: str) -> str | None:
    shown = git("show", f"{ref}:./{path}")  # ./ resolves from the current directory, like in_working_tree
    return shown.stdout if shown.returncode == 0 else None


def in_working_tree(path: str) -> str | None:
    try:
        return Path(path).read_text()
    except FileNotFoundError:
        return None


def eslint_counts(text: str) -> Counter[tuple[str, str]]:
    return common.EslintSuppressions.parse(json.loads(text))


def lintel_counts(text: str) -> Counter[tuple[str, str]]:
    counts = common.Baseline.parse(json.loads(text))
    return Counter({(f, r): n for f, rules in counts.items() for r, n in rules.items()})


def grown_baselines(ref: str, adopting: bool) -> tuple[list[str], set[str]]:
    problems, created = [], set()
    for path, parse in ((common.ESLINT_SUPPRESSIONS_FILE, eslint_counts), (common.BASELINE_FILE, lintel_counts)):
        before, after = at_ref(ref, path), in_working_tree(path)
        if after is None:
            if before is not None:
                problems.append(f"{path}: deleted. Restore it with `git checkout {ref} -- {path}`")
            continue
        if before is None:
            if adopting:
                created.add(path)
            else:
                problems.append(f"{path}: created outside adoption. New violations are fixed, not baselined; "
                                "only the repo owner's one-time adoption commit runs with LINTEL_ADOPT=1")
            continue
        old, new = parse(before), parse(after)
        problems += [f"{path}: {f} [{r}] {old[(f, r)]} -> {n}" for (f, r), n in new.items() if n > old[(f, r)]]
    return problems, created


def added_suppressions(ref: str) -> list[str]:
    diff = git("diff", ref, "--unified=0", "--no-color", "--no-ext-diff").stdout
    net: Counter[str] = Counter()
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
            current = path if path.endswith(SOURCE_SUFFIXES) else ""
        elif current and line[:1] in "+-" and not line.startswith(("+++", "---")) and SUPPRESSION.search(line):
            net[current] += 1 if line[0] == "+" else -1
    return [f"{path}: {n} new suppression comment(s)" for path, n in sorted(net.items()) if n > 0]


def added_lines(ref: str, path: str) -> list[str]:
    diff = git("diff", ref, "--unified=0", "--no-color", "--no-ext-diff", "--", path).stdout
    return [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="HEAD")
    args = parser.parse_args()
    if git("rev-parse", "--verify", "--quiet", args.base).returncode != 0:
        return 0  # no commits yet: nothing to compare against
    problems, created = grown_baselines(args.base, adopting=os.environ.get("LINTEL_ADOPT") == "1")
    if common.BASELINE_FILE not in created:
        problems += added_suppressions(args.base)
    for problem in problems:
        print(f"baseline grew: {problem}")
    loose = [] if os.environ.get("LINTEL_LOOSEN") == "1" else config_loosening.loosened(
        args.base, at_ref, in_working_tree, lambda path: added_lines(args.base, path))
    for problem in loose:
        print(f"lint config loosened: {problem}")
    if problems:
        print(f"\nFix the code instead; baselines only shrink. See {common.DOCS_BASE}/python/README.md#baselines")
    if loose:
        print("\nLoosening lint config silences checks for every file, so it is treated like a new suppression. Fix the "
              "code instead; if a rule is wrong, fix it in lintel. Only the repo owner may approve a deliberate "
              f"loosening, with LINTEL_LOOSEN=1. See {common.DOCS_BASE}/python/README.md#config-loosening")
    return 1 if problems or loose else 0


if __name__ == "__main__":
    sys.exit(main())

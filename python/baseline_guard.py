#!/usr/bin/env python3
"""baseline-guard: fail when a change grows a baseline, adds a suppression, or edits lint config without the owner.

Compares a base ref (default HEAD) with the working tree, or with --head REF:
  - eslint-suppressions.json (any directory): per file + rule counts only shrink. Deleting one fails; creating one is
    the owner's adoption step.
  - Suppression comments in source files (noqa, ruff: ignore, type: ignore, pyright: ignore, eslint-disable,
    /* eslint rule: off */, @ts-ignore, @ts-expect-error, @ts-nocheck, ast-grep-ignore), counted per file, so moving
    one is fine. A new one needs the owner and `reason=...; until=YYYY-MM-DD` (ESLint: `-- reason; until=...`).
    `reason=baseline` with no date is accepted from the owner, for the comments an adoption adds.
  - Any tracked suppression whose `until=` date has passed fails, changed or not.
  - Lint config: any change to ruff.toml, eslint.config.*, pyrightconfig.json, .dependency-cruiser.*, .importlinter,
    knip.json, sgconfig.yml, .pre-commit-config.yaml, .gitmodules, the .lint-config pin, scripts/check (the gate)
    or .claude/** needs the owner; tsconfig*.json only when a strict flag is turned off; pyproject.toml only when
    [tool.ruff|pyright|importlinter|lintel] changes.
The repo owner approves with LINTEL_OWNER=1, and the guard prints everything that approval let through.

Usage: python3 -I .lint-config/python/baseline_guard.py [--base REF [--head REF] | --pre-push]
  --pre-push reads the pushed range from PRE_COMMIT_FROM_REF and PRE_COMMIT_TO_REF (set by the pre-commit framework).
"""

from __future__ import annotations

import argparse
import datetime
import functools
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import cast

HINTS = {
    "baselines": "Baselines only shrink: fix the code instead. Creating one is the owner's adoption step.",
    "suppressions": "Fix the code instead of suppressing it. A new suppression needs the owner and `reason=...; "
                    "until=YYYY-MM-DD`. An expired one: fix the code and delete it, or the owner extends it.",
    "lint-config": "Lint config changes need the owner. Fix the code instead, or fix the rule in lintel.",
}
SOURCE_SUFFIXES = (".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".astro", ".vue",
                   ".svelte", ".sh", ".bash")
SHELL_SHEBANG = re.compile(r"#!.*\b(?:ba|da|k|z)?sh\b")
SUPPRESSION = re.compile(r"#\s*(?:(?:ruff|flake8):\s*)?noqa\b|#\s*ruff:\s*(?:ignore|disable)\b|#\s*type:\s*ignore"
                         r"|#\s*pyright:\s*(?:ignore|basic|standard)\b|eslint-disable|/\*\s*eslint\s"
                         r"|@ts-(?:ignore|expect-error|nocheck)|ast-grep-ignore")
EXCEPTION = re.compile(r"(?:reason=|--)\s*[^;\s][^;]*;\s*until=\d{4}-\d{2}-\d{2}\b")
UNTIL = re.compile(r"\buntil=(\d{4}-\d{2}-\d{2})\b")
LINT_CONFIG = re.compile(r"(?:^|/)(?:\.?ruff\.toml|eslint\.config\.[cm]?[jt]s|pyrightconfig\.json|\.dependency-cruiser"
                         r"\.c?js|\.importlinter|knip\.json|sgconfig\.yml|\.pre-commit-config\.yaml|\.gitmodules)$"
                         r"|(?:^|/)\.claude/|^\.lint-config$|^scripts/check$")
STRICT_TS = ("strict", "noImplicitAny", "strictNullChecks", "noUncheckedIndexedAccess", "exactOptionalPropertyTypes",
             "noImplicitReturns", "noFallthroughCasesInSwitch", "noUnusedLocals", "noUnusedParameters")
PYPROJECT_TABLES = ("ruff", "pyright", "importlinter", "lintel")
Z40 = "0" * 40
Findings = list[tuple[str, str]]  # (README anchor, message)


def git(*args: str) -> str:
    run = subprocess.run(["git", "-c", "core.quotePath=false", *args], capture_output=True, text=True, errors="replace")
    return run.stdout if run.returncode == 0 else ""


def read(ref: str | None, path: str) -> str:
    """`path` at `ref`, or in the working tree when ref is None; "" when absent."""
    try:
        return Path(path).read_text(errors="replace") if ref is None else git("show", f"{ref}:{path}")
    except OSError:
        return ""


@functools.cache
def is_source(ref: str | None, path: str) -> bool:
    return path.endswith(SOURCE_SUFFIXES) or (Path(path).suffix == "" and bool(SHELL_SHEBANG.match(read(ref, path))))


def until(text: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(match.group(1)) if (match := UNTIL.search(text)) else None
    except ValueError:
        return None


def json_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object, got {type(value).__name__}")
    return cast("dict[str, object]", value)


class LintelPackage:
    @staticmethod
    def parse(raw: object) -> str:
        """lintel's package.json: its version, so README links point at the docs of the running release."""
        version = json_object(raw).get("version")
        if not isinstance(version, str):
            raise ValueError("lintel's package.json has no version")
        return version


VERSION = LintelPackage.parse(json.loads((Path(__file__).resolve().parents[1] / "package.json").read_text()))
DOCS = f"https://github.com/bishalu/lintel/blob/v{VERSION}/python/README.md"


class EslintSuppressions:
    @staticmethod
    def parse(raw: object) -> Counter[tuple[str, str]]:
        """eslint-suppressions.json: {file: {rule: {"count": int}}}."""
        counts: Counter[tuple[str, str]] = Counter()
        for file, rules in json_object(raw).items():
            for rule, entry in json_object(rules).items():
                count = json_object(entry).get("count")
                if not isinstance(count, int):
                    raise ValueError(f"{file} [{rule}]: count is not an integer")
                counts[(file, rule)] = count
        return counts


class CompilerOptions:
    @staticmethod
    def parse(raw: object) -> dict[str, object]:
        """tsconfig*.json: its compilerOptions object."""
        return json_object(json_object(raw).get("compilerOptions", {}))


def eslint_counts(text: str) -> Counter[tuple[str, str]] | None:
    try:
        return EslintSuppressions.parse(json.loads(text or "{}"))
    except ValueError:
        return None


def config_change(path: str, base: str, head: str | None) -> list[str]:
    """What a lint-config edit changed that needs the owner; [] when it needs nothing. Reads only files it compares."""
    name = Path(path).name
    if not (name.startswith("tsconfig") and name.endswith(".json")) and name != "pyproject.toml":
        return ["changed"] if LINT_CONFIG.search(path) else []
    before, after = read(base, path), read(head, path)
    try:
        if name.startswith("tsconfig") and name.endswith(".json"):
            old, new = (CompilerOptions.parse(json.loads(re.sub(r"^\s*//.*$|/\*[\s\S]*?\*/|,(?=\s*[}\]])", "",
                                                                text or "{}", flags=re.M))) for text in (before, after))
            return [f"compilerOptions.{k} turned off" for k in STRICT_TS if old.get(k) is True and new.get(k) is not True]
        if name == "pyproject.toml":
            old, new = (tomllib.loads(text).get("tool", {}) for text in (before, after))
            return [f"[tool.{t}] changed" for t in PYPROJECT_TABLES if old.get(t) != new.get(t)]
    except ValueError:
        return ["changed (could not parse it to compare)"]


def changed_files(refs: list[str], head: str | None, problems: Findings, owner_items: Findings) -> None:
    for line in git("diff", "--name-status", "--no-renames", *refs).splitlines():
        status, path = line.split("\t", 1)
        if Path(path).name != "eslint-suppressions.json":
            owner_items += [("lint-config", f"{path}: {change}") for change in config_change(path, refs[0], head)]
            continue
        if status == "A":
            owner_items.append(("baselines", f"{path}: created"))
            continue
        new = None if status == "D" else eslint_counts(read(head, path))
        if new is None:
            problems.append(("baselines", f"{path}: {'deleted' if status == 'D' else 'malformed'}. "
                                          f"Restore it: git checkout {refs[0]} -- ':/{path}'"))
        else:
            old = eslint_counts(read(refs[0], path)) or Counter()
            problems += [("baselines", f"{path}: {f} [{r}] {old[(f, r)]} -> {n}")
                         for (f, r), n in new.items() if n > old[(f, r)]]


def suppression_changes(refs: list[str], head: str | None, problems: Findings, owner_items: Findings, owner: bool) -> None:
    added: dict[str, Counter[str]] = {}
    removed: dict[str, Counter[str]] = {}
    path = None
    for line in git("diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", *refs).splitlines():
        if line.startswith(("diff --git", "--- ")):
            continue
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") and is_source(head, line[6:]) else None
        elif path and line[:1] in "+-" and (match := SUPPRESSION.search(line, 1)):
            (added if line[0] == "+" else removed).setdefault(path, Counter())[line[match.start():].strip()] += 1
    for file, comments in sorted(added.items()):
        gone = removed.get(file, Counter())
        new = comments - gone
        for comment in new:
            if not (EXCEPTION.search(comment) and until(comment)) and not (owner and "reason=baseline" in comment):
                problems.append(("suppressions", f"{file}: `{comment}` lacks `reason=...; until=YYYY-MM-DD`"))
        if comments.total() > gone.total():
            owner_items += [("suppressions", f"{file}: `{comment}`") for comment in new.elements()]


def expired(head: str | None, problems: Findings) -> None:
    today = datetime.date.today()
    for line in git("grep", "-I", "-n", "--null", "-E", "until=[0-9]{4}-", *([head] if head else [])).splitlines():
        path, number, text = line.split("\0", 2)
        path = path.removeprefix(f"{head}:")
        if (date := until(text)) and date < today and SUPPRESSION.search(text) and is_source(head, path):
            problems.append(("suppressions", f"{path}:{number}: expired on {date}: `{text.strip()}`"))


def pre_push_range() -> tuple[str, str]:
    head = os.environ.get("PRE_COMMIT_TO_REF") or "HEAD"
    base = os.environ.get("PRE_COMMIT_FROM_REF") or Z40
    if base == Z40:
        base = (git("merge-base", head, "origin/HEAD") or git("merge-base", head, "origin/main")
                or git("rev-list", "--max-parents=0", head).split()[-1])
    return base.strip(), head


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--head", help="compare with this ref instead of the working tree")
    parser.add_argument("--pre-push", action="store_true", help="range from PRE_COMMIT_FROM_REF and PRE_COMMIT_TO_REF")
    args = parser.parse_args()
    os.chdir(git("rev-parse", "--show-toplevel").strip() or ".")
    base, head = pre_push_range() if args.pre_push else (args.base, args.head)
    refs = [base, head] if head else [base]
    for ref in refs:
        if not git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"):
            if ref == "HEAD" and not args.pre_push:
                return 0  # no commits yet: nothing to compare against
            sys.stdout.write(f"baseline-guard: unknown ref {ref}\n")
            return 2
    owner = os.environ.get("LINTEL_OWNER") == "1"
    problems: Findings = []
    owner_items: Findings = []
    changed_files(refs, head, problems, owner_items)
    suppression_changes(refs, head, problems, owner_items, owner)
    expired(head, problems)
    for anchor, item in owner_items:
        if owner:
            sys.stdout.write(f"LINTEL_OWNER=1 allowed: {item}\n")
        else:
            problems.append((anchor, f"{item}: needs the owner (LINTEL_OWNER=1)"))
    for _, problem in problems:
        sys.stdout.write(f"baseline-guard: {problem}\n")
    for anchor in dict.fromkeys(anchor for anchor, _ in problems):
        sys.stdout.write(f"\n{HINTS[anchor]} See {DOCS}#{anchor}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

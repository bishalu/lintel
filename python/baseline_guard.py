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
    knip.json, sgconfig.yml, vite(st).config.*, .pre-commit-config.yaml, .gitmodules, the .lint-config pin,
    scripts/check (the gate) or .claude/** needs the owner; tsconfig*.json when a strict flag is turned off or the
    files it checks change; pyproject.toml when [tool.ruff|pyright|importlinter|lintel|vulture|pytest] changes;
    package.json when a `scripts` entry (the gate's steps) changes.
The repo owner approves with LINTEL_OWNER=1, and the guard prints everything that approval let through.

Usage: python3 -I .lint-config/python/baseline_guard.py [--base REF [--head REF] | --pre-push]
  --pre-push checks each pushed commit that no remote has yet, against its parent, up to PRE_COMMIT_TO_REF (set by
  the pre-commit framework). Merge commits are skipped: what they bring in was checked on its own branch.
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
SUPPRESSION = re.compile(r"#\s*(?:(?:ruff|flake8):\s*)?(?i:noqa)\b|#\s*ruff:\s*(?:ignore|disable)\b|#\s*type:\s*ignore"
                         r"|#\s*pyright:\s*(?:ignore|basic|standard|report\w+\s*=)|eslint-disable|/\*\s*eslint\s"
                         r"|@ts-(?:ignore|expect-error|nocheck)|ast-grep-ignore")
EXCEPTION = re.compile(r"(?:reason=|--)\s*[^;\s][^;]*;\s*until=\d{4}-\d{2}-\d{2}\b")
UNTIL = re.compile(r"\buntil=(\d{4}-\d{2}-\d{2})\b")
LINT_CONFIG = re.compile(r"(?:^|/)(?:\.?ruff\.toml|eslint\.config\.[cm]?[jt]s|pyrightconfig\.json|\.dependency-cruiser"
                         r"\.c?js|\.importlinter|knip\.json|sgconfig\.yml|vite(?:st)?\.config\.[cm]?[jt]s|\.pre-commit-config\.yaml"
                         r"|\.gitmodules)$"
                         r"|(?:^|/)\.claude/|^\.lint-config$|^scripts/check$")
STRICT_TS = ("strict", "noImplicitAny", "strictNullChecks", "noUncheckedIndexedAccess", "exactOptionalPropertyTypes",
             "noImplicitReturns", "noFallthroughCasesInSwitch", "noUnusedLocals", "noUnusedParameters")
TSCONFIG_FILES = ("include", "exclude", "files", "extends")
PYPROJECT_TABLES = ("ruff", "pyright", "importlinter", "lintel", "vulture", "pytest")
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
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


class TsConfig:
    @staticmethod
    def parse(raw: object) -> dict[str, object]:
        """tsconfig*.json: its compilerOptions object, plus the keys that choose which files tsc checks."""
        config = json_object(raw)
        return {**json_object(config.get("compilerOptions", {})), **{k: config.get(k) for k in TSCONFIG_FILES}}


class PackageScripts:
    @staticmethod
    def parse(raw: object) -> dict[str, object]:
        """package.json: its scripts object, which holds the commands the gate runs."""
        return json_object(json_object(raw).get("scripts", {}))


def eslint_counts(text: str) -> Counter[tuple[str, str]] | None:
    try:
        return EslintSuppressions.parse(json.loads(text or "{}"))
    except ValueError:
        return None


def config_change(path: str, base: str, head: str | None) -> list[str]:
    """What a lint-config edit changed that needs the owner; [] when it needs nothing. Reads only files it compares."""
    name = Path(path).name
    if not (name.startswith("tsconfig") and name.endswith(".json")) and name not in ("pyproject.toml", "package.json"):
        return ["changed"] if LINT_CONFIG.search(path) else []
    before, after = read(base, path), read(head, path)
    try:
        if name == "package.json":
            old, new = (PackageScripts.parse(json.loads(text or "{}")) for text in (before, after))
            return [f"scripts.{k} changed" for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]
        if name.startswith("tsconfig") and name.endswith(".json"):
            old, new = (TsConfig.parse(json.loads(re.sub(r"^\s*//.*$|/\*[\s\S]*?\*/|,(?=\s*[}\]])", "",
                                                         text or "{}", flags=re.M))) for text in (before, after))
            return ([f"compilerOptions.{k} turned off" for k in STRICT_TS if old.get(k) is True and new.get(k) is not True]
                    + [f"{k} changed" for k in TSCONFIG_FILES if old.get(k) != new.get(k)])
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
    for line in git("diff", "-M", "--unified=0", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/", *refs).splitlines():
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
        owner_items += [("suppressions", f"{file}: `{comment}`") for comment in new.elements()]


def expired(head: str | None, problems: Findings) -> None:
    today = datetime.date.today()
    for line in git("grep", "-I", "-n", "--null", "-E", "until=[0-9]{4}-", *([head] if head else [])).splitlines():
        path, number, text = line.split("\0", 2)
        path = path.removeprefix(f"{head}:")
        if (date := until(text)) and date < today and SUPPRESSION.search(text) and is_source(head, path):
            problems.append(("suppressions", f"{path}:{number}: expired on {date}: `{text.strip()}`"))


def pushed_commits(head: str) -> list[tuple[str, str]]:
    """(parent, commit) for each commit being pushed that no remote has yet; merges are skipped."""
    remote_tip = os.environ.get("PRE_COMMIT_FROM_REF", "").strip("0")
    known = [os.environ["PRE_COMMIT_FROM_REF"]] if remote_tip else []
    commits = git("rev-list", "--reverse", "--no-merges", head, "--not", *known, "--remotes").split()
    return [(git("rev-parse", "--verify", "--quiet", f"{c}^").strip() or EMPTY_TREE, c) for c in commits]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--head", help="compare with this ref instead of the working tree")
    parser.add_argument("--pre-push", action="store_true", help="range from PRE_COMMIT_FROM_REF and PRE_COMMIT_TO_REF")
    args = parser.parse_args()
    os.chdir(git("rev-parse", "--show-toplevel").strip() or ".")
    head = os.environ.get("PRE_COMMIT_TO_REF") or "HEAD" if args.pre_push else args.head
    for ref in [args.base, head] if not args.pre_push else [head]:
        if ref and not git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"):
            if ref == "HEAD" and not args.pre_push:
                return 0  # no commits yet: nothing to compare against
            sys.stdout.write(f"baseline-guard: unknown ref {ref}\n")
            return 2
    comparisons = pushed_commits(head) if args.pre_push else [(args.base, head)]
    owner = os.environ.get("LINTEL_OWNER") == "1"
    problems: Findings = []
    owner_items: Findings = []
    for base, commit in comparisons:
        refs = [base, commit] if commit else [base]
        changed_files(refs, commit, problems, owner_items)
        suppression_changes(refs, commit, problems, owner_items, owner)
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

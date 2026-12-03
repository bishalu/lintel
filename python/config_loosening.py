"""Lint-config changes that silence checks without leaving a suppression comment.

baseline_guard.py calls `loosened(ref, at_ref, in_working_tree)` and fails the commit on any result unless the repo
owner sets LINTEL_LOOSEN=1. Tightening (fewer ignores, more selected rules, stricter levels) always passes.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Callable

LINTEL_ROOT = Path(__file__).resolve().parent.parent

# Entries added to these keys hide code from a check.
GROWS_LOOSER = {"exclude", "extend-exclude", "ignore", "extend-ignore", "per-file-ignores", "extend-per-file-ignores",
                "settings-files", "registry-files", "ignore_imports", "ignoreDependencies", "ignoreFiles",
                "ignoreBinaries", "ignoreExportsUsedInFile"}
# Entries removed from these keys stop a check from running.
SHRINKS_LOOSER = {"select", "extend-select"}
# A higher number lets more code through.
CAPS = {"max-complexity", "max-statements", "max-branches", "max-args", "max-returns", "max-nested-blocks"}
STRICT_TS = {"strict", "noImplicitAny", "strictNullChecks", "noUncheckedIndexedAccess", "exactOptionalPropertyTypes",
             "noImplicitReturns", "noFallthroughCasesInSwitch", "noUnusedLocals", "noUnusedParameters"}
LEVEL = {"off": 0, "none": 0, False: 0, "information": 1, "warning": 1, "warn": 1, "error": 2, True: 2}
# Text config (JS): an added line that turns a rule off or down, or carves files out.
JS_LOOSE = re.compile(r"""['"](?:off|warn|info|ignore)['"]|\bignores\s*:|\bpathNot\s*:""")
JS_CONFIGS = ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts", "eslint.config.mts",
              ".dependency-cruiser.js", ".dependency-cruiser.cjs")


def _rule_defaults() -> dict[str, str]:
    defaults = {}
    for rule in LINTEL_ROOT.glob("rules/*/rule.py"):
        match = re.search(r'^SEVERITY\s*=\s*"(\w+)"', rule.read_text(), re.M)
        defaults[rule.parent.name] = match.group(1) if match else "error"
    return defaults


def _entries(value: object) -> set[str]:
    if isinstance(value, dict):
        return {f"{k}: {item}" for k, v in value.items() for item in (v if isinstance(v, list) else [v])}
    if isinstance(value, list):
        return {json.dumps(v, sort_keys=True) if not isinstance(v, str) else v for v in value}
    return set() if value is None else {str(value)}


def _walk(old: object, new: object, where: str, out: list[str]) -> None:
    if not isinstance(new, dict):
        return
    old = old if isinstance(old, dict) else {}
    for key, value in new.items():
        here = f"{where}.{key}" if where else key
        before = old.get(key)
        if key in GROWS_LOOSER:
            out += [f"{here} gained {e}" for e in sorted(_entries(value) - _entries(before))]
        elif key in CAPS and isinstance(value, (int, float)) and isinstance(before, (int, float)) and value > before:
            out.append(f"{here} raised {before} -> {value}")
        elif key == "contracts" and isinstance(value, list):  # import-linter: match contracts by name
            olds = {c.get("name"): c for c in before or [] if isinstance(c, dict)}
            for contract in value:
                if isinstance(contract, dict):
                    _walk(olds.get(contract.get("name")), contract, f"{here}[{contract.get('name')}]", out)
        elif isinstance(value, dict):
            _walk(before, value, here, out)
    for key in old:
        here = f"{where}.{key}" if where else key
        if key in SHRINKS_LOOSER:
            out += [f"{here} dropped {e}" for e in sorted(_entries(old[key]) - _entries(new.get(key)))]
        elif key == "contracts" and isinstance(old[key], list):
            names = {c.get("name") for c in new.get(key) or [] if isinstance(c, dict)}
            out += [f"{here} dropped contract {c.get('name')}" for c in old[key] if c.get("name") not in names]


def _levels(old: dict, new: dict, where: str, defaults: dict[str, str], out: list[str]) -> None:
    for key in set(old) | set(new):
        before, after = old.get(key, defaults.get(key)), new.get(key, defaults.get(key))
        if before is None or after is None:
            continue
        if LEVEL.get(before, 2) > LEVEL.get(after, 2):
            out.append(f"{where}.{key} lowered {before} -> {after}")


def _lintel(old: dict, new: dict, where: str, out: list[str]) -> None:
    _walk(old, new, where, out)
    _levels(old.get("severity", {}), new.get("severity", {}), f"{where}.severity", _rule_defaults(), out)


def _reports(config: dict) -> dict:
    return {k: v for k, v in config.items() if k.startswith("report")}


def _pyright(old: dict, new: dict, where: str, out: list[str]) -> None:
    _walk(old, new, where, out)
    if old.get("typeCheckingMode", "standard") == "strict" and new.get("typeCheckingMode", "standard") != "strict":
        out.append(f"{where or 'pyright'}.typeCheckingMode left strict")
    _levels(_reports(old), _reports(new), where or "pyright", {}, out)


def _tsconfig(old: dict, new: dict, out: list[str]) -> None:
    before, after = old.get("compilerOptions", {}), new.get("compilerOptions", {})
    out += [f"compilerOptions.{k} turned off" for k in STRICT_TS if before.get(k) is True and after.get(k) is not True]


class ConfigTable:
    """The one shape this module relies on: a config file whose top level is a table/object."""

    @staticmethod
    def parse(raw: object) -> dict | None:
        return raw if isinstance(raw, dict) else None


def _load(text: str | None, kind: str) -> dict | None:
    if text is None:
        return None
    try:
        if kind == "toml":
            return ConfigTable.parse(tomllib.loads(text))
        return ConfigTable.parse(json.loads(text))
    except (tomllib.TOMLDecodeError, json.JSONDecodeError):
        return None  # unreadable config fails its own tool; nothing to compare here


def loosened(ref: str, at_ref: Callable[[str, str], str | None], in_working_tree: Callable[[str], str | None],
             diff_added: Callable[[str], list[str]]) -> list[str]:
    out: list[str] = []
    for path, kind in (("pyproject.toml", "toml"), ("ruff.toml", "toml"), (".ruff.toml", "toml"),
                       ("lintel.toml", "toml"), ("pyrightconfig.json", "json"), ("tsconfig.json", "json"),
                       ("knip.json", "json")):
        old, new = _load(at_ref(ref, path), kind), _load(in_working_tree(path), kind)
        if old is None or new is None:
            continue
        found: list[str] = []
        if path == "pyproject.toml":
            tool_old, tool_new = old.get("tool", {}), new.get("tool", {})
            _lintel(tool_old.get("lintel", {}), tool_new.get("lintel", {}), "tool.lintel", found)
            _walk(tool_old.get("ruff", {}), tool_new.get("ruff", {}), "tool.ruff", found)
            _walk(tool_old.get("importlinter", {}), tool_new.get("importlinter", {}), "tool.importlinter", found)
            _pyright(tool_old.get("pyright", {}), tool_new.get("pyright", {}), "tool.pyright", found)
        elif path == "lintel.toml":
            _lintel(old, new, "", found)
        elif path == "pyrightconfig.json":
            _pyright(old, new, "", found)
        elif path == "tsconfig.json":
            _tsconfig(old, new, found)
        else:
            _walk(old, new, "", found)
        out += [f"{path}: {f}" for f in found]
    for path in JS_CONFIGS:
        out += [f"{path}: added `{line.strip()}`" for line in diff_added(path) if JS_LOOSE.search(line)]
    return out

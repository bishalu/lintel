#!/usr/bin/env python3
"""lintel-check: lintel's custom rules for Python and shell scripts, with a baseline that only shrinks.

Usage:
  python3 .lint-config/python/lintel_check.py [paths...]      # check (default: .)
  ... --write-baseline   # first adoption only (whole repo): record existing violations
  ... --prune-baseline   # whole repo, after fixing violations: lower the recorded counts (never raises them)
  ... --stats            # print violation counts per rule (for audits)

Config: [tool.lintel] in pyproject.toml, or lintel.toml, in the working directory:
  settings-files = ["src/*/settings.py"]   # may read env with defaults / declare data roots
  registry-files = ["src/*/llm/models.py"] # may name model IDs
  exclude = ["vendor/**"]
  [tool.lintel.severity]  model-id-registry = "error"   # off | warn | error
"""

from __future__ import annotations

import argparse
import ast
import functools
import importlib.util
import json
import re
import subprocess
import sys
import tomllib
import warnings
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Callable, Iterable, Literal

Severity = Literal["off", "warn", "error"]
SEVERITIES: tuple[Severity, ...] = ("off", "warn", "error")
DEFAULT_EXCLUDE = ["**/.git/**", "**/node_modules/**", "**/.venv/**", "**/venv/**", "**/__pycache__/**",
                   "**/dist/**", "**/build/**", "**/.lint-config/**"]


def _load_module(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"lintel_{path.parent.name.replace('-', '_')}_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = _load_module(Path(__file__).with_name("lintel_common.py"))
LINTEL_ROOT = common.LINTEL_ROOT
BASELINE_FILE = common.BASELINE_FILE
Baseline = common.Baseline
docs_url = common.docs_url


@functools.lru_cache(maxsize=None)
def _glob_regex(glob: str) -> re.Pattern[str]:
    body = re.escape(glob).replace(r"\*\*/", "\0").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.compile("^" + body.replace(r"\?", "[^/]").replace("\0", "(?:.*/)?") + "$")


def glob_match(rel_path: str, globs: Iterable[str]) -> bool:
    return any(_glob_regex(g).match(rel_path) for g in globs)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    col: int
    code: str
    rule: str
    message: str
    severity: Severity

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.col}: {self.code} [{self.rule}] {self.message} See {docs_url(self.rule)}"


@dataclass(frozen=True)
class Rule:
    name: str
    code: str
    suffixes: tuple[str, ...]
    severity: Severity
    exempt_option: str | None
    check: Callable[[str, str, ast.Module | None], Iterable[tuple[int, int, str]]]


def _load_rules() -> dict[str, Rule]:
    rules = {}
    for path in sorted(LINTEL_ROOT.glob("rules/*/rule.py")):
        m = _load_module(path)
        rules[path.parent.name] = Rule(path.parent.name, m.CODE, tuple(m.SUFFIXES), getattr(m, "SEVERITY", "error"),
                                       getattr(m, "EXEMPT_OPTION", None), m.check)
    return rules


RULES = _load_rules()


def run_rule(name: str, path: str, source: str, options: dict | None = None, severity: Severity | None = None,
             tree: ast.Module | None = None, kind: str | None = None) -> list[Finding]:
    """Run one rule on one file. Pass `tree` to reuse a parse across rules; Python files are parsed if it's omitted.
    `kind` is the suffix to match rules on when the path has none (".sh" for a script found by its shebang)."""
    rule = RULES[name]
    options = options or {}
    if not (kind or path).endswith(rule.suffixes):
        return []
    if rule.exempt_option and glob_match(path, options.get(rule.exempt_option, [])):
        return []
    if tree is None and path.endswith(".py"):
        tree = ast.parse(source, path)
    return [Finding(path, line, col, rule.code, name, msg, severity or rule.severity)
            for line, col, msg in sorted(rule.check(source, path, tree))]


def load_config(cwd: Path) -> dict:
    pyproject = cwd / "pyproject.toml"
    if pyproject.exists():
        section = tomllib.loads(pyproject.read_text()).get("tool", {}).get("lintel")
        if section is not None:
            return section
    lintel_toml = cwd / "lintel.toml"
    return tomllib.loads(lintel_toml.read_text()) if lintel_toml.exists() else {}


SHELL_SHEBANG = re.compile(rb"^#!\s*\S*/(?:env\s+)?(?:ba|z|da|k)?sh\b")


def shell_by_shebang(file: Path) -> bool:
    """An extensionless script (scripts/check, .husky/pre-commit) whose first line names a POSIX shell."""
    if "." in file.name.lstrip("."):
        return False
    try:
        with file.open("rb") as handle:
            return bool(SHELL_SHEBANG.match(handle.readline(200)))
    except OSError:
        return False


def list_files(cwd: Path, paths: list[str], exclude: list[str]) -> list[str]:
    suffixes = tuple({s for r in RULES.values() for s in r.suffixes})
    # -z: raw paths; without it git C-quotes non-ASCII names and they would be skipped.
    git = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard", "--", *paths],
                         cwd=cwd, capture_output=True, text=True)
    if git.returncode == 0:
        candidates = [p for p in git.stdout.split("\0") if p]
    else:
        candidates = [p.relative_to(cwd).as_posix() for base in paths for p in (cwd / base).rglob("*") if p.is_file()]
    return sorted(f for f in candidates
                  if not glob_match(f, DEFAULT_EXCLUDE + exclude) and (cwd / f).is_file()
                  and (f.endswith(suffixes) or shell_by_shebang(cwd / f)))


def severities(config: dict) -> dict[str, Severity]:
    overrides = config.get("severity", {})
    unknown = [f"{rule}={level!r}" for rule, level in overrides.items() if rule not in RULES or level not in SEVERITIES]
    if unknown:
        raise SystemExit(f"[tool.lintel.severity] has unknown rules or levels: {', '.join(unknown)}. "
                         f"Rules: {', '.join(RULES)}. Levels: {', '.join(SEVERITIES)}.")
    return {name: overrides.get(name, rule.severity) for name, rule in RULES.items()}


PARSE_ERROR_CODE = "LNT000"
PARSE_ERROR = ("Not parseable as Python 3 ({error}), so no lintel rule could check it. Fix the file, or add it to "
               "[tool.lintel] exclude if it is not Python 3 source.")


def _parse(raw: bytes, rel: str) -> ast.Module | Finding:
    """Parse from bytes so a BOM or `# coding:` cookie is honoured. A file Python can't parse becomes a finding."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)  # e.g. "\d" in old regex strings: noise, not our concern
            return ast.parse(raw, rel)
    except (SyntaxError, ValueError) as e:
        line, col = (e.lineno or 1, e.offset or 1) if isinstance(e, SyntaxError) else (1, 1)
        msg = e.msg if isinstance(e, SyntaxError) else str(e)
        return Finding(rel, line, col, PARSE_ERROR_CODE, "parse-error", PARSE_ERROR.format(error=msg), "error")


def collect(cwd: Path, paths: list[str]) -> tuple[list[Finding], set[str]]:
    """Return the findings and the set of files that were scanned."""
    config = load_config(cwd)
    active = {name: level for name, level in severities(config).items() if level != "off"}
    findings: list[Finding] = []
    scanned = list_files(cwd, paths, config.get("exclude", []))
    for rel in scanned:
        raw = (cwd / rel).read_bytes()
        tree = _parse(raw, rel) if rel.endswith(".py") else None
        if isinstance(tree, Finding):
            findings.append(tree)
            continue
        source = raw.decode("utf-8-sig", errors="replace")
        kind = None if "." in Path(rel).name.lstrip(".") else ".sh"
        for name, level in active.items():
            findings.extend(run_rule(name, rel, source, config, level, tree, kind))
    return findings, set(scanned)


def _counts(findings: list[Finding]) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    for f in findings:
        counts.setdefault(f.path, {}).setdefault(f.rule, 0)
        counts[f.path][f.rule] += 1
    return counts


def _write_baseline(path: Path, counts: dict[str, dict[str, int]]) -> None:
    clean = {f: dict(sorted(r.items())) for f, r in sorted(counts.items()) if any(r.values())}
    path.write_text(json.dumps({"version": 1, "counts": clean}, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lintel-check", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", default=["."])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write-baseline", action="store_true")
    mode.add_argument("--prune-baseline", action="store_true")
    mode.add_argument("--stats", action="store_true")
    args = parser.parse_args(argv)
    whole_repo = args.paths == ["."]
    if (args.write_baseline or args.prune_baseline) and not whole_repo:
        print("--write-baseline and --prune-baseline cover the whole repo; run them without paths.")
        return 2
    cwd = Path.cwd()
    findings, scanned = collect(cwd, args.paths)
    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warn"]

    if args.stats:
        for (code, rule, sev), n in sorted(Counter((f.code, f.rule, f.severity) for f in findings).items()):
            print(f"{code} {rule} ({sev}): {n}")
        return 0

    baseline_path = cwd / BASELINE_FILE
    # A file that doesn't parse gets no checking at all, so it can't be baselined; it always fails.
    unparsed = [f for f in errors if f.code == PARSE_ERROR_CODE]
    errors = [f for f in errors if f.code != PARSE_ERROR_CODE]
    current = _counts(errors)
    if args.write_baseline:
        if baseline_path.exists():
            print(f"{BASELINE_FILE} already exists and only shrinks. Fix violations, then run --prune-baseline.")
            return 2
        _write_baseline(baseline_path, current)
        print(f"Wrote {BASELINE_FILE}: {len(errors)} existing violations in {len(current)} files.")
        if unparsed:
            print(f"Not baselined: {len(unparsed)} file(s) that don't parse; fix or exclude them (see {docs_url('parse-error')}).")
        return 0

    baseline = Baseline.parse(json.loads(baseline_path.read_text())) if baseline_path.exists() else {}
    for w in warnings:
        print(f"warning: {w}")

    over = unparsed + [f for f in errors if current[f.path][f.rule] > baseline.get(f.path, {}).get(f.rule, 0)]
    for f in over:
        print(f)
    if over:
        print(f"\n{len(over)} lintel violation(s) beyond the baseline. Fix them; the baseline never grows.")
        return 1

    # A scoped run only judges the files it scanned; the whole-repo run also catches entries for deleted files.
    stale = [(p, r, n, current.get(p, {}).get(r, 0)) for p, rules in baseline.items() for r, n in rules.items()
             if (whole_repo or p in scanned) and current.get(p, {}).get(r, 0) < n]
    if args.prune_baseline:
        _write_baseline(baseline_path, {p: {r: current.get(p, {}).get(r, 0) for r in rules} for p, rules in baseline.items()})
        print(f"Pruned {len(stale)} baseline entr{'y' if len(stale) == 1 else 'ies'}.")
        return 0
    if stale:
        for p, r, was, now in stale:
            print(f"{p}: [{r}] baseline says {was}, now {now}.")
        print("\nBaseline is stale (violations were fixed). Run lintel-check --prune-baseline and commit it.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

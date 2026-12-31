#!/usr/bin/env python3
"""file_baseline: lintel's ast-grep findings (and, when a repo turns it on, shellcheck's warnings) may not grow, file
by file and rule by rule, against .lintel-baseline.json.

The baseline is {file: {rule: count}}: what each file had when lintel was adopted. Rules are ast-grep rule ids at
error severity (validate-external-data) and, with --shellcheck, shellcheck codes at warning or above (SC2034).
Nothing is suppressed inline, so source files stay untouched. The baseline is an owner path: changing it needs
LINTEL_OWNER=1 (docs/gate.md#owner-paths), so it never grows without the owner.

  check FILE...   fail when a file has more findings of a rule than the baseline allows, or, given the commit's
                  parents (--parent-rev REV, once per parent), more than any parent had while under the baseline:
                  a fixed finding may not come back. LINTEL_OWNER=1 allows up to the baseline. Fewer findings than
                  the baseline pass and print the `prune` command. A FILE that is not there could not be checked: exit 2
  prune FILE...   lower the baseline to what FILE... have now; it never raises a count
  write           rescan every tracked file and rewrite the baseline; needs LINTEL_OWNER=1

--root DIR checks another copy of the tree (the gate's temporary tree); the git repository is the current
directory's. --skip PREFIX (repeatable) names paths never scanned. Output names the file, line and rule only, never
the matched text. Exit 2 when a tool or git could not answer.

Usage: python3 -I .lint-config/python/file_baseline.py <command> [--root DIR] [--shellcheck] [--skip PREFIX]...
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

BASELINE = ".lintel-baseline.json"
AST_GREP_PIN = "ast-grep-cli==0.51.3"
SHELLCHECK_PIN = "shellcheck-py==0.11.0.1"
AST_GREP = ["uvx", "--offline", "-q", "--from", AST_GREP_PIN, "ast-grep"]
SHELLCHECK = ["uvx", "--offline", "-q", "--from", SHELLCHECK_PIN, "shellcheck", "-S", "warning"]
ALWAYS_SKIP = (".lint-config/",)
SHELL_SHEBANG = re.compile(rb"#!.*\b(?:ba|da|k|z)?sh\b")
PRUNE = "python3 -I .lint-config/python/file_baseline.py prune"
INSTALL = "Run: ./scripts/check --install"
Counts = dict[str, dict[str, int]]
Found = dict[tuple[str, str], list[int]]


class ToolError(Exception):
    """A scanner or git could not answer: the check fails closed (exit 2)."""


class Finding(NamedTuple):
    file: str
    rule: str
    line: int

    @classmethod
    def validate_python(cls, raw: object) -> Finding | None:
        """One line of `ast-grep scan --json=stream`; None for a finding below error severity."""
        rng = raw.get("range") if isinstance(raw, dict) else None
        start = rng.get("start") if isinstance(rng, dict) else None
        if not (isinstance(raw, dict) and isinstance(start, dict) and isinstance(start.get("line"), int)
                and isinstance(raw.get("file"), str) and isinstance(raw.get("ruleId"), str)):
            raise ToolError(f"unexpected ast-grep output; is {AST_GREP_PIN} installed? {INSTALL}")
        if raw.get("severity") != "error":
            return None
        return cls(raw["file"].removeprefix("./"), raw["ruleId"], start["line"] + 1)


class ShellcheckReport:
    @staticmethod
    def validate_python(raw: object) -> list[Finding]:
        """The object `shellcheck -f json1` prints."""
        comments = raw.get("comments") if isinstance(raw, dict) else None
        if not isinstance(comments, list) or not all(
                isinstance(c, dict) and isinstance(c.get("file"), str) and isinstance(c.get("line"), int)
                and isinstance(c.get("code"), int) for c in comments):
            raise ToolError(f"unexpected shellcheck output; is {SHELLCHECK_PIN} installed? {INSTALL}")
        return [Finding(c["file"].removeprefix("./"), f"SC{c['code']}", c["line"]) for c in comments]


class Baseline:
    @staticmethod
    def validate_python(raw: object) -> Counts:
        """The {file: {rule: count}} object in .lintel-baseline.json."""
        if not isinstance(raw, dict) or not all(
                isinstance(rules, dict) and all(isinstance(n, int) and not isinstance(n, bool) for n in rules.values())
                for rules in raw.values()):
            raise ToolError(f"{BASELINE} must map each file to {{rule: count}}. Restore it: git checkout HEAD -- "
                            f"{BASELINE}")
        return {str(file): {str(rule): n for rule, n in rules.items()} for file, rules in raw.items()}


class Scanner(NamedTuple):
    shellcheck: bool
    skip: tuple[str, ...]

    def scannable(self, root: Path, paths: Sequence[str]) -> list[str]:
        return [p for p in paths if not p.startswith((*ALWAYS_SKIP, *self.skip)) and (root / p).is_file()
                and not (root / p).is_symlink()]

    def scan(self, root: Path, paths: Sequence[str], settings: Path | None = None) -> Found:
        """The line numbers of each (file, rule) finding under root. settings: the tree whose sgconfig.yml and
        .shellcheckrc files to use, else root."""
        paths = self.scannable(root, paths)
        found: Found = {}
        if not paths:
            return found
        findings: list[Finding] = []
        settings = settings or root
        config = settings / "sgconfig.yml"
        if not config.is_file():
            raise ToolError(f"no sgconfig.yml in {settings}, so lintel's ast-grep rules cannot run")
        scan = [*AST_GREP, "scan", "-c", str(config), "--json=stream", "--", *paths]
        for line in run(scan, root, "ast-grep").splitlines():
            try:
                finding = Finding.validate_python(json.loads(line))
            except json.JSONDecodeError as error:
                raise ToolError(f"unexpected ast-grep output; is {AST_GREP_PIN} installed? {INSTALL}") from error
            if finding:
                findings.append(finding)
        shell: dict[tuple[str, ...], list[str]] = {}
        for path in [p for p in paths if is_shell(root, p)] if self.shellcheck else []:
            shell.setdefault(shellcheck_config(settings, path), []).append(path)
        for flags, scripts in shell.items():
            output = run([*SHELLCHECK, *flags, "-f", "json1", "--", *scripts], root, "shellcheck") or "{}"
            try:
                findings += ShellcheckReport.validate_python(json.loads(output))
            except json.JSONDecodeError as error:
                raise ToolError(f"unexpected shellcheck output; is {SHELLCHECK_PIN} installed? {INSTALL}") from error
        if unasked := {f.file for f in findings} - set(paths):
            raise ToolError(f"findings for files that were not listed: {', '.join(sorted(map(repr, unasked)))}")
        for f in findings:
            found.setdefault((f.file, f.rule), []).append(f.line)
        return found


def shellcheck_config(root: Path, path: str) -> tuple[str, ...]:
    """The flags that hold shellcheck to the nearest .shellcheckrc at or above path within root. By itself it looks on
    upwards, past the gate's temporary tree into the checkout, and then in the home directory."""
    for folder in Path(path).parents:
        for name in (".shellcheckrc", "shellcheckrc"):
            if (root / folder / name).is_file():
                return ("--rcfile", str(root / folder / name))
    return ("--norc",)


def run(cmd: list[str], root: Path, tool: str) -> str:
    done = subprocess.run(cmd, cwd=root, capture_output=True, text=True, errors="surrogateescape", check=False)
    if done.returncode not in (0, 1) or (done.returncode == 1 and not done.stdout):
        raise ToolError(f"{tool} did not run ({done.stderr.strip()[:300]}). {INSTALL}")
    return done.stdout


def is_shell(root: Path, path: str) -> bool:
    if path.endswith((".sh", ".bash")):
        return True
    if Path(path).suffix:
        return False
    with (root / path).open("rb") as f:
        return bool(SHELL_SHEBANG.match(f.readline()))


def parse(text: str) -> Counts:
    try:
        return Baseline.validate_python(json.loads(text or "{}"))
    except json.JSONDecodeError as error:
        raise ToolError(f"{BASELINE} is not valid JSON. Restore it: git checkout HEAD -- {BASELINE}") from error


def load(root: Path) -> Counts:
    try:
        return parse((root / BASELINE).read_text())
    except FileNotFoundError:
        return {}


def save(root: Path, baseline: Counts) -> None:
    kept = {f: dict(sorted(r.items())) for f, r in sorted(baseline.items()) if any(r.values())}
    (root / BASELINE).write_text(json.dumps(kept, indent=1) + "\n")


def owner() -> bool:
    """LINTEL_OWNER=1, the owner's approval switch (python/README.md#owner-approval)."""
    return "LINTEL_OWNER" in os.environ and os.environ["LINTEL_OWNER"] == "1"


def export(rev: str, files: Sequence[str], into: Path) -> None:
    """rev's copies of the files it has, under into; git errors fail closed."""
    listed = subprocess.run(["git", "ls-tree", "-r", "-z", "--name-only", rev, "--", *files], capture_output=True,
                            check=False)
    if listed.returncode != 0:
        raise ToolError(f"git ls-tree {rev} failed: {listed.stderr.decode(errors='replace').strip()}")
    for name in filter(None, listed.stdout.decode(errors="surrogateescape").split("\0")):
        blob = subprocess.run(["git", "cat-file", "blob", f"{rev}:{name}"], capture_output=True, check=False)
        if blob.returncode != 0:
            raise ToolError(f"git cat-file {rev}:{name} failed: {blob.stderr.decode(errors='replace').strip()}")
        (into / name).parent.mkdir(parents=True, exist_ok=True)
        (into / name).write_bytes(blob.stdout)


def check(scanner: Scanner, root: Path, files: list[str], parents: Sequence[str] = ()) -> int:
    if missing := [file for file in files if not os.path.lexists(root / file)]:
        raise ToolError(f"not in {root}, so not checked: {', '.join(map(repr, missing))}")
    baseline = load(root)
    found = scanner.scan(root, files)
    before_found: list[Found] = []
    for rev in parents:  # each parent's copies, scanned with the judged tree's rules
        with tempfile.TemporaryDirectory(prefix="lintel-parent-") as scratch:
            export(rev, files, Path(scratch))
            before_found.append(scanner.scan(Path(scratch), files, root))
    bounded = bool(before_found) and not owner()
    rules_found: dict[str, set[str]] = {}
    for file, rule in found:
        rules_found.setdefault(file, set()).add(rule)
    grew: list[str] = []
    shrank: set[str] = set()
    for file in scanner.scannable(root, files):
        allowed = baseline.get(file, {})
        for rule in sorted(set(allowed) | rules_found.get(file, set())):
            lines, before = found.get((file, rule), []), allowed.get(rule, 0)
            had = max((len(f.get((file, rule), [])) for f in before_found), default=before)
            ceiling = min(before, had) if bounded else before
            if len(lines) > ceiling:
                was = "the baseline allows" if ceiling == before else "a parent had (a fixed finding came back)"
                grew.append(f"{file}: {rule} {len(lines)} where {was} {ceiling} (lines {', '.join(map(str, lines))})")
            elif len(lines) < before:
                shrank.add(file)
    if grew:
        sys.stdout.write("lintel findings went up:\n  " + "\n  ".join(grew) + "\n"
                         "Fix the code: an ast-grep rule's message links its README; for an SCxxxx rule see "
                         "https://www.shellcheck.net/wiki/<rule>.\n")
    if shrank:
        names = shlex.join(sorted(shrank))
        sys.stdout.write(f"lintel findings went down in {names}. To shrink the baseline with them (optional; it is an "
                         f"owner path, so the owner commits it), run:\n  {PRUNE} {names} && git add {BASELINE}\n")
    return 1 if grew else 0


def prune(scanner: Scanner, root: Path, files: list[str]) -> int:
    baseline = load(root)
    found = scanner.scan(root, files)
    for file in files:
        if file in baseline:
            baseline[file] = {rule: min(n, len(found.get((file, rule), []))) for rule, n in baseline[file].items()}
    save(root, baseline)
    return 0


def write(scanner: Scanner, root: Path) -> int:
    if not owner():
        sys.stdout.write(f"Rewriting {BASELINE} needs the owner (LINTEL_OWNER=1).\n")
        return 1
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False)
    if out.returncode != 0:
        raise ToolError(f"git ls-files failed: {out.stderr.decode(errors='replace').strip()}")
    baseline: Counts = {}
    total = 0
    for (file, rule), lines in scanner.scan(root, [p for p in out.stdout.decode(errors="surrogateescape").split("\0") if p]).items():
        baseline.setdefault(file, {})[rule] = len(lines)
        total += len(lines)
    save(root, baseline)
    sys.stdout.write(f"{BASELINE}: {total} findings in {len(baseline)} files\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "prune", "write"])
    parser.add_argument("files", nargs="*")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--parent-rev", action="append", default=[], help="a parent commit; repeat it for each")
    parser.add_argument("--shellcheck", action="store_true", help="also count shellcheck warnings")
    parser.add_argument("--skip", action="append", default=[], help="a path prefix never scanned")
    args = parser.parse_intermixed_args()
    root = (args.root or Path.cwd()).resolve()
    scanner = Scanner(args.shellcheck, tuple(args.skip))
    try:
        if args.command == "check":
            return check(scanner, root, args.files, args.parent_rev)
        if args.command == "prune":
            return prune(scanner, root, args.files)
        return write(scanner, root)
    except ToolError as error:
        sys.stdout.write(f"file_baseline: {error}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())

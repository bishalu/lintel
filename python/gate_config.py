#!/usr/bin/env python3
"""gate_config: a repo's lintel.toml, read from a commit (never the working tree), for the gate engine and judge.

  shell --rev REV                print the [gate] settings as bash assignments for the engine to eval
  owner-paths --rev REV          print the configured owner paths, one per line (the judge's tolerant reader: every
                                 other key is ignored, so a release that adds keys never fails an older judge)
  run TIER --rev REV --wt DIR --base B --head H [--changed-from FILE] [-- ARG...]
                                 run the steps lintel.toml names for TIER (commit, push, install), or the command
                                 TIER names under [gate.commands] with ARG...
  commands --rev REV             print the configured command names, one per line

REV is a commit or tree-ish; its lintel.toml is read with `git show REV:lintel.toml`. With none, every setting takes its
default and the engine says so. The strict reader fails on an unknown key or a wrong type, naming the key.

lintel.toml (docs/gate.md#linteltoml):

  [gate]
  docs = "AGENTS.md#when-a-check-blocks-you"   # where messages point
  owner_paths = ["requirements-light.txt"]      # added to lintel's built-ins; nothing can remove a built-in
  commit_tree = "worktree"                      # or "export": staged files only, with empty stubs for other .py files
  link = ["node_modules", ".venv"]              # checkout paths linked into the temporary tree when they exist
  gitleaks_inline_allow = false                 # honor `gitleaks:allow` comments
  ruff = true                                   # lintel's Ruff base on changed Python files
  shell_coverage = true
  doc_check = "tree"                            # "tree", "changed" (changed Markdown only) or "off"
  file_baseline = { shellcheck = true, skip = ["eval/fixture/"] }   # .lintel-baseline.json; absent: off

  [[gate.step]]                                 # repo steps, in order
  name = "eslint"
  run = ["npm", "run", "-s", "lint"]
  tiers = ["commit", "push"]                    # default both
  when_exists = "package.json"                  # optional: run only when this path exists in the tree
  when_changed = ["src/", "tests/"]             # optional: run only when a changed path is one of these or under it
  offline = true                                # optional: UV_OFFLINE=1

  [gate.commands.heavy]                         # ./scripts/check --heavy [args]
  run = ["bash", "scripts/gate/heavy.sh"]

  [[gate.install.step]]                         # extra ./scripts/check --install work
  name = "light venv"
  run = ["bash", "scripts/gate/install-light.sh"]

Steps run in the temporary tree with WT, BASE, HEAD, ROOT (the checkout), LINTEL, GATE_TIER and CHANGED in their
environment. CHANGED is every changed path but the .lint-config pin, one per line: a deleted file is listed though it is
gone from the tree, and a name that holds a newline takes two lines (`git diff -z --name-only --no-renames` is exact).
A failing step shows its last 30 lines and the command to rerun it. A step that does not run is named with the reason.
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

CONFIG = "lintel.toml"
TIERS = ("commit", "push")
GATE_KEYS = {"docs", "owner_paths", "commit_tree", "link", "gitleaks_inline_allow", "ruff", "shell_coverage",
             "doc_check", "file_baseline", "step", "commands", "install"}
STEP_KEYS = {"name", "run", "tiers", "when_exists", "when_changed", "offline"}
COMMAND_KEYS = {"run", "help"}
RESERVED_COMMANDS = {"install", "pre-push", "sync-guard", "help", *TIERS}


class ConfigError(Exception):
    """lintel.toml is not valid: the gate fails closed and names the key."""


class Step(NamedTuple):
    name: str
    run: list[str]
    tiers: list[str]
    when_exists: list[str]
    when_changed: list[str]
    offline: bool


class Gate(NamedTuple):
    found: bool
    docs: str
    owner_paths: list[str]
    commit_tree: str
    link: list[str]
    gitleaks_inline_allow: bool
    ruff: bool
    shell_coverage: bool
    doc_check: str
    file_baseline: bool
    shellcheck: bool
    baseline_skip: list[str]
    steps: list[Step]
    commands: dict[str, list[str]]
    install: list[Step]


def git_show(rev: str, path: str) -> str | None:
    """path at rev, or None when rev has no such file. Any other git failure raises ConfigError (fail closed)."""
    exists = subprocess.run(["git", "cat-file", "-e", f"{rev}:{path}"], capture_output=True, check=False)
    if exists.returncode != 0:
        known = subprocess.run(["git", "rev-parse", "--verify", "-q", f"{rev}^{{tree}}"], capture_output=True,
                               check=False)
        if known.returncode != 0:
            raise ConfigError(f"cannot read {rev}: it is not a commit or tree in this repository")
        return None
    shown = subprocess.run(["git", "cat-file", "blob", f"{rev}:{path}"], capture_output=True, check=False)
    if shown.returncode != 0:
        raise ConfigError(f"cannot read {rev}:{path}: {shown.stderr.decode(errors='replace').strip()}")
    return shown.stdout.decode(errors="surrogateescape")


def parse_toml(text: str) -> dict[str, object]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{CONFIG} is not valid TOML: {error}") from error


def table(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ConfigError(f"{CONFIG}: {where} must be a table")
    return {str(k): v for k, v in value.items()}


def strings(value: object, where: str) -> list[str]:
    if isinstance(value, str):
        return [value]
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{CONFIG}: {where} must be a list of strings")
    return [str(v) for v in value]


def command(value: object, where: str) -> list[str]:
    run = strings(value, where)
    if isinstance(value, str) or not run:
        raise ConfigError(f"{CONFIG}: {where} must be a non-empty list of strings (a command and its arguments)")
    return run


def boolean(value: object, where: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{CONFIG}: {where} must be true or false")
    return value


def unknown(keys: set[str], allowed: set[str], where: str) -> None:
    if extra := sorted(keys - allowed):
        raise ConfigError(f"{CONFIG}: unknown key {', '.join(f'{where}.{k}' for k in extra)}")


def one_of(value: object, choices: Sequence[str], where: str) -> str:
    if value not in choices:
        raise ConfigError(f"{CONFIG}: {where} must be one of {', '.join(choices)}")
    return str(value)


def relative(paths: list[str], where: str) -> list[str]:
    for path in paths:
        if path.startswith("/") or ".." in Path(path).parts:
            raise ConfigError(f"{CONFIG}: {where} entry {path!r} must be a path inside the repo")
    return paths


def steps(value: object, where: str, tiers: bool) -> list[Step]:
    if not isinstance(value, list):
        raise ConfigError(f"{CONFIG}: {where} must be an array of tables ([[{where}]])")
    found: list[Step] = []
    for n, raw in enumerate(value):
        here = f"{where}[{n}]"
        item = table(raw, here)
        unknown(set(item), STEP_KEYS if tiers else {"name", "run", "offline"}, here)
        if not isinstance(item.get("name"), str) or not item["name"]:
            raise ConfigError(f"{CONFIG}: {here}.name must be a non-empty string")
        chosen = strings(item.get("tiers", list(TIERS)), f"{here}.tiers")
        for tier in chosen:
            one_of(tier, TIERS, f"{here}.tiers")
        found.append(Step(str(item["name"]), command(item.get("run"), f"{here}.run"), chosen,
                          relative(strings(item.get("when_exists", []), f"{here}.when_exists"), f"{here}.when_exists"),
                          relative(strings(item.get("when_changed", []), f"{here}.when_changed"),
                                   f"{here}.when_changed"),
                          boolean(item.get("offline", False), f"{here}.offline")))
    return found


def load(text: str | None) -> Gate:
    """The strict reader: every key is known and well typed."""
    raw = parse_toml(text) if text is not None else {}
    unknown(set(raw), {"gate"}, "lintel.toml")
    gate = table(raw.get("gate", {}), "[gate]")
    unknown(set(gate), GATE_KEYS, "gate")
    baseline = gate.get("file_baseline")
    baseline_table = table(baseline, "gate.file_baseline") if baseline is not None else {}
    unknown(set(baseline_table), {"shellcheck", "skip"}, "gate.file_baseline")
    commands = table(gate.get("commands", {}), "gate.commands")
    for name, spec in commands.items():
        unknown(set(table(spec, f"gate.commands.{name}")), COMMAND_KEYS, f"gate.commands.{name}")
        if name in RESERVED_COMMANDS or not name.replace("-", "").isalnum():
            raise ConfigError(f"{CONFIG}: gate.commands.{name} is not an allowed command name")
    install = table(gate.get("install", {}), "gate.install")
    unknown(set(install), {"step"}, "gate.install")
    docs = gate.get("docs", "AGENTS.md#when-a-check-blocks-you")
    if not isinstance(docs, str) or not docs:
        raise ConfigError(f"{CONFIG}: gate.docs must be a non-empty string")
    return Gate(
        found=text is not None,
        docs=docs,
        owner_paths=relative(strings(gate.get("owner_paths", []), "gate.owner_paths"), "gate.owner_paths"),
        commit_tree=one_of(gate.get("commit_tree", "worktree"), ("worktree", "export"), "gate.commit_tree"),
        link=relative(strings(gate.get("link", []), "gate.link"), "gate.link"),
        gitleaks_inline_allow=boolean(gate.get("gitleaks_inline_allow", False), "gate.gitleaks_inline_allow"),
        ruff=boolean(gate.get("ruff", True), "gate.ruff"),
        shell_coverage=boolean(gate.get("shell_coverage", True), "gate.shell_coverage"),
        doc_check=one_of(gate.get("doc_check", "tree"), ("tree", "changed", "off"), "gate.doc_check"),
        file_baseline=baseline is not None,
        shellcheck=boolean(baseline_table.get("shellcheck", False), "gate.file_baseline.shellcheck"),
        baseline_skip=relative(strings(baseline_table.get("skip", []), "gate.file_baseline.skip"),
                               "gate.file_baseline.skip"),
        steps=steps(gate.get("step", []), "gate.step", tiers=True),
        commands={name: command(table(spec, name).get("run"), f"gate.commands.{name}.run")
                  for name, spec in commands.items()},
        install=steps(install.get("step", []), "gate.install.step", tiers=False),
    )


def owner_paths(text: str | None) -> list[str]:
    """The tolerant reader: only [gate] owner_paths. Every other key, known or not, is ignored."""
    if text is None:
        return []
    gate = parse_toml(text).get("gate", {})
    paths = gate.get("owner_paths", []) if isinstance(gate, dict) else []
    return strings(paths, "gate.owner_paths")


def shell(gate: Gate) -> str:
    def array(name: str, values: Sequence[str]) -> str:
        return f"{name}=({' '.join(shlex.quote(v) for v in values)})"
    return "\n".join([
        f"GATE_CONFIG_FOUND={int(gate.found)}",
        f"GATE_DOCS={shlex.quote(gate.docs)}",
        f"GATE_COMMIT_TREE={gate.commit_tree}",
        array("GATE_LINK", gate.link),
        f"GATE_GITLEAKS_INLINE_ALLOW={int(gate.gitleaks_inline_allow)}",
        f"GATE_RUFF={int(gate.ruff)}",
        f"GATE_SHELL_COVERAGE={int(gate.shell_coverage)}",
        f"GATE_DOC_CHECK={gate.doc_check}",
        f"GATE_FILE_BASELINE={int(gate.file_baseline)}",
        array("GATE_BASELINE_ARGS", [*(["--shellcheck"] if gate.shellcheck else []),
                                     *(f"--skip={s}" for s in gate.baseline_skip)]),
    ]) + "\n"


def unmet(step: Step, wt: Path, changed: list[str]) -> str:
    """Why step's conditions keep it from running, or nothing."""
    if step.when_exists and not any((wt / path).exists() for path in step.when_exists):
        return f"no {' or '.join(step.when_exists)} in the tree"
    if step.when_changed and not any(path == prefix.rstrip("/") or path.startswith(prefix.rstrip("/") + "/")
                                     for path in changed for prefix in step.when_changed):
        return f"nothing changed under {' or '.join(step.when_changed)}"
    return ""


def run_steps(chosen: list[Step], wt: Path, env: dict[str, str], changed: list[str], docs: str) -> int:
    failed = ""
    for step in chosen:
        if why := unmet(step, wt, changed) or (failed and f"{failed} failed"):
            sys.stdout.write(f"\nnot run: {step.name}: {why}\n")
            continue
        sys.stdout.write(f"\n== {step.name}\n")
        sys.stdout.flush()
        log = subprocess.run(step.run, cwd=wt, env={**env, **({"UV_OFFLINE": "1"} if step.offline else {})},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        lines = log.stdout.decode(errors="replace").rstrip("\n").split("\n")
        if log.returncode == 0:
            sys.stdout.write(lines[-1] + "\n" if lines[-1] else "")
            continue
        sys.stdout.write("\n".join(lines[-30:]) + "\n")
        sys.stdout.write(f"{step.name} failed (exit {log.returncode}). Run it alone from the repo root for the full "
                         f"output: {shlex.join(step.run)}\nSee {docs}\n")
        failed = step.name
    return 1 if failed else 0


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["shell", "owner-paths", "run", "commands"])
    parser.add_argument("tier", nargs="?")
    parser.add_argument("--rev", required=True)
    parser.add_argument("--wt", type=Path)
    parser.add_argument("--base", default="")
    parser.add_argument("--head", default="")
    parser.add_argument("--changed-from", type=Path, help="a file listing the changed paths, NUL-separated")
    argv = list(argv)
    extra = argv[argv.index("--") + 1 :] if "--" in argv else []
    args = parser.parse_args(argv[: argv.index("--")] if "--" in argv else argv)
    try:
        text = git_show(args.rev, CONFIG)
        if args.action == "owner-paths":
            sys.stdout.write("".join(f"{p}\n" for p in owner_paths(text)))
            return 0
        gate = load(text)
        if args.action == "shell":
            sys.stdout.write(shell(gate))
            return 0
        if args.action == "commands":
            sys.stdout.write("".join(f"{name}\n" for name in gate.commands))
            return 0
    except ConfigError as error:
        sys.stdout.write(f"lintel.toml: {error}\n")
        return 2
    wt = (args.wt or Path.cwd()).resolve()
    listed = args.changed_from.read_bytes().decode(errors="surrogateescape") if args.changed_from else ""
    changed = [path for path in listed.split("\0") if path]
    env = {**os.environ, "WT": str(wt), "BASE": args.base, "HEAD": args.head, "GATE_TIER": args.tier or "",
           "CHANGED": "\n".join(path for path in changed if path != ".lint-config")}
    if args.tier in TIERS:
        return run_steps([s for s in gate.steps if args.tier in s.tiers], wt, env, changed, gate.docs)
    if args.tier == "install":
        return run_steps(gate.install, wt, env, changed, gate.docs)
    if args.tier in gate.commands:
        return subprocess.run([*gate.commands[args.tier], *extra], cwd=wt, env=env, check=False).returncode
    names = " ".join(f"--{name}" for name in gate.commands) or "(none configured)"
    sys.stdout.write(f"Unknown command {args.tier!r}. Usage: ./scripts/check [--install | --pre-push | --sync-guard"
                     f" | {names}]\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

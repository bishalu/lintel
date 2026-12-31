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
    knip.json, sgconfig.yml, vite(st).config.*, .pre-commit-config.yaml, .gitmodules, lintel.toml, the .lint-config
    pin, scripts/check (the gate) or .claude/** needs the owner; tsconfig*.json when a strict flag is turned off or the
    files it checks change; pyproject.toml when [tool.ruff|pyright|importlinter|lintel|vulture|pytest] changes;
    package.json when a `scripts` entry (the gate's steps) changes.
The repo owner approves with LINTEL_OWNER=1, and the guard prints everything that approval let through.

A merge is judged only on its own edits and conflict resolutions (class Parents, on judged.py): a file equal to what
git's own merge of the parents gives is not its change, and suppressions and baseline counts may reach what that merge
keeps. With --base HEAD during a merge (MERGE_HEAD), each MERGE_HEAD commit is a parent too. --commit COMMIT judges
COMMIT against all of its own parents (the gate's judge passes the staged snapshot, whose parents are HEAD and any
MERGE_HEAD).

Any git failure stops the guard with exit 2: a change it cannot read is not judged a pass (fails closed).

Usage: python3 -I .lint-config/python/baseline_guard.py [--base REF [--head REF] | --commit COMMIT | --pre-push]
  --pre-push checks each pushed commit that no remote has yet, against its parents, up to PRE_COMMIT_TO_REF (set by
  the pre-commit framework).
"""

from __future__ import annotations

import argparse
import codecs
import datetime
import functools
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType
from typing import TypeVar, cast

HINTS = {
    "baselines": "Baselines only shrink: fix the code instead. Creating one is the owner's adoption step.",
    "suppressions": "Fix the code instead of suppressing it. A new suppression needs the owner and `reason=...; "
                    "until=YYYY-MM-DD`. An expired one: fix the code and delete it, or the owner extends it.",
    "lint-config": "Lint config changes need the owner. Fix the code instead, or fix the rule in lintel.",
    "git-errors": "The guard could not read the change, so it fails closed. Fix what git reports and rerun; for a "
                  "push, run `git fetch` first so every commit the remote has is in this clone.",
}
SOURCE_SUFFIXES = (".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".astro", ".vue",
                   ".svelte", ".sh", ".bash")
# Source files are read as text whatever .gitattributes says, so a `-diff` or `binary` attribute cannot hide a
# suppression; everything else as git shows it, so large binaries are not diffed or searched as text.
AS_TEXT = tuple(f"*{suffix}" for suffix in SOURCE_SUFFIXES)
PATHSPEC_MODES = ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS")
SHELL_SHEBANG = re.compile(r"#!.*\b(?:ba|da|k|z)?sh\b")
SUPPRESSION = re.compile(r"#\s*(?:(?:ruff|flake8):\s*)?(?i:noqa)\b|#\s*ruff:\s*(?:ignore|disable)\b|#\s*type:\s*ignore"
                         r"|#\s*pyright:\s*(?:ignore|basic|standard|report\w+\s*=)|eslint-disable|/\*\s*eslint\s"
                         r"|@ts-(?:ignore|expect-error|nocheck)|ast-grep-ignore")
EXCEPTION = re.compile(r"(?:reason=|--)\s*[^;\s][^;]*;\s*until=\d{4}-\d{2}-\d{2}\b")
UNTIL = re.compile(r"\buntil=(\d{4}-\d{2}-\d{2})\b")
LINT_CONFIG = re.compile(r"(?:^|/)(?:\.?ruff\.toml|eslint\.config\.[cm]?[jt]s|pyrightconfig\.json|\.dependency-cruiser"
                         r"\.c?js|\.importlinter|knip\.json|sgconfig\.yml|vite(?:st)?\.config\.[cm]?[jt]s|\.pre-commit-config\.yaml"
                         r"|\.gitmodules|lintel\.toml)$"
                         r"|(?:^|/)\.claude/|^\.lint-config$|^scripts/check$")
STRICT_TS = ("strict", "noImplicitAny", "strictNullChecks", "noUncheckedIndexedAccess", "exactOptionalPropertyTypes",
             "noImplicitReturns", "noFallthroughCasesInSwitch", "noUnusedLocals", "noUnusedParameters")
TSCONFIG_FILES = ("include", "exclude", "files", "extends")
PYPROJECT_TABLES = ("ruff", "pyright", "importlinter", "lintel", "vulture", "pytest")
HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
Findings = list[tuple[str, str]]  # (README anchor, message)
_K = TypeVar("_K")


class GuardError(Exception):
    """The guard cannot read what it must judge; main() reports it and exits 2."""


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


# LC_ALL=C keeps git's messages in English (gettext ignores LANGUAGE under it), so its `error:` prefix is recognized
GIT_ENV = {**{k: v for k, v in os.environ.items() if k not in PATHSPEC_MODES}, "LC_ALL": "C"}


def git_run(*args: str, ok: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
    """Run git. Any exit status outside `ok` raises GuardError: an error is never read as "no change". A non-zero status
    in `ok` (git's quiet "no match", "no such ref") is an answer only when git printed no error with it."""
    raw = subprocess.run(["git", "-c", "core.quotePath=false", "-c", "color.ui=never", *args], capture_output=True,
                         env=GIT_ENV, check=False)
    # decoded by hand: text mode would turn a lone carriage return into a line break and split a line of content.
    # surrogateescape keeps bytes that are not UTF-8, so a path that holds them still names its file.
    run = subprocess.CompletedProcess(raw.args, raw.returncode, raw.stdout.decode(errors="surrogateescape"),
                                      raw.stderr.decode(errors="surrogateescape"))
    # git grep reports a file it cannot read with an `error:` line and still exits 0, so such a line always fails
    reported = any(line.startswith(("error:", "fatal:")) for line in run.stderr.splitlines())
    if run.returncode not in ok or (run.returncode != 0 and run.stderr.strip()) or reported:
        raise GuardError(f"`git {' '.join(args)}` failed (exit {run.returncode}): "
                         f"{run.stderr.strip() or 'git printed no message'}")
    return run


def git(*args: str, ok: tuple[int, ...] = (0,)) -> str:
    return git_run(*args, ok=ok).stdout


def is_commit(ref: str) -> bool:
    return bool(git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", ok=(0, 1)).strip())


@functools.cache
def empty_tree() -> str:
    """The empty tree's id in this repository's hash (SHA-1 or SHA-256): the parent of a root commit."""
    return git("hash-object", "-t", "tree", "/dev/null").strip()


@functools.cache
def blobs(ref: str) -> dict[str, str]:
    """Each file in ref's tree, with its blob id. Submodules (gitlinks) are not files."""
    entries = (entry.split("\t", 1) for entry in git("ls-tree", "-r", "-z", "--full-tree", ref).split("\0") if entry)
    return {path: meta.split()[2] for meta, path in entries if meta.split()[1] == "blob"}


def read(ref: str | None, path: str) -> str:
    """`path` at `ref`, or in the working tree when ref is None; "" when it is not a file there."""
    if ref is not None:
        blob = blobs(ref).get(path)
        return git("cat-file", "blob", blob) if blob else ""
    try:
        if Path(path).is_symlink():  # git stores a link's target, and never follows it
            return os.readlink(path)
        return Path(path).read_bytes().decode(errors="surrogateescape")  # as git reads it: a carriage return is not a line break
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return ""
    except OSError as error:
        raise GuardError(f"cannot read {path}: {error}") from error


@functools.cache
def is_source(ref: str | None, path: str) -> bool:
    return path.endswith(SOURCE_SUFFIXES) or (Path(path).suffix == "" and bool(SHELL_SHEBANG.match(start(ref, path))))


def start(ref: str | None, path: str) -> str:
    """The first bytes of `path`, enough for a shebang: a large working-tree file is not read whole."""
    if ref is not None or Path(path).is_symlink():
        return read(ref, path)[:256]
    try:
        with Path(path).open("rb") as file:
            return file.read(256).decode(errors="surrogateescape")
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return ""
    except OSError as error:
        raise GuardError(f"cannot read {path}: {error}") from error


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


def diff_args(base: str, head: str | None) -> list[str]:
    return [base, head] if head else [base]


def differences(base: str, head: str | None) -> dict[str, str]:
    """Each path that differs between base and head (the working tree when None), with its status letter."""
    fields = git("diff", "-z", "--name-status", "--no-renames", "--no-color", "--ignore-submodules=untracked",
                 *diff_args(base, head)).split("\0")[:-1]
    found = dict(zip(fields[1::2], fields[::2], strict=True))
    for path in [path for path, status in found.items() if status == "D"] if head is None else []:
        try:  # git reports a file it cannot stat as deleted; one still there was untracked, a real deletion
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError as error:
            raise GuardError(f"cannot read {path}: {error}") from error
    return found


def scripts(ref: str | None, paths: Iterable[str]) -> list[str]:
    """The paths that are source files at ref only by their shebang, having no suffix."""
    return [path for path in paths if Path(path).suffix == "" and is_source(ref, path)]


def pathspecs(scripts: list[str]) -> tuple[list[str], list[str]]:
    """Pathspecs for the source files, to read as text, and for everything else. A script without a suffix is a source
    file by its shebang, so it is named one by one."""
    return ([*AS_TEXT, *(f":(literal){path}" for path in scripts)],
            [".", *(f":(exclude){glob}" for glob in AS_TEXT), *(f":(exclude,literal){path}" for path in scripts)])


def unquote(path: str) -> str:
    """A path as a diff header prints it: in double quotes with backslash escapes when it holds a special character."""
    return codecs.escape_decode(path[1:-1].encode(errors="surrogateescape"))[0].decode(errors="surrogateescape") if path.startswith('"') else path


def exists(ref: str | None, path: str) -> bool:
    return Path(path).is_file() if ref is None else path in blobs(ref)


def allowed(base: Counter[_K], parents: list[Counter[_K]]) -> Counter[_K]:
    """Per key, the count git's merge keeps: a parent's where it changed it from the merge base (the largest, when
    several did), else the merge base's. With one parent, that parent's."""
    return Counter({key: max((counts[key] for counts in parents if counts[key] != base[key]), default=base[key])
                    for key in base.keys() | {key for counts in parents for key in counts}})


class Parents:
    """What a commit is judged against. A merge is judged only on its own edits and conflict resolutions.

    A parent moved a path when its copy differs from the merge base's (the empty tree for unrelated histories): that
    parent brought the change in. A path is not the merge's change when it equals the copy of every parent that moved
    it, or, for two parents, git's own conflict-free merge of it. Any other path is judged, and a parent that did not
    move it brought nothing: taking its copy back over a mover's change reverts that change.
    """

    def __init__(self, bases: list[str], head: str | None) -> None:
        self.bases, self.head = bases, head
        self.diffs = {base: differences(base, head) for base in bases}
        self.merge_base = bases[0]
        self.moved: list[set[str]] = [set() for _ in bases]
        self.clean: set[str] = set()
        if len(bases) == 1:
            return
        try:
            merge = judged.Merge(bases)
            self.merge_base, self.moved = merge.base, merge.moved
            if merge.tree is not None:  # head's difference from git's merge, the working tree's included
                self.clean = merge.clean(head, set(differences(merge.tree, head)))
        except judged.JudgeError as error:
            raise GuardError(str(error)) from error

    def movers(self, path: str) -> list[str]:
        """The parents that moved path; every parent when none did, as for a commit's single parent."""
        return [base for base, moved in zip(self.bases, self.moved, strict=True) if path in moved] or self.bases

    def own(self, path: str) -> bool:
        """Whether this commit changed path itself."""
        return path not in self.clean and any(path in self.diffs[base] for base in self.movers(path))

    def changed(self) -> list[str]:
        return [path for path in dict.fromkeys(path for diff in self.diffs.values() for path in diff) if self.own(path)]


def lint_config_changes(parents: Parents, path: str, head: str | None) -> list[str]:
    """What a lint-config edit changed that needs the owner. For a merge: what differs from every parent that moved
    and has the file, plus what it put back to the merge base's version over such a parent's change."""
    compared = [base for base in parents.movers(path) if exists(base, path)] or parents.movers(path)[:1]
    each = [config_change(path, base, head) for base in compared]
    if len(parents.bases) == 1:
        return each[0]
    kept = config_change(path, parents.merge_base, head)
    return list(dict.fromkeys([change for change in each[0] if all(change in other for other in each[1:])]
                              + [change for changes in each for change in changes if change not in kept]))


def changed_files(parents: Parents, head: str | None, problems: Findings, owner_items: Findings) -> None:
    """Baselines and lint config this commit changed."""
    for path in parents.changed():
        if Path(path).name != "eslint-suppressions.json":
            owner_items += [("lint-config", f"{path}: {change}") for change in lint_config_changes(parents, path, head)]
            continue
        had_it = [base for base in parents.bases if exists(base, path)]
        if not had_it:
            owner_items.append(("baselines", f"{path}: created"))
            continue
        new = eslint_counts(read(head, path)) if exists(head, path) else None
        if new is None:
            problems.append(("baselines", f"{path}: {'malformed' if exists(head, path) else 'deleted'}. "
                                          f"Restore it: git checkout {had_it[0]} -- ':/{path}'"))
            continue
        old = allowed(eslint_counts(read(parents.merge_base, path)) or Counter(),
                      [eslint_counts(read(base, path)) or Counter() for base in parents.bases])
        problems += [("baselines", f"{path}: {f} [{r}] {old[(f, r)]} -> {n}")
                     for (f, r), n in new.items() if n > old[(f, r)]]


def new_suppressions(base: str, head: str | None) -> dict[str, Counter[str]]:
    """Suppression comments each source file has more of than at base, counted by their text."""
    added: dict[str, Counter[str]] = {}
    removed: dict[str, Counter[str]] = {}
    diff = ("diff", "-M", "--unified=0", "--no-color", "--ignore-submodules=untracked", "--submodule=short", "--no-ext-diff",
            "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/", *diff_args(base, head))
    # a deleted script is judged at base, so a rename keeps both of its ends in the same diff
    moved = differences(base, head)
    text, others = pathspecs(scripts(head, [path for path, status in moved.items() if status != "D"])
                             + scripts(base, [path for path, status in moved.items() if status == "D"]))
    # old, new: the hunk's lines still to read on each side (git may add context lines), so content is never a header
    path, old, new = None, 0, 0
    for line in (git(*diff, "--text", "--", *text) + git(*diff, "--", *others)).split("\n"):
        if old or new:
            if line.startswith("\\"):  # "\ No newline at end of file"
                continue
            old -= line[:1] in " -"
            new -= line[:1] in " +"
            if path and line[:1] in "+-" and (match := SUPPRESSION.search(line, 1)):
                (added if line[0] == "+" else removed).setdefault(path, Counter())[line[match.start():].strip()] += 1
        elif hunk := HUNK.match(line):
            old, new = (1 if count is None else int(count) for count in hunk.groups())
        elif line.startswith("+++ "):
            name = unquote(line[4:].removesuffix("\t"))  # git ends a header path holding a space with a tab
            path = name[2:] if name.startswith("b/") and is_source(head, name[2:]) else None
    return {file: comments - removed.get(file, Counter()) for file, comments in added.items()}


def suppressions_in(ref: str | None, path: str) -> Counter[str]:
    return Counter(line[match.start():].strip() for line in read(ref, path).split("\n")
                   if (match := SUPPRESSION.search(line)))


def suppression_changes(parents: Parents, head: str | None, problems: Findings, owner_items: Findings,
                        owner: bool) -> None:
    """New suppression comments; for a merge, those beyond what git's merge of the parents' copies keeps."""
    if len(parents.bases) == 1:
        new_by_file = new_suppressions(parents.bases[0], head)
    else:
        new_by_file = {}
        for file in dict.fromkeys(file for base in parents.bases for file in new_suppressions(base, head)):
            if parents.own(file):
                keeps = allowed(suppressions_in(parents.merge_base, file),
                                [suppressions_in(base, file) for base in parents.bases])
                if new := suppressions_in(head, file) - keeps:
                    new_by_file[file] = new
    for file, new in sorted(new_by_file.items()):
        for comment in new:
            if not (EXCEPTION.search(comment) and until(comment)) and not (owner and "reason=baseline" in comment):
                problems.append(("suppressions", f"{file}: `{comment}` lacks `reason=...; until=YYYY-MM-DD`"))
        owner_items += [("suppressions", f"{file}: `{comment}`") for comment in new.elements()]


def expired(head: str | None, problems: Findings) -> None:
    today = datetime.date.today()
    pattern, tree = ("--no-recurse-submodules", "-n", "--null", "--no-color", "-E", "-e", "until=[0-9]{4}-"), [head] if head else []
    tracked = blobs(head) if head else git("ls-files", "-z").split("\0")[:-1]
    text, others = pathspecs(scripts(head, tracked))
    found = (git("grep", "--text", *pattern, *tree, "--", *text, ok=(0, 1))  # exit 1: no match
             + git("grep", "-I", *pattern, *tree, "--", *others, ok=(0, 1)))
    for path, number, text in re.findall(r"([^\0]+)\0(\d+)\0([^\n]*)\n", found):  # a path may hold a newline
        path = path.removeprefix(f"{head}:")
        if (date := until(text)) and date < today and SUPPRESSION.search(text) and is_source(head, path):
            problems.append(("suppressions", f"{path}:{number}: expired on {date}: `{text.strip()}`"))


def merge_heads() -> list[str]:
    """The other parents of the merge being committed (several for an octopus); [] when no merge is in progress."""
    path = Path(git("rev-parse", "--git-path", "MERGE_HEAD").strip())
    try:
        return path.read_text().split()
    except FileNotFoundError:
        return []
    except OSError as error:
        raise GuardError(f"cannot read {path}: {error}") from error


def pushed_commits(head: str) -> list[tuple[list[str], str]]:
    """(parents, commit) for each commit being pushed that no remote has yet; a root commit's parent is the empty tree."""
    remote_tip = os.environ.get("PRE_COMMIT_FROM_REF", "").strip("0")
    known = [os.environ["PRE_COMMIT_FROM_REF"]] if remote_tip else []
    if known and not is_commit(known[0]):
        raise GuardError(f"the remote's tip {known[0]} is not in this clone: run `git fetch`, then push again")
    lines = git("rev-list", "--reverse", "--parents", head, "--not", *known, "--remotes").splitlines()
    return [(line.split()[1:] or [empty_tree()], line.split()[0]) for line in lines]


def unborn() -> bool:
    """Whether HEAD names a branch that has no commit yet. A HEAD that cannot be read is not unborn."""
    branch = git("symbolic-ref", "-q", "HEAD", ok=(0, 1)).strip()  # exit 1: detached
    return bool(branch) and git_run("show-ref", "--verify", "--quiet", branch, ok=(0, 1)).returncode == 1


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):  # a path git gave as bytes that are not UTF-8 is still printable
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        return judge()
    except GuardError as error:
        sys.stdout.write(f"baseline-guard: {error}\n\n{HINTS['git-errors']} See {DOCS}#git-errors\n")
        return 2


def judge_commit(ref: str) -> int:
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    if not is_commit(ref):
        sys.stdout.write(f"baseline-guard: unknown commit {ref}\n")
        return 2
    commit = git("rev-parse", f"{ref}^{{commit}}").strip()
    parents = git("rev-list", "--parents", "-n1", commit).split()[1:] or [empty_tree()]
    return report([(parents, commit)], commit)


def judge() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--head", help="compare with this ref instead of the working tree")
    parser.add_argument("--pre-push", action="store_true", help="range from PRE_COMMIT_FROM_REF and PRE_COMMIT_TO_REF")
    parser.add_argument("--commit", help="judge this commit against all of its own parents")
    args = parser.parse_args()
    if args.commit:
        return judge_commit(args.commit)
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    # pre-commit names the pushed ref as PRE_COMMIT_TO_REF, or only as PRE_COMMIT_LOCAL_BRANCH when it pushes a root
    # commit ("all files"); HEAD only for a run by hand, which sets neither
    pushed = os.environ.get("PRE_COMMIT_TO_REF") or os.environ.get("PRE_COMMIT_LOCAL_BRANCH") or "HEAD"
    head = pushed if args.pre_push else args.head
    for ref in [args.base, head] if not args.pre_push else [head]:
        if ref and not is_commit(ref):
            if ref == "HEAD" and not args.pre_push and unborn():
                return 0  # no commits yet: nothing to compare against
            sys.stdout.write(f"baseline-guard: unknown ref {ref}\n")
            return 2
    parents = [args.base, *(merge_heads() if args.base == "HEAD" else [])]
    for ref in parents[1:]:
        if not is_commit(ref):
            sys.stdout.write(f"baseline-guard: MERGE_HEAD names an unknown commit {ref}\n")
            return 2
    return report(pushed_commits(head) if args.pre_push else [(parents, head)], head)


def report(comparisons: list[tuple[list[str], str | None]], head: str | None) -> int:
    """Judge each (parents, commit), then print what failed and what the owner's approval allowed."""
    owner = os.environ.get("LINTEL_OWNER") == "1"
    problems: Findings = []
    owner_items: Findings = []
    for bases, commit in comparisons:
        judging = Parents(bases, commit)
        changed_files(judging, commit, problems, owner_items)
        suppression_changes(judging, commit, problems, owner_items, owner)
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

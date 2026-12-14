#!/usr/bin/env python3
"""judged: what a commit changed itself, so a merge is judged only on its own edits and conflict resolutions.

One implementation, used by baseline_guard.py (class Parents), owner_paths.py, file_baseline.py and the gate engine.

What a commit changed itself: with one parent, every path that differs from it. A merge brings in what its parents
moved since their merge base (the empty tree for unrelated histories), so a path is not its change when it equals the
copy of every parent that moved it, or the copy git's own conflict-free merge of two parents gives. A file git moved
aside to NAME~PARENT (a directory in its way) is absent from that merge as if cleanly deleted, so NAME is never a clean
change. Any other path is the merge's change, so taking back a parent's copy that parent never moved (a stale
branch's, or unrelated history's) is judged like an edit.

The copy a path is compared with: for a merge, each parent that moved it and whose copy the merge does not keep (every
parent when none moved it), never REF, which can be the very copy a merge took back over the other side's change. For
a single-parent commit, REF's and its parent's: REF can be a stale branch's copy that a clean merge of main replaced
and a later commit put back. For a root commit, REF's.

As a command, for the gate engine:

    python3 -I judged.py REF TIP 'COMMIT PARENT...' ['COMMIT PARENT...' ...]

prints one or more commits, one per line, each with parent REF (a commit, or the empty tree) and TIP's tree, except
that every path one of the listed commits changed itself takes the copy it must be compared with (or is absent where
that copy has none). Checking TIP against each judges exactly those paths; a path with several copies (a resolution
that differs from both sides, an octopus, or a path several pushed commits changed) is judged against every one.
Paths are NUL-separated in git's output and kept as raw bytes. Any git error fails closed: exit 2, a message, and
nothing on stdout.
"""

from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence

PATHSPEC_MODES = ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS")
# LC_ALL=C keeps git's messages in English, so its `error:` prefix is recognized
GIT_ENV = {**{k: v for k, v in os.environ.items() if k not in PATHSPEC_MODES}, "LC_ALL": "C"}


class JudgeError(Exception):
    """git could not answer, so the change cannot be judged: callers fail closed."""


def git(*args: str, ok: tuple[int, ...] = (0,), env: dict[str, str] | None = None, data: bytes | None = None) -> bytes:
    """Run git. Any exit status outside `ok`, or an error git reports at exit 0, raises JudgeError."""
    run = subprocess.run(["git", "-c", "core.quotePath=false", *args], capture_output=True, input=data,
                         env={**GIT_ENV, **(env or {})}, check=False)
    stderr = run.stderr.decode(errors="replace").strip()
    reported = any(line.startswith(("error:", "fatal:")) for line in stderr.splitlines())
    if run.returncode not in ok or (run.returncode != 0 and stderr) or reported:
        raise JudgeError(f"`git {' '.join(args)}` failed (exit {run.returncode}): {stderr or 'git printed no message'}")
    return run.stdout


def decode(path: bytes) -> str:
    return path.decode(errors="surrogateescape")


def paths(*args: str) -> set[str]:
    return {decode(p) for p in git(*args, "-z").split(b"\0") if p}


@functools.cache
def empty_tree() -> str:
    """The empty tree's id in this repository's hash (SHA-1 or SHA-256): the parent of a root commit."""
    return git("hash-object", "-t", "tree", "/dev/null").decode().strip()


def differences(a: str, b: str) -> set[str]:
    return paths("diff", "--name-only", "--no-renames", "--ignore-submodules=none", a, b)


def merge_base(parents: Sequence[str]) -> str:
    """The parents' octopus merge base, or the empty tree for unrelated histories. A shallow clone may simply lack
    the base, so it fails closed instead."""
    found = git("merge-base", "--octopus", *parents, ok=(0, 1)).decode().strip()  # exit 1: no common ancestor
    if found:
        return found
    if git("rev-parse", "--is-shallow-repository").decode().strip() == "true":
        raise JudgeError("no merge base found, and this clone is shallow, so its history may stop before the merge "
                         "base: run `git fetch --unshallow`, then retry")
    return empty_tree()


class Merge:
    """A merge of `parents`: their merge base, what each moved since, and the paths git's own merge settles."""

    def __init__(self, parents: Sequence[str]) -> None:
        self.parents = list(parents)
        self.base = merge_base(parents)
        self.moved = [differences(self.base, parent) for parent in parents]
        self.tree: str | None = None
        self.unsettled: set[str] = set()
        if len(parents) == 2 and self.base != empty_tree():
            try:  # exit 1: conflicts, listed after the merged tree
                out = git("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", *parents, ok=(0, 1))
            except JudgeError as error:
                raise JudgeError(f"{error} (judging a merge needs git 2.38 or later)") from error
            tree, *conflicted = (decode(p) for p in out.split(b"\0"))
            if not tree:
                raise JudgeError(f"`git merge-tree` printed no merged tree for {' '.join(parents)}")
            aside = re.compile("(.+)~(?:" + "|".join(re.escape(p) for p in parents) + r")(?:_\d+)?")
            names = {name for name in conflicted if name} | paths("ls-tree", "-r", "--name-only", tree)
            self.tree = tree
            self.unsettled = {name for name in conflicted if name}
            self.unsettled |= {found[1] for name in names if (found := aside.fullmatch(name))}

    def clean(self, head: str | None, head_differences: set[str] | None = None) -> set[str]:
        """The paths git's own merge settles that head (a commit, or the working tree when None) also holds as git
        merged them: they are not the merge's change. head_differences is head's difference from git's merged tree,
        when the caller computed it (the working tree's needs the caller's own diff)."""
        if self.tree is None:
            return set()
        if head_differences is None:
            if head is None:
                raise ValueError("the working tree's difference from the merged tree must be given")
            head_differences = differences(self.tree, head)
        return set().union(*self.moved) - self.unsettled - head_differences

    def movers(self, path: str) -> list[int]:
        """The indexes of the parents that moved path; every parent when none did."""
        return [i for i, moved in enumerate(self.moved) if path in moved] or list(range(len(self.parents)))


def own(commit: str, parents: Sequence[str], ref: str) -> dict[str, list[str]]:
    """Each path commit changed itself, with the commits (or REF, maybe the empty tree) whose copies it is judged on."""
    if not parents:
        return {path: [ref] for path in paths("ls-tree", "-r", "--name-only", commit)}
    diffs = [differences(parent, commit) for parent in parents]
    if len(parents) == 1:
        return {path: [ref, parents[0]] for path in diffs[0]}
    merge = Merge(parents)
    clean = merge.clean(commit)
    changed: dict[str, list[str]] = {}
    for path in set().union(*diffs) - clean:
        if against := [parents[i] for i in merge.movers(path) if path in diffs[i]]:
            changed[path] = against
    return changed


def entry(treeish: str, path: str) -> bytes:
    """path's index line at treeish, or the line that removes it where treeish has no such file."""
    raw = path.encode(errors="surrogateescape")
    found = git("ls-tree", "-z", "--full-tree", treeish, "--", path).rstrip(b"\0")
    if found.endswith(b"\t" + raw) and not found.startswith(b"040000 "):  # a directory there is no copy of the file
        return found
    return b"0 " + b"0" * len(empty_tree()) + b"\t" + raw


def judged_commit(ref: str, tip: str, entries: list[bytes]) -> str:
    """A commit with parent ref and tip's tree, with entries written over it."""
    with tempfile.TemporaryDirectory(prefix="judged-") as scratch:
        env = {"GIT_INDEX_FILE": os.path.join(scratch, "index")}
        git("read-tree", tip, env=env)
        if entries:
            git("update-index", "-z", "--index-info", env=env, data=b"\0".join(entries) + b"\0")
        tree = git("write-tree", env=env).decode().strip()
    parent = ["-p", ref] if git("cat-file", "-t", ref).strip() == b"commit" else []  # the empty tree: a first push
    identity = {"GIT_AUTHOR_NAME": "lintel", "GIT_AUTHOR_EMAIL": "lintel@localhost",
                "GIT_COMMITTER_NAME": "lintel", "GIT_COMMITTER_EMAIL": "lintel@localhost"}
    return git("commit-tree", tree, *parent, "-m", "lintel: the changes being judged", env=identity).decode().strip()


def judged_commits(ref: str, tip: str, specs: Sequence[Sequence[str]]) -> list[str]:
    """The commits to judge TIP against: see the module docstring. specs: (commit, *parents) for each commit."""
    against: dict[str, list[str]] = {}
    for commit, *parents in specs:
        for path, copies in own(commit, parents, ref).items():
            against.setdefault(path, []).extend(copies)
    copies = {path: list(dict.fromkeys(entry(treeish, path) for treeish in treeishes))
              for path, treeishes in sorted(against.items())}
    rounds = max((len(c) for c in copies.values()), default=1)
    return [judged_commit(ref, tip, [c[min(i, len(c) - 1)] for c in copies.values()]) for i in range(rounds)]


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        sys.stderr.write(__doc__ or "")
        return 2
    ref, tip, *specs = argv
    try:
        commits = judged_commits(ref, tip, [spec.split() for spec in specs])
    except JudgeError as error:
        sys.stderr.write(f"judged: {error}\n")
        return 2
    sys.stdout.write("".join(f"{commit}\n" for commit in commits))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

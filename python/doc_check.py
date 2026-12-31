#!/usr/bin/env python3
"""doc-check: agent docs stay loaded, short, and pointing at things that exist.

Checks every tracked Markdown file:
  - relative links resolve to a tracked or existing path, and `#anchors` match a heading in the target;
  - CLAUDE.md, when present, is exactly `@AGENTS.md` (Claude Code reads only CLAUDE.md);
  - AGENTS.md, when present, is a map of at most 100 lines.

Usage: python3 -I .lint-config/python/doc_check.py
       python3 -I .lint-config/python/doc_check.py --rev REV FILE...

With --rev, only the given Markdown files are checked (the files a commit or push changes, so an older dead link
elsewhere never blocks unrelated work), and the files and their link targets are read from commit REV, never the
working tree. CLAUDE.md and the AGENTS.md budget apply when they are among the files.
"""

from __future__ import annotations

import argparse
import functools
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

AGENTS_MAX_LINES = 100
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
CODE_SPAN = re.compile(r"`[^`]*`")
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
LINK_TEXT = re.compile(r"\[([^\]]*)\]\([^)]*\)")
EMPHASIS = re.compile(r"\*+|(?<!\w)_+|_+(?!\w)")


class LintelPackage:
    @staticmethod
    def parse(raw: object) -> str:
        """lintel's package.json: its version, so README links point at the docs of the running release."""
        version = raw.get("version") if isinstance(raw, dict) else None
        if not isinstance(version, str):
            raise ValueError("lintel's package.json has no version")
        return version


VERSION = LintelPackage.parse(json.loads((Path(__file__).resolve().parents[1] / "package.json").read_text()))
DOCS = f"https://github.com/bishalu/lintel/blob/v{VERSION}/python/README.md#doc-check"


def tracked_markdown() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z", "--", "*.md"], capture_output=True, check=True).stdout
    return [Path(p) for p in out.decode(errors="surrogateescape").split("\0") if p]


def unfenced_lines(text: str) -> list[tuple[int, str]]:
    lines, fenced = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            lines.append((number, line))
    return lines


def slug(heading: str) -> str:
    """GitHub's heading anchor: code spans keep their text; link targets and emphasis markers drop."""
    parts = re.split(f"({CODE_SPAN.pattern})", heading)
    text = "".join(p[1:-1] if p.startswith("`") else EMPHASIS.sub("", LINK_TEXT.sub(r"\1", p)) for p in parts)
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text.strip().lower()))


@functools.cache
def anchors(path: Path) -> set[str]:
    found: set[str] = set()
    for _, line in unfenced_lines(path.read_text(encoding="utf-8")):
        match = HEADING.match(line)
        if match:
            base = slug(match.group(1))
            name, n = base, 0
            while name in found:
                n += 1
                name = f"{base}-{n}"
            found.add(name)
    return found


def dead_links(doc: Path) -> list[str]:
    problems = []
    for number, line in unfenced_lines(doc.read_text(encoding="utf-8")):
        for target in LINK.findall(CODE_SPAN.sub("", line)):
            if SCHEME.match(target):
                continue
            path_part, _, anchor = target.partition("#")
            dest = (doc.parent / path_part).resolve() if path_part else doc.resolve()
            where = f"{doc}:{number}: link to {target}"
            if not dest.exists():
                problems.append(f"{where}: no such file. Fix the path or delete the link.")
            elif anchor and dest.suffix == ".md" and anchor.lower() not in anchors(dest):
                problems.append(f"{where}: no heading for #{anchor}. Point it at an existing heading or drop the anchor.")
    return problems


def agent_files() -> list[str]:
    problems = []
    claude, agents = Path("CLAUDE.md"), Path("AGENTS.md")
    if claude.exists() and claude.read_text(encoding="utf-8").strip() != "@AGENTS.md":
        problems.append("CLAUDE.md must contain only `@AGENTS.md`, so Claude Code loads the one map. Move its content "
                        "into AGENTS.md (or into a check, if it is a rule).")
    if agents.exists():
        count = len(agents.read_text(encoding="utf-8").splitlines())
        if count > AGENTS_MAX_LINES:
            problems.append(f"AGENTS.md has {count} lines (max {AGENTS_MAX_LINES}). Keep it a map: move rules into "
                            "checks and details into the docs it links to.")
    return problems


class Commit:
    """A commit's files, read from git's object store."""

    def __init__(self, rev: str) -> None:
        self.rev = rev
        out = subprocess.run(["git", "ls-tree", "-r", "-z", "--name-only", rev], capture_output=True, check=False)
        if out.returncode != 0:
            raise ValueError(f"cannot read {rev}: {out.stderr.decode(errors='replace').strip()}")
        self.files = {n for n in out.stdout.decode(errors="surrogateescape").split("\0") if n}
        self.dirs = {str(p) for n in self.files for p in Path(n).parents if str(p) != "."}
        self.texts: dict[str, str | None] = {}
        self.anchor_sets: dict[str, set[str]] = {}

    def exists(self, path: str) -> bool:
        return path == "." or path in self.files or path in self.dirs

    def read(self, path: str) -> str | None:
        if path not in self.texts:
            text = None
            if path in self.files:
                run = subprocess.run(["git", "cat-file", "blob", f"{self.rev}:{path}"], capture_output=True,
                                     check=False)
                if run.returncode != 0:
                    raise ValueError(f"cannot read {self.rev}:{path}: {run.stderr.decode(errors='replace').strip()}")
                text = run.stdout.decode("utf-8", "replace")
            self.texts[path] = text
        return self.texts[path]

    def anchors(self, path: str, text: str) -> set[str]:
        if path not in self.anchor_sets:
            found: set[str] = set()
            for _, line in unfenced_lines(text):
                if match := HEADING.match(line):
                    base = slug(match.group(1))
                    name, n = base, 0
                    while name in found:
                        n += 1
                        name = f"{base}-{n}"
                    found.add(name)
            self.anchor_sets[path] = found
        return self.anchor_sets[path]


def commit_dead_links(commit: Commit, doc: str) -> list[str]:
    text = commit.read(doc)
    if text is None:
        raise ValueError(f"{doc} is not in {commit.rev}, so it was not checked")
    problems = []
    for number, line in unfenced_lines(text):
        for target in LINK.findall(CODE_SPAN.sub("", line)):
            if SCHEME.match(target) or target.startswith("/"):
                continue
            path_part, _, anchor = target.partition("#")
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(doc), path_part)) if path_part else doc
            where = f"{doc}:{number}: link to {target}"
            if not commit.exists(dest):
                problems.append(f"{where}: no such file. Fix the path or delete the link.")
            elif anchor and dest.endswith(".md") and (body := commit.read(dest)) is not None \
                    and anchor.lower() not in commit.anchors(dest, body):
                problems.append(f"{where}: no heading for #{anchor}. Point it at an existing heading or drop the anchor.")
    return problems


def changed_files(rev: str, files: list[str]) -> list[str]:
    commit = Commit(rev)
    problems: list[str] = []
    for doc in dict.fromkeys(f for f in files if f.endswith(".md")):
        problems += commit_dead_links(commit, doc)
        text = commit.read(doc)
        if doc == "CLAUDE.md" and text is not None and text.strip() != "@AGENTS.md":
            problems.append("CLAUDE.md must contain only `@AGENTS.md`, so Claude Code loads the one map. Move its "
                            "content into AGENTS.md (or into a check, if it is a rule).")
        if doc == "AGENTS.md" and text is not None and (count := len(text.splitlines())) > AGENTS_MAX_LINES:
            problems.append(f"AGENTS.md has {count} lines (max {AGENTS_MAX_LINES}). Keep it a map: move rules into "
                            "checks and details into the docs it links to.")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rev", help="check only FILE..., read from this commit")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    if args.files and not args.rev:
        parser.error("FILE... needs --rev")
    if args.rev:
        try:
            problems = changed_files(args.rev, args.files)
        except ValueError as error:
            sys.stdout.write(f"doc-check: {error}\n")
            return 2
    else:
        problems = agent_files()
        for doc in tracked_markdown():
            if doc.exists():
                problems += dead_links(doc)
    for problem in problems:
        sys.stdout.write(problem + "\n")
    if problems:
        sys.stdout.write(f"See {DOCS}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

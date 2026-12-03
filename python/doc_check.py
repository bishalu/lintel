#!/usr/bin/env python3
"""doc-check: agent docs stay loaded, short, and pointing at things that exist.

Checks every tracked Markdown file:
  - relative links resolve to a tracked or existing path, and `#anchors` match a heading in the target;
  - CLAUDE.md, when present, is exactly `@AGENTS.md` (Claude Code reads only CLAUDE.md);
  - AGENTS.md, when present, is a map of at most 100 lines.

Usage: python3 -I .lint-config/python/doc_check.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

DOCS = "https://github.com/bishalu/lintel/blob/v0.2.0/python/README.md#doc-check"
AGENTS_MAX_LINES = 100
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
CODE_SPAN = re.compile(r"`[^`]*`")
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def tracked_markdown() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z", "--", "*.md"], capture_output=True, check=True).stdout
    return [Path(p) for p in out.decode().split("\0") if p]


def prose_lines(text: str) -> list[tuple[int, str]]:
    lines, fenced = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            lines.append((number, CODE_SPAN.sub("", line)))
    return lines


def slug(heading: str) -> str:
    text = re.sub(r"[`*_]|\[([^\]]*)\]\([^)]*\)", r"\1", heading).strip().lower()
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


def anchors(path: Path) -> set[str]:
    found: set[str] = set()
    for _, line in prose_lines(path.read_text(encoding="utf-8")):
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
    for number, line in prose_lines(doc.read_text(encoding="utf-8")):
        for target in LINK.findall(line):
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


def main() -> int:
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

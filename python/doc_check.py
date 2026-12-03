#!/usr/bin/env python3
"""doc-check: agent docs stay loaded, short, and pointing at things that exist.

Checks every tracked Markdown file:
  - relative links resolve to a tracked or existing path, and `#anchors` match a heading in the target;
  - CLAUDE.md, when present, is exactly `@AGENTS.md` (Claude Code reads only CLAUDE.md);
  - AGENTS.md, when present, is a map of at most 100 lines.

Usage: python3 -I .lint-config/python/doc_check.py
"""

from __future__ import annotations

import functools
import json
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
    return [Path(p) for p in out.decode().split("\0") if p]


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

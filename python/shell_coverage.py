#!/usr/bin/env python3
"""shell-coverage: every tracked shell script is one ast-grep actually scans.

ast-grep picks a file's language by name, not by shebang, so an extensionless script (`scripts/check`, a git hook)
is only linted when its file name is listed under `languageGlobs: bash:` in sgconfig.yml. This fails on any tracked
extensionless file with a shell shebang that the list does not cover.

Usage: python3 -I .lint-config/python/shell_coverage.py
"""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

SHELL_SHEBANG = re.compile(rb"^#!\s*\S*/(?:env\s+)?(?:ba|z|da|k)?sh\b")
FLOW_LIST = re.compile(r"^\s+bash:\s*\[([^\]]*)\]", re.M)
BLOCK_LIST = re.compile(r"^(\s+)bash:\s*\n((?:\1\s+-\s*.+\n?)+)", re.M)


class LintelPackage:
    @staticmethod
    def parse(raw: object) -> str:
        """lintel's package.json: its version, so README links point at the docs of the running release."""
        version = raw.get("version") if isinstance(raw, dict) else None
        if not isinstance(version, str):
            raise ValueError("lintel's package.json has no version")
        return version


VERSION = LintelPackage.parse(json.loads((Path(__file__).resolve().parents[1] / "package.json").read_text()))
DOCS = f"https://github.com/bishalu/lintel/blob/v{VERSION}/python/README.md#shell-scripts"


def bash_globs(config: Path) -> list[str]:
    if not config.exists():
        return []
    text = config.read_text(encoding="utf-8")
    flow = FLOW_LIST.search(text)
    if flow:
        return [g.strip().strip("'\"") for g in flow.group(1).split(",") if g.strip()]
    block = BLOCK_LIST.search(text)
    if block:
        return [line.split("-", 1)[1].strip().strip("'\"") for line in block.group(2).splitlines() if line.strip()]
    return []


def unlisted_scripts() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    globs = bash_globs(Path("sgconfig.yml"))
    missing = []
    for name in (p for p in out.decode().split("\0") if p):
        path = Path(name)
        if path.suffix or not path.is_file():
            continue
        with path.open("rb") as handle:
            first = handle.readline()
        if SHELL_SHEBANG.match(first) and not any(fnmatch.fnmatchcase(path.name, g) for g in globs):
            missing.append(name)
    return missing


def main() -> int:
    missing = unlisted_scripts()
    for name in missing:
        sys.stdout.write(f"{name}: shell script that ast-grep skips (no .sh suffix, not in sgconfig.yml "
                         f"languageGlobs.bash). Rename it to {Path(name).name}.sh, or have the owner add "
                         f"`{Path(name).name}` to that list.\n")
    if missing:
        sys.stdout.write(f"See {DOCS}\n")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

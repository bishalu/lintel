"""Shared by lintel_check.py and baseline_guard.py: version, docs links, baseline file formats."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

LINTEL_ROOT = Path(__file__).resolve().parent.parent
BASELINE_FILE = "lintel-baseline.json"
ESLINT_SUPPRESSIONS_FILE = "eslint-suppressions.json"


def _read_version() -> str:
    match = re.search(r'"version"\s*:\s*"([^"]+)"', (LINTEL_ROOT / "package.json").read_text())
    if match is None:
        raise SystemExit(f"{LINTEL_ROOT / 'package.json'} has no version; lintel docs links need it.")
    return match.group(1)


VERSION = _read_version()
DOCS_BASE = f"https://github.com/bishalu/lintel/blob/v{VERSION}"


def docs_url(rule: str) -> str:
    return f"{DOCS_BASE}/rules/{rule}/README.md"


class Baseline:
    @staticmethod
    def parse(raw: object) -> dict[str, dict[str, int]]:
        """Validate a lintel-baseline.json payload: {"version": 1, "counts": {path: {rule: int}}}."""
        counts = raw.get("counts") if isinstance(raw, dict) and raw.get("version") == 1 else None
        valid = isinstance(counts, dict) and all(
            isinstance(rules, dict) and all(isinstance(r, str) and isinstance(n, int) and n >= 0 for r, n in rules.items())
            for rules in counts.values())
        if not valid:
            raise SystemExit(f"{BASELINE_FILE} is malformed. Expected {{\"version\": 1, \"counts\": {{path: {{rule: count}}}}}}; "
                             "restore it from git rather than regenerating it (the baseline only shrinks).")
        return counts


class EslintSuppressions:
    @staticmethod
    def parse(raw: object) -> Counter[tuple[str, str]]:
        """Validate eslint-suppressions.json: {file: {rule: {"count": int}}}."""
        valid = isinstance(raw, dict) and all(
            isinstance(rules, dict) and all(isinstance(v, dict) and isinstance(v.get("count"), int) for v in rules.values())
            for rules in raw.values())
        if not valid:
            raise SystemExit(f"{ESLINT_SUPPRESSIONS_FILE} is malformed; restore it from git rather than regenerating it.")
        return Counter({(f, r): v["count"] for f, rules in raw.items() for r, v in rules.items()})

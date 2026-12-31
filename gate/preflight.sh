#!/usr/bin/env bash
# lintel gate preflight: one line for each tool that is missing or too old, naming what to install. The stub runs it
# before the owner checks and the engine before its own, so an old python3 is named here and never shows as a traceback.
# Exit 0 when the gate can run, 1 when it cannot.
set -uo pipefail
rc=0
need() { printf 'The lintel gate needs %s\n' "$1"; rc=1; }

found="$(python3 -I -c 'import sys; print("%d.%d" % sys.version_info[:2]); sys.exit(sys.version_info < (3, 11))' 2>/dev/null)" \
  || need "Python 3.11 or later as python3 on PATH (found ${found:-none}). Install it: brew install python on a Mac, else https://www.python.org/downloads/"

found="$(git --version 2>/dev/null)"
if ! [[ "$found" =~ ([0-9]+)\.([0-9]+) ]] || [ "${BASH_REMATCH[1]}" -lt 2 ] \
    || { [ "${BASH_REMATCH[1]}" = 2 ] && [ "${BASH_REMATCH[2]}" -lt 38 ]; }; then
  need "git 2.38 or later on PATH (found ${found:-none}). Install it: brew install git on a Mac, else https://git-scm.com/downloads"
fi

command -v uvx >/dev/null \
  || need "uvx on PATH, which runs its pinned Ruff, ast-grep and shellcheck. Install uv: https://docs.astral.sh/uv/getting-started/installation/"
exit "$rc"

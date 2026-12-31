"""published: whether a lintel pin is a published release, that is, a vMAJOR.MINOR.PATCH tag at a URL.

Only the tags that URL lists count. It has to be a full URL or an absolute path: a relative one can name a clone beside
the repo, whose local tags would then pass. What the URL points at is not judged: .gitmodules is the owner's to change.
Usage: python3 -I published.py URL PIN
Exit 0 published, 1 not published, 2 could not check (offline, no such repo, no answer in time): callers fail closed.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Sequence

TIMEOUT_S = 30
FULL_URL = re.compile(r"/|[A-Za-z][A-Za-z0-9+.-]*://|[^-/:][^/:]*:(?!:)")  # a path, scheme://, or [user@]host:path
RELEASE = re.compile(r"refs/tags/v\d+\.\d+\.\d+(?:\^\{\})?", re.A)  # an annotated tag's ^{} line names the commit it tags


def main(argv: Sequence[str]) -> int:
    if len(argv) != 2:
        sys.stdout.write("Usage: published.py URL PIN\n")
        return 2
    url, pin = argv
    if not FULL_URL.match(url):
        sys.stdout.write(f"The lintel URL {url} is relative, so the clone it names could be a local one, whose tags prove "
                         "no release. Put the full URL in .gitmodules, such as https://github.com/bishalu/lintel.\n")
        return 1
    try:
        # no prompt: a hook that waits for a password looks like a hang
        run = subprocess.run(["git", "ls-remote", "--tags", "--", url], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                             timeout=TIMEOUT_S, check=False)
        problem = run.stderr.strip() if run.returncode else ""
        failed = run.returncode != 0
    except subprocess.TimeoutExpired:
        failed, problem = True, f"no answer in {TIMEOUT_S} seconds"
    except OSError as error:
        failed, problem = True, str(error)
    if failed:
        sys.stdout.write(f"{problem}\nCould not read the tags on {url}, so lintel {pin} is not confirmed as a published "
                         "release. A new pin is checked online: fix the error above or get online, then retry.\n")
        return 2
    tags = (line.partition("\t") for line in run.stdout.splitlines())
    if any(sha == pin and RELEASE.fullmatch(ref) for sha, _, ref in tags):
        return 0
    sys.stdout.write(f"lintel {pin} is not a published lintel release on {url} (no vMAJOR.MINOR.PATCH tag there names it). Pin a "
                     "released lintel.\n")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

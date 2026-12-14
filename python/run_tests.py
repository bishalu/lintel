"""Run every test_*.py in python/ and claude/ (or in the directories given), and fail the run if any test leaves a temp
entry behind.

The tests run with TMPDIR, and tempfile's own default, pointed at a fresh directory; anything still in it at the end
is a leak, named in the output, and the run fails. The directory is removed either way. The variables git exports to
hooks (GIT_DIR, GIT_INDEX_FILE and the rest of `git rev-parse --local-env-vars`) are removed first: lintel's pre-push
hook runs this suite, and with them set every fixture's git command would act on the repo being pushed.
Usage: python3 -I python/run_tests.py [DIR...]
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def drop_repo_env() -> None:
    """Remove the variables that would point git at another repo, as git does before entering a submodule."""
    names = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True,
                           cwd=tempfile.gettempdir(), env={k: v for k, v in os.environ.items()
                                                           if not k.startswith("GIT_")}).stdout.split()
    for name in names:
        os.environ.pop(name, None)


def main(argv: list[str]) -> int:
    drop_repo_env()
    here = Path(__file__).resolve().parent
    starts = [Path(arg).resolve() for arg in argv] if argv else [here, here.parent / "claude"]
    sandbox = Path(tempfile.mkdtemp(prefix="lintel-tests-"))
    os.environ["TMPDIR"] = str(sandbox)  # for subprocesses
    tempfile.tempdir = str(sandbox)  # for this process, which has already read TMPDIR
    try:
        suite = unittest.TestSuite(unittest.defaultTestLoader.discover(str(start), pattern="test_*.py",
                                                                       top_level_dir=str(start)) for start in starts)
        result = unittest.TextTestRunner(verbosity=1).run(suite)
        leaked = sorted(entry.name for entry in sandbox.iterdir())
    finally:
        tempfile.tempdir = None
        shutil.rmtree(sandbox)
    if leaked:
        sys.stderr.write(f"temp leak: the tests left {len(leaked)} entries in TMPDIR (clean up with TemporaryDirectory "
                         f"or addCleanup): {', '.join(leaked[:20])}\n")
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

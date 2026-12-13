"""Run every test_*.py in python/ (or in the directory given), and fail the run if any test leaves a temp entry behind.

The tests run with TMPDIR, and tempfile's own default, pointed at a fresh directory; anything still in it at the end
is a leak, named in the output, and the run fails. The directory is removed either way.
Usage: python3 -I python/run_tests.py [DIR]
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


def main(argv: list[str]) -> int:
    start = Path(argv[0]).resolve() if argv else Path(__file__).resolve().parent
    sandbox = Path(tempfile.mkdtemp(prefix="lintel-tests-"))
    os.environ["TMPDIR"] = str(sandbox)  # for subprocesses
    tempfile.tempdir = str(sandbox)  # for this process, which has already read TMPDIR
    try:
        suite = unittest.defaultTestLoader.discover(str(start), pattern="test_*.py", top_level_dir=str(start))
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

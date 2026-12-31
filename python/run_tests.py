"""Run every test_*.py in python/ and claude/ (or in the directories given), each test in its own process and several at
once, and fail the run if any test fails, leaves a temp entry behind or never reports a result.

Each test runs with TMPDIR pointed at a fresh directory of its own; anything still in it when the test ends is a leak,
and the run fails and names the test and what it left. The directories are removed either way. The variables git exports
to hooks (GIT_DIR, GIT_INDEX_FILE and the rest of `git rev-parse --local-env-vars`) are removed first: lintel's pre-push
hook runs this suite, and with them set every fixture's git command would act on the repo being pushed.

Usage: python3 -I python/run_tests.py [--jobs N] [--shard I/N] [DIR...]
  --jobs N      how many tests run at once (default: one per CPU)
  --shard I/N   only the I-th of N parts of the suite, for CI; the N parts together run every test once
A run that finds no tests fails. With LINTEL_TESTS_REQUIRE_TOOLS=1 (CI) so does any skipped test, except where the disk
refuses a file name that is not UTF-8, which no install can cure.
"""

import argparse
import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

SKIPPED = re.compile(r"\bskipped (['\"].*['\"])$", re.M)
SKIP_COUNT = re.compile(r"^OK \(.*?\bskipped=(\d+)", re.M)
DISK_REFUSES = "this disk refuses a file name that is not UTF-8"
_spec = importlib.util.spec_from_file_location("settings", Path(__file__).resolve().with_name("settings.py"))
assert _spec and _spec.loader  # by path, because -I keeps this directory off the import path
settings = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(settings)


@dataclass(frozen=True)
class Test:
    start: Path  # the directory it was found in, and runs in, so that it can import what is beside it
    name: str


@dataclass(frozen=True)
class Result:
    test: Test
    problem: str  # what to show; empty when it passed
    skipped: str  # why it was skipped; empty when it ran


def drop_repo_env() -> None:
    """Remove the variables that would point git at another repo, as git does before entering a submodule."""
    names = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True,
                           cwd=tempfile.gettempdir(), env={k: v for k, v in os.environ.items()
                                                           if not k.startswith("GIT_")}).stdout.split()
    for name in names:
        os.environ.pop(name, None)


def ids(suite: unittest.TestSuite) -> Iterator[str]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from ids(item)
        else:
            yield item.id()


def find(starts: list[Path]) -> tuple[list[Test], list[str]]:
    """Every test, in a fixed order, and what could not be loaded."""
    tests, errors = [], []
    for start in starts:
        loader = unittest.TestLoader()
        names = ids(loader.discover(str(start), pattern="test_*.py", top_level_dir=str(start)))
        tests += [Test(start, name) for name in sorted(names)]
        errors += loader.errors
    return tests, errors


def run_one(test: Test, tmp: Path) -> Result:
    tmp.mkdir()
    # -m puts the working directory on the import path; -E and -s keep the caller's Python settings out
    run = subprocess.run([sys.executable, "-E", "-s", "-m", "unittest", "-v", test.name], cwd=test.start,
                         env={**os.environ, "TMPDIR": str(tmp)}, stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, errors="replace", check=False)
    output = (run.stdout + run.stderr).strip()
    left = sorted(entry.name for entry in tmp.iterdir())
    skipped = [ast.literal_eval(reason) for reason in SKIPPED.findall(run.stderr)]
    count = SKIP_COUNT.search(run.stderr)
    skipped += ["it gave no reason"] * ((int(count[1]) if count else 0) - len(skipped))
    problems = []
    if run.returncode != 0:
        problems.append(output or f"exit {run.returncode}, with no output")
    elif not re.search(r"^OK\b", run.stderr, re.M):  # it exited before unittest reported, so nothing says it passed
        problems.append(f"{output}\nexited 0 without reporting a result".strip())
    if settings.REQUIRE_TOOLS and (refused := [reason for reason in skipped if reason != DISK_REFUSES]):
        problems.append(f"{output}\nLINTEL_TESTS_REQUIRE_TOOLS=1, so a skip is a failure: {'; '.join(refused)}")
    if left:
        problems.append(f"temp leak: it left {len(left)} entries in TMPDIR (clean up with TemporaryDirectory or "
                        f"addCleanup): {', '.join(left[:20])}")
    return Result(test, "\n".join(problems), "; ".join(skipped))


def show(result: Result) -> None:
    if result.problem:
        sys.stderr.write(f"\n{'=' * 70}\nFAIL: {result.test.name}\n{'-' * 70}\n{result.problem}\n")
    else:
        sys.stderr.write("s" if result.skipped else ".")
    sys.stderr.flush()


def run_all(tests: list[Test], jobs: int, sandbox: Path) -> list[Result]:
    results = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(run_one, test, sandbox / str(number)) for number, test in enumerate(tests)]
        try:
            for future in as_completed(futures):
                results.append(future.result())
                show(results[-1])
        except BaseException:  # Ctrl-C included: without this the pool would first run every test still waiting
            pool.shutdown(cancel_futures=True)
            raise
    return results


def report(results: list[Result], jobs: int, seconds: float) -> int:
    failed = sorted(result.test.name for result in results if result.problem)
    skipped = sorted((result.test.name, result.skipped) for result in results if result.skipped)
    sys.stderr.write(f"\n{'-' * 70}\n")
    sys.stderr.write("".join(f"skipped: {name}: {why}\n" for name, why in skipped))
    sys.stderr.write("".join(f"failed: {name}\n" for name in failed))
    sys.stderr.write(f"Ran {len(results)} test{'' if len(results) == 1 else 's'} in {seconds:.1f}s, {jobs} at a time: "
                     f"{len(failed)} failed, {len(skipped)} skipped\n")
    return 1 if failed else 0


def positive(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number above 0")
    return int(text)


def shard(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)/(\d+)", text)
    if not match or not 1 <= int(match[1]) <= int(match[2]):
        raise argparse.ArgumentTypeError(f"{text!r} is not I/N with I from 1 to N, such as 1/2")
    return int(match[1]), int(match[2])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jobs", type=positive, default=os.cpu_count() or 1)
    parser.add_argument("--shard", type=shard, default=(1, 1), metavar="I/N")
    parser.add_argument("dirs", nargs="*", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    drop_repo_env()
    here = Path(__file__).resolve().parent
    began = time.monotonic()
    tests, errors = find([path.resolve() for path in args.dirs] or [here, here.parent / "claude"])
    if errors:
        sys.stderr.write("\n".join(errors) + "\nThe test files above did not load, so nothing ran.\n")
        return 1
    part, parts = args.shard
    tests = tests[part - 1::parts]
    if not tests:
        sys.stderr.write("Found no tests to run, which is a failure: check the directories and the shard.\n")
        return 1
    sandbox = Path(tempfile.mkdtemp(prefix="lintel-tests-"))
    try:
        results = run_all(tests, args.jobs, sandbox)
    finally:
        shutil.rmtree(sandbox)
    return report(results, args.jobs, time.monotonic() - began)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

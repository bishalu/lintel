import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RUNNER = Path(__file__).with_name("run_tests.py")
LEAKY = "import tempfile, unittest\n\nclass T(unittest.TestCase):\n    def test_leaks(self):\n        tempfile.mkdtemp()\n"
CHILD_LEAKY = ("import subprocess, sys, unittest\n\nclass T(unittest.TestCase):\n    def test_child_leaks(self):\n"
               "        subprocess.run([sys.executable, '-c', 'import tempfile; tempfile.mkdtemp()'], check=True)\n")
GIT_FIXTURE = ("import subprocess, tempfile, unittest\n\nclass T(unittest.TestCase):\n    def test_git_fixture(self):\n"
               "        with tempfile.TemporaryDirectory() as d:\n"
               "            subprocess.run(['git', 'init', '-q'], cwd=d, check=True)\n"
               "            subprocess.run(['git', 'config', 'user.email', 't@t'], cwd=d, check=True)\n")
THREE = ("import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n\n    def test_b(self):\n"
         "        self.assertEqual(1, 2)\n\n    def test_c(self):\n        pass\n")
FIVE = ("import os, unittest\n\nclass T(unittest.TestCase):\n    def run_me(self):\n"
        "        with open(os.environ['RAN'], 'a') as log:\n            log.write(self.id() + '\\n')\n"
        + "".join(f"    test_{n} = run_me\n" for n in range(5)))
SLOW = FIVE.replace("            log.write(self.id() + '\\n')\n", "            log.write(self.id() + '\\n')\n"
                    "        import time; time.sleep(1)\n")
SKIPS = "import unittest\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        self.skipTest('not today')\n"
SKIPS_CLASS = ("import unittest\n\n@unittest.skip('not today')\nclass T(unittest.TestCase):\n    def test_it(self):\n"
               "        pass\n")
SKIPS_PART = ("import unittest\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        for n in range(2):\n"
              "            with self.subTest(n):\n                if n:\n                    self.skipTest('not today')\n")
QUITS = "import os, unittest\n\nclass T(unittest.TestCase):\n    def test_quits(self):\n        os._exit(0)\n"
PARALLEL = ("import os, pathlib, time, unittest\n\nclass T(unittest.TestCase):\n    def meet(self):\n"
            "        here = pathlib.Path(os.environ['MEET'])\n        (here / self.id()).touch()\n"
            "        end = time.monotonic() + 30\n"
            "        while len(list(here.iterdir())) < 2:\n"
            "            self.assertLess(time.monotonic(), end, 'the other test never started')\n"
            "            time.sleep(0.02)\n    test_one = meet\n    test_two = meet\n")
NEEDS_TOOL = ("import sys, unittest\nfrom gate_fixture import missing_tool\n\nclass T(unittest.TestCase):\n"
              "    def test_needs_it(self):\n        missing_tool(self, 'frobnicate is not on PATH')\n")
CLEAN = ("import tempfile, unittest\n\nclass T(unittest.TestCase):\n    def test_cleans(self):\n"
         "        with tempfile.TemporaryDirectory():\n            pass\n")


def interruptible() -> None:
    """A background shell starts its jobs ignoring SIGINT; a run in a terminal does not."""
    signal.signal(signal.SIGINT, signal.default_int_handler)


class RunTests(unittest.TestCase):
    """run_tests.py fails a run whose tests leave anything in TMPDIR, and leaves nothing there itself."""

    def run_on(self, source: str, *args: str, **env: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        with tempfile.TemporaryDirectory() as suite, tempfile.TemporaryDirectory() as tmp:
            (Path(suite) / "test_fixture.py").write_text(source)
            for name in ("gate_fixture.py", "settings.py"):
                (Path(suite) / name).symlink_to(RUNNER.with_name(name))
            result = subprocess.run([sys.executable, "-I", str(RUNNER), *args, suite], capture_output=True, text=True,
                                    env={**os.environ, "TMPDIR": tmp, **env})
            return result, sorted(os.listdir(tmp))

    def test_a_leaking_test_fails_the_run(self):
        result, left = self.run_on(LEAKY)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("temp leak", result.stderr)
        self.assertEqual(left, [])

    def test_a_test_whose_child_process_leaks_fails_the_run(self):
        result, left = self.run_on(CHILD_LEAKY)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("temp leak", result.stderr)
        self.assertEqual(left, [])

    def test_a_clean_run_passes(self):
        result, left = self.run_on(CLEAN)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)
        self.assertNotIn("temp leak", result.stderr)
        self.assertEqual(left, [])

    def test_a_failing_test_among_others_fails_the_run_and_is_named(self):
        result, left = self.run_on(THREE)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Ran 3 tests", result.stderr)
        self.assertIn("1 failed", result.stderr)
        self.assertIn("failed: test_fixture.T.test_b\n", result.stderr)
        self.assertIn("1 != 2", result.stderr)
        self.assertEqual(left, [])

    def test_a_leak_is_blamed_on_the_test_that_left_it(self):
        result, _ = self.run_on(LEAKY + "\n    def test_innocent(self):\n        pass\n")
        self.assertIn("failed: test_fixture.T.test_leaks\n", result.stderr)
        self.assertNotIn("failed: test_fixture.T.test_innocent", result.stderr)

    def test_two_shards_together_run_every_test_exactly_once(self):
        with tempfile.TemporaryDirectory() as logs:
            ran = []
            for part in ("1/2", "2/2"):
                log = Path(logs) / part.replace("/", "-")
                result, _ = self.run_on(FIVE, "--shard", part, RAN=str(log))
                self.assertEqual(result.returncode, 0, result.stderr)
                ran.append(log.read_text().split())
        self.assertTrue(all(ran), ran)
        self.assertEqual(sorted(ran[0] + ran[1]), [f"test_fixture.T.test_{n}" for n in range(5)])

    def test_a_run_with_no_tests_fails(self):
        for source, args in (("", ()), (CLEAN, ("--shard", "2/2"))):
            with self.subTest(args):
                result, _ = self.run_on(source, *args)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("no tests", result.stderr)

    def test_a_shard_or_job_count_that_makes_no_sense_is_refused(self):
        for args in (("--shard", "0/2"), ("--shard", "3/2"), ("--shard", "1"), ("--jobs", "0")):
            with self.subTest(args):
                self.assertEqual(self.run_on(CLEAN, *args)[0].returncode, 2)

    def test_tests_run_at_the_same_time(self):
        with tempfile.TemporaryDirectory() as meet:
            result, _ = self.run_on(PARALLEL, "--jobs", "2", MEET=meet)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_an_interrupted_run_stops_without_starting_the_rest(self):
        with tempfile.TemporaryDirectory() as suite, tempfile.TemporaryDirectory() as tmp:
            (Path(suite) / "test_fixture.py").write_text(SLOW)
            log = Path(suite) / "ran"
            run = subprocess.Popen([sys.executable, "-I", str(RUNNER), "--jobs", "1", suite], stderr=subprocess.PIPE,
                                   env={**os.environ, "TMPDIR": tmp, "RAN": str(log)}, preexec_fn=interruptible)
            deadline = time.monotonic() + 30
            while not log.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            run.send_signal(signal.SIGINT)
            run.communicate(timeout=30)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(len(log.read_text().split()), 1)
            self.assertEqual(os.listdir(tmp), [])

    def test_a_test_file_that_does_not_load_fails_the_run(self):
        result, _ = self.run_on("import no_such_module\n")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("no_such_module", result.stderr)

    def test_a_test_that_exits_before_it_reports_fails_the_run(self):
        result, _ = self.run_on(QUITS)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("without reporting a result", result.stderr)

    def test_a_missing_tool_is_a_named_skip_and_a_failure_when_tools_are_required(self):
        result, _ = self.run_on(NEEDS_TOOL, LINTEL_TESTS_REQUIRE_TOOLS="0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("skipped: test_fixture.T.test_needs_it: frobnicate is not on PATH", result.stderr)
        result, _ = self.run_on(NEEDS_TOOL, LINTEL_TESTS_REQUIRE_TOOLS="1")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("frobnicate is not on PATH", result.stderr)

    def test_any_skip_fails_the_run_when_tools_are_required(self):
        for source in (SKIPS, SKIPS_CLASS, SKIPS_PART):
            with self.subTest(source):
                self.assertEqual(self.run_on(source, LINTEL_TESTS_REQUIRE_TOOLS="0")[0].returncode, 0)
                result, _ = self.run_on(source, LINTEL_TESTS_REQUIRE_TOOLS="1")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("a skip is a failure", result.stderr)
                self.assertIn("not today", result.stderr)

    def test_the_skip_for_a_disk_that_refuses_a_name_is_let_through(self):
        disk = SKIPS.replace("not today", "this disk refuses a file name that is not UTF-8")
        result, _ = self.run_on(disk, LINTEL_TESTS_REQUIRE_TOOLS="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1 skipped", result.stderr)

    def test_a_switch_with_a_value_nobody_defined_is_refused(self):
        result, _ = self.run_on(CLEAN, LINTEL_TESTS_REQUIRE_TOOLS="yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("LINTEL_TESTS_REQUIRE_TOOLS", result.stderr)

    def test_a_hooks_git_environment_cannot_point_the_fixtures_at_the_calling_repo(self):
        """git exports GIT_DIR and friends to hooks, and lintel's own pre-push hook runs this suite."""
        with tempfile.TemporaryDirectory() as caller:
            subprocess.run(["git", "init", "-q"], cwd=caller, check=True)
            dot_git = Path(caller) / ".git"
            result, _ = self.run_on(GIT_FIXTURE, GIT_DIR=str(dot_git), GIT_WORK_TREE=caller,
                                    GIT_INDEX_FILE=str(dot_git / "index"))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("t@t", (dot_git / "config").read_text())

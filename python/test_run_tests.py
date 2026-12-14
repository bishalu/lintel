import os
import subprocess
import sys
import tempfile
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
CLEAN = ("import tempfile, unittest\n\nclass T(unittest.TestCase):\n    def test_cleans(self):\n"
         "        with tempfile.TemporaryDirectory():\n            pass\n")


class RunTests(unittest.TestCase):
    """run_tests.py fails a run whose tests leave anything in TMPDIR, and leaves nothing there itself."""

    def run_on(self, source: str, **env: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        with tempfile.TemporaryDirectory() as suite, tempfile.TemporaryDirectory() as tmp:
            (Path(suite) / "test_fixture.py").write_text(source)
            result = subprocess.run([sys.executable, "-I", str(RUNNER), suite], capture_output=True, text=True,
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

    def test_a_hooks_git_environment_cannot_point_the_fixtures_at_the_calling_repo(self):
        """git exports GIT_DIR and friends to hooks, and lintel's own pre-push hook runs this suite."""
        with tempfile.TemporaryDirectory() as caller:
            subprocess.run(["git", "init", "-q"], cwd=caller, check=True)
            dot_git = Path(caller) / ".git"
            result, _ = self.run_on(GIT_FIXTURE, GIT_DIR=str(dot_git), GIT_WORK_TREE=caller,
                                    GIT_INDEX_FILE=str(dot_git / "index"))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("t@t", (dot_git / "config").read_text())

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).with_name("run_tests.py")
LEAKY = "import tempfile, unittest\n\nclass T(unittest.TestCase):\n    def test_leaks(self):\n        tempfile.mkdtemp()\n"
CLEAN = ("import tempfile, unittest\n\nclass T(unittest.TestCase):\n    def test_cleans(self):\n"
         "        with tempfile.TemporaryDirectory():\n            pass\n")


class RunTests(unittest.TestCase):
    """run_tests.py fails a run whose tests leave anything in TMPDIR, and leaves nothing there itself."""

    def run_on(self, source: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        with tempfile.TemporaryDirectory() as suite, tempfile.TemporaryDirectory() as tmp:
            (Path(suite) / "test_fixture.py").write_text(source)
            result = subprocess.run([sys.executable, "-I", str(RUNNER), suite], capture_output=True, text=True,
                                    env={**os.environ, "TMPDIR": tmp})
            return result, sorted(os.listdir(tmp))

    def test_a_leaking_test_fails_the_run(self):
        result, left = self.run_on(LEAKY)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("temp leak", result.stderr)
        self.assertEqual(left, [])

    def test_a_clean_run_passes(self):
        result, left = self.run_on(CLEAN)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("temp leak", result.stderr)
        self.assertEqual(left, [])

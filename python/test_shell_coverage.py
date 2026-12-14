"""Tests for shell_coverage.py, run in throwaway git repos."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("shell_coverage.py")


class ShellCoverageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        self.write("sgconfig.yml", "ruleDirs:\n  - .lint-config/rules\nlanguageGlobs:\n  bash: [check, pre-push]\n")

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        subprocess.run(["git", "add", rel], cwd=self.repo, check=True)

    def run_check(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=self.repo, capture_output=True, text=True,
                              check=False)

    def test_listed_and_suffixed_scripts_pass(self) -> None:
        self.write("scripts/check", "#!/usr/bin/env bash\nset -e\n")
        self.write(".githooks/pre-push", "#!/bin/sh\nnpm test\n")
        self.write("scripts/deploy.sh", "#!/usr/bin/env bash\n")
        self.write("scripts/report", "#!/usr/bin/env python3\nprint(1)\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_unlisted_extensionless_shell_script_fails(self) -> None:
        self.write("scripts/launch", "#!/usr/bin/env bash\nPYTHONPATH=. python app.py\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("scripts/launch", result.stdout)
        self.assertIn("launch.sh", result.stdout)

    def test_zsh_and_dash_shebangs_count(self) -> None:
        self.write("bin/run", "#!/bin/dash\n")
        self.write("bin/go", "#!/usr/bin/env zsh\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("bin/run", result.stdout)
        self.assertIn("bin/go", result.stdout)

    def test_no_sgconfig_means_every_shell_script_is_unlisted(self) -> None:
        subprocess.run(["git", "rm", "-q", "-f", "sgconfig.yml"], cwd=self.repo, check=True)
        self.write("scripts/check", "#!/bin/sh\n")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)

    def test_rev_mode_reads_the_commit(self) -> None:
        self.write("scripts/launch", "#!/usr/bin/env bash\necho hi\n")
        tree = subprocess.run(["git", "write-tree"], cwd=self.repo, capture_output=True, text=True, check=True)
        (self.repo / "scripts" / "launch").write_text("not a script\n")
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), "--rev", tree.stdout.strip()], cwd=self.repo,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("scripts/launch", result.stdout)
        self.write("sgconfig.yml", "ruleDirs:\n  - .lint-config/rules\nlanguageGlobs:\n  bash: [check, launch]\n")
        tree = subprocess.run(["git", "write-tree"], cwd=self.repo, capture_output=True, text=True, check=True)
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), "--rev", tree.stdout.strip()], cwd=self.repo,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout)



if __name__ == "__main__":
    unittest.main()

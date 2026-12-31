"""file_baseline.py against a throwaway repo that uses this checkout's rules. Needs uvx with ast-grep-cli 0.51.3 and
shellcheck-py 0.11.0.1 in its cache (./scripts/check --install, or `uvx --from ... --version` once)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gate_fixture import missing_tool

SCRIPT = Path(__file__).with_name("file_baseline.py")
ROOT = Path(__file__).resolve().parents[1]
BASELINE = ".lintel-baseline.json"
UNUSED_VAR = "#!/usr/bin/env bash\nunused=1\n"
PARSE = "import json\n\n\ndef f(s):\n    return json.loads(s)\n"
TWO_PARSES = PARSE + "\n\ndef g(s):\n    return json.loads(s)\n"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def tools_cached():
    if not shutil.which("uvx"):
        return False
    return all(subprocess.run(["uvx", "--offline", "-q", "--from", pin, cmd, "--version"], capture_output=True,
                              check=False).returncode == 0
               for pin, cmd in (("ast-grep-cli==0.51.3", "ast-grep"), ("shellcheck-py==0.11.0.1", "shellcheck")))


class FileBaseline(unittest.TestCase):
    def setUp(self):
        if not tools_cached():
            missing_tool(self, "uvx with ast-grep-cli 0.51.3 and shellcheck-py 0.11.0.1 cached is needed")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "t@t")
        git(self.repo, "config", "user.name", "t")
        (self.repo / ".lint-config").symlink_to(ROOT)
        (self.repo / "sgconfig.yml").write_text("ruleDirs:\n  - .lint-config/rules\nlanguageGlobs:\n  bash: [tool]\n")
        (self.repo / "run.sh").write_text(UNUSED_VAR)
        (self.repo / "load.py").write_text(PARSE)
        (self.repo / "eval" / "fixture").mkdir(parents=True)
        (self.repo / "eval" / "fixture" / "bait.py").write_text(PARSE)
        git(self.repo, "add", "sgconfig.yml", "run.sh", "load.py", "eval/fixture/bait.py")
        self.assertEqual(self.gate("write", owner=True).returncode, 0)
        git(self.repo, "add", BASELINE)
        git(self.repo, "commit", "-q", "-m", "baseline")

    def gate(self, *args, owner=False, shellcheck=True):
        env = {k: v for k, v in os.environ.items() if k != "LINTEL_OWNER"}
        if owner:
            env["LINTEL_OWNER"] = "1"
        flags = [*(["--shellcheck"] if shellcheck else []), "--skip", "eval/fixture/"]
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args, *flags], cwd=self.repo, env=env,
                              capture_output=True, text=True, check=False)

    def counts(self):
        return json.loads((self.repo / BASELINE).read_text())

    def test_write_records_shellcheck_and_ast_grep_but_not_a_skipped_path(self):
        self.assertEqual(self.counts(), {"load.py": {"validate-external-data": 1}, "run.sh": {"SC2034": 1}})

    def test_a_file_at_its_baseline_passes(self):
        self.assertEqual(self.gate("check", "run.sh", "load.py", "eval/fixture/bait.py").returncode, 0)

    def test_one_more_finding_fails_naming_file_rule_and_lines_never_the_text(self):
        (self.repo / "run.sh").write_text(UNUSED_VAR + "other=2\n")
        out = self.gate("check", "run.sh")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("run.sh: SC2034 2 where the baseline allows 1 (lines 2, 3)", out.stdout)
        self.assertNotIn("other=2", out.stdout)
        (self.repo / "load.py").write_text(TWO_PARSES)
        self.assertIn("load.py: validate-external-data 2 where the baseline allows 1", self.gate("check", "load.py").stdout)

    def test_a_new_file_with_a_finding_fails(self):
        (self.repo / "new.sh").write_text(UNUSED_VAR)
        self.assertEqual(self.gate("check", "new.sh").returncode, 1)

    def test_a_listed_file_that_is_not_there_could_not_be_checked(self):
        out = self.gate("check", "run.sh", "gone.sh")
        self.assertEqual(out.returncode, 2, out.stdout)
        self.assertIn("gone.sh", out.stdout)

    def test_a_link_to_nothing_and_a_directory_are_there_but_not_scanned(self):
        (self.repo / "link.sh").symlink_to("nowhere")
        self.assertEqual(self.gate("check", "link.sh", "eval").returncode, 0)

    def test_the_shellcheckrc_above_the_root_or_at_home_is_not_used(self):
        """And a parent's copies are scanned with the judged tree's one, or a finding it allows would look fixed."""
        inner = self.repo / "inner"
        inner.mkdir()
        (self.repo / ".shellcheckrc").write_text("disable=all\n")
        (inner / "sgconfig.yml").write_text("ruleDirs:\n  - ../.lint-config/rules\n")
        (inner / "a.sh").write_text(UNUSED_VAR)
        out = self.gate("check", "a.sh", "--root", str(inner))
        self.assertIn("a.sh: SC2034 1 where the baseline allows 0", out.stdout)
        (inner / ".shellcheckrc").write_text("disable=SC2034\n")
        self.assertEqual(self.gate("check", "a.sh", "--root", str(inner)).returncode, 0)

    def test_the_prune_command_quotes_a_name_with_a_space(self):
        (self.repo / "a b.sh").write_text(UNUSED_VAR)
        git(self.repo, "add", "a b.sh")
        self.assertEqual(self.gate("write", owner=True).returncode, 0)
        (self.repo / "a b.sh").write_text("#!/usr/bin/env bash\necho ok\n")
        self.assertIn("prune 'a b.sh' && git add", self.gate("check", "a b.sh").stdout)

    def test_shellcheck_off_does_not_scan_shell_scripts(self):
        (self.repo / "new.sh").write_text(UNUSED_VAR)
        self.assertEqual(self.gate("check", "new.sh", shellcheck=False).returncode, 0)

    def test_an_extensionless_shell_script_is_shellchecked(self):
        (self.repo / "tool").write_text(UNUSED_VAR)
        self.assertIn("tool: SC2034 1 where the baseline allows 0", self.gate("check", "tool").stdout)

    def test_fewer_findings_pass_and_print_the_prune_command(self):
        (self.repo / "run.sh").write_text("#!/usr/bin/env bash\necho ok\n")
        out = self.gate("check", "run.sh")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn("file_baseline.py prune run.sh", out.stdout)
        self.assertEqual(self.gate("prune", "run.sh").returncode, 0)
        self.assertEqual(self.counts(), {"load.py": {"validate-external-data": 1}})

    def test_a_fixed_finding_cannot_come_back_unless_the_owner_allows_up_to_the_baseline(self):
        (self.repo / "load.py").write_text("def f(s):\n    return s\n")
        git(self.repo, "commit", "-q", "-am", "fix the finding")
        fixed = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                               check=True).stdout.strip()
        (self.repo / "load.py").write_text(PARSE)
        out = self.gate("check", "load.py", "--parent-rev", fixed)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("load.py: validate-external-data 1 where a parent had (a fixed finding came back) 0", out.stdout)
        self.assertEqual(self.gate("check", "load.py", "--parent-rev", fixed, owner=True).returncode, 0)
        self.assertEqual(self.gate("check", "load.py", "--parent-rev", fixed, "--parent-rev", "HEAD~1").returncode, 0)

    def test_write_needs_the_owner(self):
        self.assertEqual(self.gate("write").returncode, 1)

    def test_a_malformed_baseline_says_how_to_restore_it(self):
        (self.repo / BASELINE).write_text('{"run.sh": ["SC2034"]}')
        out = self.gate("check", "run.sh")
        self.assertEqual(out.returncode, 2)
        self.assertIn(f"git checkout HEAD -- {BASELINE}", out.stdout)

    def test_garbled_tool_output_fails_and_names_the_install_command(self):
        fake = self.repo / "fakebin"
        fake.mkdir()
        (fake / "uvx").write_text("#!/bin/sh\necho 'not json'\n")
        (fake / "uvx").chmod(0o755)
        env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
        out = subprocess.run([sys.executable, "-I", str(SCRIPT), "check", "load.py"], cwd=self.repo, env=env,
                             capture_output=True, text=True, check=False)
        self.assertEqual(out.returncode, 2)
        self.assertIn("./scripts/check --install", out.stdout)


if __name__ == "__main__":
    unittest.main()

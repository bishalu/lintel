import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).with_name("lintel_check.py")


def run(cwd, *args):
    return subprocess.run([sys.executable, "-I", str(CHECK), *args], cwd=cwd, capture_output=True, text=True)


class BaselineOnlyShrinks(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "app.py").write_text('A = os.getenv("A", "x")\n')

    def test_new_violation_fails_with_fix_message(self):
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 1)
        self.assertIn("app.py:1:", r.stdout)
        self.assertIn("LNT001", r.stdout)

    def test_baseline_absorbs_existing_then_blocks_new(self):
        self.assertEqual(run(self.dir, ".", "--write-baseline").returncode, 0)
        self.assertEqual(run(self.dir, ".").returncode, 0)
        (self.dir / "app.py").write_text('A = os.getenv("A", "x")\nB = os.getenv("B", "y")\n')
        self.assertEqual(run(self.dir, ".").returncode, 1)

    def test_fixed_violation_forces_prune_and_prune_never_grows(self):
        run(self.dir, ".", "--write-baseline")
        (self.dir / "app.py").write_text("A = 1\n")
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--prune-baseline", r.stdout)
        self.assertEqual(run(self.dir, ".", "--prune-baseline").returncode, 0)
        self.assertEqual(json.loads((self.dir / "lintel-baseline.json").read_text())["counts"], {})
        (self.dir / "app.py").write_text('A = os.getenv("A", "x")\n')
        self.assertEqual(run(self.dir, ".", "--prune-baseline").returncode, 1)
        self.assertEqual(run(self.dir, ".", "--write-baseline").returncode, 2)

    def test_malformed_baseline_fails_with_restore_hint(self):
        (self.dir / "lintel-baseline.json").write_text('{"counts": {"app.py": {"x": "many"}}}')
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 1)
        self.assertIn("restore it from git", r.stderr)

    def test_misspelled_severity_fails_instead_of_disabling_rule(self):
        (self.dir / "lintel.toml").write_text('[severity]\nno-silent-config-fallback = "eror"\n')
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 1)
        self.assertIn("'eror'", r.stderr)

    def test_unparseable_files_are_reported_and_the_rest_still_checked(self):
        (self.dir / "py2.py").write_text('print "hi"\n')
        (self.dir / "nul.py").write_bytes(b"x = 1\x00\n")
        (self.dir / "bom.py").write_bytes(b'\xef\xbb\xbfB = os.getenv("B", "y")\n')
        (self.dir / "regex.py").write_text('import re\nP = re.compile("\\d+")\n')
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("SyntaxWarning", r.stderr)
        self.assertIn("py2.py:1:", r.stdout)
        self.assertIn("nul.py:", r.stdout)
        self.assertIn("LNT000", r.stdout)
        self.assertIn("bom.py:1:", r.stdout)
        self.assertIn("app.py:1:", r.stdout)

    def test_non_ascii_filenames_are_checked(self):
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True)
        (self.dir / "donn\u00e9es.py").write_text('C = os.getenv("C", "z")\n')
        r = run(self.dir, ".")
        self.assertIn("donn\u00e9es.py:1:", r.stdout)

    def test_scoped_run_leaves_the_rest_of_the_baseline_alone(self):
        (self.dir / "sub").mkdir()
        (self.dir / "sub" / "a.py").write_text('A = os.getenv("A", "x")\n')
        self.assertEqual(run(self.dir, ".", "--write-baseline").returncode, 0)
        self.assertEqual(run(self.dir, "sub").returncode, 0, run(self.dir, "sub").stdout)
        self.assertEqual(run(self.dir, "sub", "--prune-baseline").returncode, 2)
        self.assertEqual(len(json.loads((self.dir / "lintel-baseline.json").read_text())["counts"]), 2)

    def test_stats_counts_per_rule(self):
        (self.dir / "py2.py").write_text('print "hi"\n')
        r = run(self.dir, ".", "--stats")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("LNT001 no-silent-config-fallback (error): 1", r.stdout)
        self.assertIn("LNT000 parse-error (error): 1", r.stdout)

    def test_parse_errors_never_enter_the_baseline(self):
        (self.dir / "py2.py").write_text('print "hi"\n')
        r = run(self.dir, ".", "--write-baseline")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("py2.py", (self.dir / "lintel-baseline.json").read_text())
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 1)
        self.assertIn("py2.py:1:", r.stdout)

    def test_extensionless_shell_scripts_are_checked_by_shebang(self):
        (self.dir / "scripts").mkdir()
        (self.dir / "scripts" / "train").write_text("#!/usr/bin/env bash\nPYTHONPATH=. python train.py\n")
        (self.dir / "scripts" / "notes").write_text("PYTHONPATH=. is how we used to run it\n")
        r = run(self.dir, ".")
        self.assertIn("scripts/train:2:", r.stdout)
        self.assertIn("LNT002", r.stdout)
        self.assertNotIn("scripts/notes", r.stdout)

    def test_warn_rules_report_but_do_not_fail(self):
        (self.dir / "app.py").write_text('M = "claude-haiku-5-5"\n')
        r = run(self.dir, ".")
        self.assertEqual(r.returncode, 0)
        self.assertIn("LNT003", r.stdout)

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).with_name("baseline_guard.py")


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class BaselineGuard(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        git(self.dir, "init", "-q", "-b", "main")
        git(self.dir, "config", "user.email", "t@t")
        git(self.dir, "config", "user.name", "t")
        self.write("app.py", "x = 1\n")
        self.write("eslint-suppressions.json", {"a.ts": {"lintel/one-logger": {"count": 2}}})
        self.write("lintel-baseline.json", {"version": 1, "counts": {"app.py": {"no-sys-path-hacks": 3}}})
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "init")

    def write(self, name, content):
        text = json.dumps(content) if isinstance(content, dict) else content
        (self.dir / name).write_text(text)

    def guard(self, cwd=None, **env):
        return subprocess.run([sys.executable, "-I", str(GUARD)], cwd=cwd or self.dir, capture_output=True, text=True,
                              env={**os.environ, **env})

    def commit_config(self):
        self.write("pyproject.toml", '[tool.lintel]\nexclude = ["vendor/**"]\n[tool.lintel.severity]\n'
                   'no-silent-config-fallback = "error"\n[tool.ruff.lint]\nselect = ["E", "F"]\n'
                   '[tool.ruff.lint.per-file-ignores]\n"tests/*" = ["S101"]\n')
        self.write("pyrightconfig.json", {"typeCheckingMode": "strict", "reportUnusedImport": "error"})
        self.write("eslint.config.js", "export default [{ rules: { 'no-console': 'error' } }];\n")
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "config")

    def test_loosening_lint_config_fails_unless_the_owner_allows_it(self):
        self.commit_config()
        loosen = {
            "pyproject.toml": ('exclude = ["vendor/**"]', 'exclude = ["vendor/**", "src/**"]'),
            "pyrightconfig.json": ('"reportUnusedImport": "error"', '"reportUnusedImport": "none"'),
            "eslint.config.js": ("'no-console': 'error'", "'no-console': 'off'"),
        }
        for name, (old, new) in loosen.items():
            original = (self.dir / name).read_text()
            (self.dir / name).write_text(original.replace(old, new))
            r = self.guard()
            self.assertEqual(r.returncode, 1, name)
            self.assertIn(name, r.stdout)
            self.assertIn("LINTEL_LOOSEN=1", r.stdout)
            self.assertEqual(self.guard(LINTEL_LOOSEN="1").returncode, 0, name)
            (self.dir / name).write_text(original)

    def test_loosening_severity_and_ruff_ignores_fails(self):
        self.commit_config()
        text = (self.dir / "pyproject.toml").read_text()
        for old, new in (('fallback = "error"', 'fallback = "warn"'), ('["S101"]', '["S101", "E501"]'),
                         ('select = ["E", "F"]', 'select = ["E"]')):
            (self.dir / "pyproject.toml").write_text(text.replace(old, new))
            r = self.guard()
            self.assertEqual(r.returncode, 1, new)
            self.assertNotIn("lowered 2", r.stdout)
        (self.dir / "pyproject.toml").write_text(text)

    def test_tightening_lint_config_passes(self):
        self.commit_config()
        text = (self.dir / "pyproject.toml").read_text()
        (self.dir / "pyproject.toml").write_text(text.replace('exclude = ["vendor/**"]', 'exclude = []')
                                                 .replace('select = ["E", "F"]', 'select = ["E", "F", "B"]'))
        self.assertEqual(self.guard().returncode, 0, self.guard().stdout)

    def test_unchanged_and_shrinking_pass(self):
        self.assertEqual(self.guard().returncode, 0)
        self.write("eslint-suppressions.json", {"a.ts": {"lintel/one-logger": {"count": 1}}})
        self.assertEqual(self.guard().returncode, 0, self.guard().stdout)

    def test_eslint_suppressions_growth_fails(self):
        self.write("eslint-suppressions.json", {"a.ts": {"lintel/one-logger": {"count": 2}}, "b.ts": {"no-empty": {"count": 1}}})
        r = self.guard()
        self.assertEqual(r.returncode, 1)
        self.assertIn("b.ts", r.stdout)

    def test_lintel_baseline_growth_fails(self):
        self.write("lintel-baseline.json", {"version": 1, "counts": {"app.py": {"no-sys-path-hacks": 4}}})
        self.assertEqual(self.guard().returncode, 1)

    def test_new_suppression_comment_fails_but_moved_one_passes(self):
        self.write("app.py", "x = 1\nimport os  # noqa: F401\n")
        git(self.dir, "add", "app.py")
        r = self.guard()
        self.assertEqual(r.returncode, 1)
        self.assertIn("app.py", r.stdout)
        git(self.dir, "commit", "-q", "--no-verify", "-m", "seed")
        self.write("app.py", "import os  # noqa: F401\nx = 1\n")
        self.assertEqual(self.guard().returncode, 0, self.guard().stdout)

    def fresh_repo(self):
        fresh = Path(tempfile.mkdtemp())
        git(fresh, "init", "-q", "-b", "main")
        git(fresh, "config", "user.email", "t@t")
        git(fresh, "config", "user.name", "t")
        (fresh / "app.py").write_text("x = 1\n")
        git(fresh, "add", "-A")
        git(fresh, "commit", "-q", "-m", "init")
        (fresh / "app.py").write_text("import os  # noqa: F401\nx = 1\n")
        (fresh / "lintel-baseline.json").write_text(json.dumps({"version": 1, "counts": {"app.py": {"x": 1}}}))
        (fresh / "eslint-suppressions.json").write_text(json.dumps({"b.ts": {"no-console": {"count": 40}}}))
        return fresh

    def test_adoption_commit_may_create_baselines_and_noqa_with_opt_in(self):
        r = self.guard(cwd=self.fresh_repo(), LINTEL_ADOPT="1")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_creating_a_baseline_without_opt_in_fails(self):
        r = self.guard(cwd=self.fresh_repo())
        self.assertEqual(r.returncode, 1)
        self.assertIn("LINTEL_ADOPT=1", r.stdout)
        self.assertIn("app.py: 1 new suppression comment(s)", r.stdout)

    def test_deleting_a_baseline_fails(self):
        (self.dir / "lintel-baseline.json").unlink()
        r = self.guard()
        self.assertEqual(r.returncode, 1)
        self.assertIn("lintel-baseline.json: deleted", r.stdout)

    def test_suppression_words_in_docs_are_not_suppressions(self):
        self.write("NOTES.md", "Never add `# noqa` or `eslint-disable` to new code.\n")
        git(self.dir, "add", "NOTES.md")
        self.assertEqual(self.guard().returncode, 0, self.guard().stdout)

    def test_run_from_subdirectory_compares_the_same_file(self):
        sub = self.dir / "svc"
        sub.mkdir()
        (sub / "lintel-baseline.json").write_text(json.dumps({"version": 1, "counts": {"a.py": {"x": 1}}}))
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "svc")
        (sub / "lintel-baseline.json").write_text(json.dumps({"version": 1, "counts": {"a.py": {"x": 9}}}))
        self.assertEqual(self.guard(cwd=sub).returncode, 1)

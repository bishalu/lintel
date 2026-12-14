"""judged.py as the gate engine runs it: which paths each judged commit carries, and that git errors fail closed."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("judged.py")


class Judged(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_AUTHOR_NAME": "t",
                    "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        self.git("init", "-q", "-b", "main")
        self.write("app.py", "x = 1\n")
        self.write("scripts/gate/x.py", "g = 1\n")
        self.commit("init")

    def git(self, *args, check=True):
        run = subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, env=self.env)
        if check and run.returncode:
            raise AssertionError(run.stderr)
        return run.stdout.strip()

    def write(self, name, text):
        (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / name).write_text(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def judged(self, ref, tip, *specs):
        run = subprocess.run([sys.executable, "-I", str(SCRIPT), ref, tip, *specs], cwd=self.dir, capture_output=True,
                             text=True, env=self.env)
        return run

    def names(self, ref, tip, *specs):
        run = self.judged(ref, tip, *specs)
        self.assertEqual(run.returncode, 0, run.stderr)
        return [set(self.git("diff", "--name-only", c, tip).split()) for c in run.stdout.split()]

    def spec(self, commit):
        return self.git("rev-list", "--parents", "-n1", commit)

    def test_a_plain_commit_is_judged_on_every_path_it_changed(self):
        base = self.git("rev-parse", "HEAD")
        self.write("app.py", "x = 2\n")
        tip = self.commit("edit")
        self.assertEqual(self.names(base, tip, self.spec(tip)), [{"app.py"}])

    def test_a_merge_that_keeps_a_stale_copy_over_mains_change_is_judged_on_it(self):
        self.git("checkout", "-q", "-b", "stale")
        self.write("stale.py", "s = 1\n")
        self.commit("stale")
        self.git("checkout", "-q", "main")
        self.write("scripts/gate/x.py", "g = 2\n")
        main = self.commit("owner edit")
        self.git("merge", "-q", "--no-ff", "--no-commit", "stale")
        self.git("checkout", "stale", "--", "scripts/gate/x.py")
        tip = self.commit("merge keeping the stale copy")
        self.assertIn("scripts/gate/x.py", set().union(*self.names(main, tip, self.spec(tip))))

    def test_a_clean_merge_of_main_is_judged_on_nothing(self):
        self.git("checkout", "-q", "-b", "feature")
        self.write("f.py", "f = 1\n")
        feature = self.commit("feature")
        self.git("checkout", "-q", "main")
        self.write("scripts/gate/x.py", "g = 2\n")
        self.commit("owner edit")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "--no-ff", "--no-edit", "main")
        tip = self.git("rev-parse", "HEAD")
        self.assertEqual(self.names(feature, tip, self.spec(tip)), [set()])

    def test_a_merge_that_deletes_a_gate_file_through_unrelated_history_is_judged(self):
        main = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--orphan", "orphan")
        self.git("rm", "-q", "-r", "--cached", ".")
        self.write("only.py", "o = 1\n")
        self.git("add", "only.py")
        self.git("commit", "-q", "-m", "root")
        self.git("checkout", "-q", "-f", "main")
        self.git("merge", "-q", "--no-commit", "--allow-unrelated-histories", "orphan")
        self.git("rm", "-q", "scripts/gate/x.py")
        tip = self.commit("merge, deleting the gate file")
        self.assertIn("scripts/gate/x.py", set().union(*self.names(main, tip, self.spec(tip))))

    def test_a_directory_put_where_main_changed_a_gate_file_is_judged(self):
        self.git("checkout", "-q", "-b", "feature")
        self.git("rm", "-q", "scripts/gate/x.py")
        self.write("scripts/gate/x.py/notes.md", "a directory\n")
        feature = self.commit("a directory in its place")
        self.git("checkout", "-q", "main")
        self.write("scripts/gate/x.py", "g = 2\n")
        self.commit("owner edit")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "--no-ff", "--no-commit", "main", check=False)
        for aside in (self.dir / "scripts" / "gate").glob("x.py~*"):
            aside.unlink()
        tip = self.commit("merge, keeping the directory")
        self.assertIn("scripts/gate/x.py", set().union(*self.names(feature, tip, self.spec(tip))))

    def test_an_octopus_is_judged_against_each_parent_that_changed_a_path(self):
        base = self.git("rev-parse", "HEAD")
        for branch, text in (("one", "g = 2\n"), ("two", "g = 3\n")):
            self.git("checkout", "-q", "-b", branch, base)
            self.write("scripts/gate/x.py", text)
            self.commit(branch)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-commit", "one", "two", check=False)
        self.write("scripts/gate/x.py", "g = 4\n")
        tip = self.commit("octopus with a new resolution")
        judged = self.names(base, tip, self.spec(tip))
        self.assertEqual(len(judged), 2)
        self.assertTrue(all("scripts/gate/x.py" in names for names in judged))

    def test_an_unknown_parent_fails_closed_with_nothing_on_stdout(self):
        tip = self.git("rev-parse", "HEAD")
        run = self.judged(tip, tip, f"{tip} {'f' * 40} {tip}")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertIn("judged:", run.stderr)


if __name__ == "__main__":
    unittest.main()

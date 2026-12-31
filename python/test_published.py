"""published.py against throwaway lintel origins: only a v* tag the origin lists makes a commit a release, and an origin
that cannot be read is its own answer."""

import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import published


class Published(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.origin = self.tmp / "origin"
        self.origin.mkdir()
        self.git("init", "-q")
        self.pin = self.commit()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.origin, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("commit", "-q", "--allow-empty", "-m", "a commit")
        return self.git("rev-parse", "HEAD")

    def ask(self, url=None, pin=None):
        """published.py's exit code and what it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = published.main([str(url or self.origin), pin or self.pin])
        return code, out.getvalue()

    def test_an_annotated_tag_is_a_release(self):
        self.git("tag", "-a", "v0.4.0", "-m", "v0.4.0")
        self.commit()
        self.assertEqual(self.ask(), (0, ""))

    def test_a_lightweight_tag_is_a_release(self):
        self.git("tag", "v0.4.0")
        self.commit()
        self.assertEqual(self.ask(), (0, ""))

    def test_a_commit_no_version_tag_names_is_not_a_release(self):
        self.git("tag", "nightly")
        self.git("tag", "x/v0.4.0")
        self.git("tag", "v0.4.0/x")
        self.git("branch", "v0.4.0")
        for tag in ("v1", "v0.4", "v0.4.0-rc.1", "v0.4.0.1", "version-1.2.3", "v0.4.x"):
            self.git("tag", tag)
        code, out = self.ask()
        self.assertEqual(code, 1)
        self.assertIn("not a published lintel release", out)

    def test_a_relative_url_is_refused_though_a_clone_beside_the_repo_would_answer(self):
        self.git("tag", "v0.4.0")
        for url in ("../origin", "./origin", "origin", "sub/../../origin"):
            with self.subTest(url), contextlib.chdir(self.tmp / "origin"):
                code, out = self.ask(url=url)
                self.assertEqual(code, 1)
                self.assertIn("is relative", out)
                self.assertIn("full URL", out)

    def test_full_urls_are_asked(self):
        for url in ("https://example.invalid/x/lintel", "ssh://git@example.invalid/x/lintel",
                    "git@example.invalid:x/lintel.git", "example.invalid:x/lintel", "file:///nonexistent/lintel"):
            with self.subTest(url), mock.patch.object(published.subprocess, "run", side_effect=OSError("asked")) as run:
                self.assertEqual(self.ask(url=url)[0], 2)
                self.assertIn(url, run.call_args.args[0])

    def test_an_origin_that_is_not_there_could_not_be_checked(self):
        code, out = self.ask(url=self.tmp / "gone")
        self.assertEqual(code, 2)
        self.assertIn("Could not read the tags", out)

    def test_an_origin_that_does_not_answer_in_time_could_not_be_checked(self):
        fakes = self.tmp / "fakes"
        fakes.mkdir()
        (fakes / "git").write_text("#!/bin/sh\nexec sleep 30\n")
        (fakes / "git").chmod(0o755)
        with mock.patch.dict(os.environ, PATH=f"{fakes}:{os.environ['PATH']}"), \
                mock.patch.object(published, "TIMEOUT_S", 0.2):
            code, out = self.ask()
        self.assertEqual(code, 2)
        self.assertIn("no answer in 0.2 seconds", out)

    def test_a_machine_without_git_could_not_check(self):
        with mock.patch.dict(os.environ, PATH=str(self.tmp)):
            self.assertEqual(self.ask()[0], 2)

    def test_a_url_that_looks_like_an_option_is_not_run_as_one(self):
        ran = self.tmp / "ran"
        self.assertEqual(self.ask(url=f"--upload-pack=touch {ran}")[0], 1)  # refused before git sees it: not a full URL
        self.assertEqual(self.ask(url=f"--upload-pack=touch {ran};:x")[0], 1)
        self.assertFalse(ran.exists())


if __name__ == "__main__":
    unittest.main()

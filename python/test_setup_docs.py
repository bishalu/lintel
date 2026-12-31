"""The setup in docs/gate.md, run as it is written: a reader who pastes it gets a gate that passes good code and refuses
bad code. Only the lintel URL and its tag are replaced, by the fixture's."""

import re
import subprocess
import textwrap
import unittest

from gate_fixture import LINTEL, GateFixture

URL = "https://github.com/bishalu/lintel"


def commands():
    """The shell blocks of the setup section, in order."""
    page = (LINTEL / "docs" / "gate.md").read_text()
    section = page.split("\n## Set up a project\n", 1)[1].split("\n## ", 1)[0]
    # GitHub's copy button drops a list item's indent too
    return [textwrap.dedent(block) for block in re.findall(r"^ *```sh\n(.*?)^ *```$", section, re.M | re.S)]


class SetupDocs(GateFixture):
    def paste(self, block, **env):
        block, urls = re.subn(re.escape(URL), str(self.lintel), block)
        block, tags = re.subn(r"\bv\d+\.\d+\.\d+\b", "v0.3.0", block)
        run = subprocess.run(["bash", "-e", "-c", block], cwd=self.project, capture_output=True, text=True, input="",
                             env={**self.env, **env})
        self.assertEqual(run.returncode, 0, f"{block}\n{run.stdout}{run.stderr}")
        return urls, tags

    def test_the_setup_works_as_written(self):
        self.project = self.tmp / "project"
        self.project.mkdir()
        remote = self.tmp / "project.git"
        self.git("init", "-q", "--bare", str(remote), cwd=self.tmp)
        self.git("init", "-q", cwd=self.project)
        self.git("remote", "add", "origin", str(remote), cwd=self.project)
        self.write("app.py", "x = 1\n", cwd=self.project)
        self.git("add", "-A", cwd=self.project)
        self.git("commit", "-q", "-m", "before lintel", cwd=self.project)
        self.git("push", "-q", "-u", "origin", "HEAD", cwd=self.project)

        add, files, install, push = commands()
        self.assertEqual(self.paste(add), (1, 1), "the first block adds lintel at a release")
        self.paste(files)
        self.paste(install, PATH=f"{self.fake_uvx()}:{self.env['PATH']}")
        self.paste(push)

        self.write("b.py", "y = 2\n", cwd=self.project)
        self.assertAccepted(self.commit("good code", cwd=self.project), "All checks passed")
        self.assertAccepted(self.run_git("push", "-q", cwd=self.project))
        self.write("stop.sh", "pkill -f worker\n", cwd=self.project)
        self.assertRefused(self.commit("bad shell", cwd=self.project), "anchored-process-match",
                           "See .lint-config/docs/gate.md")
        self.git("rm", "-q", "-f", "stop.sh", cwd=self.project)
        self.write("c.py", 'import json\n\nD = json.loads("x")\n', cwd=self.project)
        self.assertRefused(self.commit("bad Python", cwd=self.project), "validate-external-data")


if __name__ == "__main__":
    unittest.main()

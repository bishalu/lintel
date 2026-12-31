"""The fixture the end-to-end gate tests share: a fixture lintel (built from this checkout) pinned by a fixture repo
through the stub, driven by the real hooks, with its own bare remote, HOME and git config.

settings.py has the switches: the bash the gate's scripts run under, and whether a missing tool is a failure."""

import functools
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import settings

LINTEL = Path(__file__).resolve().parents[1]
SHIPPED = ("gate", "claude", "python", "rules", "package.json")
# A made-up AWS key pair for gitleaks to find, joined at runtime from short pieces so no scanner flags this source file.
KEY_ID = "".join(("AKIAZ", "7QF3L", "HXN2B", "P4K6M"))
SECRET_KEY = "".join(("q8Vt3", "nR2xL", "9pK4m", "W7sZ1", "yB6cJ", "0hF5d", "G3aE8", "uT2iO"))
SECRET = f"aws_access_key_id = {KEY_ID}\naws_secret_access_key = {SECRET_KEY}\n"
FAKE_GITLEAKS = '#!/bin/sh\n[ "$1" = version ] && { echo 8.30.1; exit 0; }\nexit 0\n'
CONFIG = '[gate]\nruff = false\ndoc_check = "changed"\n'
ZERO = "0" * 40


def git(cwd, *args, env=None, check=True):
    run = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)
    if check and run.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {run.stdout}{run.stderr}")
    return run.stdout.strip()


def missing_tool(case, what):
    """Skip case because a tool is missing, or fail it where the run says every tool must be there."""
    if settings.REQUIRE_TOOLS:
        raise AssertionError(f"{what}, and LINTEL_TESTS_REQUIRE_TOOLS=1 makes that a failure")
    case.skipTest(what)


def pinned_gitleaks():
    found = shutil.which("gitleaks")
    if found and subprocess.run([found, "version"], capture_output=True, text=True).stdout.strip() == "8.30.1":
        return found
    return None


REAL_GITLEAKS = pinned_gitleaks()


def gate_bash():
    found = shutil.which(settings.BASH)
    if not found:  # a dangling link in the fixture's bin would quietly fall through to another bash on PATH
        raise AssertionError(f"the bash to run the gate under is missing: {settings.BASH} (LINTEL_TESTS_BASH names one)")
    return str(Path(found).absolute())


@functools.cache
def uv_cache():
    """uv's real cache: the fixtures change HOME, and the gate runs its pinned tools from the cache only."""
    run = subprocess.run(["uv", "cache", "dir"], capture_output=True, text=True, check=True)
    return run.stdout.strip()


class GateFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One fixture lintel release, built from this checkout and cloned by each test."""
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.template = Path(tmp.name) / "lintel"
        cls.template.mkdir()
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        for name in SHIPPED:
            src = LINTEL / name
            if src.is_dir():
                shutil.copytree(src, cls.template / name, ignore=shutil.ignore_patterns("__pycache__", "test_*", "gate_fixture.py"))
            else:
                shutil.copy2(src, cls.template / name)
        git(cls.template, "init", "-q", env=env)
        git(cls.template, "add", "-A", env=env)
        git(cls.template, "commit", "-q", "-m", "v0.3.0", env=env)
        git(cls.template, "tag", "-a", "v0.3.0", "-m", "v0.3.0", env=env)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        if REAL_GITLEAKS:
            (self.bin / "gitleaks").symlink_to(REAL_GITLEAKS)
        else:
            (self.bin / "gitleaks").write_text(FAKE_GITLEAKS)
            (self.bin / "gitleaks").chmod(0o755)
        (self.bin / "bash").symlink_to(gate_bash())
        self.env = {k: v for k, v in os.environ.items()
                    if k != "LINTEL_OWNER" and not k.startswith(("GIT_", "PRE_COMMIT_"))}
        self.env.update(PATH=f"{self.bin}:{os.environ['PATH']}", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1",
                        HOME=str(self.tmp), UV_CACHE_DIR=uv_cache(), GIT_CONFIG_GLOBAL=str(self.tmp / "gitconfig"))
        (self.tmp / "gitconfig").write_text("[protocol \"file\"]\n\tallow = always\n[init]\n\tdefaultBranch = main\n")
        self.lintel = self.tmp / "lintel"
        git(self.tmp, "clone", "-q", str(self.template), str(self.lintel), env=self.env)
        self.v1 = git(self.lintel, "rev-parse", "HEAD", env=self.env)
        self.dir = self.tmp / "repo"
        self.remote = self.tmp / "remote.git"
        git(self.tmp, "init", "-q", "--bare", str(self.remote), env=self.env)
        self.make_repo(self.dir)

    # fixtures

    def release(self, tag, edit=None):
        """A new fixture lintel release: the last one, optionally edited, committed and tagged."""
        if edit:
            edit(self.lintel)
        git(self.lintel, "add", "-A", env=self.env)
        git(self.lintel, "commit", "-q", "--allow-empty", "-m", tag, env=self.env)
        git(self.lintel, "tag", "-a", tag, "-m", tag, env=self.env)
        return git(self.lintel, "rev-parse", "HEAD", env=self.env)

    def make_repo(self, path, config=CONFIG):
        path.mkdir()
        self.git("init", "-q", cwd=path)
        self.git("remote", "add", "origin", str(self.remote), cwd=path)
        self.git("submodule", "add", "-q", str(self.lintel), ".lint-config", cwd=path)
        self.git("-C", ".lint-config", "checkout", "-q", self.v1, cwd=path)
        (path / "scripts").mkdir()
        shutil.copy2(self.lintel / "gate" / "stub-check", path / "scripts" / "check")
        (path / ".claude" / "hooks").mkdir(parents=True)
        shutil.copy2(self.lintel / "claude" / "guard_bash.py", path / ".claude" / "hooks" / "guard_bash.py")
        (path / "sgconfig.yml").write_text("ruleDirs:\n  - .lint-config/rules\nlanguageGlobs:\n  bash: [check]\n")
        (path / "lintel.toml").write_text(config)
        (path / "AGENTS.md").write_text("# AGENTS.md\n\nSee [docs](docs/a.md).\n")
        (path / "docs").mkdir()
        (path / "docs" / "a.md").write_text("# A\n")
        (path / "app.py").write_text("x = 1\n")
        self.git("add", "-A", cwd=path)
        self.git("commit", "-q", "--no-verify", "-m", "adopt the lintel gate", cwd=path)
        self.install_hooks(path)

    def install_hooks(self, path):
        hooks = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "hooks", cwd=path))
        hooks.mkdir(exist_ok=True)
        for hook in ("pre-commit", "pre-push"):
            shutil.copy2(path / ".lint-config" / "gate" / "hooks" / hook, hooks / hook)

    def git(self, *args, cwd=None, check=True, **env):
        return git(cwd or self.dir, *args, env={**self.env, **env}, check=check)

    def run_git(self, *args, cwd=None, **env):
        return subprocess.run(["git", *args], cwd=cwd or self.dir, capture_output=True, text=True,
                              env={**self.env, **env})

    def write(self, name, text, cwd=None):
        path = (cwd or self.dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message="change", *paths, cwd=None, **env):
        self.git("add", "-A", *paths, cwd=cwd)
        return self.run_git("commit", "-q", "-m", message, cwd=cwd, **env)

    def check(self, *args, cwd=None, stdin=None, **env):
        # never the caller's stdin: --pre-push reads refs from it, and would wait there for ever
        return subprocess.run([str((cwd or self.dir) / "scripts" / "check"), *args], cwd=cwd or self.dir,
                              capture_output=True, text=True, input=stdin or "", env={**self.env, **env})

    def assertRefused(self, result, *texts):
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, out)
        for text in texts:
            self.assertIn(text, out)

    def assertAccepted(self, result, *texts):
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        for text in texts:
            self.assertIn(text, out)

    def bump(self, edit=None, tag="v0.3.1", revendor=True):
        """Bump the fixture repo's pin to a new release; returns the release's commit."""
        new = self.release(tag, edit)
        self.git("-C", ".lint-config", "fetch", "-q", "origin")
        self.git("-C", ".lint-config", "checkout", "-q", new)
        if revendor:
            shutil.copy2(self.dir / ".lint-config" / "claude" / "guard_bash.py",
                         self.dir / ".claude" / "hooks" / "guard_bash.py")
        return new

    def fake_uvx(self):
        fakes = self.tmp / "fakes"
        fakes.mkdir(exist_ok=True)
        (fakes / "uvx").write_text("#!/bin/sh\necho fake\n")
        (fakes / "uvx").chmod(0o755)
        return fakes

    def push(self, *args, cwd=None, **env):
        return self.run_git("push", "-q", "origin", *args, cwd=cwd, **env)

    def publish(self):
        """The first push: adopting the gate is itself an owner change."""
        self.assertAccepted(self.push("main", LINTEL_OWNER="1"))

    def install_gitleaks(self):
        """gitleaks where --install puts it, for the hook's ungated path, which has no pin to read a version from."""
        tools = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "lintel-tools"
        (tools / "gitleaks-8.30.1").mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.bin / "gitleaks", tools / "gitleaks-8.30.1" / "gitleaks")
        return tools


class Published(GateFixture):
    """A repo whose gate files are already on the remote, so a push carries only what the test commits."""

    def setUp(self):
        super().setUp()
        self.git("push", "-q", "--no-verify", "origin", "main")

    def stage(self, name, text):
        self.write(name, text)
        self.git("add", "--", name)

    def stage_secret(self, name="settings.env"):
        self.stage(name, f"AWS_ACCESS_KEY_ID={KEY_ID}\n")

    def commit_staged(self, *paths, **env):
        return self.run_git("commit", "-q", "-m", "a change", *(("--", *paths) if paths else ()), **env)

    def commit_unchecked(self):
        self.git("commit", "-q", "--no-verify", "-m", "a commit the hooks never saw")

    def branch_with(self, branch, name, text="x\n"):
        """A new branch from main with one commit the hooks never saw."""
        self.git("checkout", "-q", "-b", branch, "main")
        self.stage(name, text)
        self.commit_unchecked()

    def assertFound(self, result, *texts):
        """Refused for the secret, without printing it."""
        self.assertRefused(result, *texts)
        self.assertNotIn(KEY_ID, result.stdout + result.stderr)

    def fake_gitleaks(self, version, status=0, say=""):
        """A gitleaks first on PATH that reports version, and scans by printing say and exiting with status."""
        fakes = self.tmp / "fake-gitleaks"
        fakes.mkdir()
        (fakes / "gitleaks").write_text(f'#!/bin/sh\n[ "$1" = version ] && {{ echo {version}; exit 0; }}\n'
                                        f'echo "{say}"\nexit {status}\n')
        (fakes / "gitleaks").chmod(0o755)
        return {"PATH": f"{fakes}:{self.env['PATH']}"}

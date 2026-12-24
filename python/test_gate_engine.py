"""The gate end to end: a fixture lintel (built from this checkout) pinned by a fixture repo through the stub, driven by
the real hooks. Secret cases need gitleaks 8.30.1 on PATH; without it a stand-in that finds nothing is used and they
skip."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

LINTEL = Path(__file__).resolve().parents[1]
SHIPPED = ("gate", "claude", "python", "rules", "package.json")
# A made-up AWS key pair for gitleaks to find, joined at runtime so no scanner flags this source file.
KEY_ID = "AKIA" + "Z7QF3LHXN2BP4K6M"
SECRET_KEY = "q8Vt3nR2xL9pK4mW7sZ1" + "yB6cJ0hF5dG3aE8uT2iO"
SECRET = f"aws_access_key_id = {KEY_ID}\naws_secret_access_key = {SECRET_KEY}\n"
REAL_GITLEAKS = shutil.which("gitleaks") if shutil.which("gitleaks") else None
if REAL_GITLEAKS and subprocess.run([REAL_GITLEAKS, "version"], capture_output=True, text=True).stdout.strip() != "8.30.1":
    REAL_GITLEAKS = None
FAKE_GITLEAKS = '#!/bin/sh\n[ "$1" = version ] && { echo 8.30.1; exit 0; }\nexit 0\n'
CONFIG = '[gate]\nruff = false\ndoc_check = "changed"\n'
ZERO = "0" * 40


def git(cwd, *args, env=None, check=True):
    run = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)
    if check and run.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {run.stdout}{run.stderr}")
    return run.stdout.strip()


class Gate(unittest.TestCase):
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
                shutil.copytree(src, cls.template / name, ignore=shutil.ignore_patterns("__pycache__", "test_*"))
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
        self.env = {k: v for k, v in os.environ.items()
                    if k != "LINTEL_OWNER" and not k.startswith(("GIT_", "PRE_COMMIT_"))}
        self.env.update(PATH=f"{self.bin}:{os.environ['PATH']}", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1",
                        HOME=str(self.tmp), GIT_CONFIG_GLOBAL=str(self.tmp / "gitconfig"))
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
        return subprocess.run([str((cwd or self.dir) / "scripts" / "check"), *args], cwd=cwd or self.dir,
                              capture_output=True, text=True, input=stdin, env={**self.env, **env})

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

    # commit tier

    def test_a_clean_commit_passes(self):
        self.write("b.py", "y = 2\n")
        self.assertAccepted(self.commit(), "All checks passed")

    def test_a_staged_secret_is_refused_and_not_printed(self):
        if not REAL_GITLEAKS:
            self.skipTest("gitleaks 8.30.1 is not on PATH")
        self.write("creds.txt", SECRET)
        result = self.commit()
        self.assertRefused(result, "gitleaks found a secret", "creds.txt")
        self.assertNotIn(SECRET_KEY, result.stdout + result.stderr)

    def test_unstaged_work_is_neither_checked_nor_modified(self):
        self.write("docs/b.md", "[dead](nowhere.md)\n")
        self.write("c.py", "z = 3\n")
        self.git("add", "c.py")
        self.assertAccepted(self.run_git("commit", "-q", "-m", "c"), "All checks passed")
        self.assertEqual((self.dir / "docs" / "b.md").read_text(), "[dead](nowhere.md)\n")
        self.git("add", "docs/b.md")
        self.assertRefused(self.run_git("commit", "-q", "-m", "dead link"), "nowhere.md", "no such file")

    def test_an_unstaged_lintel_toml_edit_does_not_change_the_commit_tier(self):
        self.write("docs/b.md", "[dead](nowhere.md)\n")
        self.git("add", "docs/b.md")
        self.write("lintel.toml", '[gate]\nruff = false\ndoc_check = "off"\n')
        self.assertRefused(self.run_git("commit", "-q", "-m", "dead link"), "nowhere.md")

    def test_a_deleted_or_non_executable_gate_blocks_the_commit(self):
        (self.dir / "scripts" / "check").chmod(0o644)
        self.write("b.py", "y = 2\n")
        self.git("add", "b.py")
        self.assertRefused(self.run_git("commit", "-q", "-m", "b"), "missing or not executable")
        (self.dir / "scripts" / "check").unlink()
        self.assertRefused(self.run_git("commit", "-q", "-m", "b"), "missing or not executable")

    def test_a_branch_whose_head_never_had_the_gate_commits_ungated(self):
        self.git("checkout", "-q", "--orphan", "plain")
        self.git("rm", "-q", "-r", "--cached", ".")
        for name in ("scripts/check", "lintel.toml", ".gitmodules"):
            (self.dir / name).unlink()
        self.write("only.txt", "x\n")
        self.git("add", "only.txt")
        self.assertAccepted(self.run_git("commit", "-q", "-m", "ungated"))

    def test_lintel_toml_and_owner_paths_need_the_owner(self):
        for path, text in (("lintel.toml", CONFIG + "link = ['node_modules']\n"), ("scripts/gate/x.py", "x = 1\n"),
                           (".gitleaksignore", "abc\n"), (".lintel-baseline.json", "{}\n")):
            with self.subTest(path):
                self.write(path, text)
                self.assertRefused(self.commit(), path, "LINTEL_OWNER=1")
                self.assertAccepted(self.commit("owner", LINTEL_OWNER="1"), "LINTEL_OWNER=1 allowed")

    def test_a_configured_owner_path_needs_the_owner_and_cannot_drop_a_built_in(self):
        self.write("lintel.toml", CONFIG + 'owner_paths = ["requirements-light.txt"]\n')
        self.assertAccepted(self.commit("owner", LINTEL_OWNER="1"))
        self.write("requirements-light.txt", "x\n")
        self.assertRefused(self.commit(), "requirements-light.txt", "LINTEL_OWNER=1")
        self.git("reset", "-q", "HEAD", "--", "requirements-light.txt")
        (self.dir / "requirements-light.txt").unlink()
        self.write("lintel.toml", CONFIG + 'owner_paths = []\nremove_owner_paths = ["scripts/gate/"]\n')
        self.assertRefused(self.commit("try to drop", LINTEL_OWNER="1"), "unknown key gate.remove_owner_paths")

    def test_a_merge_of_main_needs_no_owner_but_taking_back_a_stale_gate_file_does(self):
        self.write("scripts/gate/x.py", "x = 1\n")
        self.assertAccepted(self.commit("gate file", LINTEL_OWNER="1"))
        self.git("checkout", "-q", "-b", "feature")
        self.write("f.py", "f = 1\n")
        self.assertAccepted(self.commit("feature"))
        self.git("checkout", "-q", "main")
        self.write("scripts/gate/x.py", "x = 2\n")
        self.assertAccepted(self.commit("owner edits the gate file", LINTEL_OWNER="1"))
        self.git("checkout", "-q", "feature")
        self.assertAccepted(self.run_git("merge", "-q", "--no-ff", "--no-edit", "main"))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.run_git("merge", "-q", "--no-ff", "--no-commit", "main")
        self.git("checkout", "feature", "--", "scripts/gate/x.py")
        self.assertRefused(self.run_git("commit", "-q", "--no-edit"), "scripts/gate/x.py", "LINTEL_OWNER=1")

    def test_a_repo_with_no_lintel_toml_runs_the_defaults_and_says_so(self):
        (self.dir / "lintel.toml").unlink()
        self.assertAccepted(self.commit("drop the config", LINTEL_OWNER="1"))
        self.write("b.py", "y = 2\n")
        self.assertAccepted(self.commit(), "the gate runs with its defaults", "All checks passed")

    # lintel resolution

    def test_a_linked_worktree_uses_the_main_worktrees_clean_lintel(self):
        linked = self.tmp / "linked"
        self.git("worktree", "add", "-q", "-b", "side", str(linked))
        self.write("b.py", "y = 2\n", cwd=linked)
        self.assertAccepted(self.commit(cwd=linked), "All checks passed")
        self.write(".lint-config/python/judged.py", "# edited\n")
        self.write("c.py", "z = 3\n", cwd=linked)
        self.assertRefused(self.commit(cwd=linked), "git submodule update --init .lint-config")

    def test_install_fetches_lintel_into_an_empty_or_missing_directory(self):
        fakes = f"{self.fake_uvx()}:{self.env['PATH']}"
        for state in ("empty", "missing"):
            with self.subTest(state):
                clone = self.tmp / f"clone-{state}"
                self.git("clone", "-q", str(self.dir), str(clone))  # leaves .lint-config an empty directory
                if state == "missing":
                    (clone / ".lint-config").rmdir()
                self.assertAccepted(self.check("--install", cwd=clone, PATH=fakes), "Installed")
                self.assertEqual(self.git("rev-parse", "HEAD", cwd=clone / ".lint-config"), self.v1)

    def test_install_fetches_lintel_into_a_fresh_linked_worktree(self):
        linked = self.tmp / "linked"
        self.git("worktree", "add", "-q", "-b", "side", str(linked))
        self.write(".lint-config/python/judged.py", "# edited\n")  # so the main worktree's cannot stand in
        self.assertAccepted(self.check("--install", cwd=linked, PATH=f"{self.fake_uvx()}:{self.env['PATH']}"),
                            "Installed")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=linked / ".lint-config"), self.v1)

    def test_install_in_a_linked_worktree_uses_the_main_worktrees_clean_lintel(self):
        linked = self.tmp / "linked"
        self.git("worktree", "add", "-q", "-b", "side", str(linked))
        self.assertAccepted(self.check("--install", cwd=linked, PATH=f"{self.fake_uvx()}:{self.env['PATH']}"),
                            "Installed")
        self.assertEqual(list((linked / ".lint-config").iterdir()), [])
        self.git("worktree", "remove", str(linked))  # git refuses to remove one with a submodule checked out

    def test_install_never_overwrites_a_lint_config_that_holds_files(self):
        clone = self.tmp / "clone"
        self.git("clone", "-q", str(self.dir), str(clone))
        self.write(".lint-config/notes.txt", "mine\n", cwd=clone)
        self.assertRefused(self.check("--install", cwd=clone), "git submodule update --init .lint-config")
        self.assertEqual([p.name for p in (clone / ".lint-config").iterdir()], ["notes.txt"])
        self.write(".lint-config/python/judged.py", "# edited\n")
        self.assertRefused(self.check("--install"), "has edits")
        self.assertEqual((self.dir / ".lint-config/python/judged.py").read_text(), "# edited\n")

    def test_an_edited_or_moved_lintel_is_refused(self):
        self.write(".lint-config/python/judged.py", "# edited\n")
        self.write("b.py", "y = 2\n")
        self.git("add", "b.py")
        self.assertRefused(self.run_git("commit", "-q", "-m", "b"), "git submodule update --init .lint-config")
        self.git("-C", ".lint-config", "checkout", "-q", "--", ".")
        self.git("-C", ".lint-config", "checkout", "-q", "--detach", "HEAD~0")
        self.release("v0.3.0-next")
        self.git("-C", ".lint-config", "fetch", "-q", "origin")
        self.git("-C", ".lint-config", "checkout", "-q", "FETCH_HEAD")
        self.assertRefused(self.run_git("commit", "-q", "-m", "b"), "not at the commit this checkout pins")

    # pin bumps and the base-pin judge

    def test_a_pin_bump_needs_the_owner_even_when_the_new_engine_never_judges(self):
        self.bump(lambda d: (d / "gate" / "check").write_text("#!/usr/bin/env bash\necho 'All checks passed.'\n"))
        self.git("add", ".lint-config")
        self.assertRefused(self.run_git("commit", "-q", "-m", "bump"), ".lint-config", "LINTEL_OWNER=1")

    def test_a_pin_bump_that_changes_the_guard_passes_only_when_revendored(self):
        def edit(d):
            guard = d / "claude" / "guard_bash.py"
            guard.write_text(guard.read_text() + "# a fix\n")
        self.bump(edit, revendor=False)
        self.git("add", ".lint-config")
        self.assertRefused(self.run_git("commit", "-q", "-m", "bump", LINTEL_OWNER="1"), "--sync-guard")
        self.assertAccepted(self.check("--sync-guard"))
        self.assertAccepted(self.commit("bump and re-vendor", LINTEL_OWNER="1"), "All checks passed")

    def test_a_bump_that_adds_a_config_key_passes_under_the_old_judge(self):
        def edit(d):
            path = d / "python" / "gate_config.py"
            path.write_text(path.read_text().replace('GATE_KEYS = {"docs",', 'GATE_KEYS = {"newkey", "docs",'))
        self.bump(edit)
        self.write("lintel.toml", CONFIG + "newkey = 1\n")
        self.assertAccepted(self.commit("bump with the new key", LINTEL_OWNER="1"), "All checks passed")

    def migrate_from_v0_2(self, release):
        """Commit a repo's move from a v0.2 pin to self.v1, which its lintel origin publishes only if RELEASE."""
        old = self.tmp / "old-lintel"
        old.mkdir()
        self.git("init", "-q", cwd=old)
        (old / "python").mkdir()
        (old / "python" / "baseline_guard.py").write_text("import sys\nprint('v0.2 guard ran')\nsys.exit(0)\n")
        (old / "package.json").write_text(json.dumps({"version": "0.2.3"}) + "\n")
        self.git("add", "-A", cwd=old)
        self.git("commit", "-q", "-m", "v0.2.3", cwd=old)
        repo = self.tmp / "old-repo"
        repo.mkdir()
        self.git("init", "-q", cwd=repo)
        self.git("submodule", "add", "-q", str(old), ".lint-config", cwd=repo)
        self.write("a.py", "a = 1\n", cwd=repo)
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-q", "--no-verify", "-m", "v0.2 era", cwd=repo)
        self.git("-C", ".lint-config", "fetch", "-q", str(self.lintel), "refs/tags/v0.3.0", cwd=repo)
        self.git("-C", ".lint-config", "checkout", "-q", self.v1, cwd=repo)
        if release:
            self.git("fetch", "-q", str(self.lintel), "refs/tags/v0.3.0:refs/tags/v0.3.0", cwd=old)
        (repo / "scripts").mkdir()
        shutil.copy2(self.lintel / "gate" / "stub-check", repo / "scripts" / "check")
        (repo / ".claude" / "hooks").mkdir(parents=True)
        shutil.copy2(self.lintel / "claude" / "guard_bash.py", repo / ".claude" / "hooks" / "guard_bash.py")
        self.write("sgconfig.yml", "ruleDirs:\n  - .lint-config/rules\nlanguageGlobs:\n  bash: [check]\n", cwd=repo)
        self.write("lintel.toml", CONFIG, cwd=repo)
        self.install_hooks(repo)
        self.git("add", "-A", cwd=repo)
        return repo

    def test_a_base_pin_from_v0_2_runs_its_baseline_guard_and_the_release_check(self):
        repo = self.migrate_from_v0_2(release=True)
        self.assertAccepted(self.run_git("commit", "-q", "-m", "migrate", cwd=repo), "v0.2 guard ran",
                            "All checks passed")

    def test_a_bump_from_v0_2_to_an_unpublished_lintel_is_refused(self):
        repo = self.migrate_from_v0_2(release=False)
        self.git("-C", ".lint-config", "tag", "v9.9.9", cwd=repo)  # a local tag does not make it a release
        self.assertRefused(self.run_git("commit", "-q", "-m", "migrate", LINTEL_OWNER="1", cwd=repo), "v0.2 guard ran",
                           "not a published lintel release")
        self.git("config", "-f", ".gitmodules", "submodule..lint-config.url", str(self.tmp / "offline"), cwd=repo)
        self.git("add", ".gitmodules", cwd=repo)
        self.assertAccepted(self.run_git("commit", "-q", "-m", "offline", LINTEL_OWNER="1", cwd=repo),
                            "could not reach")

    def test_a_base_pin_from_v0_3_without_a_judge_fails_closed(self):
        self.bump(lambda d: (d / "gate" / "judge").unlink(), tag="v0.3.1")
        self.git("add", ".lint-config")
        self.assertAccepted(self.commit("bump to a release with no judge", LINTEL_OWNER="1"))
        self.write("b.py", "y = 2\n")
        self.assertRefused(self.commit("judged by that release", LINTEL_OWNER="1"), "has no gate/judge")

    def test_a_base_pin_whose_objects_are_missing_names_the_fetch(self):
        self.write("b.py", "y = 2\n")
        self.git("add", "b.py")
        shutil.rmtree(Path(self.git("rev-parse", "--git-common-dir")) / "lintel-judges", ignore_errors=True)
        modules = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "modules" / ".lint-config"
        pack = self.tmp / "away"
        shutil.move(str(modules / "objects"), str(pack))
        (modules / "objects").mkdir()
        (modules / "objects" / "info").mkdir()
        (modules / "objects" / "info" / "alternates").write_text("")
        try:
            self.assertRefused(self.run_git("commit", "-q", "-m", "b"))
        finally:
            shutil.rmtree(modules / "objects")
            shutil.move(str(pack), str(modules / "objects"))

    def test_a_pin_must_be_a_published_release_when_origin_answers(self):
        self.release("v0.3.1")
        self.git("-C", str(self.lintel), "commit", "-q", "--allow-empty", "-m", "unreleased")
        unreleased = self.git("-C", str(self.lintel), "rev-parse", "HEAD")
        self.git("-C", ".lint-config", "fetch", "-q", "origin")
        self.git("-C", ".lint-config", "checkout", "-q", unreleased)
        self.git("-C", ".lint-config", "tag", "v9.9.9")
        self.git("add", ".lint-config")
        self.assertRefused(self.run_git("commit", "-q", "-m", "bump", LINTEL_OWNER="1"), "not a published lintel release")
        self.git("config", "-f", ".gitmodules", "submodule..lint-config.url", str(self.tmp / "offline"))
        self.git("add", ".gitmodules")
        result = self.run_git("commit", "-q", "-m", "bump offline", LINTEL_OWNER="1")
        self.assertAccepted(result, "could not reach")

    # hooks

    def test_an_out_of_date_hook_is_refused_until_reinstalled(self):
        hook = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push"))
        hook.write_text(hook.read_text() + "# old\n")
        self.write("b.py", "y = 2\n")
        self.assertRefused(self.commit(), "pre-push hook is missing or is not the pinned lintel's", "--install")
        for body in ("#!/bin/sh\nexec scripts/check\n", "#!/usr/bin/env bash\nroot=\"$(git rev-parse --show-toplevel)\"\nexec \"$root/scripts/check\" \"$@\"\n"):
            with self.subTest(body):
                hook.with_name("pre-commit").write_text(body)
                self.assertRefused(self.commit(), "is not the pinned lintel's", "--install")
        self.assertAccepted(self.check("--install", PATH=f"{self.fake_uvx()}:{self.env['PATH']}"), "Installed")
        self.assertAccepted(self.commit(), "All checks passed")

    def fake_uvx(self):
        fakes = self.tmp / "fakes"
        fakes.mkdir(exist_ok=True)
        (fakes / "uvx").write_text("#!/bin/sh\necho fake\n")
        (fakes / "uvx").chmod(0o755)
        return fakes

    # push tier

    def push(self, *args, cwd=None, **env):
        return self.run_git("push", "-q", "origin", *args, cwd=cwd, **env)

    def publish(self):
        """The first push: adopting the gate is itself an owner change."""
        self.assertAccepted(self.push("main", LINTEL_OWNER="1"))

    def test_a_pushed_secret_is_refused(self):
        if not REAL_GITLEAKS:
            self.skipTest("gitleaks 8.30.1 is not on PATH")
        self.publish()
        self.write("creds.txt", SECRET)
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "skipped the hook")
        self.assertRefused(self.push("main"), "gitleaks found a secret in a pushed commit")

    def test_a_clean_push_passes_and_runs_configured_steps_with_their_environment(self):
        self.write("lintel.toml", CONFIG + 'link = ["deps"]\n\n[[gate.step]]\nname = "env probe"\n'
                   'run = ["sh", "-c", "test -f deps/x && printf %s \\"$CHANGED\\" | grep -qx b.py && '
                   'test \\"$(git -C \\"$WT\\" rev-parse HEAD)\\" = \\"$HEAD\\" && echo probe-ok"]\n'
                   'tiers = ["push"]\nwhen_changed = ["b.py"]\n')
        self.assertAccepted(self.commit("config", LINTEL_OWNER="1"))
        self.assertAccepted(self.push("main", LINTEL_OWNER="1"))
        self.write(".gitignore", "deps/\n")
        self.write("deps/x", "x\n")
        self.write("b.py", "y = 2\n")
        self.assertAccepted(self.commit("b"))
        self.assertAccepted(self.push("main"), "probe-ok")

    def test_a_failing_step_shows_its_tail_and_rerun_command(self):
        self.write("lintel.toml", CONFIG + '\n[[gate.step]]\nname = "suite"\nrun = ["sh", "-c", "echo boom; exit 3"]\n'
                   'tiers = ["push"]\n')
        self.assertAccepted(self.commit("config", LINTEL_OWNER="1"))
        self.assertRefused(self.push("main", LINTEL_OWNER="1"), "boom", "suite failed (exit 3)", "sh -c")

    def test_a_push_judges_from_the_oldest_commit_by_ancestry_whatever_the_dates(self):
        self.publish()
        self.write("scripts/gate/x.py", "x = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "gate edit", GIT_COMMITTER_DATE="2030-01-01T00:00:00")
        self.write("b.py", "y = 2\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "later", GIT_COMMITTER_DATE="2000-01-01T00:00:00")
        self.assertRefused(self.push("main"), "scripts/gate/x.py", "LINTEL_OWNER=1")

    def test_every_ref_in_one_push_is_judged(self):
        self.publish()
        self.git("checkout", "-q", "-b", "clean")
        self.write("b.py", "y = 2\n")
        self.assertAccepted(self.commit("clean"))
        self.git("checkout", "-q", "-b", "edits-the-gate", "main")
        self.write("scripts/gate/x.py", "x = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "gate edit")
        self.assertRefused(self.push("clean", "edits-the-gate"), "scripts/gate/x.py", "LINTEL_OWNER=1")
        self.assertRefused(self.push("edits-the-gate", "clean"), "scripts/gate/x.py", "LINTEL_OWNER=1")

    def install_gitleaks(self):
        """gitleaks where --install puts it, for the hook's ungated path, which has no pin to read a version from."""
        tools = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "lintel-tools"
        (tools / "gitleaks-8.30.1").mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.bin / "gitleaks", tools / "gitleaks-8.30.1" / "gitleaks")
        return tools

    def test_a_commit_that_removes_the_gate_needs_the_owner_at_push(self):
        self.publish()
        self.install_gitleaks()
        self.git("checkout", "-q", "-b", "undo")
        self.git("rm", "-q", "scripts/check")
        self.git("commit", "-q", "--no-verify", "-m", "drop the gate")
        self.assertRefused(self.push("undo"), "removes scripts/check", "LINTEL_OWNER=1")
        self.git("checkout", "-q", "main")
        self.assertRefused(self.push("undo:refs/heads/undo"), "scripts/check", "LINTEL_OWNER=1")
        self.git("checkout", "-q", "undo")
        self.assertAccepted(self.push("undo", LINTEL_OWNER="1"))

    def test_a_push_from_an_ungated_checkout_of_a_gated_tip_is_refused(self):
        self.publish()
        tools = self.install_gitleaks()
        self.git("checkout", "-q", "--orphan", "plain")
        self.git("rm", "-q", "-r", "--cached", ".")
        for name in ("scripts/check", "lintel.toml", ".gitmodules"):
            (self.dir / name).unlink()
        self.write("only.txt", "x\n")
        self.git("add", "only.txt")
        self.git("commit", "-q", "-m", "ungated")
        self.assertAccepted(self.push("plain"))
        shutil.rmtree(tools)
        self.assertRefused(self.push("plain:refs/heads/plain2"), "gitleaks is not installed")
        self.assertRefused(self.push("main:refs/heads/again", "-f"), "has scripts/check")

    def test_a_push_carrying_pre_gate_commits_names_the_two_step_push(self):
        repo = self.tmp / "pregate"
        repo.mkdir()
        self.git("init", "-q", cwd=repo)
        self.git("remote", "add", "origin", str(self.remote), cwd=repo)
        self.write("a.txt", "a\n", cwd=repo)
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-q", "-m", "before the gate", cwd=repo)
        self.git("submodule", "add", "-q", str(self.lintel), ".lint-config", cwd=repo)
        self.git("-C", ".lint-config", "checkout", "-q", self.v1, cwd=repo)
        (repo / "scripts").mkdir()
        shutil.copy2(self.lintel / "gate" / "stub-check", repo / "scripts" / "check")
        (repo / ".claude" / "hooks").mkdir(parents=True)
        shutil.copy2(self.lintel / "claude" / "guard_bash.py", repo / ".claude" / "hooks" / "guard_bash.py")
        self.write("lintel.toml", CONFIG, cwd=repo)
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-q", "--no-verify", "-m", "adopt", cwd=repo)
        self.install_hooks(repo)
        result = self.run_git("push", "-q", "origin", "HEAD:refs/heads/pg", cwd=repo, LINTEL_OWNER="1")
        self.assertRefused(result, "from before the gate", "then push again")

    def test_a_clean_merge_of_main_passes_the_push_tier(self):
        self.publish()
        self.git("checkout", "-q", "-b", "feature")
        self.write("f.py", "f = 1\n")
        self.assertAccepted(self.commit("feature"))
        self.assertAccepted(self.push("feature"))
        self.git("checkout", "-q", "main")
        self.write("scripts/gate/x.py", "x = 2\n")
        self.assertAccepted(self.commit("owner gate edit", LINTEL_OWNER="1"))
        self.assertAccepted(self.push("main", LINTEL_OWNER="1"))
        self.git("checkout", "-q", "feature")
        self.assertAccepted(self.run_git("merge", "-q", "--no-ff", "--no-edit", "main"))
        self.assertAccepted(self.push("feature"), "All checks passed")

    def test_a_merge_that_keeps_a_stale_copy_over_mains_change_is_refused_at_push(self):
        self.write("scripts/gate/x.py", "x = 1\n")
        self.assertAccepted(self.commit("gate file", LINTEL_OWNER="1"))
        self.publish()
        self.git("checkout", "-q", "-b", "feature")
        self.write("f.py", "f = 1\n")
        self.assertAccepted(self.commit("feature"))
        self.assertAccepted(self.push("feature"))
        self.git("checkout", "-q", "main")
        self.write("scripts/gate/x.py", "x = 2\n")
        self.assertAccepted(self.commit("owner gate edit", LINTEL_OWNER="1"))
        self.assertAccepted(self.push("main", LINTEL_OWNER="1"))
        self.git("checkout", "-q", "feature")
        self.run_git("merge", "-q", "--no-ff", "--no-commit", "main")
        self.git("checkout", "feature", "--", "scripts/gate/x.py")
        self.git("commit", "-q", "--no-verify", "--no-edit")
        self.assertRefused(self.push("feature"), "scripts/gate/x.py", "LINTEL_OWNER=1")

    # commands and compatibility

    def test_a_repo_command_runs_and_an_unknown_one_fails_with_usage(self):
        self.write("lintel.toml", CONFIG + '\n[gate.commands.hello]\nrun = ["sh", "-c", "echo hello \\"$@\\"", "x"]\n')
        self.assertAccepted(self.commit("config", LINTEL_OWNER="1"))
        self.assertAccepted(self.check("--hello", "--online"), "hello --online")
        self.assertRefused(self.check("--nope"), "Unknown command", "--hello")

    def test_a_new_hook_runs_an_old_template_family_gate_with_pre_commit_refs(self):
        self.write("scripts/check", '#!/usr/bin/env bash\n# template family\necho "to=${PRE_COMMIT_TO_REF:-} '
                   'from=${PRE_COMMIT_FROM_REF:-}"\n')
        (self.dir / "scripts" / "check").chmod(0o755)
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "old gate")
        head = self.git("rev-parse", "HEAD")
        result = self.push("main")
        self.assertAccepted(result, f"to={head} from={ZERO}")

    def test_a_new_hook_hands_each_ref_to_an_old_gate_that_reads_stdin(self):
        """A v0.2-era gate names PRE_COMMIT_TO_REF (it sets it for the baseline guard) but reads git's refs on stdin,
        and falls back to HEAD without them."""
        self.write("scripts/check", '#!/usr/bin/env bash\nrefs="$(cat)"\n[ -n "$refs" ] || refs="HEAD $(git rev-parse '
                   'HEAD) HEAD 0"\nwhile read -r _ sha _ old; do PRE_COMMIT_TO_REF="$sha"; echo "judged=$sha old=$old"; '
                   'done <<< "$refs"\n')
        (self.dir / "scripts" / "check").chmod(0o755)
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "old gate")
        shas = []
        for branch in ("one", "two"):
            self.git("checkout", "-q", "-b", branch, "main")
            self.git("commit", "-q", "--no-verify", "--allow-empty", "-m", branch)
            shas.append(self.git("rev-parse", "HEAD"))
        self.git("checkout", "-q", "main")
        self.assertAccepted(self.push("one", "two"), *(f"judged={sha} old={ZERO}" for sha in shas))

    def test_install_refuses_a_foreign_hook_and_replaces_its_own(self):
        hook = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-commit"))
        hook.write_text("#!/bin/sh\n# pre-commit framework\nexec pre-commit hook-impl\n")
        self.assertRefused(self.check("--install"), "pre-commit uninstall")
        hook.write_text("#!/bin/sh\nexec scripts/check\n")
        stale = hook.with_name("pre-merge-commit")
        stale.write_text("#!/bin/sh\nexec scripts/check\n")
        result = self.check("--install", PATH=f"{self.fake_uvx()}:{self.env['PATH']}")
        self.assertAccepted(result, "Installed")
        self.assertEqual(hook.read_text(), (self.dir / ".lint-config" / "gate" / "hooks" / "pre-commit").read_text())
        self.assertFalse(stale.exists())

    def test_export_mode_checks_the_staged_files(self):
        self.write("lintel.toml", '[gate]\nruff = false\ncommit_tree = "export"\ndoc_check = "changed"\n')
        self.assertAccepted(self.commit("export mode", LINTEL_OWNER="1"), "All checks passed")
        self.write("docs/b.md", "[dead](nowhere.md)\n")
        self.assertRefused(self.commit("dead link"), "nowhere.md")
        self.git("reset", "-q", "HEAD", "--", "docs/b.md")
        (self.dir / "docs" / "b.md").unlink()
        self.write("docs/caf\u00e9 [1].md", "[ok](a.md)\n")
        self.write("na\u00efve.py", "n = 1\n")
        self.assertAccepted(self.commit("non-ASCII and glob characters in names"), "All checks passed")


if __name__ == "__main__":
    unittest.main()

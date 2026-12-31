"""What the gate must not let past it, end to end (gate_fixture.py): secrets however they are hidden, work the hooks never
saw, and worktrees or hooks that are not the approved ones."""

import os
import unittest

from gate_fixture import CONFIG, KEY_ID, REAL_GITLEAKS, GateFixture, missing_tool

NOQA = "# no" + "qa: F401"
ALLOW = "[extend]\nuseDefault = true\n[allowlist]\npaths = ['settings[.]env']\n"  # gitleaks: skip settings.env
IGNORE = "settings.env:aws-access-token:1\n"
CLEAN = '"""A probe for the gate tests."""\n\nVALUE = 1\n'
STAGED = "gitleaks found a secret in the staged changes"
PUSHED = "gitleaks found a secret in a pushed commit"
DEAD_LINK = "\n[gone](no-such-file.md)\n"


class Published(GateFixture):
    """A repo whose gate files are already on the remote, so a push carries only what the test commits."""

    def setUp(self):
        super().setUp()
        self.git("push", "-q", "--no-verify", "origin", "main")

    def stage(self, name, text):
        self.write(name, text)
        self.git("add", name)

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


class Secrets(Published):
    def setUp(self):
        if not REAL_GITLEAKS:
            missing_tool(self, "gitleaks 8.30.1 is not on PATH")
        super().setUp()

    # which commits are scanned

    def test_a_push_of_another_branch_is_scanned(self):
        self.git("checkout", "-q", "-b", "other")
        self.stage_secret()
        self.commit_unchecked()
        self.git("checkout", "-q", "main")
        self.assertFound(self.push("other"), PUSHED, "settings.env")

    def test_the_second_ref_of_a_push_is_scanned(self):
        self.branch_with("one", "one.txt")
        self.git("checkout", "-q", "-b", "two", "main")
        self.stage_secret()
        self.commit_unchecked()
        self.assertFound(self.push("one", "two"), PUSHED, "settings.env")

    def test_a_push_run_by_hand_scans_head(self):
        self.assertAccepted(self.check("--pre-push"), "All checks passed")
        self.stage_secret()
        self.commit_unchecked()
        self.assertFound(self.check("--pre-push"), PUSHED)

    def test_a_secret_in_the_first_commit_of_a_branch_is_refused_at_push(self):
        """The commit tier has nothing to compare an unborn branch's first commit against, so the push catches it."""
        self.git("config", "log.showRoot", "false")
        self.git("checkout", "-q", "--orphan", "fresh")
        self.stage_secret()
        self.assertAccepted(self.commit_staged(), "No commits yet")
        # a new root commit adds the gate, so without the owner it would be refused for that instead
        self.assertFound(self.push("fresh", LINTEL_OWNER="1"), PUSHED, "settings.env")

    def test_a_secret_already_on_the_remote_does_not_fail_a_merge_of_it(self):
        start = self.git("rev-parse", "HEAD")
        self.stage_secret()
        self.commit_unchecked()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "feature", start)
        self.stage("feature.txt", "feature\n")
        self.assertAccepted(self.commit_staged(), "All checks passed")
        self.git("merge", "-q", "--no-commit", "origin/main")
        self.assertAccepted(self.commit_staged(), "All checks passed")

    # merges

    def test_a_secret_added_in_a_merge_is_refused(self):
        self.branch_with("side", "side.txt")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-commit", "side")
        self.stage_secret()
        self.assertFound(self.commit_staged(), STAGED, "settings.env")
        self.commit_unchecked()
        self.assertFound(self.push("main"), PUSHED, "settings.env")

    def test_a_secret_added_in_an_octopus_merge_is_refused(self):
        self.branch_with("b1", "b1.txt")
        self.branch_with("b2", "b2.txt")
        self.git("checkout", "-q", "main")
        self.stage("main.txt", "main\n")
        self.commit_unchecked()
        self.git("merge", "-q", "--no-commit", "b1", "b2")
        self.stage_secret()
        self.assertFound(self.commit_staged(), STAGED, "settings.env")
        self.commit_unchecked()
        self.assertFound(self.push("main"), PUSHED, "settings.env")

    def test_an_old_octopus_merge_does_not_fail_later_commits(self):
        self.branch_with("b1", "settings.env", f"AWS_ACCESS_KEY_ID={KEY_ID}\n")
        self.branch_with("b2", "b2.txt")
        self.git("checkout", "-q", "main")
        self.stage("main.txt", "main\n")
        self.commit_unchecked()
        self.git("merge", "-q", "--no-verify", "-m", "an octopus, long since pushed", "b1", "b2")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.stage("later.txt", "later\n")
        self.assertAccepted(self.commit_staged(), "All checks passed")

    # settings that would hide a secret

    def hidden_by(self, config=None, files=None, tracked=()):
        """Each setting, alone, hides the secret from a plain `git log -p` or from gitleaks. The gate still finds it."""
        for key, value in (config or {}).items():
            self.git("config", key, value)
        for name, text in (files or {}).items():
            self.write(name, text)
        if tracked:
            self.git("add", *tracked)
        self.stage_secret()
        self.assertFound(self.commit_staged(), STAGED, "settings.env")
        self.commit_unchecked()
        self.assertFound(self.push("main"), PUSHED, "settings.env")

    def test_colored_diffs_hide_nothing(self):
        self.hidden_by({"color.ui": "always"})

    def test_diffs_without_a_prefix_hide_nothing(self):
        self.hidden_by({"diff.noprefix": "true"})

    def test_mnemonic_diff_prefixes_hide_nothing(self):
        self.hidden_by({"diff.mnemonicPrefix": "true"})

    def test_a_textconv_filter_hides_nothing(self):
        self.hidden_by({"diff.hide.textconv": "true"}, {".git/info/attributes": "*.env diff=hide\n"})

    def test_an_external_diff_hides_nothing(self):
        self.hidden_by({"diff.external": "true"})

    def test_a_diff_driver_command_hides_nothing(self):
        self.hidden_by({"diff.hide.command": "true"}, {".git/info/attributes": "*.env diff=hide\n"})

    def test_a_binary_attribute_hides_nothing(self):
        self.hidden_by(files={".git/info/attributes": "*.env -diff\n"})

    def test_a_tracked_binary_attribute_hides_nothing(self):
        self.hidden_by(files={".gitattributes": "*.env -diff\n"}, tracked=[".gitattributes"])

    def test_an_ignore_file_in_gits_directory_hides_nothing(self):
        self.hidden_by(files={".git/.gitleaksignore": IGNORE})

    def test_a_replace_ref_hides_nothing(self):
        self.stage_secret()
        secret = self.git("rev-parse", ":settings.env")
        self.write("../clean.txt", "nothing here\n")
        self.git("replace", secret, self.git("hash-object", "-w", str(self.tmp / "clean.txt")))
        self.assertFound(self.commit_staged(), STAGED, "settings.env")
        self.commit_unchecked()
        self.assertFound(self.push("main"), PUSHED, "settings.env")

    def test_gitleaks_settings_outside_the_judged_commit_allow_nothing(self):
        self.write(".gitleaks.toml", ALLOW)
        self.write("permissive.toml", ALLOW)
        self.write(".gitleaksignore", IGNORE)
        self.stage_secret()
        loose = {"GITLEAKS_CONFIG": str(self.dir / "permissive.toml"), "GITLEAKS_CONFIG_TOML": ALLOW}
        self.assertFound(self.commit_staged(**loose), STAGED, "settings.env")
        self.commit_unchecked()
        self.assertFound(self.push("main", **loose), PUSHED, "settings.env")

    def test_an_inline_allow_is_ignored(self):
        self.stage("settings.env", f"AWS_ACCESS_KEY_ID={KEY_ID}  # gitleaks" + ":allow\n")
        self.assertFound(self.commit_staged(), STAGED, "settings.env")

    def test_renaming_an_allowed_file_does_not_hide_its_secret(self):
        self.stage(".gitleaks.toml", ALLOW)
        self.stage_secret()
        self.commit_unchecked()
        self.git("mv", "settings.env", "prod.env")
        self.assertFound(self.commit_staged(), STAGED, "prod.env")
        self.commit_unchecked()
        self.assertFound(self.push("main", LINTEL_OWNER="1"), PUSHED, "prod.env")

    # settings the commit tracks

    def refuses_an_extended_path(self, config):
        self.write(".gitleaks.local.toml", ALLOW)
        self.stage(".gitleaks.toml", config)
        self.stage_secret()
        self.assertFound(self.commit_staged(LINTEL_OWNER="1"), "extends a file by path")
        self.commit_unchecked()
        self.assertFound(self.push("main", LINTEL_OWNER="1"), "extends a file by path")

    def test_a_tracked_config_cannot_extend_a_file_by_path(self):
        self.refuses_an_extended_path('[extend]\npath = ".gitleaks.local.toml"\n')

    def test_a_tracked_config_cannot_extend_a_file_by_a_capitalized_path(self):
        self.refuses_an_extended_path('[Extend]\nPath = ".gitleaks.local.toml"\n')

    def test_a_tracked_config_cannot_extend_a_file_by_a_quoted_dotted_path(self):
        self.refuses_an_extended_path('"extend.path" = ".gitleaks.local.toml"\n')

    def test_a_tracked_config_cannot_extend_a_file_by_a_dotted_path(self):
        self.refuses_an_extended_path('extend.PATH = ".gitleaks.local.toml"\n')

    def test_a_tracked_config_is_honored_and_needs_the_owner(self):
        self.stage(".gitleaks.toml", ALLOW)
        self.stage_secret()
        self.assertRefused(self.commit_staged(), ".gitleaks.toml", "LINTEL_OWNER=1")
        self.assertAccepted(self.commit_staged(LINTEL_OWNER="1"), "All checks passed")

    def test_a_tracked_ignore_file_is_honored_and_needs_the_owner(self):
        self.stage(".gitleaksignore", IGNORE)
        self.stage_secret()
        self.assertRefused(self.commit_staged(), ".gitleaksignore", "LINTEL_OWNER=1")
        self.assertAccepted(self.commit_staged(LINTEL_OWNER="1"), "All checks passed")


class Scanner(Published):
    """A scan that did not run, or not with the pinned gitleaks, is never a pass."""

    def test_without_the_pinned_gitleaks_the_check_fails(self):
        self.stage("b.py", CLEAN)
        self.assertRefused(self.commit_staged(**self.fake_gitleaks("8.30.10")), "gitleaks 8.30.1 is not installed",
                           "Run: ./scripts/check --install")

    def test_the_installed_gitleaks_is_used_when_path_has_another_version(self):
        self.install_gitleaks()
        self.stage("b.py", CLEAN)
        self.assertAccepted(self.commit_staged(**self.fake_gitleaks("8.30.10", status=1)), "All checks passed")

    def test_a_scan_that_reports_an_error_and_exits_0_fails_closed(self):
        """What gitleaks does when its git log fails."""
        self.stage("b.py", CLEAN)
        fake = self.fake_gitleaks("8.30.1", say="12:00PM ERR [git] fatal: bad revision")
        self.assertRefused(self.commit_staged(**fake), "gitleaks could not scan", "bad revision")

    def test_a_scan_that_fails_with_no_finding_fails_closed(self):
        self.stage("b.py", CLEAN)
        self.assertRefused(self.commit_staged(**self.fake_gitleaks("8.30.1", status=2)),
                           "gitleaks could not scan (exit 2)")


class Snapshot(Published):
    """Only what is committed or pushed is judged, whatever the working tree holds."""

    def test_bad_staged_content_is_refused_though_the_working_tree_is_clean(self):
        self.stage("app.py", f"import os  {NOQA}\n")
        self.write("app.py", CLEAN)
        self.assertRefused(self.commit_staged(), "app.py", "lacks `reason=")

    def test_a_staged_dead_link_is_refused_though_the_working_tree_fixed_it(self):
        self.stage("docs/a.md", "# A\n" + DEAD_LINK)
        self.write("docs/a.md", "# A\n")
        self.assertRefused(self.commit_staged(), "no-such-file.md")

    def test_an_unstaged_sgconfig_edit_does_not_change_the_commit_tier(self):
        self.write("lintel.toml", CONFIG + "file_baseline = {}\n")
        self.assertAccepted(self.commit("turn on the ast-grep rules", LINTEL_OWNER="1"))
        self.stage("b.py", 'import os\n\nos.environ["PYTHONPATH"] = "lib"\n')
        self.write("sgconfig.yml", "ruleDirs: []\n")
        self.assertRefused(self.commit_staged(), "b.py", "no-sys-path-hacks")

    def test_an_unscanned_shell_script_is_refused(self):
        self.stage("tools/deploy", "#!/usr/bin/env bash\necho deploy\n")
        self.assertRefused(self.commit_staged(), "tools/deploy")

    def test_a_run_by_hand_judges_the_staged_snapshot(self):
        self.write("app.py", f"import os  {NOQA}\n")
        self.assertAccepted(self.check(), "All checks passed")
        self.git("add", "app.py")
        self.assertRefused(self.check(), "app.py", "lacks `reason=")

    def test_a_commit_of_named_paths_is_judged_as_git_commits_it(self):
        self.stage("app.py", CLEAN)
        self.write("app.py", f"import os  {NOQA}\n")
        self.assertRefused(self.commit_staged("app.py"), "lacks `reason=")
        self.write("app.py", CLEAN)
        self.assertAccepted(self.commit_staged("app.py"), "All checks passed")

    def test_a_clean_first_commit_of_a_branch_passes(self):
        self.git("checkout", "-q", "--orphan", "fresh")
        self.assertAccepted(self.commit_staged(), "No commits yet")

    def test_a_suppression_the_hooks_never_saw_is_refused_at_push(self):
        self.stage("app.py", f"import os  {NOQA}\n")
        self.commit_unchecked()
        self.assertRefused(self.push("main"), "app.py", "lacks `reason=")

    def test_a_push_of_another_branch_gets_the_full_checks(self):
        self.branch_with("other", "docs/a.md", "# A\n" + DEAD_LINK)
        self.git("checkout", "-q", "main")
        self.assertRefused(self.push("other"), "no-such-file.md")

    def test_two_clean_branches_push_at_once(self):
        self.branch_with("one", "one.txt")
        self.branch_with("two", "two.txt")
        self.assertAccepted(self.push("one", "two"), "All checks passed")
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "two").split()[0], self.git("rev-parse", "two"))

    def test_a_push_ignores_uncommitted_and_untracked_work(self):
        self.stage("b.py", CLEAN)
        self.commit_unchecked()
        self.write("docs/a.md", "# A\n" + DEAD_LINK)
        self.write("notes.py", f"import os  {NOQA}\n")
        self.assertAccepted(self.push("main"), "All checks passed")


class Approved(Published):
    """The hooks, lintel and the agent guard in use are the approved ones, in every worktree."""

    def test_a_missing_hook_is_refused(self):
        (self.dir / ".git" / "hooks" / "pre-push").unlink()
        self.stage("b.py", CLEAN)
        self.assertRefused(self.commit_staged(), "The pre-push hook is missing", "--install")

    def test_redirected_hooks_are_refused(self):
        self.git("config", "core.hooksPath", "elsewhere")
        self.stage("b.py", CLEAN)
        self.assertRefused(self.check(), "core.hooksPath is set")
        self.assertRefused(self.check("--install"), "core.hooksPath is set")

    def test_an_edited_lintel_is_refused_at_push(self):
        self.stage("b.py", CLEAN)
        self.commit_unchecked()
        self.write(".lint-config/python/judged.py", "# weakened\n")
        self.assertRefused(self.push("main"), ".lint-config", "git submodule update")

    def test_an_owner_edit_of_the_vendored_guard_is_refused(self):
        guard = ".claude/hooks/guard_bash.py"
        text = (self.dir / guard).read_text()
        self.assertIn("def main() -> None:\n", text)
        self.stage(guard, text.replace("def main() -> None:\n", "def main() -> None:\n    return\n"))
        self.assertRefused(self.commit_staged(), guard, "LINTEL_OWNER=1")
        self.assertRefused(self.commit_staged(LINTEL_OWNER="1"), f"{guard} differs from lintel's")

    def linked_worktree(self):
        linked = self.tmp / "linked"
        self.git("worktree", "add", "-q", "-b", "feature", str(linked))
        return linked

    def commits_and_pushes(self, linked):
        self.write("b.py", CLEAN, cwd=linked)
        self.assertAccepted(self.commit(cwd=linked), "All checks passed")
        self.assertAccepted(self.push("feature", cwd=linked), "All checks passed")

    def test_a_linked_worktree_without_its_own_lintel_commits_and_pushes(self):
        linked = self.linked_worktree()
        self.commits_and_pushes(linked)
        self.assertEqual(os.listdir(linked / ".lint-config"), [])

    def test_a_linked_worktree_with_its_own_lintel_does_not_need_the_main_worktrees(self):
        linked = self.linked_worktree()
        self.git("submodule", "update", "--init", "-q", ".lint-config", cwd=linked)
        self.write(".lint-config/python/judged.py", "# edited\n")  # so the main worktree's cannot stand in
        self.commits_and_pushes(linked)


if __name__ == "__main__":
    unittest.main()

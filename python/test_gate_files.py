"""Which files the gate hands to each check, end to end (gate_fixture.py): every changed path whatever its name or the
kind of change, judged with the judged tree's settings and never the checkout's untracked ones."""

import shutil
import unittest

from gate_fixture import CONFIG, KEY_ID, SECRET, Published

BAD_PY = 'import os\n\nx = os.getenv("A")\n'
BAD_SH = "#!/usr/bin/env bash\nunused=1\n"
DEAD_LINK = "[gone](no-such-file.md)\n"
ODD_NAMES = ('quo"te', "ta\tb", "back\\slash", "new\nline")
AST_GREP_OFF = "not run: lintel's shell and Python rules (ast-grep): add file_baseline to lintel.toml"
WATCH = ('[gate]\nruff = false\ndoc_check = "off"\n\n[[gate.step]]\nname = "watch src"\n'
         "run = [\"sh\", \"-c\", \"printf 'changed=%s' \\\"$CHANGED\\\" | tr '\\\\n' '|'\"]\nwhen_changed = [\"src/\"]\n")
LINT = '[gate]\ndoc_check = "changed"\nfile_baseline = { shellcheck = true }\n'
EXPORT = LINT + 'commit_tree = "export"\n'


class Files(Published):
    def configured(self, config, **files):
        """The repo with config, and files the hooks never saw, already on the remote."""
        self.write("lintel.toml", config)
        for name, text in files.items():
            self.write(name, text)
        self.git("add", "-A")
        self.commit_unchecked()
        self.git("push", "-q", "--no-verify", "origin", "main")

    def link(self, name, target):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        path.symlink_to(target)
        self.git("add", "-A")


class Steps(Files):
    def test_a_step_sees_a_deleted_file(self):
        self.configured(WATCH, **{"src/a.txt": "a\n"})
        self.git("rm", "-q", "src/a.txt")
        self.assertAccepted(self.commit_staged(), "== watch src", "changed=src/a.txt")
        self.assertAccepted(self.push("main"), "== watch src", "changed=src/a.txt")

    def test_a_step_sees_a_file_that_became_a_link(self):
        self.configured(WATCH, **{"src/a.txt": "a\n"})
        self.link("src/a.txt", "../app.py")
        self.assertAccepted(self.commit_staged(), "== watch src", "changed=src/a.txt")

    def test_a_step_sees_both_ends_of_a_rename(self):
        self.configured(WATCH, **{"src/a.txt": "a\n"})
        self.git("mv", "src/a.txt", "moved.txt")
        self.assertAccepted(self.commit_staged(), "changed=moved.txt|src/a.txt")

    def test_a_step_runs_whatever_the_changed_file_is_called(self):
        self.configured(WATCH)
        for name in ODD_NAMES:
            with self.subTest(name):
                self.stage(f"src/{name}", "a\n")
                self.assertAccepted(self.commit_staged(), "changed=src/" + name.replace("\n", "|"))

    def test_a_step_can_watch_the_lintel_pin(self):
        self.configured(WATCH.replace('["src/"]', '[".lint-config"]'))
        self.bump()
        self.assertAccepted(self.commit("bump", LINTEL_OWNER="1"), "== watch src")

    def test_a_step_that_did_not_run_is_named_with_its_reason(self):
        self.configured(WATCH + '\n[[gate.step]]\nname = "needs a manifest"\nrun = ["true"]\n'
                                'when_exists = ["package.json"]\n'
                                '\n[[gate.step]]\nname = "push only"\nrun = ["true"]\ntiers = ["push"]\n')
        self.stage("b.txt", "b\n")
        result = self.commit_staged()
        self.assertAccepted(result, "not run: watch src: nothing changed under src/",
                            "not run: needs a manifest: no package.json in the tree")
        self.assertNotIn("push only", result.stdout + result.stderr)


class Linters(Files):
    def test_a_link_replaced_by_a_file_is_linted(self):
        self.configured(LINT)
        self.link("b.py", "app.py")
        self.commit_unchecked()
        self.git("push", "-q", "--no-verify", "origin", "main")
        (self.dir / "b.py").unlink()
        self.stage("b.py", BAD_PY)
        self.assertRefused(self.commit_staged(), "b.py", "TID251")
        self.commit_unchecked()
        self.assertRefused(self.push("main"), "b.py", "TID251")

    def test_a_file_replaced_by_a_dangling_link_passes(self):
        self.configured(LINT, **{"b.py": "y = 2\n", "b.sh": "echo b\n", "docs/b.md": "# B\n"})
        for name in ("b.py", "b.sh", "docs/b.md"):
            self.link(name, "nowhere")
        self.assertAccepted(self.commit_staged(), "All checks passed")

    def test_deleted_files_are_not_linted(self):
        for config in (LINT, EXPORT):
            with self.subTest(config):
                self.configured(config, **{"b.py": "y = 2\n", "b.sh": "echo b\n", "docs/b.md": "# B\n"})
                self.git("rm", "-q", "b.py", "b.sh", "docs/b.md")
                self.assertAccepted(self.commit_staged(), "All checks passed")
                self.assertAccepted(self.push("main"), "All checks passed")

    def refused_whatever_the_name(self, suffix, text, *findings):
        for config in (LINT, EXPORT):
            self.configured(config)
            for name in ODD_NAMES:
                with self.subTest(name, config=config):
                    self.stage(name + suffix, text)
                    self.assertRefused(self.commit_staged(), *findings)
                    self.git("rm", "-q", "-f", name + suffix)

    def test_ruff_reads_a_file_whatever_it_is_called(self):
        self.refused_whatever_the_name(".py", BAD_PY, "TID251")

    def test_the_file_baseline_reads_a_file_whatever_it_is_called(self):
        self.refused_whatever_the_name(".sh", BAD_SH, "SC2034 1 where the baseline allows 0")

    def test_the_doc_check_reads_a_file_whatever_it_is_called(self):
        self.refused_whatever_the_name(".md", DEAD_LINK, "no-such-file.md")

    def test_a_secret_is_found_whatever_the_file_is_called(self):
        for name in ODD_NAMES:
            with self.subTest(name):
                self.stage(name, SECRET)
                result = self.commit_staged()
                self.assertRefused(result, "gitleaks found a secret")
                self.assertNotIn(KEY_ID, result.stdout + result.stderr)
                self.git("rm", "-q", "-f", name)

    def test_a_file_named_like_an_option_is_linted(self):
        self.configured(LINT)
        self.stage("-h.py", BAD_PY)
        self.assertRefused(self.commit_staged(), "TID251")
        self.git("rm", "-q", "-f", "--", "-h.py")
        self.stage("-h.sh", BAD_SH)
        self.assertRefused(self.commit_staged(), "SC2034")

    def test_export_mode_reads_a_file_git_archive_would_leave_out(self):
        self.configured(EXPORT, **{".gitattributes": "b.py export-ignore\n"})
        self.stage("b.py", BAD_PY)
        self.assertRefused(self.commit_staged(), "b.py", "TID251")


class Settings(Files):
    """The checkout holds the temporary tree, so a tool that looks upwards for its settings would find the checkout's."""

    def test_an_untracked_ruff_config_is_not_used(self):
        self.configured(LINT)
        self.write("ruff.toml", 'exclude = ["*"]\n')
        self.stage("b.py", BAD_PY)
        self.assertRefused(self.commit_staged(), "TID251")
        self.commit_unchecked()
        self.assertRefused(self.push("main"), "TID251")

    def test_a_pyproject_without_ruff_settings_is_not_a_ruff_config(self):
        self.configured(LINT, **{"pyproject.toml": '[project]\nname = "x"\nversion = "1"\n'})
        self.write("ruff.toml", 'exclude = ["*"]\n')
        self.stage("b.py", BAD_PY)
        self.assertRefused(self.commit_staged(), "TID251")

    def test_the_repos_own_ruff_config_is_used(self):
        for name, text in (("ruff.toml", '[lint]\nselect = ["F401"]\n'), (".ruff.toml", '[lint]\nselect = ["F401"]\n'),
                           ("pyproject.toml", '[tool.ruff.lint]\nselect = ["F401"]\n')):
            for config in (LINT, EXPORT):
                with self.subTest(name, config=config):
                    self.configured(config, **{name: text})
                    self.stage("b.py", BAD_PY)
                    self.assertAccepted(self.commit_staged(), "All checks passed")
                    self.git("rm", "-q", "b.py", name)

    def test_a_nested_ruff_config_is_used(self):
        for config in (LINT, EXPORT):
            with self.subTest(config):
                self.configured(config, **{"old/ruff.toml": '[lint]\nselect = ["F401"]\n'})
                self.stage("old/b.py", BAD_PY)
                self.assertAccepted(self.commit_staged(), "All checks passed")
                self.stage("b.py", BAD_PY)
                self.assertRefused(self.commit_staged(), "TID251")
                self.git("rm", "-q", "-f", "old/b.py", "b.py")

    def test_the_stand_in_ruff_config_is_gone_before_the_repos_steps(self):
        self.configured(LINT + '\n[[gate.step]]\nname = "as committed"\nrun = ["test", "!", "-e", "ruff.toml"]\n')
        self.stage("b.py", "y = 2\n")
        self.assertAccepted(self.commit_staged(), "== as committed", "All checks passed")

    def test_an_untracked_shellcheckrc_is_not_used(self):
        self.configured(LINT)
        self.write(".shellcheckrc", "disable=all\n")
        self.stage("b.sh", BAD_SH)
        self.assertRefused(self.commit_staged(), "SC2034")

    def test_the_repos_own_shellcheckrc_is_used_the_nearest_one(self):
        for config in (LINT, EXPORT):
            with self.subTest(config):
                self.configured(config, **{"old/.shellcheckrc": "disable=SC2034\n"})
                self.stage("old/deep/b.sh", BAD_SH)
                self.assertAccepted(self.commit_staged(), "All checks passed")
                self.stage("b.sh", BAD_SH)
                self.assertRefused(self.commit_staged(), "b.sh: SC2034")
                self.git("rm", "-q", "-f", "old/deep/b.sh", "b.sh")

    def test_a_ruff_that_cannot_start_is_not_reported_as_findings(self):
        self.configured(LINT)
        self.stage("b.py", "y = 2\n")
        result = self.commit_staged(UV_CACHE_DIR=str(self.tmp / "empty-cache"))
        self.assertRefused(result, "Ruff could not run", "--install")
        self.assertNotIn("Ruff found", result.stdout + result.stderr)

    def test_the_ast_grep_rules_being_off_is_said_and_only_then(self):
        self.stage("b.py", "y = 2\n")
        result = self.commit_staged()
        self.assertAccepted(result, AST_GREP_OFF)
        self.assertEqual((result.stdout + result.stderr).count(AST_GREP_OFF), 1)
        self.assertAccepted(self.push("main"), AST_GREP_OFF)
        self.configured(LINT)
        self.stage("c.py", "z = 3\n")
        result = self.commit_staged()
        self.assertAccepted(result, "All checks passed")
        self.assertNotIn(AST_GREP_OFF, result.stdout + result.stderr)


class SkippedHooks(Files):
    """A commit made with --no-verify is judged when it is pushed."""

    def test_what_the_commit_hook_would_have_refused_is_refused_at_push(self):
        self.configured(LINT)
        for name, text, finding in (("s.env", f"AWS_ACCESS_KEY_ID={KEY_ID}\n", "gitleaks found a secret"),
                                    ("b.py", BAD_PY, "TID251"), ("b.sh", BAD_SH, "SC2034"),
                                    ("b.md", DEAD_LINK, "no-such-file.md"),
                                    ("c.py", "import os  # noqa: F401\n", "owner checks refused"),
                                    ("lintel.toml", CONFIG, "owner checks refused")):
            with self.subTest(name):
                self.git("checkout", "-q", "-B", "try", "main")
                self.stage(name, text)
                self.commit_unchecked()
                self.assertRefused(self.push("try"), finding)

    def test_a_later_commit_mends_a_lint_finding_but_not_a_secret_or_a_suppression(self):
        """The file checks read the pushed tip; the secret scan and the owner checks read each commit."""
        self.configured(LINT)
        for name, text, mended in (("b.py", BAD_PY, True), ("s.env", f"AWS_ACCESS_KEY_ID={KEY_ID}\n", False),
                                   ("c.py", "import os  # noqa: F401\n", False)):
            with self.subTest(name):
                self.git("checkout", "-q", "-B", f"mend-{name}", "main")
                self.stage(name, text)
                self.commit_unchecked()
                self.stage(name, "x = 1\n")
                self.commit_unchecked()
                result = self.push(f"mend-{name}")
                (self.assertAccepted if mended else self.assertRefused)(result)


class FirstCommit(Files):
    """With no parent to compare with, every file counts as new."""

    def fresh(self, config=CONFIG):
        """A new repo with the gate in place and nothing committed."""
        self.write("lintel.toml", config)
        shutil.rmtree(self.dir / ".git" / "refs" / "remotes", ignore_errors=True)
        self.git("checkout", "-q", "--orphan", "fresh")
        self.git("branch", "-q", "-D", "main")
        self.git("add", "-A")

    def test_a_clean_one_passes_and_says_what_it_left_out(self):
        self.fresh(LINT)
        self.assertAccepted(self.commit_staged(), "first commit", "owner checks run when it is pushed",
                            "All checks passed")

    def test_a_secret_in_it_is_refused(self):
        self.fresh()
        self.stage_secret()
        self.assertFound(self.commit_staged(), "gitleaks found a secret in the staged changes", "settings.env")

    def test_a_lint_finding_in_it_is_refused(self):
        self.fresh(LINT)
        self.stage("b.py", BAD_PY)
        self.assertRefused(self.commit_staged(), "b.py", "TID251")

    def test_the_repos_steps_run_on_it(self):
        self.fresh(WATCH)
        self.stage("src/a.txt", "a\n")
        self.assertAccepted(self.commit_staged(), "changed=", "src/a.txt")


if __name__ == "__main__":
    unittest.main()

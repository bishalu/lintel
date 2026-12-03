import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).with_name("baseline_guard.py")
FUTURE = "until=2999-01-01"
PAST = "until=2000-01-01"
Z40 = "0" * 40


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def new_repo():
    path = Path(tempfile.mkdtemp())
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@t")
    git(path, "config", "user.name", "t")
    return path


class BaselineGuard(unittest.TestCase):
    def setUp(self):
        self.dir = new_repo()
        self.write("app.py", "x = 1\n")
        self.write("eslint-suppressions.json", {"a.ts": {"lintel/one-logger": {"count": 2}}})
        self.commit("init")

    def write(self, name, content):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content) if isinstance(content, dict) else content)
        git(self.dir, "add", "-A")

    def commit(self, message):
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "--no-verify", "-m", message)
        return git(self.dir, "rev-parse", "HEAD")

    def guard(self, *args, cwd=None, **env):
        base = {k: v for k, v in os.environ.items() if k != "LINTEL_OWNER" and not k.startswith("PRE_COMMIT_")}
        return subprocess.run([sys.executable, "-I", str(GUARD), *args], cwd=cwd or self.dir, capture_output=True,
                              text=True, env={**base, **env})

    def assertFails(self, result, *texts):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for text in texts:
            self.assertIn(text, result.stdout)

    def assertPasses(self, result, *texts):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for text in texts:
            self.assertIn(text, result.stdout)

    # eslint-suppressions.json

    def test_repo_without_commits_passes(self):
        fresh = new_repo()
        (fresh / "app.py").write_text("import os  # noqa: F401\n")
        self.assertPasses(self.guard(cwd=fresh))

    def test_unchanged_and_shrinking_pass(self):
        self.assertPasses(self.guard())
        self.write("eslint-suppressions.json", {"a.ts": {"lintel/one-logger": {"count": 1}}})
        self.assertPasses(self.guard())

    def test_eslint_suppressions_growth_fails(self):
        self.write("eslint-suppressions.json", {"a.ts": {"lintel/one-logger": {"count": 2}},
                                                "b.ts": {"no-empty": {"count": 1}}})
        self.assertFails(self.guard(), "b.ts", "README.md#baselines")

    def test_deleting_a_baseline_fails_and_says_how_to_restore(self):
        (self.dir / "eslint-suppressions.json").unlink()
        self.assertFails(self.guard(LINTEL_OWNER="1"), "eslint-suppressions.json: deleted", "git checkout HEAD --")

    def test_creating_a_baseline_needs_the_owner(self):
        self.write("web/eslint-suppressions.json", {"b.ts": {"no-console": {"count": 40}}})
        self.assertFails(self.guard(), "web/eslint-suppressions.json", "LINTEL_OWNER=1", "README.md#baselines")
        self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed", "web/eslint-suppressions.json")

    def test_run_from_subdirectory_compares_the_same_file(self):
        self.write("svc/eslint-suppressions.json", {"a.ts": {"no-empty": {"count": 1}}})
        self.commit("svc")
        self.write("svc/eslint-suppressions.json", {"a.ts": {"no-empty": {"count": 9}}})
        self.assertFails(self.guard(cwd=self.dir / "svc"), "svc/eslint-suppressions.json")

    # inline suppressions

    def test_new_suppression_needs_the_owner_and_a_moved_one_passes(self):
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {FUTURE}\n")
        self.assertFails(self.guard(), "app.py", "LINTEL_OWNER=1", "README.md#suppressions")
        self.commit("seed")
        self.write("app.py", f"import os  # noqa: F401  reason=x; {FUTURE}\nx = 1\n")
        self.assertPasses(self.guard())

    def test_new_suppression_without_reason_and_until_fails_even_for_the_owner(self):
        for comment in ("# noqa: F401", "# noqa: F401  reason=x", f"# noqa: F401  {FUTURE}",
                        "# noqa: F401  reason=x; until=2999-13-45"):
            self.write("app.py", f"x = 1\nimport os  {comment}\n")
            self.assertFails(self.guard(LINTEL_OWNER="1"), "app.py", "reason=", "README.md#suppressions")

    def test_owner_approved_suppression_with_reason_and_until_passes_and_is_reported(self):
        line = f"import os  # noqa: F401  reason=re-export; {FUTURE}"
        self.write("app.py", f"x = 1\n{line}\n")
        self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed", "app.py", f"# noqa: F401  reason=re-export; {FUTURE}")

    def test_adoption_baseline_comments_pass_only_for_the_owner(self):
        self.write("app.py", "import os  # noqa: F401 reason=baseline\nimport sys  # noqa: F401 reason=baseline\n")
        self.write("web/eslint-suppressions.json", {"b.ts": {"no-console": {"count": 40}}})
        self.assertFails(self.guard(), "app.py", "LINTEL_OWNER=1")
        self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed", "reason=baseline")
        self.write("app.py", f"import os  # noqa: F401  reason=x; {FUTURE}\n")
        self.commit("dated")
        self.write("app.py", "import os  # noqa: F401 reason=baseline\n")
        self.assertFails(self.guard(), "app.py", "reason=")

    def test_expired_suppression_anywhere_fails(self):
        self.write("lib/old.py", f"import os  # noqa: F401  reason=x; {PAST}\n")
        self.commit("old")
        self.assertFails(self.guard(), "lib/old.py:1", "expired", "README.md#suppressions")
        self.assertFails(self.guard(LINTEL_OWNER="1"), "lib/old.py:1")

    def test_eslint_description_syntax_is_accepted(self):
        self.write("a.ts", f"// eslint-disable-next-line no-console -- logs to stderr; {FUTURE}\nconsole.log(1);\n"
                           f"// @ts-expect-error -- upstream type is wrong; {FUTURE}\nconst b: string = 1;\n")
        self.assertFails(self.guard(), "a.ts")
        self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed", "a.ts")

    def test_ast_grep_ignore_is_counted(self):
        self.write("app.py", f"x = 1  # ast-grep-ignore: no-getenv  reason=x; {FUTURE}\n")
        self.assertFails(self.guard(), "app.py")

    def test_extensionless_shell_script_is_counted(self):
        self.write("bin/run", "#!/usr/bin/env bash\npgrep -f foo  # ast-grep-ignore: no-pgrep-f\n")
        self.assertFails(self.guard(), "bin/run")
        self.write("bin/notes", "pgrep -f foo  # ast-grep-ignore: no-pgrep-f\n")
        self.write("bin/run", "#!/usr/bin/env bash\n")
        self.assertPasses(self.guard())

    def test_suppression_words_in_docs_are_not_suppressions(self):
        self.write("NOTES.md", f"Never add `# noqa` or `eslint-disable` to new code. `# noqa: X  reason=x; {PAST}`\n")
        self.commit("docs")
        self.write("NOTES.md", "Never add `# noqa` or `eslint-disable` to new code. Or `# noqa` again.\n")
        self.assertPasses(self.guard())

    def test_suppressions_are_found_whatever_the_users_diff_prefix_config(self):
        self.write("app.py", "x = 1\nimport os  # noqa: F401\n")
        for key in ("diff.mnemonicPrefix", "diff.noprefix"):
            with self.subTest(key=key):
                result = self.guard(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=key, GIT_CONFIG_VALUE_0="true")
                self.assertFails(result, "app.py", "lacks")

    def test_editing_an_existing_suppression_needs_the_owner(self):
        self.write("app.py", f"x = 1  # noqa: E501  reason=long url; {PAST}\n")
        self.commit("expired exception")
        for edited in (f"x = 1  # noqa: E501  reason=long url; {FUTURE}\n",
                       f"x = 1  # noqa: S603  reason=long url; {PAST}\n", f"x = 1  # noqa  reason=all; {FUTURE}\n"):
            with self.subTest(edited=edited):
                self.write("app.py", edited)
                self.assertFails(self.guard(), "app.py", "needs the owner")

    def test_uppercase_noqa_and_pyright_rule_overrides_are_suppressions(self):
        for line in ("import os  # NOQA: F401\n", "# pyright: reportUnknownMemberType=false\n"):
            with self.subTest(line=line):
                self.write("app.py", "x = 1\n" + line)
                self.assertFails(self.guard(), "app.py", "lacks")

    # lint config

    def test_any_lint_config_change_needs_the_owner(self):
        paths = ["ruff.toml", ".ruff.toml", "svc/ruff.toml", "eslint.config.js", "eslint.config.mjs",
                 "eslint.config.cjs", "eslint.config.ts", "eslint.config.mts", "pyrightconfig.json",
                 ".dependency-cruiser.js", ".dependency-cruiser.cjs", ".importlinter", "knip.json", "sgconfig.yml",
                 ".pre-commit-config.yaml", ".claude/settings.json", ".claude/hooks/guard.sh", "scripts/check"]
        for path in paths:
            self.write(path, "a = 1\n")
        self.commit("config")
        for path in paths:
            with self.subTest(path=path):
                self.write(path, "a = 2\n")
                self.assertFails(self.guard(), path, "LINTEL_OWNER=1", "README.md#lint-config")
                self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed", path)
                self.write(path, "a = 1\n")
        (self.dir / "knip.json").unlink()
        self.assertFails(self.guard(), "knip.json")
        self.write("knip.json", "a = 1\n")
        self.write("tools/lint/rules/x.yml", "id: x\n")
        self.assertPasses(self.guard())

    def test_gate_steps_in_package_json_and_tool_tables_need_the_owner(self):
        self.write("package.json", {"name": "a", "scripts": {"lint": "eslint ."}, "devDependencies": {"x": "1"}})
        self.write("pyproject.toml", '[project]\nname = "a"\n')
        self.commit("manifests")
        self.write("package.json", {"name": "a", "scripts": {"lint": "eslint ."}, "devDependencies": {"x": "2"}})
        self.assertPasses(self.guard())
        self.write("package.json", {"name": "a", "scripts": {"lint": "eslint . || true"}, "devDependencies": {"x": "1"}})
        self.assertFails(self.guard(), "package.json: scripts.lint changed", "LINTEL_OWNER=1")
        self.write("package.json", {"name": "a", "scripts": {"lint": "eslint ."}, "devDependencies": {"x": "1"}})
        for table in ('[tool.pytest.ini_options]\naddopts = "-k nothing"\n', '[tool.vulture]\nexclude = ["src/"]\n'):
            with self.subTest(table=table):
                self.write("pyproject.toml", '[project]\nname = "a"\n' + table)
                self.assertFails(self.guard(), "pyproject.toml", "tool.")
        self.write("pyproject.toml", '[project]\nname = "a"\n')
        self.write("vitest.config.ts", "export default {}\n")
        self.assertFails(self.guard(), "vitest.config.ts")

    def test_moving_the_lintel_submodule_needs_the_owner(self):
        rules = new_repo()
        git(rules, "commit", "-q", "--allow-empty", "-m", "v1")
        v1 = git(rules, "rev-parse", "HEAD")
        git(rules, "commit", "-q", "--allow-empty", "-m", "v2")
        git(self.dir, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(rules), ".lint-config")
        self.commit("pin lintel")
        git(self.dir / ".lint-config", "checkout", "-q", v1)
        self.assertFails(self.guard(), ".lint-config", "LINTEL_OWNER=1")
        self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed", ".lint-config")
        git(self.dir / ".lint-config", "checkout", "-q", "-")
        self.write(".gitmodules", (self.dir / ".gitmodules").read_text().replace(str(rules), "https://example.com/x.git"))
        self.assertFails(self.guard(), ".gitmodules")

    def test_tsconfig_fails_only_when_a_strict_flag_is_turned_off(self):
        self.write("tsconfig.json", {"compilerOptions": {"strict": True, "target": "es2022"}})
        self.write("web/tsconfig.app.json", {"compilerOptions": {"noUncheckedIndexedAccess": True}})
        self.commit("ts")
        self.write("tsconfig.json", {"compilerOptions": {"strict": True, "target": "es2024"}})
        self.assertPasses(self.guard())
        self.write("tsconfig.json", {"compilerOptions": {"strict": True, "target": "es2024"}, "exclude": ["src/legacy"]})
        self.assertFails(self.guard(), "tsconfig.json", "exclude changed")
        self.write("tsconfig.json", {"compilerOptions": {"strict": False, "target": "es2024"}})
        self.assertFails(self.guard(), "tsconfig.json", "strict")
        self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed")
        self.write("tsconfig.json", {"compilerOptions": {"strict": True, "target": "es2022"}})
        self.write("web/tsconfig.app.json", {"compilerOptions": {}})
        self.assertFails(self.guard(), "web/tsconfig.app.json", "noUncheckedIndexedAccess")

    def test_pyproject_fails_only_when_a_lint_table_changes(self):
        self.write("pyproject.toml", '[project]\nname = "a"\n[tool.ruff.lint]\nselect = ["E", "F"]\n')
        self.commit("pyproject")
        self.write("pyproject.toml", '[project]\nname = "b"\n[tool.ruff.lint]\nselect = ["E", "F"]\n')
        self.assertPasses(self.guard())
        for table in ('[tool.ruff.lint]\nselect = ["E"]\n', '[tool.ruff.lint]\nselect = ["E", "F"]\n[tool.pyright]\nx = 1\n'):
            self.write("pyproject.toml", '[project]\nname = "a"\n' + table)
            self.assertFails(self.guard(), "pyproject.toml", "tool.")
            self.assertPasses(self.guard(LINTEL_OWNER="1"), "allowed")

    # pre-push range mode

    def test_range_mode_catches_a_commit_made_with_no_verify(self):
        base = git(self.dir, "rev-parse", "HEAD")
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {FUTURE}\n")
        self.commit("sneak")
        self.write("other.py", "y = 2\n")
        head = self.commit("later")
        self.write("app.py", "x = 1\n")  # the working tree must not matter
        self.assertFails(self.guard("--base", base, "--head", head), "app.py")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=base, PRE_COMMIT_TO_REF=head), "app.py")
        self.assertPasses(self.guard("--pre-push", PRE_COMMIT_FROM_REF=base, PRE_COMMIT_TO_REF=head,
                                     LINTEL_OWNER="1"), "allowed")
        self.assertPasses(self.guard("--base", head, "--head", head))
        self.assertPasses(self.guard("--pre-push", PRE_COMMIT_FROM_REF=head, PRE_COMMIT_TO_REF=head))

    def test_new_branch_compares_against_the_remote_default_or_the_root(self):
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {FUTURE}\n")
        self.commit("on main before the remote existed")
        git(self.dir, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("feature.py", "y = 1\n")
        head = self.commit("clean feature commit")
        self.assertPasses(self.guard("--pre-push", PRE_COMMIT_FROM_REF=Z40, PRE_COMMIT_TO_REF=head))
        self.assertPasses(self.guard("--pre-push"))
        self.write("feature.py", f"import os  # noqa: F401  reason=x; {FUTURE}\n")
        head = self.commit("sneak")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=Z40, PRE_COMMIT_TO_REF=head), "feature.py")
        git(self.dir, "update-ref", "-d", "refs/remotes/origin/main")
        result = self.guard("--pre-push", PRE_COMMIT_FROM_REF=Z40, PRE_COMMIT_TO_REF=head)
        self.assertFails(result, "app.py", "feature.py")


    def test_pre_push_checks_only_commits_not_already_on_a_remote(self):
        pushed = git(self.dir, "rev-parse", "HEAD")
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("feature.py", "y = 1\n")
        self.commit("feature work")
        git(self.dir, "update-ref", "refs/remotes/origin/feature", "HEAD")
        feature_tip = git(self.dir, "rev-parse", "HEAD")
        git(self.dir, "checkout", "-q", "main")
        self.write("ruff.toml", "line-length = 120\n")
        self.commit("owner-approved config on main")
        git(self.dir, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.dir, "checkout", "-q", "feature")
        git(self.dir, "merge", "-q", "--no-edit", "main")
        head = git(self.dir, "rev-parse", "HEAD")
        self.assertPasses(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature_tip, PRE_COMMIT_TO_REF=head))
        self.write("feature.py", "import os  # noqa: F401\n")
        head = self.commit("sneak after the merge")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature_tip, PRE_COMMIT_TO_REF=head),
                         "feature.py")
        self.assertNotEqual(pushed, head)


if __name__ == "__main__":
    unittest.main()

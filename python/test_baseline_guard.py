import errno
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).with_name("baseline_guard.py")
FUTURE = "until=2999-01-01"
PAST = "until=2000-01-01"
Z40 = "0" * 40
FAILING_GIT = """#!/bin/sh
n=$(( $(cat "$GIT_CALLS") + 1 ))
echo "$n" > "$GIT_CALLS"
if [ "$n" = "$GIT_FAIL_AT" ] && [ "$GIT_FAIL_STATUS" = 0 ]; then  # git's answer, with an error it reports and exits 0
  word=error; [ "${{LC_ALL:-}}" = C ] || word="${{GIT_ERROR_WORD:-error}}"  # gettext translates it, but not under C
  {git} "$@"; echo "$word: injected failure" >&2; exit 0
fi
if [ "$n" = "$GIT_FAIL_AT" ]; then echo "fatal: injected failure" >&2; exit "$GIT_FAIL_STATUS"; fi
for arg in "$@"; do [ "$arg" = "${{GIT_SILENT:-}}" ] && exit 0; done  # this subcommand succeeds, printing nothing
exec {git} "$@"
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def temp_dir(case):
    """A fresh directory that is removed when case ends, pass or fail."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(tmp.name)


def new_repo(case):
    path = temp_dir(case)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@t")
    git(path, "config", "user.name", "t")
    return path


class BaselineGuard(unittest.TestCase):
    def setUp(self):
        self.dir = new_repo(self)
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
        fresh = new_repo(self)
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
        rules = new_repo(self)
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

    # merges: only what git's own merge of the parents would not give is the merge's change

    def write_json(self, name, content):
        self.write(name, json.dumps(content, indent=1) + "\n")

    def branch_then_advance_main(self):
        """feature branches off main, then main gains owner-approved gate changes and pre-adoption suppressions."""
        self.write("ruff.toml", "line-length = 100\n")
        self.write_json("package.json", {"name": "a", "scripts": {"lint": "eslint .", "x": "x", "test": "vitest"}})
        self.write_json("eslint-suppressions.json", {"a.ts": {"no-console": {"count": 2}}, "b.ts": {"no-empty": {"count": 1}}})
        self.commit("gate files")
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("feature.py", "y = 1\n")
        self.write_json("package.json", {"name": "a", "scripts": {"lint": "eslint .", "x": "x", "test": "vitest run"}})
        self.write_json("eslint-suppressions.json", {"a.ts": {"no-console": {"count": 1}}, "b.ts": {"no-empty": {"count": 1}}})
        feature = self.commit("feature work, its gate edits approved on the branch")
        git(self.dir, "update-ref", "refs/remotes/origin/feature", feature)
        git(self.dir, "checkout", "-q", "main")
        self.write("ruff.toml", "line-length = 120\n")
        self.write(".claude/settings.json", "{}\n")
        self.write("app.py", "x = 1\nimport os  # noqa: F401\n")
        self.write("web/a.ts", "// eslint-disable-next-line no-console\nconsole.log(1);\n")
        self.write_json("package.json", {"name": "a", "scripts": {"lint": "eslint . --max-warnings 0", "x": "x",
                                                                 "test": "vitest"}})
        self.write_json("eslint-suppressions.json", {"a.ts": {"no-console": {"count": 2}}, "b.ts": {"no-empty": {"count": 1}},
                                                     "c.ts": {"no-empty": {"count": 3}}})
        main = self.commit("owner-approved changes on main")
        git(self.dir, "update-ref", "refs/remotes/origin/main", main)
        git(self.dir, "checkout", "-q", "feature")
        return feature

    def snapshot(self):
        return git(self.dir, "commit-tree", git(self.dir, "write-tree"), "-p", "HEAD", "-m", "index")

    def test_a_merge_that_only_brings_in_main_needs_nothing_from_the_owner(self):
        feature = self.branch_then_advance_main()
        git(self.dir, "merge", "-q", "--no-commit", "--no-ff", "main")
        for result in (self.guard(), self.guard("--base", "HEAD", "--head", self.snapshot())):
            self.assertPasses(result)
            self.assertNotIn("allowed", result.stdout)
        head = self.commit("merge main")
        result = self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature, PRE_COMMIT_TO_REF=head)
        self.assertPasses(result)
        self.assertNotIn("allowed", result.stdout)
        self.write("ruff.toml", "line-length = 80\n")
        self.assertFails(self.guard(), "ruff.toml", "LINTEL_OWNER=1")

    def test_a_merge_is_judged_on_what_differs_from_every_parent(self):
        self.branch_then_advance_main()
        git(self.dir, "merge", "-q", "--no-commit", "--no-ff", "main")
        edits = [("feature.py", "y = 1\n", "y = 1\nimport sys  # noqa: F401\n", "lacks"),
                 ("ruff.toml", "line-length = 120\n", "line-length = 80\n", "ruff.toml: changed: needs the owner"),
                 ("package.json", '"x": "x"', '"x": "y"', "scripts.x changed"),
                 ("eslint-suppressions.json", '"count": 3', '"count": 4', "c.ts [no-empty] 3 -> 4")]
        for path, old, new, text in edits:
            with self.subTest(path=path):
                before = (self.dir / path).read_text()
                self.assertIn(old, before)
                self.write(path, before.replace(old, new))
                self.assertFails(self.guard(), text)
                self.assertFails(self.guard("--base", "HEAD", "--head", self.snapshot()), text)
                self.write(path, before)
        self.assertPasses(self.guard())

    def test_a_conflict_resolution_is_judged_line_by_line(self):
        self.branch_then_advance_main()
        self.write("app.py", "x = 2\n")
        feature = self.commit("feature edits app.py")
        git(self.dir, "update-ref", "refs/remotes/origin/feature", feature)
        result = subprocess.run(["git", "merge", "-q", "--no-ff", "main"], cwd=self.dir, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0, "expected a conflict in app.py")
        self.write("app.py", "x = 2\nimport os  # noqa: F401\n")
        self.assertPasses(self.guard())
        self.write("app.py", "x = 2\nimport os  # noqa: F401\nimport sys  # noqa: F401\n")
        self.assertFails(self.guard(), "app.py: `# noqa: F401` lacks")
        self.write("app.py", "x = 2\nimport os  # noqa: F401\nimport sys  # noqa: E402\n")
        result = self.guard()
        self.assertFails(result, "app.py: `# noqa: E402` lacks")
        self.assertNotIn("F401", result.stdout)
        head = self.commit("merge main, sneaking a suppression into the resolution")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature, PRE_COMMIT_TO_REF=head), "E402")

    def test_an_octopus_merge_accepts_each_paths_version_from_any_parent(self):
        self.write("ruff.toml", "line-length = 100\n")
        self.commit("gate file")
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("feature.py", "y = 1\n")
        feature = self.commit("feature work")
        for branch, path, content in (("one", "ruff.toml", "line-length = 120\n"),
                                      ("two", "app.py", "x = 1\nimport os  # noqa: F401\n")):
            git(self.dir, "checkout", "-q", "-b", branch, "main")
            self.write(path, content)
            git(self.dir, "update-ref", f"refs/remotes/origin/{branch}", self.commit(branch))
        git(self.dir, "checkout", "-q", "feature")
        git(self.dir, "merge", "-q", "--no-commit", "one", "two")
        self.assertEqual(len((self.dir / ".git" / "MERGE_HEAD").read_text().split()), 2)
        self.assertPasses(self.guard())
        self.write("ruff.toml", "line-length = 80\n")
        self.assertFails(self.guard(), "ruff.toml")
        self.write("ruff.toml", "line-length = 120\n")
        head = self.commit("octopus")
        self.assertEqual(len(git(self.dir, "rev-list", "--parents", "-n1", head).split()), 4)
        self.assertPasses(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature, PRE_COMMIT_TO_REF=head))

    def test_a_merge_that_takes_back_a_stale_parents_copy_reverts_main_and_fails(self):
        self.branch_then_advance_main()
        git(self.dir, "checkout", "-q", "-b", "stale", "main~1")
        self.write("stale.py", "z = 1\n")
        stale = self.commit("a branch from before main's owner-approved changes")
        git(self.dir, "checkout", "-q", "main")
        self.write("ruff.toml", "line-length = 88\n")
        self.write("app.py", "x = 1\n")
        self.write_json("eslint-suppressions.json", {"a.ts": {"no-console": {"count": 2}}, "b.ts": {"no-empty": {"count": 1}}})
        main = self.commit("owner tightens ruff, drops the noqa and the c.ts entry")
        git(self.dir, "update-ref", "refs/remotes/origin/main", main)
        git(self.dir, "merge", "-q", "--no-commit", "--no-ff", "stale")
        self.assertPasses(self.guard())
        git(self.dir, "checkout", "main~1", "--", "ruff.toml", "app.py", "eslint-suppressions.json")
        texts = ("ruff.toml: changed", "app.py: `# noqa: F401`", "c.ts [no-empty] 0 -> 3")
        self.assertFails(self.guard(), *texts)
        head = self.commit("merge stale, taking back its copies")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=main, PRE_COMMIT_TO_REF=head), *texts)
        git(self.dir, "reset", "-q", "--hard", main)
        (self.dir / ".git" / "MERGE_HEAD").write_text(git(self.dir, "rev-parse", "main~1") + "\n")
        git(self.dir, "checkout", "main~1", "--", "ruff.toml")
        self.assertFails(self.guard(), "ruff.toml: changed")
        self.assertTrue(stale)

    def test_a_merge_of_unrelated_history_cannot_delete_the_gate(self):
        self.write("ruff.toml", "line-length = 100\n")
        main = self.commit("gate file")
        git(self.dir, "update-ref", "refs/remotes/origin/main", main)
        git(self.dir, "checkout", "-q", "--orphan", "orphan")
        git(self.dir, "rm", "-q", "-r", "--cached", ".")
        for path in ("app.py", "ruff.toml", "eslint-suppressions.json"):
            (self.dir / path).unlink()
        self.write("only.py", "o = 1\n")
        self.commit("unrelated root")
        git(self.dir, "checkout", "-q", "main")
        git(self.dir, "merge", "-q", "--no-commit", "--allow-unrelated-histories", "orphan")
        self.assertPasses(self.guard())
        git(self.dir, "rm", "-q", "ruff.toml", "eslint-suppressions.json")
        self.assertFails(self.guard(), "ruff.toml: changed", "eslint-suppressions.json: deleted")

    def test_a_merge_that_puts_a_directory_where_main_changed_lint_config_is_judged(self):
        self.write("ruff.toml", "line-length = 100\n")
        self.commit("gate file")
        git(self.dir, "checkout", "-q", "-b", "feature")
        git(self.dir, "rm", "-q", "ruff.toml")
        self.write("ruff.toml/notes.md", "a directory where the file was\n")
        feature = self.commit("a directory in ruff.toml's place")
        git(self.dir, "checkout", "-q", "main")
        self.write("ruff.toml", "line-length = 88\n")
        git(self.dir, "update-ref", "refs/remotes/origin/main", self.commit("owner tightens ruff"))
        git(self.dir, "checkout", "-q", "feature")
        subprocess.run(["git", "merge", "-q", "--no-ff", "--no-commit", "main"], cwd=self.dir, capture_output=True)
        for aside in self.dir.glob("ruff.toml~*"):
            aside.unlink()
        git(self.dir, "add", "-A")
        self.assertFalse((self.dir / "ruff.toml").is_file())
        self.assertFails(self.guard(), "ruff.toml: changed")
        head = self.commit("merge main, keeping the directory")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature, PRE_COMMIT_TO_REF=head),
                         "ruff.toml: changed")

    def test_a_conflict_resolution_in_a_file_with_a_non_ascii_name_is_judged(self):
        self.write("café.py", "x = 1\n")
        self.commit("café")
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("café.py", "x = 2\n")
        feature = self.commit("feature edits café.py")
        git(self.dir, "checkout", "-q", "main")
        self.write("café.py", "x = 3\n")
        git(self.dir, "update-ref", "refs/remotes/origin/main", self.commit("main edits café.py"))
        git(self.dir, "checkout", "-q", "feature")
        result = subprocess.run(["git", "merge", "-q", "--no-ff", "main"], cwd=self.dir, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0, "expected a conflict in café.py")
        self.write("café.py", "x = 3\nimport os  # noqa: F401\n")
        self.assertFails(self.guard(), "café.py: `# noqa: F401` lacks")
        head = self.commit("merge main, with a suppression in the resolution")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature, PRE_COMMIT_TO_REF=head), "F401")

    def test_a_merge_cannot_turn_off_a_strict_flag_that_one_parent_lacks(self):
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("feature.py", "y = 1\n")
        self.commit("feature from before the tsconfig")
        git(self.dir, "checkout", "-q", "main")
        self.write_json("tsconfig.json", {"compilerOptions": {"strict": True}, "include": ["src"]})
        main = self.commit("tsconfig")
        git(self.dir, "update-ref", "refs/remotes/origin/main", main)
        git(self.dir, "merge", "-q", "--no-commit", "--no-ff", "feature")
        self.assertPasses(self.guard())
        self.write_json("tsconfig.json", {"compilerOptions": {"strict": False}, "include": ["src"]})
        self.assertFails(self.guard(), "tsconfig.json: compilerOptions.strict turned off")

    def test_a_clean_merge_of_both_sides_edits_needs_nothing_but_dropping_one_side_does(self):
        self.write("ruff.toml", "line-length = 100\n\n\n[lint]\nselect = ['E']\n")
        self.commit("gate file")
        git(self.dir, "checkout", "-q", "-b", "feature")
        self.write("ruff.toml", "line-length = 120\n\n\n[lint]\nselect = ['E']\n")
        self.commit("feature's approved ruff edit")
        git(self.dir, "checkout", "-q", "main")
        self.write("ruff.toml", "line-length = 100\n\n\n[lint]\nselect = ['E', 'F']\n")
        main = self.commit("main's approved ruff edit")
        git(self.dir, "update-ref", "refs/remotes/origin/main", main)
        git(self.dir, "merge", "-q", "--no-commit", "--no-ff", "feature")
        self.assertIn("line-length = 120", (self.dir / "ruff.toml").read_text())
        self.assertPasses(self.guard())
        git(self.dir, "checkout", "feature", "--", "ruff.toml")
        self.assertFails(self.guard(), "ruff.toml: changed")

    def test_a_merge_head_that_is_not_a_commit_stops_the_guard(self):
        (self.dir / ".git" / "MERGE_HEAD").write_text("f" * 40 + "\n")
        result = self.guard()
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("MERGE_HEAD names an unknown commit", result.stdout)

    # git errors: the guard cannot judge a change it cannot read, so every git failure stops it (exit 2)

    def guard_with_git_failing_at(self, call, *args, cwd=None, status=128, **env):
        """The guard, with its call-th git invocation failing with `status` and an error message (0: none fails); also
        returns how many git calls it made. Status 1 with a message is an error too, not "no match" or "no such ref"."""
        bin_dir = temp_dir(self)
        (bin_dir / "git").write_text(FAILING_GIT.format(git=shutil.which("git")))
        (bin_dir / "git").chmod(0o755)
        (bin_dir / "calls").write_text("0\n")
        result = self.guard(*args, cwd=cwd, PATH=f"{bin_dir}:{os.environ['PATH']}", GIT_CALLS=str(bin_dir / "calls"),
                            GIT_FAIL_AT=str(call), GIT_FAIL_STATUS=str(status), **env)
        return result, int((bin_dir / "calls").read_text())

    def assertEveryGitFailureFailsClosed(self, *args, cwd=None, **env):
        result, calls = self.guard_with_git_failing_at(0, *args, cwd=cwd, **env)
        self.assertGreater(calls, 3, result.stdout + result.stderr)
        for call, status in ((call, status) for call in range(1, calls + 1) for status in (128, 1, 0)):
            with self.subTest(args=args, call=call, status=status):
                result, _ = self.guard_with_git_failing_at(call, *args, cwd=cwd, status=status, **env)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("injected failure", result.stdout)
                self.assertIn("fails closed", result.stdout)
                self.assertNotIn("Traceback", result.stderr)

    def test_a_git_error_in_merge_judging_fails_closed(self):
        self.branch_then_advance_main()
        git(self.dir, "checkout", "-q", "-b", "stale", "main~1")
        self.write("stale.py", "z = 1\n")
        self.commit("a branch from before main's owner-approved changes")
        git(self.dir, "checkout", "-q", "main")
        self.write("app.py", "x = 1\n")
        main = self.commit("owner drops the noqa")
        git(self.dir, "update-ref", "refs/remotes/origin/main", main)
        git(self.dir, "merge", "-q", "--no-commit", "--no-ff", "stale")
        git(self.dir, "checkout", "main~1", "--", "app.py")
        self.assertFails(self.guard(), "app.py: `# noqa: F401`")
        self.assertEveryGitFailureFailsClosed()
        self.assertEveryGitFailureFailsClosed("--base", "HEAD", "--head", self.snapshot())
        result, _ = self.guard_with_git_failing_at(0, GIT_SILENT="merge-tree")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("`git merge-tree` printed no merged tree", result.stdout)
        head = self.commit("merge stale, taking back its noqa")
        self.assertEveryGitFailureFailsClosed("--pre-push", PRE_COMMIT_FROM_REF=main, PRE_COMMIT_TO_REF=head)

    @unittest.skipIf(os.geteuid() == 0, "root reads a file whatever its mode")
    def test_a_working_tree_file_or_merge_head_that_cannot_be_read_fails_closed(self):
        self.write("deploy", "#!/bin/bash\necho hi\n")
        self.commit("a script")
        self.unreadable("deploy")
        try:
            result = self.guard()
        finally:
            (self.dir / "deploy").chmod(0o644)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("cannot read deploy", result.stdout)
        self.write("pkg/a.py", "x = 1\n")
        self.commit("a package")
        (self.dir / "pkg").chmod(0o600)
        try:
            result = self.guard()
        finally:
            (self.dir / "pkg").chmod(0o755)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("cannot read pkg/a.py", result.stdout)
        (self.dir / ".git" / "MERGE_HEAD").mkdir()
        result = self.guard()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("MERGE_HEAD", result.stdout)

    def test_every_git_failure_in_a_plain_commit_fails_closed(self):
        self.write("tsconfig.json", {"compilerOptions": {"strict": True}})
        self.commit("tsconfig")
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {FUTURE}\n")
        self.write("tsconfig.json", {"compilerOptions": {"strict": False}})
        self.assertEveryGitFailureFailsClosed()
        self.assertEveryGitFailureFailsClosed(LINTEL_OWNER="1")

    def test_every_git_failure_in_a_repo_without_commits_fails_closed(self):
        fresh = new_repo(self)
        (fresh / "app.py").write_text("import os  # noqa: F401\n")
        self.assertPasses(self.guard(cwd=fresh))
        self.assertEveryGitFailureFailsClosed(cwd=fresh)

    def test_a_merge_with_no_merge_base_in_a_shallow_clone_fails_closed(self):
        git(self.dir, "checkout", "-q", "-b", "stale")
        self.write("stale.py", "z = 1\n")
        self.commit("stale")
        git(self.dir, "checkout", "-q", "main")
        self.write("app.py", "x = 1\nimport os  # noqa: F401  reason=x; " + FUTURE + "\n")
        self.commit("owner-approved noqa")
        for n in range(3):
            self.write("more.py", f"m = {n}\n")
            self.commit(f"more {n}")
        shallow = temp_dir(self) / "shallow"
        git(self.dir.parent, "clone", "-q", "--depth", "2", "--no-single-branch", f"file://{self.dir}", str(shallow))
        git(shallow, "config", "user.email", "t@t")
        git(shallow, "config", "user.name", "t")
        self.assertEqual(git(shallow, "rev-parse", "--is-shallow-repository"), "true")
        subprocess.run(["git", "merge", "-q", "--no-commit", "--no-ff", "--allow-unrelated-histories", "origin/stale"],
                       cwd=shallow, capture_output=True, text=True)
        self.assertTrue((shallow / ".git" / "MERGE_HEAD").exists())
        result = self.guard(cwd=shallow)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("git fetch --unshallow", result.stdout)

    def test_a_diff_attribute_cannot_hide_a_suppression(self):
        self.write(".gitattributes", "*.py -diff\n*.min.js -diff\n")
        self.write("app.py", "x = 1\nimport os  # noqa: F401\n")
        self.write("web/app.min.js", "var a=1;\n")
        self.assertFails(self.guard(), "app.py: `# noqa: F401` lacks")
        self.write("app.py", "x = 1\n")
        self.commit("the attributes")
        self.write("web/app.min.js", "var a=2;\n")
        self.assertPasses(self.guard())
        self.write("web/app.min.js", "var a=2; // eslint-disable-line\n")
        self.assertFails(self.guard(), "web/app.min.js: `eslint-disable-line` lacks")
        self.write("web/app.min.js", "var a=2;\n")
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {FUTURE}\n")
        self.commit("an approved suppression")
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {PAST}\n")
        self.assertFails(self.guard(LINTEL_OWNER="1"), "app.py:2: expired")
        head = self.commit("it expires")
        self.assertFails(self.guard("--base", head, "--head", head), "app.py:2: expired")

    def test_a_textconv_driver_cannot_hide_a_suppression(self):
        self.write(".gitattributes", "*.py diff=strip\n")
        self.commit("attribute")
        git(self.dir, "config", "diff.strip.textconv", "sed s/noqa//")
        self.write("app.py", "x = 1\nimport os  # noqa: F401\n")
        self.assertFails(self.guard(), "app.py: `# noqa: F401` lacks")

    def test_lines_that_look_like_diff_headers_or_line_breaks_cannot_hide_a_suppression(self):
        self.write("app.py", "x = 1\n++ b/notes.md\nimport os  # noqa: F401\n")
        self.assertFails(self.guard(), "app.py: `# noqa: F401` lacks")
        self.write("app.py", "x = 1\ny = 2  \u2028# noqa: E501\n")
        self.assertFails(self.guard(), "app.py: `# noqa: E501` lacks")

    def test_a_sha256_repo_judges_root_commits_and_unrelated_merges(self):
        repo = temp_dir(self)
        git(repo, "init", "-q", "-b", "main", "--object-format=sha256")
        git(repo, "config", "user.email", "t@t")
        git(repo, "config", "user.name", "t")
        (repo / "app.py").write_text("import os  # noqa: F401\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "--no-verify", "-m", "root")
        head = git(repo, "rev-parse", "HEAD")
        self.assertFails(self.guard("--pre-push", cwd=repo, PRE_COMMIT_FROM_REF="0" * 64, PRE_COMMIT_TO_REF=head),
                         "app.py: `# noqa: F401` lacks")

    def test_context_lines_git_adds_cannot_hide_the_next_files_suppression(self):
        self.write("a.py", "".join(f"v{n} = {n}\n" for n in range(20)))
        self.write("b.py", "x = 1\n")
        self.commit("two files")
        self.write("a.py", "".join(f"v{n} = {n + (n in (2, 8))}\n" for n in range(20)))
        self.write("b.py", "x = 1\nimport os  # noqa: F401\n")
        git(self.dir, "config", "diff.interHunkContext", "10")
        self.assertFails(self.guard(), "b.py: `# noqa: F401` lacks")
        git(self.dir, "config", "--unset", "diff.interHunkContext")
        self.assertFails(self.guard(GIT_DIFF_OPTS="-u3"), "b.py: `# noqa: F401` lacks")

    def test_a_diff_attribute_cannot_hide_a_suppression_in_a_script_without_a_suffix(self):
        self.write(".gitattributes", "scripts/deploy -diff\n")
        self.write("scripts/deploy", "#!/bin/bash\necho hi\n")
        self.commit("a script")
        self.write("scripts/deploy", "#!/bin/bash\necho hi  # ast-grep-ignore\n")
        self.assertFails(self.guard(), "scripts/deploy: `ast-grep-ignore` lacks")
        self.write("scripts/deploy", f"#!/bin/bash\necho hi  # ast-grep-ignore reason=x; {PAST}\n")
        head = self.commit("it expires")
        self.assertFails(self.guard("--base", head, "--head", head), "scripts/deploy:2: expired")

    def test_a_conflicted_gate_file_with_a_quoted_name_is_judged_as_committed(self):
        for name in ("web/ruff.toml", 'we"b/ruff.toml'):
            git(self.dir, "checkout", "-q", "main")
            self.write(name, "line-length = 100\n")
            start = self.commit(f"{name} gate file")
            git(self.dir, "checkout", "-q", "-b", f"side-{len(name)}")
            self.write(name, "line-length = 110\n")
            side = self.commit("side")
            git(self.dir, "checkout", "-q", "-b", f"feature-{len(name)}", start)
            self.write(name, "line-length = 120\n")
            feature = self.commit("feature")
            for ref, sha in (("side", side), ("feature", feature)):
                git(self.dir, "update-ref", f"refs/remotes/origin/{ref}-{len(name)}", sha)
            subprocess.run(["git", "merge", "-q", "--no-ff", side], cwd=self.dir, capture_output=True, check=False)
            tree = subprocess.run(["git", "merge-tree", "--write-tree", feature, side], cwd=self.dir,
                                  capture_output=True, text=True, check=False).stdout.split("\n")[0]
            (self.dir / name).write_bytes(subprocess.run(["git", "cat-file", "blob", f"{tree}:{name}"], cwd=self.dir,
                                                         capture_output=True, check=True).stdout)
            head = self.commit("merge, keeping merge-tree's conflicted version")
            self.assertFails(self.guard("--pre-push", PRE_COMMIT_FROM_REF=feature, PRE_COMMIT_TO_REF=head),
                             f"{name}: changed")

    def test_renaming_a_script_without_a_suffix_keeps_its_judged_suppressions(self):
        self.write("deploy", "#!/bin/bash\necho hi  # ast-grep-ignore\n")
        base = self.commit("a suppression from before lintel")
        (self.dir / "deploy").rename(self.dir / "deploy.sh")
        self.assertPasses(self.guard("--base", base, "--head", self.commit("rename")))

    def test_a_carriage_return_cannot_split_a_suppression_off_its_line(self):
        self.write("app.js", "var a = 1;\n")
        self.commit("js")
        self.write("app.js", "var a = 1;\r// eslint-disable-next-line no-console\nconsole.log(a);\n")
        self.assertFails(self.guard(), "app.js: `eslint-disable-next-line no-console` lacks")

    @unittest.skipIf(os.geteuid() == 0, "root reads a file whatever its mode")
    def unreadable(self, name):
        """Make a committed file unreadable, its index entry old enough that git diff trusts it without reading it."""
        git(self.dir, "config", "core.trustctime", "false")
        git(self.dir, "config", "core.checkStat", "minimal")
        before = (self.dir / name).stat().st_mtime - 60
        os.utime(self.dir / name, (before, before))
        git(self.dir, "update-index", "--refresh")
        (self.dir / name).chmod(0)

    def test_a_file_git_grep_cannot_read_fails_closed(self):
        self.write("a.py", f"import os  # noqa: F401  reason=x; {FUTURE}\n")
        self.write("b.py", f"import os  # noqa: F401  reason=x; {PAST}\n")
        self.commit("suppressions")
        self.unreadable("b.py")
        try:
            result = self.guard(LINTEL_OWNER="1")
        finally:
            (self.dir / "b.py").chmod(0o644)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("`git grep", result.stdout)
        self.assertIn("b.py", result.stdout)

    def test_paths_git_quotes_are_judged(self):
        self.write("we\tird.py", "y = 1\n")
        self.write("a b.py", "y = 1\n")
        self.write("c d\\e.py", "y = 1\n")
        self.write('we"b/eslint-suppressions.json', {"a.ts": {"no-empty": {"count": 1}}})
        base = self.commit("odd names")
        self.write("we\tird.py", "y = 1\nimport os  # noqa: F401\n")
        self.write("a b.py", "y = 1\nimport os  # noqa: E401\n")
        self.write("c d\\e.py", "y = 1\nimport os  # noqa: E402\n")
        self.write('we"b/eslint-suppressions.json', {"a.ts": {"no-empty": {"count": 5}}})
        self.write("svc\tb/ruff.toml", "x = 1\n")
        result = self.guard()
        self.assertFails(result, "we\tird.py: `# noqa: F401` lacks", "a b.py: `# noqa: E401` lacks",
                         "c d\\e.py: `# noqa: E402` lacks", 'we"b/eslint-suppressions.json: a.ts [no-empty] 1 -> 5',
                         "svc\tb/ruff.toml: changed")
        head = self.commit("odd names, worse")
        self.assertFails(self.guard("--base", base, "--head", head), "we\tird.py", 'we"b/eslint-suppressions.json')
        self.write("we\tird.py", f"y = 1\nimport os  # noqa: F401  reason=x; {PAST}\n")
        self.assertFails(self.guard(LINTEL_OWNER="1"), "we\tird.py:2: expired")

    def test_color_config_cannot_hide_an_expired_suppression(self):
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {PAST}\n")
        self.commit("expired")
        for key in ("color.ui", "color.grep", "color.diff"):
            git(self.dir, "config", key, "always")
        self.assertFails(self.guard(), "app.py:2: expired")
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {PAST}\nimport sys  # noqa: F401\n")
        self.assertFails(self.guard(), "app.py: `# noqa: F401` lacks")

    def test_a_push_whose_remote_tip_is_not_in_the_clone_fails_closed_and_says_to_fetch(self):
        self.write("app.py", "x = 1\nimport os  # noqa: F401\n")
        head = self.commit("sneak")
        result = self.guard("--pre-push", PRE_COMMIT_FROM_REF="1" * 40, PRE_COMMIT_TO_REF=head)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(f"the remote's tip {'1' * 40} is not in this clone: run `git fetch`", result.stdout)

    def test_a_submodule_bump_is_judged_in_range_mode(self):
        rules = new_repo(self)
        git(rules, "commit", "-q", "--allow-empty", "-m", "v1")
        git(rules, "commit", "-q", "--allow-empty", "-m", "v2")
        git(self.dir, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(rules), ".lint-config")
        base = self.commit("pin lintel")
        git(self.dir / ".lint-config", "checkout", "-q", "HEAD~1")
        head = self.commit("move the pin")
        self.assertFails(self.guard("--base", base, "--head", head), ".lint-config: changed", "LINTEL_OWNER=1")
        self.assertPasses(self.guard("--pre-push", PRE_COMMIT_FROM_REF=base, PRE_COMMIT_TO_REF=head,
                                     LINTEL_OWNER="1"), "allowed: .lint-config")


    def test_submodule_settings_cannot_hide_a_bump_or_search_the_submodule(self):
        rules = new_repo(self)
        (rules / "fixture.py").write_text(f"import os  # noqa: F401  reason=x; {PAST}\n")
        git(rules, "add", "-A")
        git(rules, "commit", "-q", "-m", "v1")
        git(rules, "commit", "-q", "--allow-empty", "-m", "v2")
        git(self.dir, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(rules), ".lint-config")
        base = self.commit("pin lintel")
        git(self.dir, "config", "diff.ignoreSubmodules", "all")
        git(self.dir, "config", "submodule.recurse", "true")
        self.assertPasses(self.guard("--base", base, "--head", base))
        git(self.dir / ".lint-config", "checkout", "-q", "HEAD~1")
        self.assertFails(self.guard(), ".lint-config: changed", "LINTEL_OWNER=1")
        head = self.commit("move the pin")
        self.assertFails(self.guard("--base", base, "--head", head), ".lint-config: changed", "LINTEL_OWNER=1")
        git(self.dir, "config", "--unset", "diff.ignoreSubmodules")
        self.write(".gitmodules", (self.dir / ".gitmodules").read_text() + "\tignore = all\n")
        self.commit("ignore the submodule")
        git(self.dir / ".lint-config", "checkout", "-q", "-")
        self.assertFails(self.guard(), ".lint-config: changed", "LINTEL_OWNER=1")

    def test_a_carriage_return_cannot_hide_a_python_suppression(self):
        self.write("app.py", "x = 1\ny = 2\r+0\nimport os  # noqa: F401\n")
        self.assertFails(self.guard(), "app.py: `# noqa: F401` lacks")

    def test_a_symlink_without_a_suffix_is_read_as_git_reads_it(self):
        os.symlink("/dev/zero", self.dir / "zero")
        os.symlink("loop", self.dir / "loop")
        self.commit("links")
        result = subprocess.run([sys.executable, "-I", str(GUARD)], cwd=self.dir, capture_output=True, text=True,
                                timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    def test_a_push_pre_commit_runs_in_all_files_mode_judges_the_pushed_branch(self):
        git(self.dir, "checkout", "-q", "--orphan", "other")
        git(self.dir, "rm", "-rqf", ".")
        self.write("app.py", "import os  # noqa: F401\n")
        self.commit("a root commit with a suppression")
        git(self.dir, "checkout", "-q", "main")
        self.assertFails(self.guard("--pre-push", PRE_COMMIT_LOCAL_BRANCH="refs/heads/other",
                                    PRE_COMMIT_REMOTE_NAME="origin"), "app.py: `# noqa: F401` lacks")

    def test_a_diff_setting_for_submodules_cannot_block_an_owner_bump(self):
        rules = new_repo(self)
        git(rules, "commit", "-q", "--allow-empty", "-m", "v1")
        git(self.dir, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(rules), ".lint-config")
        base = self.commit("pin lintel")
        (rules / "fixture.py").write_text("import os  # noqa: F401\n")
        git(rules, "add", "-A")
        git(rules, "commit", "-q", "-m", "v2")
        git(self.dir / ".lint-config", "pull", "-q")
        head = self.commit("move the pin")
        git(self.dir, "config", "diff.submodule", "diff")
        self.assertPasses(self.guard("--base", base, "--head", head, LINTEL_OWNER="1"), "allowed: .lint-config")

    def test_a_comment_in_a_file_with_an_odd_name_is_judged(self):
        for name in ('quo"te.py', "ta\tb.py", "back\\slash.py", "new\nline.py"):
            with self.subTest(name):
                self.write(name, "import os  # noqa: F401\n")
                self.assertFails(self.guard(), "lacks `reason=")
                self.write(name, f"import os  # noqa: F401  reason=x; {PAST}\n")
                self.assertFails(self.guard(LINTEL_OWNER="1"), "expired on 2000-01-01")
                self.write(name, f"import os  # noqa: F401  reason=x; {FUTURE}\n")
                self.assertPasses(self.guard(LINTEL_OWNER="1"))
                git(self.dir, "rm", "-q", "-f", name)

    def test_a_committed_file_name_that_is_not_utf8_is_judged(self):
        """Built in the index, because a Mac's disk refuses the name but a commit can still hold it."""
        script = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.dir, capture_output=True, check=True,
                                input=b"#!/bin/bash\necho hi  # noqa\n").stdout.strip()
        git(self.dir, "update-index", "--add", "--cacheinfo", b"100755," + script + b",run\xe9")
        git(self.dir, "commit", "-q", "--no-verify", "-m", "a name that is not UTF-8")
        result = self.guard("--base", "HEAD~1", "--head", "HEAD")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("`# noqa` lacks", result.stdout)

    def test_a_file_name_that_is_not_utf8_is_judged(self):
        name = os.fsencode(self.dir) + b"/run\xe9"
        try:
            with open(name, "wb") as script:
                script.write(b"#!/bin/bash\necho hi  # noqa\n")
        except OSError as error:
            if error.errno != errno.EILSEQ:
                raise
            self.skipTest("this disk refuses a file name that is not UTF-8")
        git(self.dir, "add", "-A")
        result = self.guard()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("`# noqa` lacks", result.stdout)


    def test_untracking_a_file_that_stays_on_disk_is_a_deletion(self):
        self.write("a.py", "import os  # noqa: F401\n")
        self.commit("a file")
        git(self.dir, "rm", "-q", "--cached", "a.py")
        self.assertPasses(self.guard())
        git(self.dir, "reset", "-q")
        (self.dir / "a.py").unlink()
        (self.dir / "a.py").mkdir()
        self.assertPasses(self.guard())


    def test_an_error_git_reports_in_another_language_fails_closed(self):
        self.write("app.py", f"x = 1\nimport os  # noqa: F401  reason=x; {FUTURE}\n")
        _, calls = self.guard_with_git_failing_at(0)
        for call in range(1, calls + 1):
            with self.subTest(call=call):
                result, _ = self.guard_with_git_failing_at(call, status=0, GIT_ERROR_WORD="Fehler", LANGUAGE="de")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)


    def test_an_untracked_file_inside_the_lintel_submodule_is_not_a_pin_change(self):
        rules = new_repo(self)
        git(rules, "commit", "-q", "--allow-empty", "-m", "v1")
        git(self.dir, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(rules), ".lint-config")
        self.commit("pin lintel")
        (self.dir / ".lint-config" / "scratch.txt").write_text("x\n")
        self.assertPasses(self.guard())


if __name__ == "__main__":
    unittest.main()

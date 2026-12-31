"""gate_config.py: the lintel.toml schema (strict), the judge's tolerant owner-path reader, and the step runner."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("gate_config.py")
SPEC = importlib.util.spec_from_file_location("gate_config_under_test", SCRIPT)
assert SPEC and SPEC.loader
gate_config = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = gate_config
SPEC.loader.exec_module(gate_config)
OWNER_SPEC = importlib.util.spec_from_file_location("owner_paths_under_test", SCRIPT.with_name("owner_paths.py"))
assert OWNER_SPEC and OWNER_SPEC.loader
owner_paths = importlib.util.module_from_spec(OWNER_SPEC)
OWNER_SPEC.loader.exec_module(owner_paths)

FULL = """
[gate]
docs = "docs/rules/README.md#hooks"
owner_paths = ["requirements-light.txt"]
commit_tree = "export"
link = ["node_modules", ".venv"]
gitleaks_inline_allow = true
ruff = false
shell_coverage = true
doc_check = "changed"
file_baseline = { shellcheck = true, skip = ["eval/fixture/"] }

[[gate.step]]
name = "eslint"
run = ["npm", "run", "-s", "lint"]
when_exists = "package.json"

[[gate.step]]
name = "tests"
run = ["bash", "scripts/gate/tests.sh"]
tiers = ["push"]
when_changed = ["src/", "tests/"]
offline = true

[gate.commands.heavy]
run = ["bash", "scripts/gate/heavy.sh"]

[[gate.install.step]]
name = "venv"
run = ["bash", "scripts/gate/venv.sh"]
"""


class Schema(unittest.TestCase):
    def test_every_setting_loads(self):
        gate = gate_config.load(FULL)
        self.assertEqual((gate.docs, gate.commit_tree, gate.link, gate.doc_check),
                         ("docs/rules/README.md#hooks", "export", ["node_modules", ".venv"], "changed"))
        self.assertTrue(gate.file_baseline and gate.shellcheck and gate.gitleaks_inline_allow)
        self.assertEqual([s.name for s in gate.steps], ["eslint", "tests"])
        self.assertEqual(gate.steps[1].tiers, ["push"])
        self.assertEqual(gate.commands, {"heavy": ["bash", "scripts/gate/heavy.sh"]})
        self.assertEqual([s.name for s in gate.install], ["venv"])

    def test_no_config_runs_the_defaults(self):
        gate = gate_config.load(None)
        self.assertFalse(gate.found)
        self.assertEqual((gate.commit_tree, gate.ruff, gate.doc_check, gate.file_baseline), ("worktree", True, "tree", False))

    def test_an_unknown_key_fails_the_strict_reader_naming_it_and_passes_the_tolerant_one(self):
        text = FULL.replace("[gate]\n", "[gate]\nfuture_key = 1\n", 1)
        with self.assertRaisesRegex(gate_config.ConfigError, "unknown key gate.future_key"):
            gate_config.load(text)
        self.assertEqual(gate_config.owner_paths(text), ["requirements-light.txt"])
        with self.assertRaisesRegex(gate_config.ConfigError, r"unknown key gate.step\[0\].shell"):
            gate_config.load('[[gate.step]]\nname = "x"\nrun = ["x"]\nshell = true\n')

    def test_wrong_types_and_paths_outside_the_repo_fail(self):
        for text, message in (('[gate]\ncommit_tree = "tmp"\n', "commit_tree must be one of"),
                              ("[gate]\nlink = [1]\n", "link must be a list of strings"),
                              ('[gate]\nlink = ["../x"]\n', "inside the repo"),
                              ('[gate]\nowner_paths = ["/etc"]\n', "inside the repo"),
                              ('[[gate.step]]\nname = "x"\nrun = "make"\n', "non-empty list"),
                              ('[gate.commands.install]\nrun = ["x"]\n', "not an allowed command name"),
                              ('[gate.commands.push]\nrun = ["x"]\n', "not an allowed command name"),
                              ("[gate\n", "not valid TOML")):
            with self.subTest(text), self.assertRaisesRegex(gate_config.ConfigError, message):
                gate_config.load(text)

    def test_no_setting_can_remove_a_built_in_owner_path(self):
        self.assertFalse({k for k in gate_config.GATE_KEYS if any(w in k for w in ("drop", "remove", "exclude"))})
        for built_in in owner_paths.BUILT_IN:
            self.assertTrue(owner_paths.matches(built_in.rstrip("/") + ("/x.py" if built_in.endswith("/") else ""),
                                                tuple(dict.fromkeys([*owner_paths.BUILT_IN]))))

    def test_the_shell_output_is_what_the_engine_evals(self):
        out = gate_config.shell(gate_config.load(FULL))
        run = subprocess.run(["bash", "-c", out + '\necho "$GATE_COMMIT_TREE|${GATE_LINK[1]}|${GATE_BASELINE_ARGS[*]}"'],
                             capture_output=True, text=True, check=True)
        self.assertEqual(run.stdout.strip(), "export|.venv|--shellcheck --skip=eval/fixture/")


class Steps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@t"}
        self.env = env
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True, env=env)

    def run_tier(self, config, tier, changed=(), *extra):
        (self.dir / "lintel.toml").write_text(config)
        subprocess.run(["git", "add", "-A"], cwd=self.dir, check=True, env=self.env)
        tree = subprocess.run(["git", "write-tree"], cwd=self.dir, capture_output=True, text=True, check=True,
                              env=self.env).stdout.strip()
        listing = self.dir / ".changed"
        listing.write_bytes("".join(f"{c}\0" for c in changed).encode(errors="surrogateescape"))
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "run", tier, "--rev", tree, "--wt", str(self.dir),
                               "--base", "B", "--head", "H", "--changed-from", str(listing), *extra],
                              cwd=self.dir, capture_output=True, text=True, env=self.env)

    def test_steps_run_by_tier_and_condition_with_the_gate_environment(self):
        config = ('[[gate.step]]\nname = "probe"\nrun = ["sh", "-c", "echo $GATE_TIER $BASE $HEAD $CHANGED"]\n'
                  'when_changed = ["src/"]\n\n[[gate.step]]\nname = "needs pkg"\nrun = ["echo", "it ran"]\n'
                  'when_exists = "package.json"\n')
        out = self.run_tier(config, "push", ["docs/a.md"])
        self.assertNotIn("push B H", out.stdout)
        self.assertIn("not run: probe: nothing changed under src/\n", out.stdout)
        self.assertIn("not run: needs pkg: no package.json in the tree\n", out.stdout)
        out = self.run_tier(config, "push", ["src/a.py"])
        self.assertIn("push B H src/a.py", out.stdout)
        self.assertNotIn("it ran", out.stdout)
        (self.dir / "package.json").write_text("{}")
        self.assertIn("it ran", self.run_tier(config, "commit", ["src/a.py"]).stdout)

    def test_a_failing_step_shows_its_last_30_lines_and_its_rerun_command(self):
        config = '[[gate.step]]\nname = "suite"\nrun = ["sh", "-c", "seq 1 50; exit 4"]\n'
        out = self.run_tier(config, "commit")
        self.assertEqual(out.returncode, 1)
        self.assertIn("\n21\n", out.stdout)
        self.assertNotIn("\n20\n", out.stdout)
        self.assertIn("suite failed (exit 4)", out.stdout)
        self.assertIn("sh -c 'seq 1 50; exit 4'", out.stdout)

    def test_the_steps_after_a_failing_one_are_named_as_not_run(self):
        config = ('[[gate.step]]\nname = "first"\nrun = ["false"]\n\n[[gate.step]]\nname = "second"\nrun = ["true"]\n'
                  '\n[[gate.step]]\nname = "never"\nrun = ["true"]\nwhen_exists = "nope"\n')
        out = self.run_tier(config, "commit")
        self.assertEqual(out.returncode, 1)
        self.assertIn("not run: second: first failed\n", out.stdout)
        self.assertIn("not run: never: no nope in the tree\n", out.stdout)

    def test_changed_paths_keep_a_carriage_return_and_bytes_that_are_not_utf8(self):
        config = '[[gate.step]]\nname = "probe"\nrun = ["sh", "-c", "printf %s \\"$CHANGED\\" | od -An -c"]\nwhen_changed = ["src/"]\n'
        out = self.run_tier(config, "commit", ["src/a\rb\udce9"])
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertRegex(out.stdout, r"a\s+\\r\s+b\s+351")

    def test_the_lintel_pin_selects_a_step_but_is_not_in_changed(self):
        config = '[[gate.step]]\nname = "probe"\nrun = ["sh", "-c", "echo [$CHANGED]"]\nwhen_changed = [".lint-config"]\n'
        self.assertIn("[a.py]", self.run_tier(config, "commit", [".lint-config", "a.py"]).stdout)

    def test_a_command_gets_its_arguments_and_an_unknown_one_names_the_choices(self):
        config = '[gate.commands.hello]\nrun = ["echo", "hello"]\n'
        self.assertIn("hello --online", self.run_tier(config, "hello", (), "--", "--online").stdout)
        out = self.run_tier(config, "nope")
        self.assertEqual(out.returncode, 2)
        self.assertIn("--hello", out.stdout)


if __name__ == "__main__":
    unittest.main()

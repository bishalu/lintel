import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gate_fixture import missing_tool

ROOT = Path(__file__).resolve().parent.parent
VERSION = json.loads((ROOT / "package.json").read_text())["version"]
CONSUMER_CONFIG = "ruleDirs:\n  - .lint-config/rules\nlanguageGlobs:\n  bash: [train, pre-commit]\n"


def ast_grep_command() -> list[str] | None:
    local = ROOT / "node_modules" / ".bin" / "ast-grep"
    if local.exists():
        return [str(local)]
    if shutil.which("ast-grep"):
        return ["ast-grep"]
    if shutil.which("uvx"):
        return ["uvx", "--from", "ast-grep-cli==0.51.3", "ast-grep"]
    return None


class RuleFiles(unittest.TestCase):
    def test_every_rule_links_its_readme_at_this_version(self):
        rules = sorted(ROOT.glob("rules/*/*.yml"))
        self.assertTrue(rules)
        for rule in rules:
            text = rule.read_text()
            self.assertRegex(text, re.compile(rf"^id: {rule.stem}$", re.M), rule)
            url = f"https://github.com/bishalu/lintel/blob/v{VERSION}/rules/{rule.parent.name}/README.md"
            self.assertIn(f"\nurl: {url}\n", text, rule)
            self.assertTrue((rule.parent / "README.md").exists(), rule)
            for field in ("language", "severity", "message", "note"):
                self.assertRegex(text, re.compile(rf"^{field}: \S", re.M), rule)


class ConsumerScan(unittest.TestCase):
    """A repo with lintel at .lint-config and its own sgconfig.yml, scanned the way python/README.md documents."""

    def setUp(self):
        self.cmd = ast_grep_command()
        if self.cmd is None:
            missing_tool(self, "ast-grep/uvx not installed")
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / ".lint-config").symlink_to(ROOT)
        (self.dir / "sgconfig.yml").write_text(CONSUMER_CONFIG)

    def write(self, files: dict[str, str]) -> None:
        for name, source in files.items():
            path = self.dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source)

    def scan(self, *args: str) -> tuple[int, list[tuple[str, int, str, str]]]:
        out = subprocess.run([*self.cmd, "scan", "--json=compact", *args], cwd=self.dir, capture_output=True, text=True)
        found = sorted((m["file"], m["range"]["start"]["line"] + 1, m["ruleId"], m["severity"])
                       for m in json.loads(out.stdout or "[]"))
        return out.returncode, found

    def test_extensionless_scripts_listed_in_language_globs_are_checked(self):
        self.write({
            "scripts/train": "#!/usr/bin/env bash\nPYTHONPATH=. python train.py\npkill -f train\n",
            "scripts/NOTES": "PYTHONPATH=. is how we used to run it\n",
            ".githooks/pre-commit": "#!/bin/sh\nPYTHONPATH=src python -m app\n",
        })
        code, found = self.scan(".", ".githooks")
        self.assertEqual(code, 1)
        self.assertEqual(found, [(".githooks/pre-commit", 2, "no-sys-path-hacks", "error"),
                                 ("scripts/train", 2, "no-sys-path-hacks", "error"),
                                 ("scripts/train", 3, "anchored-process-match", "error")])

    def test_settings_module_may_declare_data_roots(self):
        self.write({
            "src/app/settings.py": 'from pathlib import Path\nDATA_ROOT = Path("/mnt/d/data")\n',
            "src/app/données.py": 'P = "/home/alice/data/catalog.json"\n',
        })
        self.assertEqual(self.scan(), (1, [("src/app/données.py", 1, "no-hardcoded-data-paths", "error")]))

    def test_model_ids_warn_by_default_and_fail_in_a_repo_with_a_registry(self):
        self.write({
            "src/app/models.py": ("# ast-grep-ignore: model-id-registry  reason=models registry; until=2027-06-30\n\n"
                                  'MODELS = {"judge": ("api", "claude-haiku-5-5"), "planner": ("claude-cli", "claude-opus-5-5")}\n'),
            "src/app/bakeoff.py": 'import subprocess\nM = "claude-haiku-5-5"\nsubprocess.run(["claude", "-p", "hi"])\n',
        })
        self.assertEqual(self.scan(), (0, [("src/app/bakeoff.py", 2, "model-id-registry", "warning")]))
        self.assertEqual(self.scan("--error=model-id-registry", "--error=unused-suppression"),
                         (1, [("src/app/bakeoff.py", 2, "model-id-registry", "error")]))

    def test_inline_ignores_take_a_reason_and_stale_ones_fail(self):
        self.write({"src/app/eval.py": (
            "# ast-grep-ignore: no-hardcoded-data-paths  reason=fixture path; until=2027-06-30\n"
            'P = "/home/alice/data/catalog.json"\n'
            "# ast-grep-ignore: no-hardcoded-data-paths  reason=stale; until=2027-06-30\n"
            "Q = 1\n")})
        self.assertEqual(self.scan("--error=unused-suppression"),
                         (1, [("src/app/eval.py", 3, "unused-suppression", "error")]))

import json
import shutil
import subprocess
import unittest
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "py"


def ruff_command() -> list[str] | None:
    if shutil.which("ruff"):
        return ["ruff"]
    if shutil.which("uvx"):
        return ["uvx", "ruff"]
    return None


class RuffBase(unittest.TestCase):
    def test_base_flags_each_category_with_fix_messages(self):
        cmd = ruff_command()
        if cmd is None:
            self.skipTest("ruff/uvx not installed")
        out = subprocess.run([*cmd, "check", "--output-format", "json", "--no-cache", "bad_module.py"],
                             cwd=FIXTURES, capture_output=True, text=True)
        diagnostics = json.loads(out.stdout)
        codes = {d["code"] for d in diagnostics}
        for code in ["ANN401", "PGH003", "ERA001", "T201", "E722", "S110", "TID251"]:
            self.assertIn(code, codes, out.stdout or out.stderr)
        banned = [d["message"] for d in diagnostics if d["code"] == "TID251"]
        self.assertTrue(any("google-genai" in m for m in banned), banned)
        self.assertTrue(any("get_running_loop" in m for m in banned), banned)

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gate_fixture import missing_tool

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "py"


def ruff_command() -> list[str] | None:
    if shutil.which("ruff"):
        return ["ruff"]
    if shutil.which("uvx"):
        return ["uvx", "ruff@0.17.6"]
    return None


class RuffBase(unittest.TestCase):
    def test_base_flags_each_category_with_fix_messages(self):
        cmd = ruff_command()
        if cmd is None:
            missing_tool(self, "ruff/uvx not installed")
        out = subprocess.run([*cmd, "check", "--output-format", "json", "--no-cache", "bad_module.py"],
                             cwd=FIXTURES, capture_output=True, text=True)
        diagnostics = json.loads(out.stdout)
        codes = {d["code"] for d in diagnostics}
        for code in ["ANN401", "PGH003", "ERA001", "T201", "E722", "S110", "TID251"]:
            self.assertIn(code, codes, out.stdout or out.stderr)
        banned = [d["message"] for d in diagnostics if d["code"] == "TID251"]
        self.assertTrue(any("google-genai" in m for m in banned), banned)
        self.assertTrue(any("get_running_loop" in m for m in banned), banned)


ROOT = Path(__file__).resolve().parent.parent
DOCS = f"https://github.com/bishalu/lintel/blob/v{json.loads((ROOT / 'package.json').read_text())['version']}/rules"


class BannedApis(unittest.TestCase):
    def setUp(self):
        self.cmd = ruff_command()
        if self.cmd is None:
            missing_tool(self, "ruff/uvx not installed")
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / "ruff.toml").write_text(f'extend = "{ROOT / "python" / "ruff-base.toml"}"\n')

    def check(self, files: dict[str, str | bytes]) -> tuple[int, list[dict]]:
        for name, source in files.items():
            path = self.dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source if isinstance(source, bytes) else source.encode())
        out = subprocess.run([*self.cmd, "check", "--output-format", "json", "--no-cache", "--select", "TID251,RUF100",
                              *files], cwd=self.dir, capture_output=True, text=True)
        return out.returncode, json.loads(out.stdout)

    def lines(self, diagnostics: list[dict], code: str = "TID251") -> list[int]:
        return sorted(d["location"]["row"] for d in diagnostics if d["code"] == code)

    def test_env_reads_go_through_the_settings_module(self):
        # Real pattern: a benchmark script whose missing CHECKPOINT_PATH silently benchmarked an old checkpoint.
        src = (
            "import os\n"
            "from os import environ\n"
            'CHECKPOINT = os.getenv("CHECKPOINT_PATH", "experiments/run_x/checkpoints/best.pt")\n'
            'ckpt = os.environ.get("MODEL_PATH", None)\n'
            'url = os.environ.get("BACKEND_URL") or "http://localhost:8000"\n'
            'port = environ.get("PORT", default="8000")\n'
            'mode = os.getenv("MODE")\n'
            'seed = os.environ.setdefault("SEED", "0")\n'
            'token = os.environ["API_TOKEN"]\n'
            'x = os.environ["MODE"] if "MODE" in os.environ else "dev"\n'
        )
        _, diagnostics = self.check({"app.py": src})
        self.assertEqual(self.lines(diagnostics), [3, 4, 5, 6, 7, 8], diagnostics)
        for d in diagnostics:
            self.assertIn("settings module", d["message"])
            self.assertIn(f"{DOCS}/no-silent-config-fallback/README.md", d["message"])

    def test_imported_getenv_is_flagged(self):
        _, diagnostics = self.check({"app.py": 'from os import getenv\nhome = getenv("HOME")\n'})
        self.assertIn(1, self.lines(diagnostics), diagnostics)

    def test_settings_module_is_exempt(self):
        fallback = 'import os\nURL = os.getenv("URL", "http://localhost")\n'
        code, diagnostics = self.check({"settings.py": fallback, "pkg/settings.py": fallback})
        self.assertEqual((code, diagnostics), (0, []))

    def test_sys_path_edits_point_to_an_installed_package(self):
        # Real pattern: a training diagnostics script that patched its own import path.
        src = (
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))\n"
            "sys.path.append('/home/alice/projects/app')\n"
            "sys.path += [ROOT]\n"
            "print(sys.path[0])\n"
        )
        _, diagnostics = self.check({"diag.py": src})
        self.assertEqual(self.lines(diagnostics), [3, 4, 5, 6], diagnostics)
        for d in diagnostics:
            self.assertIn("python -m", d["message"])
            self.assertIn(f"{DOCS}/no-sys-path-hacks/README.md", d["message"])

    def test_noqa_with_reason_and_expiry_suppresses_and_stale_ones_fail(self):
        src = (
            "import os\n"
            'A = os.getenv("A")  # noqa: TID251  reason=read before settings load; until=2027-01-01\n'
            "B = 1  # noqa: TID251  reason=stale; until=2027-01-01\n"
        )
        code, diagnostics = self.check({"app.py": src})
        self.assertEqual(code, 1)
        self.assertEqual(self.lines(diagnostics), [])
        self.assertEqual(self.lines(diagnostics, "RUF100"), [3], diagnostics)

    def test_unparseable_files_fail(self):
        code, diagnostics = self.check({"py2.py": 'print "hi"\n', "nul.py": b"x = 1\x00\n",
                                      "bom.py": b'\xef\xbb\xbfimport os\nB = os.getenv("B")\n'})
        self.assertEqual(code, 1)
        for name in ("py2.py", "nul.py"):
            self.assertTrue(any(d["filename"].endswith(name) and d["code"] == "invalid-syntax" for d in diagnostics),
                            diagnostics)
        self.assertEqual([d["location"]["row"] for d in diagnostics if d["filename"].endswith("bom.py")], [2])


class SizeCaps(unittest.TestCase):
    def test_statement_cap_is_80(self):
        cmd = ruff_command()
        if cmd is None:
            missing_tool(self, "ruff/uvx not installed")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "ruff.toml").write_text(f'extend = "{ROOT / "python" / "ruff-base.toml"}"\n')
        for n, expect_flag in ((80, False), (81, True)):
            body = "".join(f"    v{i} = {i}\n" for i in range(n))
            (tmp / "mod.py").write_text(f"def big() -> int:\n{body}    return 0\n")
            out = subprocess.run([*cmd, "check", "--no-cache", "--select", "PLR0915", "--output-format", "json", "."],
                                 cwd=tmp, capture_output=True, text=True)
            flagged = any(d["code"] == "PLR0915" for d in json.loads(out.stdout))
            self.assertEqual(flagged, expect_flag, f"{n} statements: {out.stdout}")

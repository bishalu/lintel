import unittest

from lintel_check import run_rule


class NoHardcodedDataPaths(unittest.TestCase):
    def test_flags_machine_paths(self):
        # Real pattern: an evaluation script's data paths.
        src = (
            'CATALOG = Path("/home/alice/projects/app/data/catalog_manifest_v1.json")\n'
            'CKPT = "/mnt/d/experiments/best.pt"\n'
            'OUT = f"~/outputs/{run}"\n'
            'WIN = "C:\\\\Users\\\\me\\\\data"\n'
        )
        self.assertEqual([f.line for f in run_rule("no-hardcoded-data-paths", "eval.py", src)], [1, 2, 3, 4])

    def test_allows_settings_relative_and_docstrings(self):
        src = '"""Reads from /home/<user>/data by default."""\nP = settings.data_root / "catalog.json"\nR = "./data/x"\n'
        self.assertEqual(run_rule("no-hardcoded-data-paths", "a.py", src), [])
        decl = 'DATA_ROOT: Path = Path("/mnt/d/data")\n'
        self.assertEqual(run_rule("no-hardcoded-data-paths", "pkg/settings.py", decl, {"settings-files": ["**/settings.py"]}), [])

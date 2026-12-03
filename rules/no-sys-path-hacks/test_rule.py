import unittest

from lintel_check import run_rule


class NoSysPathHacks(unittest.TestCase):
    def test_flags_sys_path_mutation(self):
        # Real pattern: a training diagnostics script (one repo had 309 such lines).
        src = (
            "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))\n"
            "sys.path.append('/home/alice/projects/app')\n"
            "sys.path += [ROOT]\n"
            "os.environ['PYTHONPATH'] = ROOT\n"
        )
        self.assertEqual([f.line for f in run_rule("no-sys-path-hacks", "diag.py", src)], [1, 2, 3, 4])

    def test_flags_pythonpath_in_shell(self):
        # Real pattern: two training launch scripts.
        src = (
            "#!/usr/bin/env bash\n"
            "# PYTHONPATH= is mentioned in a comment only\n"
            'export PYTHONPATH="${SCRIPT_DIR}:${PROJECT_ROOT}:${PYTHONPATH:-}"\n'
            "PYTHONPATH=/home/alice/projects/app \\\n"
            "  python train.py\n"
        )
        self.assertEqual([f.line for f in run_rule("no-sys-path-hacks", "run.sh", src)], [3, 4])

    def test_allows_reading_sys_path(self):
        self.assertEqual(run_rule("no-sys-path-hacks", "a.py", "print(sys.path[0])\n"), [])
        self.assertEqual(run_rule("no-sys-path-hacks", "run.sh", "uv run python -m pkg.train\n"), [])

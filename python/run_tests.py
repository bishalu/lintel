"""Run every rules/*/test_rule.py and python/test_*.py. Rule folders are hyphenated, so they are loaded by path."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


load("lintel_check", ROOT / "python" / "lintel_check.py")
loader = unittest.TestLoader()
suite = unittest.TestSuite()
for i, path in enumerate(sorted([*ROOT.glob("rules/*/test_rule.py"), *ROOT.glob("python/test_*.py")])):
    suite.addTests(loader.loadTestsFromModule(load(f"lintel_test_{i}", path)))
result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)

import unittest

from lintel_check import run_rule


class NoSilentConfigFallback(unittest.TestCase):
    def test_flags_default_argument(self):
        # Real pattern: a benchmark script. A missing CHECKPOINT_PATH silently
        # benchmarked an old run's checkpoint.
        src = 'CHECKPOINT = os.getenv("CHECKPOINT_PATH", "experiments/run_x/checkpoints/best.pt")\n'
        self.assertEqual([f.line for f in run_rule("no-silent-config-fallback", "bench.py", src)], [1])

    def test_flags_environ_get_default_and_or(self):
        src = (
            'ckpt = os.environ.get("MODEL_CHECKPOINT", None)\n'
            'url = os.environ.get("BACKEND_URL") or "http://localhost:8000"\n'
            'port = environ.get("PORT", default="8000")\n'
            'x = os.environ["MODE"] if "MODE" in os.environ else "dev"\n'
        )
        self.assertEqual([f.line for f in run_rule("no-silent-config-fallback", "app.py", src)], [1, 2, 3])

    def test_allows_required_reads_and_settings_module(self):
        src = 'token = os.environ["API_TOKEN"]\nmode = os.getenv("MODE")\n'
        self.assertEqual(run_rule("no-silent-config-fallback", "app.py", src), [])
        fallback = 'URL = os.getenv("URL", "http://localhost")\n'
        opts = {"settings-files": ["**/settings.py"]}
        self.assertEqual(run_rule("no-silent-config-fallback", "pkg/settings.py", fallback, opts), [])

    def test_message_names_fix_and_docs(self):
        [f] = run_rule("no-silent-config-fallback", "a.py", 'a = os.getenv("A", "x")\n')
        shown = str(f)
        self.assertIn("Settings schema", shown)
        self.assertIn("rules/no-silent-config-fallback/README.md", shown)

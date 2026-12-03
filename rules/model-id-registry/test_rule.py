import unittest

from lintel_check import RULES, run_rule


class ModelIdRegistry(unittest.TestCase):
    def test_flags_literals_outside_registry(self):
        # Real pattern: an LLM utils module (16 literals) and its tests.
        src = 'resp = client.messages.create(model="claude-haiku-5-5", messages=m)\nG = "gemini-3.8-flash"\nB = "us.anthropic.claude-sonnet-5-5-v1:0"\n'
        self.assertEqual([f.line for f in run_rule("model-id-registry", "bakeoff.py", src)], [1, 2, 3])

    def test_allows_registry_and_lookalikes(self):
        src = 'MODELS = {"judge": ("api", "claude-haiku-5-5"), "cli": ("claude-cli", "claude-opus-5-5")}\n'
        self.assertEqual(run_rule("model-id-registry", "pkg/llm/models.py", src, {"registry-files": ["**/models.py"]}), [])
        self.assertEqual(run_rule("model-id-registry", "a.py", 'css = "claude-panel"\n'), [])

    def test_ships_report_only(self):
        self.assertEqual(RULES["model-id-registry"].severity, "warn")

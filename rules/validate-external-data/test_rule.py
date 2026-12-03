import unittest

from lintel_check import run_rule


class ValidateExternalData(unittest.TestCase):
    def test_flags_unvalidated_json(self):
        src = "cfg = json.loads(path.read_text())\ndata = resp.json()\nrows = json.load(f)\n"
        self.assertEqual([f.line for f in run_rule("validate-external-data", "a.py", src)], [1, 2, 3])

    def test_allows_schema_at_entry(self):
        src = (
            "cfg = Config.model_validate(json.loads(path.read_text()))\n"
            "data = Body.model_validate(resp.json())\n"
            "rows = ROWS.validate_python(json.load(f))\n"
            "s = json.dumps(obj)\n"
            "copy = json.loads(json.dumps(state))\n"
        )
        self.assertEqual(run_rule("validate-external-data", "a.py", src), [])

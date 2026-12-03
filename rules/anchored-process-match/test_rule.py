import unittest

from lintel_check import run_rule


class AnchoredProcessMatch(unittest.TestCase):
    def test_flags_unanchored_literal_patterns(self):
        # Real pattern: an experiment launcher and its status script. The bare word also
        # matches editors, tails and the checking shell itself.
        src = (
            "pgrep -f mem_watchdog >/dev/null || bash experiments/mem_watchdog.sh 8\n"
            'if pgrep -f "bench_option_a.py" > /dev/null; then\n'
            "pkill -9 -f train\n"
            "pgrep -af 'python'\n"
        )
        self.assertEqual([f.line for f in run_rule("anchored-process-match", "s.sh", src)], [1, 2, 3, 4])

    def test_allows_anchored_variable_and_non_f(self):
        src = (
            "# `pgrep -f <pattern>` explained in a comment\n"
            "pgrep -f '^python -m app.train' >/dev/null\n"
            'pgrep -fc "$PATTERN"\n'
            "pkill -F run/train.pid\n"
            "pgrep python\n"
        )
        self.assertEqual(run_rule("anchored-process-match", "s.sh", src), [])

import unittest

from benchmarks.tokens import summarize


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.calls = [dict(op="skill", shown="abc"), dict(op="movie", arg=["setup", {}], shown="ab")]
        self.trace = dict(mode="mcp", commit="abc", snapshot="kr", model="test",
                          turns=[dict(question="q", calls=self.calls, answer="ok")])

    def test_count_reloads_references_and_retries(self):
        self.calls.extend([dict(op="skill", shown="defg"), dict(op="reference", shown="doc"),
                           dict(op="web", arg="q", shown="[]"),
                           dict(op="movie", arg=["x"], shown="error"),
                           dict(op="movie", arg=["x"], shown={"ok": True})])
        row = summarize(self.trace, len)
        self.assertEqual(row["tokens"], dict(initial=5, initial_args=12, reload=4, question=1,
                                             answer=2, reference=3, web_args=1, web=2,
                                             movie_args=10, movie=16))
        self.assertEqual(row["total"], 56)

    def test_failed_setup_is_counted_but_not_loaded(self):
        success = self.calls.pop()
        self.calls.append(dict(op="setup", failed=True, shown="timeout", arg=None))
        with self.assertRaises(ValueError):
            summarize(self.trace, len)
        self.calls.append(success)
        row = summarize(self.trace, len)
        self.assertEqual(row["tokens"]["setup_error"], 7)
        self.assertEqual(row["tokens"]["setup_error_args"], 4)
        self.assertNotIn("reload", row["tokens"])

    def test_incomplete_or_mismatched_trace(self):
        self.calls.pop()
        with self.assertRaises(ValueError):
            summarize(self.trace, len)
        self.trace["mode"] = "skill"
        self.assertEqual(summarize(self.trace, len)["total"], 6)
        self.calls.append(dict(op="other", shown="text"))
        with self.assertRaises(ValueError):
            summarize(self.trace, len)

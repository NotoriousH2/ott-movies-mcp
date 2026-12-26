import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from catalog import movie
from movies import create_movie_page


def sample(year):
    return movie("달", None, year, 91, ["SF"], "", 7, {"tvk": "https://tving.com/ok"},
                 "https://www.justwatch.com/kr/test")


class CardTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.dict(os.environ, OTT_MOVIES_HOME=tmp.name)
        home.start()
        self.addCleanup(home.stop)
        self.root = Path(tmp.name)

    def test_cli_question(self):
        script = Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts/movies.py"
        out = subprocess.check_output([sys.executable, "-S", str(script)])
        self.assertEqual(json.loads(out)["status"], "ask_subscriptions")

    @patch("movies.justwatch")
    def test_validate(self, lookup):
        self.assertEqual(create_movie_page(["달"])["status"], "ask_subscriptions")
        for kwargs in (dict(reasons=[]), dict(years=[1]), dict(heading=" ")):
            self.assertEqual(create_movie_page(["달"], ["티빙"], **kwargs)["status"], "invalid_filter")
        lookup.assert_not_called()
        self.assertFalse((self.root / "pages").exists())

    @patch("movies.justwatch", return_value=[sample(2020), sample(1999)])
    def test_year(self, lookup):
        self.assertEqual(create_movie_page(["달"], ["티빙"])["status"], "ask_year")
        result = create_movie_page(["해", "달"], ["티빙"], years=[1999, 2020], reasons=["wrong", "right"])
        self.assertEqual(result["status"], "partial")
        html = Path(result["path"]).read_text("utf8")
        self.assertIn("2020", html)
        self.assertNotIn("1999", html)
        self.assertIn("<p>right</p>", html)
        self.assertNotIn("<p>wrong</p>", html)
        self.assertNotIn("<img", html)

    @patch("movies.justwatch")
    def test_escape_and_links(self, lookup):
        lookup.return_value = [dict(sample(2000), trailer_url="javascript:alert(1)",
                                    poster_url="https://images.justwatch.com.evil.invalid/fake",
                                    sources=["https://evil.invalid/"])]
        out = create_movie_page(["달"], ["티빙"], reasons=["</p><script>bad()</script>"], heading="<b>x</b>")
        self.assertEqual(out["status"], "ok")
        html = Path(out["path"]).read_text("utf8")
        self.assertIn("&lt;script&gt;bad()", html)
        self.assertIn("&lt;b&gt;x", html)
        self.assertNotIn("evil.invalid", html)
        self.assertNotIn("javascript:", html)
        self.assertIn('href="https://tving.com/ok"', html)

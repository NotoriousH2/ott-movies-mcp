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
        home = patch.dict(os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=tmp.name)
        home.start()
        self.addCleanup(home.stop)
        self.root = Path(tmp.name)

    @patch("movies.justwatch")
    def test_shared_recommendation_filters(self, lookup):
        from movies import find_movies, check_availability_batch, movie_preferences
        titles = ["달", "별", "집", "산", "꽃"]
        lookup.return_value = [dict(sample(2020), title=t, minutes=120 if t == "산" else 90,
                                    genres=["공포" if t == "집" else "SF"]) for t in titles]
        movie_preferences("update", subscriptions=["티빙"], watched=["달 (2020)"], max_minutes=100,
                          avoid_genres=["공포"], confirm=True)
        opts = dict(use_profile=True, watched=["별"])
        self.assertEqual([m["title"] for m in find_movies(**opts)["movies"]], ["꽃"])
        direct = check_availability_batch(titles, use_profile=True)
        self.assertTrue(all(r["movies"] for r in direct["results"]))
        batch = check_availability_batch(titles, recommendation=True, subscriptions=["티빙"], **opts)
        self.assertEqual([r["query"] for r in batch["results"] if r["movies"]], ["꽃"])
        self.assertEqual(create_movie_page(titles, **opts)["titles"], ["꽃"])
        self.assertEqual(create_movie_page(titles, **opts, min_year=2021)["status"], "no_match")

    @patch("movies.justwatch", return_value=[sample(1984), sample(2021)])
    def test_reasons_cannot_move_between_remakes(self, lookup):
        out = create_movie_page(["달"], ["티빙"], watched=["달 (1984)"], reasons=["1984년 영화"])
        self.assertEqual(out["status"], "ask_year")
        self.assertFalse((self.root / "pages").exists())

    @patch("movies.justwatch", side_effect=TimeoutError)
    def test_empty_page_distinguishes_partial_and_unavailable(self, fetch):
        with patch("movies.coupang", return_value=([], [])):
            out = create_movie_page(["달"], ["티빙", "쿠플"])
            self.assertEqual(out["status"], "partial")
            self.assertEqual(out["skipped"][0]["status"], "partial")
            self.assertTrue(out["warnings"])
            self.assertNotIn("path", out)
        self.assertEqual(create_movie_page(["달"], ["티빙"])["status"], "unavailable")
        self.assertFalse((self.root / "pages").exists())

    @patch("movies.justwatch", side_effect=[TimeoutError, [sample(2021)]])
    def test_unverified_year_never_attaches_reason(self, fetch):
        out = create_movie_page(["달"], ["티빙"], reasons=["1984년 영화"])
        self.assertEqual(out["status"], "unavailable")
        self.assertTrue(out["warnings"])
        self.assertNotIn("path", out)
        fetch.assert_called_once()

    @patch("movies.justwatch", side_effect=[[sample(1999)], [sample(2020)]])
    def test_changed_year_between_requests(self, fetch):
        out = create_movie_page(["달"], ["티빙"], reasons=["1999년판"])
        self.assertEqual(out["status"], "ask_year")
        self.assertEqual(out["skipped"][0]["years"], [1999, 2020])
        self.assertNotIn("path", out)

    @patch("movies.justwatch", return_value=[sample(2001), sample(2020)])
    def test_card_numbers_after_missing_first_candidate(self, lookup):
        result = create_movie_page(["별", "달", "달"], ["티빙"], years=[1998, 2001, 2020])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["cards"], [dict(number=1, title="달", year=2001),
                                            dict(number=2, title="달", year=2020)])
        html = Path(result["path"]).read_text("utf8")
        self.assertIn("<strong>02</strong>", html)
        self.assertNotIn("<strong>03</strong>", html)
        for year in (2001, 2020):
            self.assertIn(f'aria-label="티빙 · 달 ({year})"', html)

    @patch("movies.justwatch", return_value=[sample(2001), sample(2020)])
    def test_comparison_controls(self, lookup):
        page = create_movie_page(["달", "달"], ["티빙"], years=[2001, 2020])
        html = Path(page["path"]).read_text("utf8")
        self.assertEqual(html.count('class="toggle"'), 2)
        self.assertIn('aria-label="2번 달 2020 선택"', html)
        self.assertNotIn("localStorage", html)
        self.assertNotIn("fetch(", html)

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

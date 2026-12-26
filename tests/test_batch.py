import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from movies import check_availability_batch as batch
from catalog import movie


class BatchTests(unittest.TestCase):
    @patch("movies.justwatch")
    def test_invalid_inputs(self, fetch):
        for titles in [[], [" "], ["별"] * 13]:
            self.assertEqual(batch(titles, ["티빙"])["status"], "invalid_filter")
        self.assertEqual(batch(["별"], ["없음"])["status"], "ask_subscriptions")
        fetch.assert_not_called()

    @patch("movies.justwatch")
    def test_titles(self, fetch):
        fetch.return_value = [movie(t, None, year, 90, [], "", 7, {"tvk": None}, "source")
                              for t, year in [("별", 2001), ("별", 2020), ("별똥별", 2021)]]
        out = batch(["별", "똥별", " 별 "], ["티빙"])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([r["status"] for r in out["results"]], ["ok", "no_match", "ok"])
        self.assertEqual([m["year"] for m in out["results"][0]["movies"]], [2001, 2020])

    @patch("movies.justwatch")
    def test_compact(self, fetch):
        fetch.return_value = [movie("별", "Star", 2020, 90, [], "줄거리", 7, {"tvk": None}, "source")]
        out = batch(["Star"], ["티빙"], compact=True)["results"][0]["movies"][0]
        self.assertNotIn("overview", out)
        self.assertEqual(out["sources"], ["source"])
        self.assertEqual(out["streaming"], {"티빙": "source"})
        self.assertEqual(out["match"], "exact")

    @patch("movies.find_movies")
    def test_continue_one_title(self, lookup):
        lookup.return_value = dict(status="no_match", movies=[], next_page=2, warnings=[])
        row = batch(["달"], ["티빙"])["results"][0]
        self.assertEqual(row["next_lookup"], {"titles": ["달"], "page": 2})
        lookup.return_value = dict(status="partial", movies=[], next_page=2, warnings=["조회 실패"])
        self.assertNotIn("next_lookup", batch(["달"], ["티빙"])["results"][0])
        self.assertEqual(batch(["달", "별"], ["티빙"], page=2)["status"], "invalid_filter")

    @patch("movies.movie_preferences", return_value=dict(profile=dict(subscriptions=["티빙"], watched=["달"])))
    @patch("movies.justwatch")
    def test_followup_keeps_watched_filter(self, lookup, prefs):
        from catalog import Page
        item = movie("달", None, 2020, 90, [], "", 7, {"tvk": None}, "source")
        lookup.side_effect = [Page([], True), Page([item], False)]
        opts = dict(use_profile=True, recommendation=True)
        row = batch(["달"], **opts)["results"][0]
        second = batch(**row["next_lookup"], **opts)["results"][0]
        self.assertEqual(second["page"], 2)
        self.assertEqual(second["movies"], [])

    def test_partial(self):
        def lookup(codes, title, *args):
            if title == "별":
                raise TimeoutError
            return []
        with patch("movies.justwatch", lookup):
            out = batch(["달", "별"], ["왓챠"])
            self.assertEqual(out["status"], "partial")
            self.assertEqual(out["results"][1]["status"], "unavailable")

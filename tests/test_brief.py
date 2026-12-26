import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import os

scripts = Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"
sys.path.insert(0, str(scripts))
from movies import check_availability_batch as batch, create_movie_page, find_movies
from catalog import movie, Page


def film(year=2020):
    return movie("달", "Moon", year, 90, ["SF"], "연구원" * 100, 8, {"tvk": "https://tving.com/m"}, "source")


class Brief(unittest.TestCase):
    @patch("movies.justwatch", return_value=Page([film(), film(1999)], True))
    def test_discovery_pages(self, lookup):
        opts = dict(subscriptions=["티빙"], title="Moon", limit=1)
        full = find_movies(**opts)
        out = find_movies(**opts, brief=True)
        self.assertEqual(out["movies"][0], ["달 (2020)", 90, {"티빙": "https://tving.com/m"},
                                            full["movies"][0]["overview"] + "…"])
        self.assertEqual(out["facts"], [{"match": "exact", "genres": ["SF"]}])
        for k in ("checked", "subscriptions", "next_offset", "next_page", "page", "warnings", "status"):
            self.assertEqual(full[k], out[k])
        self.assertEqual(find_movies(**opts, brief=True, compact=True, offset=1)["movies"][0][3], "")

    @patch("movies.justwatch", side_effect=TimeoutError)
    def test_discovery_failure(self, lookup):
        out = find_movies(["티빙"], brief=True)
        self.assertEqual(out["status"], "unavailable")
        self.assertTrue(out["warnings"])
        self.assertEqual(out["movies"], [])

    @patch("movies.justwatch", return_value=[film()])
    def test_comma_services(self, lookup):
        out = batch(["달"], ["넷플, 티빙", "넷플릭스 광고형，티빙"], brief=True)
        self.assertEqual(out["movies"][0][0], "달 (2020)")
        self.assertCountEqual(lookup.call_args.args[0], ["nfa", "tvk"])
        lookup.reset_mock()
        for invalid in ["넷플,", "넷플,기타", "넷플，,티빙"]:
            self.assertEqual(batch(["달"], [invalid])["status"], "ask_subscriptions")
        lookup.assert_not_called()

    @patch.dict(os.environ, OTT_MOVIES_CACHE="0")
    @patch("movies.justwatch", return_value=Page([], True))
    @patch("catalog.fetch")
    def test_verify_missing_offer(self, fetch, lookup):
        def run(offers, years=(2020,), **opts):
            edges = [dict(node=dict(objectType="MOVIE", content=dict(
                title="달", originalReleaseYear=y, fullPath="/kr/movie/moon"), offers=offers)) for y in years]
            fetch.return_value = json.dumps(dict(data=dict(popularTitles=dict(edges=edges))))
            return batch(["달"], ["티빙"], brief=True, **opts)

        rental = dict(package=dict(shortName="tvk"), monetizationType="RENT")
        offer = dict(rental, monetizationType="FLATRATE")
        out = run([rental])
        self.assertEqual(out["not_listed"], ["티빙"])
        self.assertEqual(out["next"], {"달": 2})
        self.assertEqual(out["movies"], [])
        self.assertIn("offers(", json.loads(fetch.call_args.args[1])["query"])
        for opts in [dict(offers=None), dict(offers=[]), dict(offers=[offer]),
                     dict(offers=[rental], years=(1990, 2020)), dict(offers=[rental], max_year=2010),
                     dict(offers=[rental], director="Bob"), dict(offers=[rental], max_minutes=90),
                     dict(offers=[dict(offer, package={"shortName": "  TVK "})]),
                     dict(offers=[dict(offer, package={"shortName": "   "})]),
                     dict(offers=[dict(rental, monetizationType="UNKNOWN")]), dict(offers=[None])]:
            self.assertNotIn("not_listed", run(**opts))

    @patch("movies.justwatch", return_value=[dict(film(), minutes=None)])
    def test_unknown_runtime(self, lookup):
        result = batch(["달"], ["티빙"], brief=True, compact=True)
        self.assertIsNone(result["movies"][0][1])

    @patch("movies.coupang", return_value=([], []))
    @patch("brief.exact_details", side_effect=AssertionError("unexpected request"))
    def test_coupang_only(self, details, lookup):
        with patch.dict(os.environ, OTT_MOVIES_PRIVATE="1"):
            result = batch(["달"], ["쿠팡플레이"], kinolights_ids=[345], brief=True)
            self.assertEqual(result["no_match"], ["달"])
            details.assert_not_called()

    @patch("movies.justwatch", return_value=Page([film(), film(1999)], True))
    def test_identity(self, lookup):
        result = batch(["Moon"], ["티빙"], brief=True)
        self.assertEqual(result["movies"][0], ["달 (2020)", 90, {"티빙": "https://tving.com/m"}])
        self.assertEqual(result["aliases"]["Moon"], ["달 (2020)", "달 (1999)"])
        self.assertEqual(result["next"], {"Moon": 2})
        self.assertNotIn("results", result)
        self.assertTrue(batch(["Moon"], ["티빙"])["results"])

    @patch("movies.justwatch", return_value=[film(), film(1999)])
    def test_preserve_review(self, lookup):
        for compact in [False, True]:
            opts = dict(compact=compact, recommendation=True, watched=["달 (1999)"])
            original = batch(["달"], ["티빙"], **opts)
            slim = batch(["달"], ["티빙"], brief=True, **opts)
            self.assertEqual(len(slim["movies"]), 1)
            self.assertEqual(slim["movies"][0][-1], "" if compact else ("연구원" * 100)[:160]+"…")
            self.assertEqual({k: v for k, v in original["review"].items() if v}, slim["review"])

    @patch("movies.justwatch", side_effect=TimeoutError)
    @patch("brief.exact_details")
    def test_failure(self, details, lookup):
        out = batch(["달"], ["티빙"], brief=True)
        self.assertEqual(out["status"], "unavailable")
        self.assertTrue(out["warnings"])
        self.assertEqual(out["unavailable"], ["달"])
        details.assert_not_called()

    def test_per_title_failures(self):
        def lookup(codes, query, *args):
            if query == "달":
                raise TimeoutError
            return []

        def kino(query, *args):
            if query == "별":
                raise TimeoutError
            return [], []

        with patch("movies.justwatch", lookup), patch("movies.coupang", kino):
            out = batch(["달", "별"], ["티빙", "쿠팡플레이"], brief=True)
            self.assertIn("JustWatch", out["warnings"]["달"][0])
            self.assertIn("키노라이츠", out["warnings"]["별"][0])

    @patch("movies.justwatch", return_value=[])
    @patch("brief.exact_details", return_value=dict(status="ok", movies=[dict(title="달", year=2020, source="url")]))
    def test_no_offer(self, details, lookup):
        out = batch(["달"], ["티빙"], brief=True)
        self.assertEqual(out["identity_only"], [["달", 2020, "url"]])
        self.assertEqual(out["movies"], [])
        self.assertEqual(out["no_match"], ["달"])
        batch(["달"], ["티빙"], brief=True, recommendation=True)
        details.assert_called_once()

    @patch("watcha.verify", return_value="conflict")
    @patch("movies.justwatch")
    def test_conflicts(self, lookup, verify):
        item = film()
        item["streaming"]["왓챠"] = "https://watcha.com/contents/mAB12"
        lookup.return_value = [item]
        out = batch(["달"], ["티빙", "왓챠"], brief=True)
        self.assertEqual(out["watcha"][0]["status"], "conflict")
        self.assertEqual(list(out["movies"][0][2]), ["티빙"])

    @patch("movies.justwatch", return_value=[film()])
    def test_cards(self, lookup):
        with TemporaryDirectory() as home, patch.dict(os.environ, OTT_MOVIES_HOME=home, OTT_MOVIES_PRIVATE="0"):
            out = create_movie_page(["달"], ["티빙"], years=[2020], brief=True)
            self.assertEqual(set(out), {"status", "path"})
            self.assertTrue(Path(out["path"]).exists())
            out = create_movie_page(["달", "별"], ["티빙"], years=[2020, 2000], brief=True)
            self.assertTrue(out["skipped"])
            self.assertEqual(out["cards"][0]["number"], 1)

    def test_cli(self):
        proc = subprocess.check_output([sys.executable, "-S", str(scripts / "movies.py"),
                                        "--titles", "달", "--brief"])
        self.assertEqual(json.loads(proc)["status"], "ask_subscriptions")

"""Deterministic checks of agent-selected candidates, without live catalogs or an LLM."""
import os
import re
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from catalog import movie
from movies import find_movies, check_availability_batch, create_movie_page


def film(title, year, minutes, genres, score, provider="tvk"):
    return movie(title, None, year, minutes, genres, "", score,
                 {provider: None} if provider else {}, "https://www.justwatch.com/kr/sample")


CATALOG = [
    film("기억의 방", 2000, 115, ["SF"], 9),
    film("기억의 방", 2020, 118, ["SF", "드라마"], 8),
    film("한밤", 2021, 100, ["SF", "공포"], 9),
    film("장거리", 2019, 121, ["SF"], 9),
    film("달빛", 2012, 120, ["드라마"], 7),
    film("밤바다", 2014, None, ["드라마"], 8),
    film("별길", 2015, 92, ["코미디"], 8),
    film("상점", 2025, 98, ["SF"], 10, None),
]
TITLES = list(dict.fromkeys(m["title"] for m in CATALOG))
CASES = [
    ("꿈 같은 영화, 공포는 빼고 두 시간 이내", dict(genres=["SF"], avoid_genres=["공포"], max_minutes=120),
     [("기억의 방", 2000), ("기억의 방", 2020)]),
    ("2000년판은 봤어. 리메이크는 괜찮아", dict(watched=["기억의 방 (2000)"], genres=["SF"]),
     [("한밤", 2021), ("장거리", 2019), ("기억의 방", 2020)]),
    ("두 시간 안에 끝나는 드라마", dict(genres=["드라마"], max_minutes=120),
     [("기억의 방", 2020), ("달빛", 2012)]),
    ("코미디는 이미 본 별길 빼고", dict(genres=["코미디"], watched=["별길"]), []),
    ("2012년부터 2015년 사이 코미디", dict(genres=["코미디"], min_year=2012, max_year=2015),
     [("별길", 2015)]),
]


class RecommendationCases(unittest.TestCase):
    @patch("movies.justwatch")
    def test_review_evidence(self, lookup):
        lookup.return_value = [
            dict(CATALOG[0], overview="단서를 찾는다."),
            dict(CATALOG[1], overview=" "),
            dict(CATALOG[4], year=None, overview="대회에 재도전한다."),
        ]
        args = dict(titles=["기억의 방", "달빛", "기억의 방"], subscriptions=["티빙"])
        result = check_availability_batch(**args, recommendation=True)
        self.assertEqual(result["review"]["needs_overview"], ["기억의 방 (2020)"])
        self.assertCountEqual(result["review"]["needs_year"], ["기억의 방 (2000)", "기억의 방 (2020)", "달빛 (?)"])
        compact = check_availability_batch(**args, recommendation=True, compact=True)
        self.assertCountEqual(compact["review"]["needs_overview"], result["review"]["needs_year"])
        self.assertNotIn("review", check_availability_batch(**args))

    @patch("movies.justwatch")
    def test_missing_and_truncated_overviews(self, lookup):
        def candidate(name, text):
            return movie(name, None, 2000, 90, ["SF"], text, 7, {"tvk": None}, "source")
        lookup.return_value = [candidate("별", ["bad"]), candidate("달", "밤" * 161),
                               candidate("집", "집" * 160), dict(candidate("산", ""), overview=["bad"])]
        args = dict(titles=["별", "달", "집", "산"], subscriptions=["티빙"])
        result = check_availability_batch(**args, recommendation=True)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["review"]["needs_overview"], ["별 (2000)", "산 (2000)"])
        self.assertEqual(result["review"]["truncated_overview"], ["달 (2000)"])
        self.assertEqual(result["results"][0]["movies"][0]["overview"], "")

    @patch("movies.justwatch", side_effect=TimeoutError)
    def test_failed_recommendation_keeps_status(self, lookup):
        result = check_availability_batch(["기억의 방"], ["티빙"], recommendation=True)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["review"], {"needs_overview": [], "truncated_overview": [], "needs_year": []})

    @patch("movies.justwatch", return_value=CATALOG)
    def test_other_three_are_session_only(self, lookup):
        with TemporaryDirectory() as home, patch.dict(os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=home):
            first = find_movies(["티빙"], limit=3)["movies"]
            shown = [m["shown_key"] for m in first]
            later = find_movies(["티빙"], shown=shown, limit=3)["movies"]
            self.assertEqual(len(later), 3)
            self.assertFalse(any(m in first for m in later))
            self.assertIn(("기억의 방", 2020), [(m["title"], m["year"]) for m in later])
            self.assertEqual(find_movies(["티빙"], limit=3)["movies"], first)
            self.assertFalse((Path(home) / "preferences.json").exists())
            page = create_movie_page(["기억의 방"], ["티빙"], years=[2000], shown=shown)
            self.assertEqual(page["status"], "no_match")

    @patch("movies.justwatch", return_value=[film("달", None, 90, [], 9), film("달", 2020, 90, [], 7)])
    def test_unknown_year(self, lookup):
        first = find_movies(["티빙"], limit=1, compact=True)["movies"][0]
        self.assertEqual(first["shown_key"], "달 (?)")
        for seen in (first["shown_key"], "달 (None)"):
            rest = find_movies(["티빙"], shown=[seen])["movies"]
            self.assertEqual([f["year"] for f in rest], [2020])

    @patch("movies.justwatch", return_value=CATALOG)
    def test_one_turn_feedback(self, lookup):
        args = dict(subscriptions=["티빙"], max_minutes=120, avoid_genres=["공포"],
                    shown=["기억의 방 (2000)"])
        usual = find_movies(**args)["movies"]
        changed = find_movies(**args, prefer_genres=["코미디"])["movies"]
        self.assertEqual(changed[0]["title"], "별길")
        self.assertNotEqual(usual[0]["title"], "별길")
        self.assertCountEqual(changed, usual)
        self.assertEqual(find_movies(**args)["movies"], usual)
        self.assertEqual(find_movies(**args, prefer_genres=["공포"])["status"], "invalid_filter")

    @patch("movies.justwatch", return_value=CATALOG)
    def test_feedback_extends_profile(self, lookup):
        from movies import movie_preferences
        with TemporaryDirectory() as home, patch.dict(os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=home):
            movie_preferences("update", subscriptions=["티빙"], avoid_genres=["공포"], confirm=True)
            opts = dict(use_profile=True, exclude_more=["드라마"])
            out = find_movies(**opts, prefer_genres=["코미디"])
            self.assertFalse(any(set(m["genres"]) & {"공포", "드라마"} for m in out["movies"]))
            self.assertEqual(create_movie_page(["한밤", "달빛", "별길"], **opts)["titles"], ["별길"])
            self.assertEqual(movie_preferences()["profile"]["avoid_genres"], ["공포"])

    @patch("catalog.fetch", side_effect=AssertionError("external lookup"))
    @patch("movies.justwatch", return_value=CATALOG)
    def test_constraints_and_order(self, lookup, network):
        for request, filters, expected in CASES:
            with self.subTest(request=request), TemporaryDirectory() as home, patch.dict(
                    os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=home):
                args = dict(subscriptions=["티빙"], **filters)
                found = find_movies(**args)
                actual = [(m["title"], m["year"]) for m in found["movies"]]
                self.assertEqual(actual, expected)
                batch = check_availability_batch(TITLES, recommendation=True, **args)
                pairs = [(m["title"], m["year"]) for r in batch["results"] for m in r["movies"]]
                self.assertCountEqual(pairs, expected)
                self.assertEqual(found["status"], "ok" if expected else "no_match")
                for m in found["movies"]:
                    self.assertEqual(list(m["streaming"]), ["티빙"])
                if expected:
                    rejected = [(m["title"], m["year"]) for m in CATALOG
                                if (m["title"], m["year"]) not in expected]
                    candidates = (expected + rejected)[:6]
                    page = create_movie_page([t for t, _ in candidates], years=[y for _, y in candidates], **args)
                    self.assertEqual(page["status"], "partial")
                    self.assertEqual(page["titles"], [t for t, _ in expected])
                    html = Path(page["path"]).read_text("utf8")
                    actual = re.findall(r'<h2>([^<]+)</h2>\s*<div class="meta">(\d{4})', html)
                    self.assertEqual([(t, int(y)) for t, y in actual], expected)
                else:
                    self.assertEqual(create_movie_page(["별길"], **args)["status"], "no_match")
                    self.assertFalse((Path(home) / "pages").exists())

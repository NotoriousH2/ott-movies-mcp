import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from catalog import movie_details


def reply(*items):
    edges = [dict(node=dict(objectType="MOVIE", content=item)) for item in items]
    return json.dumps(dict(data=dict(popularTitles=dict(edges=edges))))


@patch("catalog.fetch")
@patch.dict("os.environ", OTT_MOVIES_CACHE="0")
class Details(unittest.TestCase):
    def test_identity(self, fetch):
        content = dict(title="달", originalTitle="Moon", fullPath="/kr/movie/moon")
        fetch.return_value = reply(dict(content, originalReleaseYear=2001),
                                   dict(content, originalReleaseYear=2020),
                                   dict(content, originalReleaseYear=2020, title="보름달", originalTitle="Full Moon"))
        self.assertEqual(len(movie_details("달")["movies"]), 2)
        movies = movie_details("Moon", 2020)["movies"]
        self.assertEqual(len(movies), 1)
        self.assertIsNone(movies[0]["certification_kr"])
        self.assertEqual(movies[0]["directors"], [])
        self.assertEqual(movie_details("Moon", 2002)["status"], "no_match")

    def test_original_title_candidate_is_not_an_exact_match(self, fetch):
        newer = dict(title="달", originalTitle="Moon", originalReleaseYear=2020, fullPath="/kr/movie/new")
        older = dict(newer, title="월", originalReleaseYear=1984, fullPath="/kr/movie/old")
        fetch.side_effect = [reply(), reply(newer), reply(older, dict(older, originalTitle="Other"))]
        result = movie_details("달", 1984)
        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["movies"], [])
        self.assertEqual(result["candidate_basis"], "original_title")
        self.assertEqual([m["title"] for m in result["candidates"]], ["월"])
        self.assertEqual(fetch.call_count, 3)

    def test_year_difference_and_ambiguous_names(self, fetch):
        recent = dict(title="달", originalTitle="Moon", originalReleaseYear=2004, fullPath="/kr/movie/m")
        fetch.side_effect = [reply(), reply(recent, dict(recent, originalTitle="Luna", originalReleaseYear=1984))]
        result = movie_details("달", 2005)
        self.assertEqual(result["candidate_basis"], "release_year")
        self.assertEqual([m["year"] for m in result["candidates"]], [2004])
        self.assertEqual(result["movies"], [])
        self.assertEqual(fetch.call_count, 2)

    def test_original_lookup_timeout_keeps_nearby_candidate(self, fetch):
        nearby = dict(title="달", originalTitle="Moon", originalReleaseYear=2004, fullPath="/kr/movie/m")
        fetch.side_effect = [reply(), reply(nearby), TimeoutError]
        result = movie_details("달", 2005)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["candidates"][0]["year"], 2004)
        self.assertTrue(result["warnings"])

    def test_failed_recovery(self, fetch):
        fetch.side_effect = [reply(), TimeoutError]
        self.assertEqual(movie_details("달", 2005)["status"], "unavailable")

    def test_people(self, fetch):
        fetch.return_value = reply(dict(title="달", fullPath="/kr/movie/moon", ageCertification="12",
                                        credits=[dict(role="DIRECTOR", name="A"),
                                                 dict(role="ACTOR", name="B", characterName="해"),
                                                 dict(role="WRITER", name="C")]))
        film = movie_details("달")["movies"][0]
        self.assertEqual(film["directors"], ["A"])
        self.assertEqual(film["cast"], [dict(name="B", character="해")])
        self.assertEqual(film["certification_kr"], "12")
        self.assertNotIn("streaming", film)

    def test_validation(self, fetch):
        self.assertEqual(movie_details("달", 0)["status"], "invalid_filter")
        fetch.assert_not_called()
        fetch.side_effect = TimeoutError
        self.assertEqual(movie_details("달")["status"], "unavailable")

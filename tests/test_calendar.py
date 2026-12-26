from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from movies import find_movies
from catalog import movie


def entry(title, day, window="new"):
    item = movie(title, None, 1995, 89, ["드라마"], "", 7, {"nfx": None, "tvk": None}, "url")
    item["offer_dates"] = {"넷플릭스": {window: day}, "티빙": {window: None}}
    return item


@patch("movies.today", return_value="2026-01-01")
class Calendar(unittest.TestCase):
    @patch("movies.justwatch")
    def test_ending(self, fetch, clock):
        fetch.return_value = [entry(k, v, "ending") for k, v in [
            ("끝", "2026-01-03"), ("밖", "2026-01-04"), ("미상", None), ("오류", "2026-01-32"),
            ("오늘", "2026-01-01"), ("어제", "2025-12-31")]]
        out = find_movies(["넷플릭스", "티빙"], days=3, window="ending")
        self.assertEqual([m["title"] for m in out["movies"]], ["오늘", "끝"])
        self.assertEqual(list(out["movies"][0]["streaming"]), ["넷플릭스"])

    def test_new(self, clock):
        def daily(*args, day):
            if day == "2025-12-31":
                raise TimeoutError
            return [entry(day, day)]
        with patch("movies.justwatch", daily):
            out = find_movies(["넷플릭스"], days=3, window="new")
        self.assertEqual(out["status"], "partial")
        self.assertEqual([m["title"] for m in out["movies"]], ["2026-01-01", "2025-12-30"])

    @patch("movies.justwatch", side_effect=TimeoutError)
    def test_invalid_or_failed(self, fetch, clock):
        self.assertEqual(find_movies(["티빙"], window="new", days=15)["status"], "invalid_filter")
        self.assertEqual(find_movies(["티빙"], window="new", days=1)["status"], "unavailable")

    @patch("movies.coupang", return_value=([entry("달", None)], []))
    def test_no_dates(self, fetch, clock):
        self.assertEqual(find_movies(["쿠플"], window="new")["status"], "no_match")

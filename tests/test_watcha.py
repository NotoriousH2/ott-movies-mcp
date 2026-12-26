"""Offline regression checks for public movie pages, including fail-closed Watcha results."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
import movies
from catalog import movie
import watcha

LINK = "https://watcha.com/contents/mAB12"


def html(state="in_service", title="달", playable=True):
    item = dict(id="mAB12", contentType="movies", titles={"original": title},
                playability=dict(inService=state == "in_service", playable=playable, availability=state, duration=5400))
    route = dict(contentCode="mAB12", ogData=dict(result=item))
    data = dict(loaderData={"routes/contents.$code._index": route})
    table = []

    def put(value):
        if isinstance(value, str) and value in table:
            return table.index(value)
        index = len(table)
        table.append(None)
        if isinstance(value, dict):
            value = {"_" + str(put(k)): put(v) for k, v in value.items()}
        table[index] = value
        return index

    put(data)
    return ("<p>서비스 중인 콘텐츠가 아니에요</p><script>window.__reactRouterContext.streamController.enqueue("
            + json.dumps(json.dumps(table)) + ");</script>")


@patch.dict(os.environ, OTT_MOVIES_CACHE="0", OTT_MOVIES_PRIVATE="0")
class Watcha(unittest.TestCase):
    def test_scoped_availability(self):
        for state, expected in [("in_service", "listed"), ("unavailable", "conflict"),
                                ("upcoming", "unknown"), ("rental", "unknown")]:
            with patch.object(watcha, "page", return_value=html(state)):
                self.assertEqual(watcha.verify(LINK, "달"), expected)

    def test_no_guess(self):
        for value in [html(title="해"), html(playable=False), html() * 2, "서비스 중인 콘텐츠가 아니에요",
                      html()[:-20], "<script>window.__reactRouterContext.streamController.enqueue(1);</script>"]:
            with patch.object(watcha, "page", return_value=value):
                self.assertEqual(watcha.verify(LINK, "달"), "unknown")
        with patch.object(watcha, "page", return_value=html()):
            self.assertEqual(watcha.verify(LINK + "1", "달"), "unknown")

    def test_no_arbitrary_network(self):
        with patch.object(watcha, "page") as load:
            for url in ["http://watcha.com/contents/mAB12", LINK+"?next=x", LINK+"/../x",
                        "https://watcha.com@localhost/contents/mAB12", "https://example.org/contents/mAB12"]:
                self.assertEqual(watcha.verify(url, "달"), "unknown")
            load.assert_not_called()
        self.assertIsNone(watcha.NoRedirect().redirect_request(None, None, 302, "", {}, LINK))


    def test_state_and_card(self):
        film = movie("달", None, 2020, 90, [], "", 7, {"wac": LINK}, "source")
        with patch("movies.justwatch", return_value=[film]), patch("cards.save_page") as save:
            with patch.object(watcha, "page", return_value=html("unavailable")):
                out = movies.find_movies(["왓챠"])
                self.assertEqual(out["status"], "no_match")
                self.assertEqual(out["watcha"], [dict(status="conflict", url=LINK, shown_key="달 (2020)")])
                cards = movies.create_movie_page(["달"], ["왓챠"], years=[2020])
                self.assertNotIn("path", cards)
                save.assert_not_called()
            with patch.object(watcha, "page", side_effect=TimeoutError):
                out = movies.check_availability_batch(["달"], ["왓챠"], compact=True)
                self.assertEqual(out["status"], "partial")
                self.assertEqual(out["results"][0]["movies"], [])
                self.assertEqual(out["results"][0]["watcha"][0]["status"], "unknown")
            with patch.object(watcha, "page", return_value=html()):
                self.assertEqual(movies.find_movies(["왓챠"])["movies"][0]["streaming"], {"왓챠": LINK})

    def test_keep_other_dates(self):
        film = movie("달", None, 2020, 90, [], "", 7, {"wac": LINK, "tvk": None}, "source")
        film["offer_dates"] = {k: {"ending": movies.today()} for k in film["streaming"]}
        with patch("movies.justwatch", return_value=[film]), patch("watcha.verify", return_value="conflict"):
            out = movies.find_movies(["왓챠", "티빙"], window="ending")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["movies"][0]["dates"], {"티빙": movies.today()})
        self.assertEqual(out["movies"][0]["streaming"], {"티빙": "source"})

    def test_only_selected_titles(self):
        films = [movie(t, None, 2020, 90, [], "", 7, {"wac": LINK}, "source") for t in ["달", "달빛"]]
        with patch("movies.justwatch", return_value=films), patch("watcha.verify", return_value="conflict") as check:
            result = movies.find_movies(["왓챠"], limit=1)
            self.assertEqual(result["next_offset"], 1)
            self.assertEqual(result["movies"], [])
            check.reset_mock()
            movies.check_availability_batch(["달"], ["왓챠"])
            check.assert_called_once_with(LINK, "달", 90)

    def test_reused_code_and_duration(self):
        films = [movie("달", None, y, 90, [], "", 7, {"wac": LINK}, "source") for y in (1990, 2020)]
        with patch("movies.justwatch", return_value=films), patch("watcha.page", return_value=html()):
            self.assertEqual(watcha.verify(LINK, "달", 135), "unknown")
            out = movies.find_movies(["왓챠"], min_year=2020)
            self.assertEqual(out["watcha"][0]["status"], "unknown")
            self.assertFalse(out["movies"])
            with patch("cards.save_page") as save:
                movies.create_movie_page(["달"], ["왓챠"], years=[1990])
                save.assert_not_called()

    def test_window_order_and_timeout_cursor(self):
        first = movie("달", None, 2020, 90, [], "", 8, {"wac": LINK, "tvk": None}, "source")
        first["offer_dates"] = {"왓챠": {"ending": "2026-01-01"}, "티빙": {"ending": "2026-01-07"}}
        second = movie("별", None, 2020, 90, [], "", 7, {"tvk": None}, "source")
        second["offer_dates"] = {"티빙": {"ending": "2026-01-02"}}
        with patch("movies.justwatch", return_value=[first, second]), patch("movies.today", return_value="2026-01-01"):
            with patch("watcha.verify", return_value="conflict"):
                out = movies.find_movies(["티빙", "왓챠"], window="ending", limit=1)
                self.assertEqual(out["movies"][0]["title"], "별")
            with patch("watcha.verify", return_value="unknown"):
                out = movies.find_movies(["티빙", "왓챠"], limit=1)
                self.assertEqual((out["status"], out["next_offset"]), ("partial", 1))
            self.assertEqual(movies.find_movies(["티빙"], " ", exact_only=True)["status"], "invalid_filter")

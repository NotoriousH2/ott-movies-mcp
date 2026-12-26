import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"
sys.path.insert(0, str(SCRIPTS))
from preferences import movie_preferences as prefs
from movies import find_movies
from catalog import movie


class Preferences(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.path = Path(home.name) / "preferences.json"

    def test_cli_persists(self):
        def run(*args):
            cmd = [sys.executable, str(SCRIPTS / "movies.py"), "--profile", *args]
            return json.loads(subprocess.check_output(cmd))
        self.assertEqual(run("update", "--watched", "달")["status"], "confirmation_required")
        self.assertFalse(self.path.exists())
        run("update", "--watched", "달", "--confirm")
        run("append", "--watched", "달", "별", "--confirm")
        self.assertEqual(run("read")["profile"]["watched"], ["달", "별"])
        run("clear")
        self.assertTrue(self.path.exists())
        run("clear", "--confirm")
        self.assertFalse(self.path.exists())

    @patch("movies.justwatch")
    def test_remakes(self, fetch):
        fetch.return_value = [movie("달", "Moon", y, 90, [], "", 7, {"tvk": None}, "src")
                              for y in (1984, 2021, None)]
        prefs("update", subscriptions=["티빙"], watched=["Moon (1984)"], confirm=True)
        self.assertEqual([m["year"] for m in find_movies(use_profile=True)["movies"]], [2021, None])
        self.assertFalse(find_movies(["티빙"], watched=["달"])["movies"])
        self.assertEqual(len(find_movies(["티빙"], watched=["달 1984"])["movies"]), 3)
        prefs("update", liked=["달 (1984)", "달 1984"], disliked=["달 (2021)"], confirm=True)
        self.assertEqual(len(prefs()["profile"]["liked"]), 2)

    def test_overlapping_ratings(self):
        for a, b in [("듄", "듄 (1984)"), ("듄 (1984)", "듄")]:
            self.assertEqual(prefs("update", liked=[a], disliked=[b], confirm=True)["status"],
                             "profile_error")

    def test_legacy_ratings(self):
        self.path.write_text('{"liked":["Moon"],"disliked":["Moon (1984)"]}', encoding="utf8")
        self.assertEqual(prefs()["status"], "ok")
        self.assertEqual(prefs("update", watched=["달"], confirm=True)["status"], "saved")

    def test_bad_data(self):
        prefs("update", subscriptions=["티빙"], confirm=True)
        self.assertEqual(prefs("update", genres=["오류"], confirm=True)["status"], "profile_error")
        self.assertEqual(prefs()["profile"], {"subscriptions": ["티빙"]})
        self.path.write_text("!", encoding="utf8")
        self.assertEqual(find_movies(use_profile=True)["status"], "profile_error")
        self.assertEqual(self.path.read_text(), "!")

    @patch("movies.justwatch")
    def test_override_and_title(self, fetch):
        prefs("update", subscriptions=["티빙"], genres=["SF"], watched=["달"],
              liked=["별"], disliked=["물"], max_minutes=110, confirm=True)
        fetch.return_value = [movie(t, None, 2020, 99, ["SF"], "", 8, {"tvk": None}, "link")
                              for t in ("달", "별", "물", "꽃")]
        self.assertEqual(find_movies()["status"], "ask_subscriptions")
        self.assertEqual([m["title"] for m in find_movies(use_profile=True)["movies"]], ["꽃"])
        self.assertEqual(fetch.call_args.args[2:4], ({"SF"}, 110))
        self.assertTrue(find_movies(use_profile=True, title="달")["movies"])
        self.assertEqual(fetch.call_args.args[2:4], (set(), None))
        find_movies(["왓챠"], genres=[], use_profile=True)
        self.assertEqual(fetch.call_args.args[:3], (["wac"], "", set()))

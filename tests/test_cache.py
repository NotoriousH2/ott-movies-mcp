import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"
sys.path.insert(0, str(SCRIPTS))
from catalog_cache import cached, movie_cache
from movies import create_movie_page, find_movies, movie_options
from preferences import movie_preferences


class CacheTests(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=home.name, OTT_MOVIES_CACHE="1")
        env.start()
        self.addCleanup(env.stop)
        self.loader = Mock(return_value=[{"title": "달"}])

    def test_shared_pc(self):
        movie_preferences("append", liked=["별"], confirm=True)
        cached(b"film", self.loader)
        with patch.dict(os.environ, OTT_MOVIES_PRIVATE="1"):
            self.assertTrue(movie_options()["private_mode"])
            self.assertEqual(cached(b"film", lambda: []), [])
            for result in [movie_cache(), movie_cache("clear"), movie_preferences(),
                           movie_preferences("clear", confirm=True), find_movies(use_profile=True),
                           create_movie_page(["별"], subscriptions=["티빙"])]:
                self.assertEqual(result["status"], "private_mode")
        self.assertEqual(movie_cache()["entries"], 1)
        self.assertEqual(movie_preferences()["profile"], {"liked": ["별"]})

    def test_private_cli(self):
        for args in (["--profile", "update", "--liked", "별", "--confirm"], ["--cache", "status"],
                     ["--cards", "--titles", "별", "--subscriptions", "티빙"]):
            data = subprocess.check_output([sys.executable, "-S", str(SCRIPTS / "movies.py"), "--private", *args])
            self.assertEqual(json.loads(data)["status"], "private_mode")
        self.assertEqual(list(Path(os.environ["OTT_MOVIES_HOME"]).iterdir()), [])

    def test_expiry(self):
        with patch("catalog_cache.time", return_value=1000):
            cached(b"request", self.loader)
        with patch("catalog_cache.time", return_value=1599):
            cached(b"request", self.loader)
            self.assertEqual(self.loader.call_count, 1)
        with patch("catalog_cache.time", return_value=1600):
            cached(b"request", self.loader)
            self.assertEqual(self.loader.call_count, 2)

    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            result = list(pool.map(lambda _: cached(b"film", self.loader), range(10)))
        self.assertEqual(self.loader.call_count, 1)
        result[0].clear()
        self.assertEqual(result[1][0]["title"], "달")

    def test_errors_not_cached(self):
        faulty = Mock(side_effect=[TimeoutError, [], [{"title": "달"}]])
        with self.assertRaises(TimeoutError):
            cached(b"film", faulty)
        self.assertEqual(cached(b"film", faulty), [])
        self.assertEqual(cached(b"film", faulty), [{"title": "달"}])
        self.assertEqual(faulty.call_count, 3)

    @patch("catalog.fetch")
    def test_key_and_local_filters(self, fetch):
        node = dict(objectType="MOVIE", content=dict(title="달", fullPath="/kr/movie/moon", genres=[]),
                    offers=[dict(package=dict(shortName="tvk"), monetizationType="FLATRATE")])
        fetch.return_value = json.dumps(dict(data=dict(popularTitles=dict(edges=[dict(node=node)]))))
        self.assertTrue(find_movies(["티빙", "왓챠"])["movies"])
        self.assertFalse(find_movies(["왓챠", "티빙"], watched=["달"])["movies"])
        self.assertEqual(fetch.call_count, 1)
        find_movies(["왓챠"])
        find_movies(["티빙"], title="달")
        self.assertEqual(fetch.call_count, 3)

    def test_process_and_profile_isolation(self):
        movie_preferences("append", liked=["별"], confirm=True)
        cached(b"film", self.loader)
        script = "from catalog_cache import cached; print(cached(b'film', lambda: 1/0)[0]['title'])"
        data = subprocess.check_output([sys.executable, "-X", "utf8", "-c", script], cwd=SCRIPTS)
        self.assertEqual(data.decode().strip(), "달")
        result = subprocess.check_output([sys.executable, str(SCRIPTS / "movies.py"), "--cache", "clear"])
        self.assertEqual(json.loads(result)["status"], "cleared")
        self.assertEqual(movie_cache()["entries"], 0)
        self.assertEqual(movie_preferences()["profile"], {"liked": ["별"]})

    def test_cap_and_disable(self):
        with patch("catalog_cache.CAPACITY", 2):
            for tag in (b"1", b"2", b"3"):
                cached(tag, self.loader)
            self.assertEqual(movie_cache()["entries"], 2)
        with patch.dict(os.environ, OTT_MOVIES_CACHE="0"):
            cached(b"3", self.loader)
            self.assertEqual(self.loader.call_count, 4)

    def test_storage_error(self):
        with patch("catalog_cache.sqlite3.connect", side_effect=OSError):
            self.assertEqual(cached(b"film", self.loader), [{"title": "달"}])
            self.loader.assert_called_once()

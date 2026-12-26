import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "ott-movies" / "scripts"))
import catalog
from movies import find_movies


def film(name="별", year=2020, minutes=100, service="tvk", rating=7):
    return catalog.movie(name, None, year, minutes, ["SF"], "", rating, {service: None}, "https://example.org")


@patch.dict("os.environ", OTT_MOVIES_CACHE="0")
class Movies(unittest.TestCase):
    def test_installed_version(self):
        script = Path(catalog.__file__).with_name("movies.py")
        version = subprocess.check_output([sys.executable, "-S", str(script), "--version"], text=True).strip()
        self.assertTrue(version)
        self.assertEqual(version, find_movies()["version"])

    @patch("catalog.fetch", side_effect=AssertionError("unexpected web request"))
    def test_ask_before_search(self, fetch):
        for services in (None, [], ["티빙", "모르는 서비스"]):
            self.assertEqual(find_movies(services)["status"], "ask_subscriptions")
        self.assertEqual(find_movies(["왓챠"], min_year=2015, max_year=2000)["status"], "invalid_filter")
        self.assertEqual(find_movies(["왓챠"], genres=["잘못된 장르"])["status"], "invalid_filter")
        fetch.assert_not_called()

    @patch("catalog.fetch")
    def test_page_after_local_filtering(self, fetch):
        fetch.return_value = json.dumps({"data": {"popularTitles": {
            "edges": [], "pageInfo": {"hasNextPage": True}}}})
        result = find_movies(["티빙"], page=2)
        self.assertEqual(result["next_page"], 3)
        self.assertEqual(json.loads(fetch.call_args.args[1])["variables"]["skip"], 60)
        for page in (0, 51):
            self.assertEqual(find_movies(["티빙"], page=page)["status"], "invalid_filter")
        fetch.assert_called_once()

    @patch("movies.justwatch")
    def test_people(self, lookup):
        lookup.return_value = [dict(film(), credits=[dict(role="ACTOR", name="Song Kang-ho"),
                                                     dict(role="DIRECTOR", name="Bong Joon Ho")])]
        out = find_movies(["티빙"], director="봉준호", actor="송강호")
        self.assertEqual(lookup.call_args.args[1], "Bong Joon-ho")
        self.assertEqual(out["movies"][0]["matched_people"]["actor"], "Song Kang-ho")
        self.assertFalse(find_movies(["티빙"], actor="봉준호")["movies"])
        self.assertEqual(find_movies(["티빙"], actor=" ")["status"], "invalid_filter")

    def test_media(self):
        good = dict(provider="YOUTUBE", externalId="abc_DEF-012", name="Official Trailer")
        bad = dict(good, externalId="../unsafe!!")
        poster = "/poster/123/s592/test.jpg"
        info = dict(posterUrl=poster, clips=[bad, dict(good, name="Interview")], international=[good])
        self.assertEqual(catalog.media(info), {
            "poster_url": "https://images.justwatch.com" + poster,
            "trailer_url": "https://www.youtube.com/watch?v=abc_DEF-012"})
        self.assertEqual(catalog.media(dict(posterUrl="//external.com", clips=[bad])), {})
        local = dict(good, name="2차 예고편", externalId="12345678901")
        info["clips"].append(local)
        self.assertTrue(catalog.media(info)["trailer_url"].endswith(local["externalId"]))

    @patch("movies.justwatch")
    def test_consume_remaining_candidates(self, fetch):
        rows = [film(f"별{i}") for i in range(60)]
        fetch.return_value = catalog.Page([*rows, *rows, film("본 영화")], False)
        titles, offset = [], 0
        for _ in range(20):
            result = find_movies(["티빙"], watched=["본 영화"], limit=3, offset=offset)
            self.assertIsNone(result["next_page"])
            titles.extend(m["title"] for m in result["movies"])
            offset = result["next_offset"]
        self.assertIsNone(offset)
        self.assertEqual(titles, [m["title"] for m in rows])
        self.assertEqual(find_movies(["티빙"], offset=-1)["status"], "invalid_filter")
        fetch.return_value = catalog.Page(rows, True)
        self.assertEqual(find_movies(["티빙"], limit=3, offset=57)["next_page"], 2)

    @patch("movies.coupang", side_effect=TimeoutError)
    @patch("movies.justwatch", return_value=[film("달"), film("별")])
    def test_partial_does_not_resume_unstable_ranking(self, lookup, kino):
        out = find_movies(["티빙", "쿠플"], limit=1)
        self.assertEqual(out["status"], "partial")
        self.assertIsNone(out["next_offset"])

    @patch("movies.justwatch", return_value=[])
    def test_ad_plan_names(self, lookup):
        for alias in ("Netflix with ads", "NETFLIX Standard With Ads", "넷플릭스 스탠다드 광고형"):
            find_movies([alias, "Apple TV+"])
            self.assertEqual(lookup.call_args.args[0], ["nfa", "atp"])
        find_movies(["Netflix"])
        self.assertEqual(lookup.call_args.args[0], ["nfx"])
        lookup.reset_mock()
        result = find_movies(["Netflix with dogs", "Apple TV+"])
        self.assertEqual(result["unknown"], ["Netflix with dogs"])
        lookup.assert_not_called()

    @patch("movies.justwatch", return_value=[])
    def test_aliases_and_plan(self, lookup):
        result = find_movies(["Netflix", "넷플릭스 광고형", "티빙", "TVING", "Apple TV+", "프라임비디오"])
        self.assertEqual(lookup.call_args.args[0], ["nfa", "tvk", "atp", "prv"])
        self.assertEqual(result["status"], "no_match")

    @patch("catalog.fetch")
    def test_only_subscribed_and_current(self, fetch):
        content = dict(title="영화", genres=[dict(shortName="scf")], fullPath="/kr/영화/test")
        offers = [dict(package=dict(shortName=service), monetizationType=mode, availableTo=end)
                  for service, mode, end in [("wac", "FLATRATE", None), ("tvk", "RENT", None),
                                             ("atp", "BUY", None), ("nfx", "FLATRATE", "2000-01-01")]]
        node = dict(content=content, objectType="MOVIE", offers=offers)
        def reply():
            return json.dumps(dict(data=dict(popularTitles=dict(edges=[dict(node=node)]))))
        fetch.return_value = reply()
        self.assertFalse(find_movies(["티빙", "애플TV", "Netflix"])["movies"])
        offers.append(dict(package=dict(shortName="tvk"), monetizationType="FLATRATE",
                           standardWebURL="https://tving.com.example.org/fake"))
        fetch.return_value = reply()
        answer = find_movies(["티빙"])["movies"][0]
        self.assertEqual(answer["streaming"], {"티빙": answer["sources"][0]})
        node["objectType"] = "SHOW"
        fetch.return_value = reply()
        self.assertFalse(find_movies(["티빙"])["movies"])

    @patch("movies.justwatch")
    def test_preferences(self, lookup):
        lookup.return_value = [film("본 영화"), film("늦게", minutes=101), film("불명", minutes=None),
                               film("옛날", year=1999), film(), film("혜성", rating=8)]
        result = find_movies(["티빙"], watched=["본영화"], min_year=2000, max_year=2020,
                             max_minutes=100, genres=["sf"])
        self.assertEqual([x["title"] for x in result["movies"]], ["혜성", "별"])
        self.assertFalse(find_movies(["티빙"], avoid_genres=["SF"])["movies"])

    @patch("movies.coupang")
    @patch("movies.justwatch")
    def test_exact_title_and_dedup(self, lookup, kino):
        lookup.return_value = [film("별똥별", rating=9), film(), film(year=1999), film("다른 영화")]
        kino.return_value = ([film(service="cou")], [])
        result = find_movies(["티빙", "쿠플"], title="별")["movies"]
        self.assertEqual([m["title"] for m in result], ["별", "별", "별똥별"])
        self.assertEqual(set(result[0]["streaming"]), {"쿠팡플레이", "티빙"})

    @patch("movies.justwatch")
    def test_alias_and_typo(self, lookup):
        item = dict(film("너의 이름은."), original_title="君の名は。", english_title="Your Name.")
        lookup.return_value = [item]
        for query in ("너의이름은", "君の名は", "YOUR NAME"):
            self.assertEqual(find_movies(["티빙"], title=query)["movies"][0]["match"], "exact")
        self.assertFalse(find_movies(["티빙"], watched=["Your Name"])["movies"])
        lookup.side_effect = [[], [film("인터스텔라"), film("인터스텔라 2")]]
        out = find_movies(["티빙"], title="인터스텔러")
        self.assertEqual([m["match"] for m in out["movies"]], ["similar"])
        self.assertEqual(lookup.call_args.args[1], "인터스")

    @patch("movies.justwatch", side_effect=TimeoutError)
    def test_failure_is_distinct_from_no_matches(self, lookup):
        self.assertEqual(find_movies(["티빙"])["status"], "unavailable")
        with patch("movies.coupang", return_value=([film(service="cou")], [])):
            self.assertEqual(find_movies(["쿠플", "티빙"])["status"], "partial")

    @patch("catalog.kino_movie")
    @patch("catalog.kino_page")
    def test_cross_chart(self, chart, detail):
        def entry(i, price=0):
            return dict(id=i, titleKr="별", vodOfferItems=[
                dict(providerId=14, monetizationType="streaming", retailPrice=price)])
        chart.side_effect = lambda p: ([entry(i) for i in range(1, 13)] if p.endswith("coupangplay")
                                       else [entry(12), entry(13), entry(14, 100)])
        detail.return_value = film(service="cou")
        r = find_movies(["쿠플"], page=2)
        self.assertEqual(r["status"], "ok")
        self.assertIsNone(r["next_page"])
        detail.assert_called_once_with(13)
        self.assertEqual(find_movies(["쿠플"], page=2, kinolights_ids=[1])["status"], "invalid_filter")

    @patch("catalog.fetch")
    def test_kino_details(self, fetch):
        offer = dict(providerId=14, monetizationType="streaming")
        item = {"__typename": "MovieOutput", "id": "314", "titleKr": "달", "contentTypes": ["영화"],
                "vodOfferItems": [offer], "showTime": 90, "openYear": "2024"}
        def check():
            payload = json.dumps([1, json.dumps(item)])
            fetch.return_value = "<script>self.__next_f.push(" + payload + ")</script>"
            return find_movies(["쿠팡 플레이"], title="달", kinolights_ids=[314])["movies"]
        self.assertEqual(check()[0]["minutes"], 90)
        item["contentTypes"] = ["드라마"]
        self.assertFalse(check())
        item["contentTypes"] = ["영화"]
        offer["monetizationType"] = "rental"
        self.assertFalse(check())
        offer.update(monetizationType="streaming", expireDate="2001-01-01")
        self.assertFalse(check())


if __name__ == "__main__":
    unittest.main()

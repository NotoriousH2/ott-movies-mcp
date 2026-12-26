"""Read Korean movie offers. Only subscription offers leave this module."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import re
from time import monotonic
from unicodedata import normalize
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
KINO = "https://kinolights.com"
SERVICES = {
    "nfx": ("넷플릭스", "netflix.com", "netflix", "넷플"),
    "wac": ("왓챠", "watcha.com", "watcha", "왓챠플레이"),
    "tvk": ("티빙", "tving.com", "tving"),
    "wav": ("웨이브", "wavve.com", "wavve", "wave"),
    "cou": ("쿠팡플레이", "coupangplay.com", "coupangplay", "쿠플", "쿠팡"),
    "atp": ("애플TV", "tv.apple.com", "appletv", "appletv+", "Apple TV Plus", "애플티비", "애플tv+", "애플티비플러스", "애플티비+"),
    "prv": ("아마존 프라임 비디오", "primevideo.com", "primevideo", "amazonprimevideo",
            "아마존프라임", "프라임비디오", "amazonprime"),
    "nfa": ("넷플릭스 광고형", "netflix.com", "넷플릭스광고형스탠다드", "넷플광고형"),
}
GENRES = dict(act="액션", ani="애니메이션", cmy="코미디", crm="범죄", doc="다큐멘터리",
              drm="드라마", fml="가족", fnt="판타지", hst="역사", hrr="공포", msc="음악",
              rma="로맨스", scf="SF", spt="스포츠", trl="스릴러", war="전쟁", wsn="서부극",
              rly="리얼리티", eur="유럽")
KINO_GENRES = {"멜로/로맨스":"로맨스", "서사/드라마":"드라마", "공포(호러)":"공포",
               "애니메이션":"애니메이션", "시대물":"역사", "뮤지컬":"음악", "미스터리":"스릴러",
               "미스테리":"스릴러", "어드벤처":"액션"}
QUERY = """
query Movies($where: TitleFilter!, $count: Int!) {
  popularTitles(country: KR, filter: $where, first: $count, sortBy: POPULAR) {
    edges { node {
      ... on Movie {
        objectType
        content(country: KR, language: ko) {
          title originalTitle originalReleaseYear runtime shortDescription
          fullPath genres { shortName } scoring { imdbScore }
        }
        offers(country: KR, platform: WEB, filter: {bestOnly: true}) {
          monetizationType package { shortName } standardWebURL availableTo
        }
      }
    } }
  }
}
"""


def key(text):
    return re.sub(r"[\W_]+", "", normalize("NFKC", text).casefold().replace("+", "플러스"))


def today():
    return datetime.now(KST).date().isoformat()


def fetch(url, body=None):
    headers = {"User-Agent": "OTT-Movies/1.0 (personal movie search)"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    with urlopen(Request(url, data=body, headers=headers), timeout=8) as response:
        return response.read(5_000_000).decode("utf8")


def watch_link(code, link):
    host = urlsplit(link or "").hostname or ""
    domain = SERVICES[code][1]
    if link and link.startswith("https://") and (host == domain or host.endswith("." + domain)):
        return link
    return None


def movie(title, original, year, minutes, genres, overview, rating, links, source):
    return dict(title=title, original_title=original, year=int(year) if year else None,
                minutes=minutes, genres=list(dict.fromkeys(genres)), overview=(overview or "")[:160],
                imdb=rating, streaming={SERVICES[c][0]: watch_link(c, link) or source for c, link in links.items()},
                sources=[source])


NEW_QUERY = (QUERY.replace("popularTitles", "newTitles")
             .replace("sortBy: POPULAR", "date: $day")
             .replace("$count: Int!", "$count: Int!, $day: Date!")
             .replace("edges { node", "edges { newOffer(platform: WEB) { dateCreated monetizationType "
                      "package { shortName } } node"))
ENDING_QUERY = QUERY.replace("sortBy: POPULAR", "sortBy: AVAILABLE_TO")


def justwatch(codes, title, genres, max_minutes, min_year, max_year, *, day=None, ending=False):
    where = {"objectTypes": ["MOVIE"], "packages": codes, "monetizationTypes": ["FLATRATE"]}
    if title:
        where["searchQuery"] = title
    if genres:
        where["genres"] = [code for code, name in GENRES.items() if name in genres]
    if max_minutes:
        where["runtime"] = {"max": max_minutes}
    if min_year or max_year:
        where["releaseYear"] = {"min": min_year, "max": max_year}
    query = NEW_QUERY if day else ENDING_QUERY if ending else QUERY
    variables = {"where": where, "count": 60}
    if day:
        variables["day"] = day
    body = json.dumps({"query": query, "variables": variables}).encode()
    result = json.loads(fetch("https://apis.justwatch.com/graphql", body))
    if result.get("errors"):
        raise ValueError("JustWatch query failed")
    movies = []
    for edge in result["data"]["newTitles" if day else "popularTitles"]["edges"]:
        node = edge["node"]
        if node.get("objectType") != "MOVIE":
            continue
        info = node["content"]
        links = {}
        dates = {}
        new = edge.get("newOffer") or {}
        for offer in node.get("offers") or []:
            code = offer["package"]["shortName"]
            if code not in codes or offer["monetizationType"] != "FLATRATE":
                continue
            if offer.get("availableTo") and offer["availableTo"][:10] < today():
                continue
            if day and (new.get("monetizationType") != "FLATRATE"
                        or (new.get("package") or {}).get("shortName") != code):
                continue
            links[code] = offer.get("standardWebURL")
            dates[SERVICES[code][0]] = {"new": new.get("dateCreated"), "ending": offer.get("availableTo")}
        path = info.get("fullPath") or ""
        if not links or not info.get("title") or not path.startswith("/kr/"):
            continue
        tags = [GENRES.get(g["shortName"], g["shortName"]) for g in info["genres"]]
        movies.append(movie(info["title"], info.get("originalTitle"), info.get("originalReleaseYear"),
                            info.get("runtime"), tags, info.get("shortDescription"),
                            (info.get("scoring") or {}).get("imdbScore"), links, "https://www.justwatch.com" + path))
        if day or ending:
            movies[-1]["offer_dates"] = dates
    return movies


# Public ranking and film pages contain records for both series and movies.
def records(html):
    chunks = []
    for raw in re.findall(r"<script>self\.__next_f\.push\((.*?)\)</script>", html, re.S):
        row = json.loads(raw)
        if row[0] == 1 and isinstance(row[1], str):
            chunks.append(row[1])
    data = "".join(chunks)
    decoder = json.JSONDecoder()
    for match in re.finditer(r'\{\s*"__typename"\s*:\s*"MovieOutput"', data):
        try:
            item, _ = decoder.raw_decode(data, match.start())
        except ValueError:
            continue
        if "vodOfferItems" in item and item.get("titleKr"):
            yield item


def coupang_offer(item):
    for offer in item["vodOfferItems"] or []:
        if offer["providerId"] != 14 or offer["monetizationType"] != "streaming":
            continue
        if offer.get("openDate") and offer["openDate"][:10] > today():
            continue
        if offer.get("expireDate") and offer["expireDate"][:10] < today():
            continue
        if not offer.get("retailPrice"):
            return offer
    return None


# Only public catalog records are cached in memory, never a user's subscriptions.
_cache = {}


def kino_page(path):
    cached = _cache.get(path)
    if cached and monotonic() - cached[0] < 600:
        return cached[1]
    rows = list(records(fetch(KINO + path)))
    if not rows:
        raise ValueError("No readable catalog records")
    if len(_cache) >= 80:
        _cache.pop(next(iter(_cache)), None)
    _cache[path] = monotonic(), rows
    return rows


def kino_movie(number):
    path = f"/season/{number}"
    for item in kino_page(path):
        if str(item["id"]) != str(number) or "영화" not in (item.get("contentTypes") or []):
            continue
        offer = coupang_offer(item)
        if offer:
            tags = [KINO_GENRES.get(g, g) for g in item.get("genres") or []]
            film = movie(item["titleKr"], item.get("titleOri") or item.get("titleEn"),
                         item.get("openYear"), item.get("showTime"), tags, item.get("synopsis"),
                         item.get("imdbScore"), {"cou": offer.get("url")}, KINO + path)
            film["offer_dates"] = {"쿠팡플레이": {"new": offer.get("openDate"), "ending": offer.get("expireDate")}}
            return film


CATALOG_ERRORS = (OSError, HTTPException, ValueError, LookupError, TypeError, AttributeError, OverflowError)


def coupang(title, ids):
    warnings = []
    if not ids:
        rows = kino_page("/ranking/coupangplay")
        ids = [int(m["id"]) for m in rows if coupang_offer(m)
               and (not title or key(title) in key(m["titleKr"]))]
        warnings.append("쿠팡플레이는 키노라이츠 인기 순위 내 작품만 확인했습니다. 순위 밖 작품은 별도 검색이 필요합니다.")
    movies = []
    failures = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(kino_movie, i) for i in list(dict.fromkeys(ids))[:12]]
        for task in tasks:
            try:
                film = task.result()
                if film:
                    movies.append(film)
            except CATALOG_ERRORS:
                failures += 1
    if failures:
        if failures == len(tasks):
            raise ValueError("All details unavailable")
        warnings.append("쿠팡플레이 일부 작품 상세 조회 실패")
    return movies, warnings

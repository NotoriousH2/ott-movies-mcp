"""Read Korean movie offers. Only subscription offers leave this module."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import re
from typing import Any
from unicodedata import normalize
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from catalog_cache import cached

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
    "nfa": ("넷플릭스 광고형", "netflix.com", "넷플릭스광고형스탠다드", "넷플광고형",
            "Netflix with ads", "Netflix Standard with ads", "넷플릭스 스탠다드 광고형"),
}
GENRES = dict(act="액션", ani="애니메이션", cmy="코미디", crm="범죄", doc="다큐멘터리",
              drm="드라마", fml="가족", fnt="판타지", hst="역사", hrr="공포", msc="음악",
              rma="로맨스", scf="SF", spt="스포츠", trl="스릴러", war="전쟁", wsn="서부극",
              rly="리얼리티", eur="유럽")
KINO_GENRES = {"멜로/로맨스":"로맨스", "서사/드라마":"드라마", "공포(호러)":"공포",
               "애니메이션":"애니메이션", "시대물":"역사", "뮤지컬":"음악", "미스터리":"스릴러",
               "미스테리":"스릴러", "어드벤처":"액션"}
QUERY = """
query Movies($where: TitleFilter!, $count: Int!, $skip: Int!) {
  popularTitles(country: KR, filter: $where, first: $count, offset: $skip, sortBy: POPULAR) {
    pageInfo { hasNextPage }
    edges { node {
      ... on Movie {
        objectType
        english: content(country: US, language: en) { title }
        content(country: KR, language: ko) {
          title originalTitle originalReleaseYear runtime shortDescription
          ageCertification posterUrl(profile: S592, format: JPG)
          clips(first: 4, country: KR, language: ko) { name provider externalId }
          international: clips(first: 4, country: KR, language: en) { name provider externalId }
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


def media(info):
    result = {}
    poster = info.get("posterUrl") or ""
    if re.fullmatch(r"/poster/[0-9]+/s592/[\w.-]+\.jpg", poster):
        result["poster_url"] = "https://images.justwatch.com" + poster
    for clip in (info.get("clips") or []) + (info.get("international") or []):
        if not clip or clip.get("provider") != "YOUTUBE":
            continue
        code = clip.get("externalId") or ""
        name = clip.get("name") or ""
        if re.fullmatch(r"[\w-]{11}", code, re.ASCII) and re.search(r"예고편|\btrailer\b", name, re.I):
            result["trailer_url"] = "https://www.youtube.com/watch?v=" + code
            break
    return result


def movie(title, original, year, minutes, genres, overview, rating, links, source):
    overview = overview if isinstance(overview, str) else ""
    return dict(title=title, original_title=original, year=int(year) if year else None,
                minutes=minutes, genres=list(dict.fromkeys(genres)), overview=overview[:160],
                overview_truncated=len(overview) > 160,
                **({"_synopsis": overview[:4097]} if len(overview) > 160 else {}),
                imdb=rating, streaming={SERVICES[c][0]: watch_link(c, link) or source for c, link in links.items()},
                sources=[source])


NEW_QUERY = (QUERY.replace("popularTitles", "newTitles")
             .replace("sortBy: POPULAR", "date: $day")
             .replace("$count: Int!", "$count: Int!, $day: Date!")
             .replace("edges { node", "edges { newOffer(platform: WEB) { dateCreated monetizationType "
                      "package { shortName } } node"))
ENDING_QUERY = QUERY.replace("sortBy: POPULAR", "sortBy: AVAILABLE_TO")


class Page(list):
    def __init__(self, films, has_next):
        super().__init__(films)
        self.has_next = has_next


def justwatch(codes, title, genres, max_minutes, min_year, max_year, *, day=None, ending=False, page=1, people=False):
    where = {"objectTypes": ["MOVIE"], "packages": sorted(codes), "monetizationTypes": ["FLATRATE"]}
    if title:
        where["searchQuery"] = title
    if genres:
        where["genres"] = [code for code, name in GENRES.items() if name in genres]
    if max_minutes:
        where["runtime"] = {"max": max_minutes}
    if min_year or max_year:
        where["releaseYear"] = {"min": min_year, "max": max_year}
    query = NEW_QUERY if day else ENDING_QUERY if ending else QUERY
    if people:
        query = query.replace("title originalTitle", "credits { name role } title originalTitle")
    variables = {"where": where, "count": 60, "skip": 60 * (page - 1)}
    if day:
        variables["day"] = day
    body = json.dumps({"query": query, "variables": variables}).encode()
    data = cached(b"overview3:" + today().encode() + body, lambda: _offers(body, codes, day, ending))
    return Page(**data[0]) if data else Page([], False)


def _offers(body, codes, day, ending):
    result = json.loads(fetch("https://apis.justwatch.com/graphql", body))
    if result.get("errors"):
        raise ValueError("JustWatch query failed")
    movies = []
    connection = result["data"]["newTitles" if day else "popularTitles"]
    for edge in connection["edges"]:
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
        movies[-1].update(media(info), certification_kr=info.get("ageCertification") or None)
        if "credits" in info:
            movies[-1]["credits"] = [dict(name=p["name"], role=p["role"])
                                      for p in info["credits"] or [] if p and p.get("name")]
        movies[-1]["english_title"] = (node.get("english") or {}).get("title")
        if day or ending:
            movies[-1]["offer_dates"] = dates
    more = bool((connection.get("pageInfo") or {}).get("hasNextPage"))
    return [dict(films=movies, has_next=more)] if movies or more else []


DETAILS_QUERY = """
query MovieDetails($where: TitleFilter!) {
  popularTitles(country: KR, filter: $where, first: 12, sortBy: POPULAR) {
    edges { node { ... on Movie {
      objectType
      english: content(country: US, language: en) { title }
      content(country: KR, language: ko) {
        title originalTitle originalReleaseYear originalReleaseDate runtime fullPath
        productionCountries ageCertification genres { shortName } scoring { imdbScore }
        posterUrl(profile: S592, format: JPG)
        clips(first: 4, country: KR, language: ko) { name provider externalId }
        international: clips(first: 4, country: KR, language: en) { name provider externalId }
        externalIds { imdbId tmdbId }
        credits { name role characterName }
      }
    } } }
  }
}
"""


def movie_details(title: str, year: int | None = None) -> dict[str, Any]:
    """동명 영화는 year로 구분합니다. candidates는 원제, 연도와 감독을 대조할 미확정 후보입니다."""
    result = exact_details(title, year)
    if year is None or result["status"] != "no_match":
        return result

    # Keep possible remakes and regional release dates out of exact matches.
    related = exact_details(title)
    if related["status"] == "unavailable":
        return related
    films = related["movies"]
    nearby = [f for f in films if isinstance(f["year"], int) and abs(f["year"] - year) <= 1]
    originals = {f["original_title"] for f in films}
    if len(originals) == 1:
        original = originals.pop()
        if isinstance(original, str) and len(original) <= 160 and key(original) not in ("", key(title)):
            retry = exact_details(original, year)
            if retry["status"] == "unavailable":
                if not nearby:
                    return retry
                result.update(status="partial", warnings=["원제 조회에 실패해 연도가 가까운 후보만 표시합니다."])
            same = [f for f in retry["movies"] if key(f["original_title"] or "") == key(original)]
            if same:
                result["candidates"] = same
                result["candidate_basis"] = "original_title"
    if nearby and "candidates" not in result:
        result["candidates"] = nearby
        result["candidate_basis"] = "release_year"
    if "candidates" in result:
        result["message"] = "원제와 연도, 감독을 대조하세요. 후보의 구독 여부는 별도 조회가 필요합니다."
    return result


def exact_details(title, year=None, *, with_offers=False):
    if not key(title) or len(title) > 160 or (year is not None and not 1800 <= year <= 2200):
        return dict(status="invalid_filter", message="제목과 개봉연도를 확인하세요.")
    where = {"objectTypes": ["MOVIE"], "searchQuery": title.strip()}
    if year:
        where["releaseYear"] = {"min": year, "max": year}
    query = DETAILS_QUERY
    if with_offers:
        query = query.replace("objectType\n", """objectType
        offers(country: KR, platform: WEB) { monetizationType package { shortName } }
""")
    body = json.dumps({"query": query, "variables": {"where": where}}).encode()
    try:
        matches = cached(today().encode() + body, lambda: _details(body, title, year, with_offers))
    except CATALOG_ERRORS:
        return dict(status="unavailable", movies=[], message="JustWatch 상세 정보를 확인할 수 없습니다.")
    return dict(status="ok" if matches else "no_match", movies=matches, checked=today(), region="KR")


def _details(body, title, year, with_offers=False):
    matches = []
    try:
        result = json.loads(fetch("https://apis.justwatch.com/graphql", body))
        if result.get("errors"):
            raise ValueError
        for edge in result["data"]["popularTitles"]["edges"]:
            node = edge["node"]
            if node.get("objectType") != "MOVIE":
                continue
            info = node["content"]
            names = [key(info.get(k) or "") for k in ("title", "originalTitle")]
            names.append(key((node.get("english") or {}).get("title") or ""))
            if key(title) not in names or (year and info.get("originalReleaseYear") != year):
                continue
            path = info.get("fullPath") or ""
            if not path.startswith("/kr/"):
                continue
            people = [p for p in info.get("credits") or [] if p and p.get("name")]
            directors = [p["name"] for p in people if p["role"] == "DIRECTOR"]
            cast = [dict(name=p["name"], character=p.get("characterName"))
                    for p in people if p["role"] == "ACTOR"]
            matches.append(dict(
                title=info["title"], original_title=info.get("originalTitle"),
                year=info.get("originalReleaseYear"), original_release=info.get("originalReleaseDate"),
                minutes=info.get("runtime"), countries=info.get("productionCountries") or [],
                certification_kr=info.get("ageCertification") or None,
                genres=[GENRES.get(g["shortName"], g["shortName"]) for g in info.get("genres") or []],
                imdb=(info.get("scoring") or {}).get("imdbScore"), ids=info.get("externalIds") or {},
                directors=list(dict.fromkeys(directors)), cast=cast[:10],
                source="https://www.justwatch.com" + path, **media(info)))
            if with_offers and isinstance(node.get("offers"), list):
                matches[-1]["offers"] = [(o["package"]["shortName"], o["monetizationType"])
                                         for o in node["offers"]]
    except CATALOG_ERRORS as exc:
        raise ValueError("Invalid movie details") from exc
    return matches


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


def kino_page(path):
    return cached(("overview2:" + today() + KINO + path).encode(), lambda: _kino_rows(path))


def _kino_rows(path):
    fields = ("id", "titleKr", "contentTypes", "vodOfferItems", "genres", "titleOri",
              "titleEn", "openYear", "showTime", "synopsis", "imdbScore", "posterImage")
    rows = [{k: row.get(k) for k in fields} for row in records(fetch(KINO + path))]
    if not rows:
        raise ValueError("No readable catalog records")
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
            poster = (item.get("posterImage") or {}).get("pathUrl") or ""
            if poster.startswith("https://file.kinolights.com/original/content_poster/"):
                film["poster_url"] = poster
            film["english_title"] = item.get("titleEn")
            film["offer_dates"] = {"쿠팡플레이": {"new": offer.get("openDate"), "ending": offer.get("expireDate")}}
            return film


CATALOG_ERRORS = (OSError, HTTPException, ValueError, LookupError, TypeError, AttributeError, OverflowError)


CHARTS = ("coupangplay", "netflix", "watcha", "tving", "wavve", "boxoffice")


def chart_candidates(title):
    charts = CHARTS
    ids, missing = {}, []
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = {chart: pool.submit(kino_page, "/ranking/" + chart) for chart in charts}
        for chart, task in tasks.items():
            try:
                for m in task.result():
                    if coupang_offer(m) and (not title or key(title) in key(m["titleKr"])):
                        ids[int(m["id"])] = None
            except CATALOG_ERRORS:
                missing.append(chart)
    if len(missing) == len(charts):
        raise ValueError("No ranking available")
    return list(ids), missing


def coupang(title, ids, page=1):
    warnings = []
    more = False
    if not ids:
        ids, missing = chart_candidates(title)
        if missing:
            warnings.append("키노라이츠 일부 순위 조회 실패 " + ", ".join(missing))
        more = len(ids) > 12 * page
        ids = ids[(page - 1) * 12:page * 12]
        warnings.append("쿠팡플레이는 키노라이츠 공개 순위에 나온 후보만 확인합니다. 전체 목록과 다를 수 있습니다.")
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
    return Page(movies, more), warnings

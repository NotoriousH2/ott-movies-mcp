"""Shared MCP/CLI movie selection."""
import argparse
import json
import os
import re
import sys
from difflib import SequenceMatcher
from unicodedata import normalize
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any, Literal

from catalog import CATALOG_ERRORS, GENRES, SERVICES, coupang, exact_details, justwatch, key, movie_details, today
from preferences import ALIASES, GENRE_NAMES, film_key, movie_preferences
from catalog_cache import movie_cache, private_mode, private_notice
from watcha import ambiguous_links, corroborate
from brief import discovery, summarize

VERSION = "0.9.0"
QUESTION = (
    "어떤 OTT를 구독하고 계세요? 넷플릭스, 왓챠, 티빙, 웨이브, 쿠팡플레이, "
    "애플TV, 아마존 프라임 비디오 중 여러 개를 골라도 됩니다. "
    "찾는 제목이나 원하는 장르·분위기·상영시간도 있으면 알려주세요."
)


def movie_options() -> dict[str, Any]:
    """Return the subscription question and supported search filters for Korea."""
    return dict(version=VERSION, private_mode=private_mode(), question=QUESTION, region="KR",
                services=[s[0] for s in SERVICES.values()],
                genres=list(GENRES.values()))


def dated_movies(films, window, start, end):
    for film in films:
        matches = {}
        for name, dates in film.get("offer_dates", {}).items():
            value = dates.get(window)
            if not isinstance(value, str) or name not in film["streaming"]:
                continue
            try:
                event = date.fromisoformat(value[:10])
            except ValueError:
                continue
            if start <= event <= end:
                matches[name] = event.isoformat()
        if matches:
            yield dict(film, dates=matches, streaming={s: film["streaming"][s] for s in matches})


PERSON_NAMES = {
    "봉준호": "Bong Joon-ho", "박찬욱": "Park Chan-wook", "이창동": "Lee Chang-dong",
    "김지운": "Kim Jee-woon", "최동훈": "Choi Dong-hoon", "나홍진": "Na Hong-jin",
    "송강호": "Song Kang-ho", "전도연": "Jeon Do-yeon", "이병헌": "Lee Byung-hun",
    "김혜수": "Kim Hye-soo", "최민식": "Choi Min-sik", "황정민": "Hwang Jung-min",
    "마동석": "Ma Dong-seok", "배두나": "Bae Doona", "김태리": "Kim Tae-ri",
    "크리스토퍼놀란": "Christopher Nolan", "드니빌뇌브": "Denis Villeneuve",
    "미야자키하야오": "Hayao Miyazaki", "신카이마코토": "Makoto Shinkai",
    "톰크루즈": "Tom Cruise", "톰행크스": "Tom Hanks", "티모시샬라메": "Timothée Chalamet",
}


def credited(film, people):
    if "credits" in film:
        credits = film.pop("credits")
    else:
        details = exact_details(film["title"], film["year"])
        if details["status"] == "unavailable":
            raise ValueError("Missing credits")
        matches = details.get("movies", [])
        if len(matches) != 1 or not film["year"]:
            return
        info = matches[0]
        credits = [dict(name=n, role="DIRECTOR") for n in info["directors"]]
        credits.extend(dict(name=p["name"], role="ACTOR") for p in info["cast"])
    matched = {}
    for role, name in people.items():
        for person in credits:
            if person["role"] == role and key(name) == key(person["name"]):
                matched[role.lower()] = person["name"]
                break
        else:
            return
    return dict(film, matched_people=matched)


def titles_of(film):
    return {key(film[k]) for k in ("title", "original_title", "english_title") if film.get(k)}


def title_match(query, names):
    if query in names:
        return "exact"
    if any(query in n for n in names):
        return "partial"
    if len(query) >= 3:
        for n in names:
            if len(n) < 3 or re_digits(n) != re_digits(query):
                continue
            if SequenceMatcher(None, normalize("NFD", query), normalize("NFD", n)).ratio() >= .82:
                return "similar"


def re_digits(s):
    return "".join(c for c in s if c.isdigit())


def shown_key(value):
    title, _, suffix = value.strip().rpartition(" (")
    if title and suffix.lower() in ("?)", "none)", "null)"):
        return key(title), 0
    return film_key(value)


def select(films, title, genres, avoid, watched, max_minutes, min_year, max_year, window=None, preferred=frozenset()):
    chosen = {}
    query = key(title)
    for film in films:
        name = key(film["title"])
        names = titles_of(film)
        year, runtime = film["year"], film["minutes"]
        if not name or not film["streaming"]:
            continue
        if any((n, None) in watched or (n, year or 0) in watched for n in names):
            continue
        film = dict(film)
        if query:
            film["match"] = title_match(query, names)
            if not film["match"]:
                continue
        if max_minutes and (not runtime or runtime > max_minutes):
            continue
        if (min_year and (not year or year < min_year)) or (max_year and (not year or year > max_year)):
            continue
        tags = set(film["genres"])
        if (genres and not tags.intersection(genres)) or tags.intersection(avoid):
            continue
        identity = (name, year)
        if identity in chosen:
            prior = chosen[identity]
            if window:
                prior["dates"].update(film["dates"])
            prior["streaming"].update(film["streaming"])
            prior["sources"] = list(dict.fromkeys(prior["sources"] + film["sources"]))
            continue
        film.pop("offer_dates", None)
        chosen[identity] = film

    def rank(film):
        score = {"exact": 3, "partial": 2, "similar": 1}.get(film.get("match"), 0)
        return (score, len(preferred.intersection(film["genres"])), len(genres.intersection(film["genres"])),
                film["imdb"] or 0)
    ordered = sorted(chosen.values(), key=rank, reverse=True)
    if window:
        nearest = max if window == "new" else min
        ordered.sort(key=lambda m: nearest(m["dates"].values()), reverse=window == "new")
    return ordered


def recommendation_filters(profile, genres, avoid_genres, max_minutes, watched):
    excluded = [s for field in ("watched", "liked", "disliked") for s in profile.get(field, [])]
    return (profile.get("genres") if genres is None else genres,
            profile.get("avoid_genres") if avoid_genres is None else avoid_genres,
            profile.get("max_minutes") if max_minutes is None else max_minutes,
            (watched or []) + excluded)


def search_services(subscriptions):
    # A single option may contain several services. Keep empty or unknown
    # entries for validation, never silently drop part of a subscription.
    return [part.strip() for value in subscriptions
            for part in value.replace("，", ",").split(",")]


def excerpt(film, clues):
    """Choose a contiguous passage. A literal hit is not a relevance verdict."""
    text = film.pop("_synopsis", "")
    if not text or not clues:
        return
    terms = {s.strip().casefold() for s in clues}
    best = 0
    # Keep whole sentences. Never stitch distant hits into one assertion.
    sentences = re.split(r"(?<=[.!?。！？])\s+", text)
    # The extra character distinguishes an exact 4096-character synopsis.
    if len(text) > 4096:
        sentences.pop()
    for sentence in sentences:
        sentence = sentence.strip()
        if not 1 <= len(sentence) <= 160:
            continue
        folded = sentence.casefold()
        score = sum(t in folded for t in terms)
        if score > best:
            best = score
            film["overview"] = sentence


def find_movies(subscriptions: list[str] | None = None, title: str = "",
                genres: list[str] | None = None, avoid_genres: list[str] | None = None,
                watched: list[str] | None = None, max_minutes: int | None = None,
                min_year: int | None = None, max_year: int | None = None,
                limit: int = 5, kinolights_ids: list[int] | None = None,
                use_profile: bool = False, window: Literal["new", "ending"] | None = None,
                days: int = 7, page: int = 1,
                director: str = "", actor: str = "", compact: bool = False,
                offset: int = 0, shown: list[str] | None = None,
                prefer_genres: list[str] | None = None, exclude_more: list[str] | None = None,
                exact_only: bool = False, clues: list[str] | None = None,
                brief: bool = False) -> dict[str, Any]:
    """한국 구독 영화 검색. 제목을 비우면 추천. 구독 OTT를 모르면 반환된 question을 먼저 묻는다.
    분위기 요청은 에이전트가 해석하고 후보를 check_availability_batch로 확인합니다.
    title은 한국어, 영어, 원제를 지원합니다. match=similar는 오타 후보이므로 사용자에게 확인합니다.
    exact_only는 제목이 정확히 일치한 작품만 조회합니다.
    subscriptions는 서비스 이름 배열. genres는 하나 이상 일치, avoid_genres와 watched는 제외.
    watched는 제목 또는 제목 (개봉연도) 형식입니다. 연도 생략 시 동명 작품을 모두 제외합니다.
    연도와 분은 경계 포함, limit 1~15. 쿠팡플레이는 공개 순위에서 페이지당 최대 12건을 확인합니다.
    순위 외에는 웹 검색으로 확인한 kinolights.com/season/숫자의 숫자를 kinolights_ids에 전달(최대 12개).
    status=unavailable은 조회 실패, partial은 일부 실패. warnings를 확인해 제공 여부를 단정하지 않는다.
    use_profile은 저장된 구독과 추천 조건을 적용합니다. 제목 검색에는 구독만 사용합니다.
    compact=true는 줄거리와 대체 제목 등을 생략합니다. 후보를 많이 비교할 때 사용합니다.
    director와 actor는 감독과 배우 이름입니다. 크레딧의 영문 이름을 권장합니다. 둘 다 지정하면 교집합입니다.
    exclude_more는 기존 제외 목록에 추가할 장르입니다. avoid_genres는 저장한 목록을 대체합니다.
    prefer_genres는 이번 검색에서 우선할 장르입니다. 일치하지 않는 후보도 남기고 프로필은 그대로 둡니다.
    shown은 이번 대화에 이미 제시한 영화의 shown_key 목록입니다. 목록 변경 시 offset은 0부터 시작합니다.
    같은 조건이면 next_offset을 offset에 넣고 같은 page에서 계속합니다.
    next_offset이 없으면 next_page로 이동하며 offset은 0으로 되돌립니다.
    window는 신규 등록(new) 또는 종료 예정(ending)입니다. days는 오늘을 포함한 1~14일입니다.
    """
    if clues is not None and (compact or not 1 <= len(clues) <= 5 or
                              any(not key(c) or len(c) > 40 for c in clues)):
        return dict(status="invalid_filter", message="줄거리 단서는 40자 이내로 1~5개 입력하고 compact를 끄세요.")
    if use_profile:
        stored = movie_preferences()
        if "profile" not in stored:
            return stored
        profile = stored["profile"]
        if subscriptions is None:
            subscriptions = profile.get("subscriptions")
        if not title.strip():
            genres, avoid_genres, max_minutes, watched = recommendation_filters(
                profile, genres, avoid_genres, max_minutes, watched)
    if not subscriptions:
        return dict(status="ask_subscriptions", **movie_options())
    subscriptions = search_services(subscriptions)
    unknown = [s for s in subscriptions if key(s) not in ALIASES]
    if unknown:
        return dict(status="ask_subscriptions", unknown=unknown, **movie_options())
    codes = list(dict.fromkeys(ALIASES[key(s)] for s in subscriptions))
    if "nfa" in codes and "nfx" in codes:
        codes.remove("nfx")
    genres, avoid_genres = genres or [], (avoid_genres or []) + (exclude_more or [])
    unsupported = [s for s in genres + avoid_genres + (prefer_genres or []) if key(s) not in GENRE_NAMES]
    if unsupported:
        return dict(status="invalid_filter", unknown=unsupported, genres=list(GENRES.values()))
    wanted = {GENRE_NAMES[key(s)] for s in genres}
    avoid = {GENRE_NAMES[key(s)] for s in avoid_genres}
    preferred = {GENRE_NAMES[key(s)] for s in prefer_genres or []}
    title = title.strip()
    if exact_only and not title:
        return dict(status="invalid_filter", message="정확한 제목을 입력하세요.")
    if (window not in (None, "new", "ending") or not 1 <= days <= 14):
        return dict(status="invalid_filter", message="조회 기간은 오늘을 포함해 1일부터 14일까지입니다.")
    if any(n and (not key(n) or len(n) > 100) for n in (director, actor)):
        return dict(status="invalid_filter", message="감독과 배우 이름을 확인하세요.")
    people = {role: PERSON_NAMES.get(key(n), n.strip()) for role, n in
              (("DIRECTOR", director), ("ACTOR", actor)) if n}
    if offset < 0:
        return dict(status="invalid_filter", message="offset은 0 이상이어야 합니다.")
    if not 1 <= page <= 50 or (page > 1 and kinolights_ids):
        return dict(status="invalid_filter", message="후보 페이지는 1~50입니다. 작품 번호를 직접 지정하면 첫 페이지만 지원합니다.")
    if (not 1 <= limit <= 15 or (max_minutes is not None and max_minutes < 1)
            or any(y is not None and not 1800 <= y <= 2200 for y in (min_year, max_year))
            or (min_year and max_year and min_year > max_year) or (wanted | preferred) & avoid
            or len(title) > 160 or (title and not key(title))
            or len(kinolights_ids or []) > 12 or any(n <= 0 for n in kinolights_ids or [])):
        return dict(status="invalid_filter", message="검색어, 장르 중복, 상영시간, 연도 범위, 결과 수 또는 작품 번호를 확인하세요.")

    films, warnings, failed = [], [], []
    now = date.fromisoformat(today())
    span = timedelta(days=days - 1)
    start, end = (now - span, now) if window == "new" else (now, now + span)
    incomplete = False
    other = [c for c in codes if c != "cou"]
    query = title or next(iter(people.values()), "")
    params = (other, query, wanted, max_minutes, min_year, max_year)
    more = False
    paging = {"page": page} if page > 1 else {}

    if people:
        paging["people"] = True

    def collect(rows):
        nonlocal more
        more |= getattr(rows, "has_next", False)
        films.extend(rows)

    if other and window == "new":
        missing = []
        with ThreadPoolExecutor(max_workers=3) as pool:
            dates = [(now - timedelta(days=i)).isoformat() for i in range(days)]
            tasks = {d: pool.submit(justwatch, *params, day=d, **paging) for d in dates}
            for day, task in tasks.items():
                try:
                    collect(task.result())
                except CATALOG_ERRORS:
                    missing.append(day)
        if len(missing) == days:
            failed.append("JustWatch")
        elif missing:
            warnings.append("신규 목록 조회 실패일 " + ", ".join(missing))
            incomplete = True
    elif other:
        try:
            collect(justwatch(*params, **paging, **({"ending": True} if window else {})))
        except CATALOG_ERRORS:
            failed.append("JustWatch")
    if other and not films and not failed and not window and not people and page == 1 and len(key(title)) >= 4:
        try:
            prefix = key(title)[:max(3, len(key(title)) // 2)]
            films.extend(justwatch(other, prefix, *params[2:]))
        except CATALOG_ERRORS:
            incomplete = True
            warnings.append("비슷한 제목을 추가로 조회할 수 없습니다.")
    if "cou" in codes:
        try:
            kino_title = title
            if title and title.isascii() and not kinolights_ids:
                exact = [f["title"] for f in films if key(title) in titles_of(f)]
                if not exact:
                    translation = movie_details(title)
                    if translation["status"] == "unavailable":
                        incomplete = True
                        warnings.append("쿠팡플레이 검색에 사용할 한국어 제목을 확인할 수 없습니다.")
                    exact = [f["title"] for f in translation.get("movies", [])]
                if len(set(exact)) == 1:
                    kino_title = exact[0]
            extra, notices = coupang(kino_title, kinolights_ids, page)
            collect(extra)
            warnings.extend(notices)
            incomplete |= any("실패" in n for n in notices)
        except CATALOG_ERRORS:
            failed.append("키노라이츠")
    if failed:
        warnings.append(", ".join(failed) + " 조회 실패. 해당 서비스에서 시청 불가하다는 뜻은 아닙니다.")
    ambiguous = ambiguous_links(films)
    if people:
        verified = []
        for film in films:
            try:
                match = credited(dict(film), people)
                if match:
                    verified.append(match)
            except CATALOG_ERRORS:
                incomplete = True
        films = verified
        if incomplete:
            warnings.append("일부 후보의 크레딧 또는 목록을 확인할 수 없습니다.")
        if any(any("가" <= c <= "힣" for c in n) for n in people.values()):
            warnings.append("결과가 부족하면 크레딧의 영문 이름으로 다시 조회하세요.")
    period = {}
    if window:
        period = dict(window=window, start=start.isoformat(), end=end.isoformat())
        warnings.append("날짜가 확인된 구독 상품만 표시합니다. 제공처의 전체 목록과 다를 수 있습니다.")
        films = dated_movies(films, window, start, end)
    excluded = {film_key(s) for s in watched or []}
    excluded.update(shown_key(s) for s in shown or [])
    ranked = select(films, title, wanted, avoid, excluded,
                    max_minutes, min_year, max_year, window, preferred)
    if title and exact_only:
        ranked = [film for film in ranked if film["match"] == "exact"]
    for film in ranked:
        film["shown_key"] = f"{film['title']} ({film['year'] or '?'})"
    issues = []
    if window and "wac" in codes:
        # Only mixed dates can move a film to another page after verification.
        mixed = [m for m in ranked if "왓챠" in m["dates"] and len(set(m["dates"].values())) > 1]
        _, issues = corroborate(mixed, ambiguous)
        nearest = max if window == "new" else min
        ranked.sort(key=lambda m: nearest(m["dates"].values()), reverse=window == "new")
        incomplete |= any(issue["status"] == "unknown" for issue in issues)
    result, selected = corroborate(ranked[offset:offset + limit], ambiguous)
    for film in result:
        film.pop("_checked", None)
        excerpt(film, clues)
    unstable = incomplete or bool(failed)
    issues.extend(selected)
    if issues:
        for issue in issues:
            reason = "서비스 중단 표시" if issue["status"] == "conflict" else "상태 확인 실패"
            warnings.append(f"왓챠 {reason} · {issue['shown_key']}")
        incomplete |= any(issue["status"] == "unknown" for issue in issues)
    next_offset = offset + limit if offset + limit < len(ranked) else None
    if compact:
        fields = {"title", "year", "minutes", "genres", "imdb", "streaming", "sources",
                  "dates", "matched_people", "match", "certification_kr", "shown_key"}
        result = [{k: v for k, v in m.items() if k in fields and v is not None} for m in result]
    status = "partial" if incomplete else "ok" if result else "no_match"
    if failed:
        sources_requested = 2 if other and "cou" in codes else 1
        status = "unavailable" if len(failed) == sources_requested else "partial"
    if status == "partial" and unstable:
        next_offset = None
        warnings.append("일부 조회에 실패해 순서가 바뀔 수 있습니다. 같은 페이지를 처음부터 다시 확인하세요.")
    output = dict(status=status, region="KR", checked=today(), subscriptions=[SERVICES[c][0] for c in codes],
                  page=page, next_offset=next_offset,
                  next_page=page + 1 if more and page < 50 and not kinolights_ids else None,
                  warnings=warnings, movies=result, **period, **({"watcha": issues} if issues else {}))
    return discovery(output) if brief else output


def check_availability_batch(titles: list[str], subscriptions: list[str] | None = None,
                             kinolights_ids: list[int] | None = None,
                             use_profile: bool = False, compact: bool = False,
                             recommendation: bool = False,
                             genres: list[str] | None = None, avoid_genres: list[str] | None = None,
                             watched: list[str] | None = None, max_minutes: int | None = None,
                             min_year: int | None = None, max_year: int | None = None,
                             director: str = "", actor: str = "", shown: list[str] | None = None,
                             exclude_more: list[str] | None = None, page: int = 1,
                             brief: bool = False, clues: list[str] | None = None) -> dict[str, Any]:
    """영화 1~12편을 입력 순서대로 확인합니다. compact=true는 줄거리를 생략합니다.
    다음 페이지는 해당 작품의 next_lookup으로 titles와 page만 바꿔 다시 조회합니다.
    추천 후보는 recommendation=true로 확인합니다. use_profile도 켜면 저장한 추천 조건을 적용합니다.
    review는 현재 응답에서 줄거리가 빠졌거나 작품의 연도를 대조할 필요가 있는 후보를 표시합니다.
    """
    if clues is not None and (not recommendation or compact):
        return dict(status="invalid_filter", message="줄거리 단서는 추천 후보 확인 시 compact를 끄고 사용하세요.")
    if not titles or len(titles) > 12 or any(not key(t) or len(t) > 160 for t in titles):
        return dict(status="invalid_filter", message="영화 제목을 1개 이상 12개 이하로 입력하세요.")
    if not 1 <= page <= 50 or (page != 1 and len(titles) != 1):
        return dict(status="invalid_filter", message="다음 페이지는 제목 하나와 1~50 사이의 페이지로 조회하세요.")
    if use_profile and (subscriptions is None or recommendation):
        stored = movie_preferences()
        if "profile" not in stored:
            return stored
        if subscriptions is None:
            subscriptions = stored["profile"].get("subscriptions")
        if recommendation:
            genres, avoid_genres, max_minutes, watched = recommendation_filters(
                stored["profile"], genres, avoid_genres, max_minutes, watched)
    if subscriptions:
        subscriptions = search_services(subscriptions)
    if not subscriptions or any(key(s) not in ALIASES for s in subscriptions):
        return find_movies(subscriptions)

    def check(title):
        response = find_movies(subscriptions=subscriptions, title=title, limit=15, page=page,
                               exact_only=True, clues=clues,
                               kinolights_ids=kinolights_ids, compact=compact,
                               genres=genres, avoid_genres=avoid_genres, watched=watched,
                               max_minutes=max_minutes, min_year=min_year, max_year=max_year,
                               director=director, actor=actor, shown=shown, exclude_more=exclude_more)
        if "movies" in response:
            response.pop("next_offset", None)
            if response.get("next_page") and response["status"] in ("ok", "no_match"):
                response["next_lookup"] = dict(titles=[title], page=response["next_page"])
            response["movies"] = [m for m in response["movies"]
                                  if m["match"] == "exact"]
            if not response["movies"] and response["status"] == "ok":
                response["status"] = "no_match"
        return response

    unique = {key(t): t.strip() for t in titles}
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(zip(unique, pool.map(check, unique.values())))
    states = {r["status"] for r in results.values()}
    if "invalid_filter" in states:
        return next(r for r in results.values() if r["status"] == "invalid_filter")
    status = "ok"
    if states == {"unavailable"}:
        status = "unavailable"
    elif states & {"unavailable", "partial"}:
        status = "partial"
    elif states == {"no_match"}:
        status = "no_match"
    output = dict(status=status, results=[dict(query=t, **results[key(t)]) for t in titles])
    if recommendation:
        candidates = [film for row in results.values() for film in row.get("movies", [])]
        output["review"] = dict(
            needs_overview=list(dict.fromkeys(f["shown_key"] for f in candidates
                                              if not isinstance(f.get("overview"), str) or not f["overview"].strip())),
            truncated_overview=list(dict.fromkeys(f["shown_key"] for f in candidates if f.get("overview_truncated"))),
            needs_year=list(dict.fromkeys(f["shown_key"] for row in results.values()
                                          for f in row.get("movies", [])
                                          if not f.get("year") or len(row["movies"]) > 1)),
        )
    if not brief:
        return output
    filtered = any((genres, avoid_genres, watched, max_minutes, director, actor, shown, exclude_more))
    return summarize(output, recommendation, min_year, max_year, filtered=filtered)


def create_movie_page(titles: list[str], subscriptions: list[str] | None = None,
                      reasons: list[str] | None = None, heading: str = "오늘의 추천 영화",
                      years: list[int] | None = None, use_profile: bool = False,
                      kinolights_ids: list[int] | None = None,
                      genres: list[str] | None = None, avoid_genres: list[str] | None = None,
                      watched: list[str] | None = None, max_minutes: int | None = None,
                      min_year: int | None = None, max_year: int | None = None,
                      director: str = "", actor: str = "", shown: list[str] | None = None,
                      exclude_more: list[str] | None = None, brief: bool = False) -> dict[str, Any]:
    """추천을 마치면 에이전트가 검색에서 고른 1~6편을 titles에 넣습니다. 사용자에게 제목을 묻지 않습니다.
    heading은 선택 사항입니다. 구독을 다시 확인해 로컬 HTML로 저장하고 포스터는 열 때 외부에서 읽습니다.
    reasons에는 제목 순서대로 추천 이유를 입력합니다. 동명 작품이면 years에 각 작품의 연도를 입력합니다.
    """
    if private_mode():
        return private_notice()
    from cards import save_page
    if (not 1 <= len(titles) <= 6 or not heading.strip() or len(heading) > 80
            or (years is not None and (len(years) != len(titles) or any(not 1800 <= y <= 2200 for y in years)))
            or (reasons is not None and (len(reasons) != len(titles) or any(len(r) > 400 for r in reasons)))):
        return dict(status="invalid_filter", message="영화 1~6편과 제목 순서에 맞는 추천 이유, 개봉연도를 확인하세요.")
    original = None
    if reasons and not years:
        original = check_availability_batch(titles, subscriptions, kinolights_ids, use_profile)
        if "results" not in original:
            return original
        ambiguous = [dict(title=row["query"], status="ambiguous", years=[m["year"] for m in row["movies"]])
                     for row in original["results"] if len(row["movies"]) > 1]
        if ambiguous or original["status"] in ("partial", "unavailable"):
            state = original["status"] if original["status"] in ("partial", "unavailable") else "ask_year"
            notes = [w for r in original["results"] for w in r["warnings"]]
            notes.append("작품을 구분할 수 없어 카드 생성을 보류했습니다. 개봉연도를 확인해 주세요.")
            missing = [dict(title=r["query"], status=r["status"]) for r in original["results"]
                       if r["status"] in ("partial", "unavailable") and len(r["movies"]) <= 1]
            return dict(status=state, skipped=ambiguous + missing, warnings=list(dict.fromkeys(notes)))
    batch = check_availability_batch(titles, subscriptions, kinolights_ids, use_profile,
                                     recommendation=True, genres=genres, avoid_genres=avoid_genres, watched=watched,
                                     max_minutes=max_minutes, min_year=min_year, max_year=max_year,
                                     director=director, actor=actor, shown=shown, exclude_more=exclude_more)
    if "results" not in batch:
        return batch
    entries, skipped, warnings, seen = [], [], [], set()
    for i, row in enumerate(batch["results"]):
        warnings.extend(row["warnings"])
        films = [m for m in row["movies"] if years is None or m["year"] == years[i]]
        if original and films:
            prior = original["results"][i]["movies"]
            identities = {(m["title"], m["year"]) for m in prior}
            if any((m["title"], m["year"]) not in identities for m in films):
                skipped.append(dict(title=titles[i], status="ambiguous",
                                    years=list(dict.fromkeys(m["year"] for m in prior + films))))
                continue
        if len(films) != 1:
            state = "ambiguous" if films else row["status"] if row["status"] != "ok" else "no_match"
            skipped.append(dict(title=titles[i], status=state, years=[f["year"] for f in films]))
            continue
        m = films[0]
        identity = (m["title"], m["year"])
        if identity in seen:
            continue
        seen.add(identity)
        entries.append((m, reasons[i] if reasons else ""))
    if not entries:
        state = batch["status"]
        if state not in ("unavailable", "partial"):
            state = "ask_year" if any(s["status"] == "ambiguous" for s in skipped) else "no_match"
        return dict(status=state, skipped=skipped, warnings=list(dict.fromkeys(warnings)))
    try:
        path = save_page(entries, heading, today(), warnings)
    except OSError:
        return dict(status="write_error", message="추천 화면 파일과 저장 폴더 권한을 확인하세요.")
    if brief and not skipped and not warnings and batch["status"] == "ok" and len(entries) == len(titles):
        return dict(status="ok", path=str(path))
    return dict(status="partial" if skipped or batch["status"] != "ok" else "ok",
                path=str(path), url=path.as_uri(), titles=[m["title"] for m, _ in entries],
                cards=[dict(number=i, title=m["title"], year=m["year"]) for i, (m, _) in enumerate(entries, 1)],
                skipped=skipped, warnings=list(dict.fromkeys(warnings)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="한국 OTT 구독 영화 검색 및 추천")
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("--private", action="store_true", help="프로필, 조회 캐시, 카드 파일 없이 실행")
    p.add_argument("--subscriptions", nargs="+")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--title", default="")
    p.add_argument("--exact-only", action="store_true")
    mode.add_argument("--titles", nargs="+")
    mode.add_argument("--details", metavar="TITLE")
    mode.add_argument("--cache", choices=["status", "clear"])
    p.add_argument("--recommendation", action="store_true")
    p.add_argument("--clues", nargs="+", help="긴 줄거리에서 확인할 표현 1~5개")
    p.add_argument("--cards", action="store_true")
    p.add_argument("--reasons", nargs="+")
    p.add_argument("--years", nargs="+", type=int)
    p.add_argument("--heading")
    p.add_argument("--year", type=int)
    mode.add_argument("--profile", choices=["read", "update", "append", "clear"])
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--use-profile", action="store_true")
    p.add_argument("--window", choices=["new", "ending"])
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--liked", nargs="+")
    p.add_argument("--disliked", nargs="+")
    for arg in ("genres", "avoid-genres", "watched"):
        p.add_argument("--" + arg, nargs="+")
    for arg in ("max-minutes", "min-year", "max-year"):
        p.add_argument("--" + arg, type=int)
    p.add_argument("--compact", action="store_true")
    p.add_argument("--brief", action="store_true", help="검색 또는 카드 결과에서 반복 정보 생략")
    p.add_argument("--director", default="")
    p.add_argument("--actor", default="")
    p.add_argument("--exclude-more", nargs="+")
    p.add_argument("--prefer-genres", nargs="+")
    p.add_argument("--shown", nargs="+")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--kinolights-ids", type=int, nargs="+")
    args = vars(p.parse_args())
    if args.pop("private"):
        os.environ["OTT_MOVIES_PRIVATE"] = "1"
    cache_action = args.pop("cache")
    if cache_action:
        if any(v != p.get_default(k) for k, v in args.items()):
            p.error("--cache는 단독으로 사용하세요.")
        print(json.dumps(movie_cache(cache_action), ensure_ascii=False, indent=2))
        sys.exit(0)
    cards = args.pop("cards")
    card_args = {k: v for k in ("years", "reasons", "heading") if (v := args.pop(k)) is not None}
    filters = {"genres", "avoid_genres", "max_minutes", "min_year", "max_year", "watched", "director", "actor", "shown", "exclude_more"}
    recommendation = args.pop("recommendation")
    if recommendation and not args["titles"]:
        p.error("--recommendation에는 --titles가 필요합니다.")
    if cards:
        supported = {"titles", "subscriptions", "kinolights_ids", "use_profile", "brief"} | filters
        if not args["titles"] or any(v != p.get_default(k) for k, v in args.items() if k not in supported):
            p.error("--cards에는 --titles와 구독 정보, 화면 옵션만 함께 사용하세요.")
        print(json.dumps(create_movie_page(**{k: args[k] for k in supported}, **card_args), ensure_ascii=False))
        sys.exit(0)
    if card_args:
        p.error("추천 화면 옵션에는 --cards가 필요합니다.")
    titles = args.pop("titles")
    brief = args.pop("brief")
    if brief and (args["profile"] or args["details"] is not None):
        p.error("--brief는 영화 검색과 카드에만 사용할 수 있습니다.")
    if args["exact_only"] and not args["title"].strip():
        p.error("--exact-only에는 --title이 필요합니다.")
    details, year = args.pop("details"), args.pop("year")
    if details is not None:
        if any(v != p.get_default(k) for k, v in args.items()):
            p.error("--details에는 --year만 함께 사용하세요.")
        print(json.dumps(movie_details(details, year), ensure_ascii=False, indent=2))
        sys.exit(0)
    if year is not None:
        p.error("--year는 --details와 함께 사용하세요.")
    action = args.pop("profile")
    if (titles or action) and args["prefer_genres"]:
        p.error("--prefer-genres는 추천 검색에서만 사용하세요.")
    if action and args["clues"]:
        p.error("--profile에는 --clues를 사용할 수 없습니다.")
    if action and (args["director"] or args["actor"]):
        p.error("인물 조건은 영화 검색에서만 사용하세요.")
    if (titles or action) and args["offset"]:
        p.error("--offset은 영화 검색에서만 사용하세요.")
    if action and args["page"] != 1:
        p.error("--profile에는 --page를 사용할 수 없습니다.")
    if (titles or action) and (args["window"] or args["days"] != 7):
        p.error("기간 검색은 --titles 또는 --profile과 함께 사용할 수 없습니다.")
    confirm = args.pop("confirm")
    liked, disliked = args.pop("liked"), args.pop("disliked")
    if not action and (liked or disliked or confirm):
        p.error("저장 작업에는 --profile을 지정하세요.")
    if action:
        if args["exclude_more"] or args["shown"] or args["compact"] or args["use_profile"] or args["kinolights_ids"] or args["limit"] != 5 or any(
                args[k] is not None for k in ("min_year", "max_year")):
            p.error("프로필 작업에 검색 전용 조건을 사용할 수 없습니다.")
        fields = {k: args[k] for k in ("subscriptions", "genres", "avoid_genres", "watched", "max_minutes")}
        output = movie_preferences(action, confirm=confirm, liked=liked, disliked=disliked, **fields)
    elif titles:
        if args["limit"] != 5:
            p.error("--titles에는 --limit을 사용할 수 없습니다.")
        output = check_availability_batch(titles, args["subscriptions"], args["kinolights_ids"],
                                          args["use_profile"], args["compact"], recommendation,
                                          page=args["page"], brief=brief, clues=args["clues"],
                                          **{k: args[k] for k in filters})
    else:
        output = find_movies(**args, brief=brief)
    print(json.dumps(output, ensure_ascii=False, indent=None if args["compact"] or brief else 2,
                     separators=(",", ":") if brief else None))

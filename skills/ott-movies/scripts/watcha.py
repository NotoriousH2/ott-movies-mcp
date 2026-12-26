"""Corroborate a catalog subscription with Watcha's public Korean movie page."""
import json
import re
from urllib.request import build_opener, HTTPRedirectHandler, Request
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from catalog import CATALOG_ERRORS, key
from catalog_cache import cached

_slots = BoundedSemaphore(3)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def page(code):
    req = Request("https://watcha.com/ko/contents/" + code,
                  headers={"User-Agent": "OTT-Movies/1.0 (personal movie search)"})
    with _slots, build_opener(NoRedirect).open(req, timeout=4) as response:
        return response.read(1_000_000).decode("utf8")


def parse(html, code):
    # Only decode JSON in the movie route. Translations and plot text also
    # contain availability phrases, even on active titles. Never execute JS.
    prefix = "window.__reactRouterContext.streamController.enqueue("
    parts = [s.strip() for s in re.findall(r"<script\b[^>]*>(.*?)</script>", html, re.S)
             if s.strip().startswith(prefix)]
    if len(parts) != 1 or not parts[0].endswith(");"):
        return None
    pool = json.loads(json.loads(parts[0][len(prefix):-2]))
    if not isinstance(pool, list):
        return None

    def get(node, name):
        index = node["_" + str(pool.index(name))]
        if type(index) is not int or index < 0:
            raise ValueError("Missing page field")
        return pool[index]

    route = get(get(pool[0], "loaderData"), "routes/contents.$code._index")
    item = get(get(route, "ogData"), "result")
    if (get(route, "contentCode") != code or get(item, "id") != code
            or get(item, "contentType") != "movies"):
        return None
    title = get(get(item, "titles"), "original")
    info = get(item, "playability")
    state = get(info, "availability")
    duration = get(info, "duration")
    if type(duration) is not int or duration <= 0:
        return None
    if state == "unavailable":
        return dict(title=title, duration=duration, state="conflict")
    if (state == "in_service" and get(info, "inService") is True
            and get(info, "playable") is True):
        return dict(title=title, duration=duration, state="listed")
    return None


def verify(link, title, minutes=None):
    if not isinstance(link, str):
        return "unknown"
    match = re.fullmatch(r"https://watcha\.com/(?:ko/)?contents/([a-zA-Z0-9]{4,24})/?", link)
    if not match:
        return "unknown"
    code = match[1]

    def load():
        result = parse(page(code), code)
        return [result] if result else []

    try:
        rows = cached(("watcha-v2:" + code).encode(), load)
        if len(rows) == 1 and key(rows[0]["title"]) == key(title):
            if minutes and abs(minutes * 60 - rows[0]["duration"]) > 180:
                return "unknown"
            if rows[0]["state"] in ("listed", "conflict"):
                return rows[0]["state"]
    except CATALOG_ERRORS + (RecursionError,):
        pass
    return "unknown"


def ambiguous_links(films):
    years = {}
    for film in films:
        link = film["streaming"].get("왓챠")
        if link:
            years.setdefault(link.rstrip("/").split("/")[-1], set()).add(film["year"])
    return {code for code, values in years.items() if len(values) > 1}


def corroborate(films, ambiguous):
    """Keep other providers and their dates when removing a Watcha offer."""
    candidates = [m for m in films if "왓챠" in m["streaming"] and not m.get("_checked")]
    if not candidates:
        return films, []

    def check(film):
        link = film["streaming"]["왓챠"]
        if link and link.rstrip("/").split("/")[-1] in ambiguous:
            return "unknown"
        return verify(link, film["title"], film["minutes"])

    issues = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        states = pool.map(check, candidates)
        for film, state in zip(candidates, states):
            film["_checked"] = True
            if state == "listed":
                continue
            film["streaming"] = dict(film["streaming"])
            link = film["streaming"].pop("왓챠")
            if "dates" in film:
                film["dates"] = {k: v for k, v in film["dates"].items() if k != "왓챠"}
            issue = dict(shown_key=film["shown_key"], status=state)
            if state == "conflict":
                issue["url"] = link
            issues.append(issue)
    return [m for m in films if m["streaming"]], issues

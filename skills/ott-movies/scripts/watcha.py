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
    if state == "unavailable":
        return dict(title=title, state="conflict")
    if (state == "in_service" and get(info, "inService") is True
            and get(info, "playable") is True):
        return dict(title=title, state="listed")
    return None


def verify(link, title):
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
        rows = cached(("watcha-v1:" + code).encode(), load)
        if len(rows) == 1 and key(rows[0]["title"]) == key(title):
            if rows[0]["state"] in ("listed", "conflict"):
                return rows[0]["state"]
    except CATALOG_ERRORS + (RecursionError,):
        pass
    return "unknown"


def corroborate(films):
    """Check only the requested slice, retaining other providers and their dates."""
    candidates = [m for m in films if "왓챠" in m["streaming"]]
    if not candidates:
        return films, []
    issues = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        states = pool.map(verify, [m["streaming"]["왓챠"] for m in candidates],
                          [m["title"] for m in candidates])
        for film, state in zip(candidates, states):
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

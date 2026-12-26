"""Present exact-title checks without repeating the search context for every film."""
from catalog import SERVICES, exact_details


def movie_row(film, plot):
    fields = [film["shown_key"], film.get("minutes"), film["streaming"]]
    if plot:
        text = film.get("overview") or ""
        fields.append(text + ("…" if film.get("overview_truncated") else ""))
    return fields


def discovery(output):
    """Keep pagination and all failure states, with facts in movie order."""
    movies = output.pop("movies")
    output["movies"] = [movie_row(f, True) for f in movies]
    if movies:
        keys = ("genres", "match", "dates", "matched_people", "certification_kr")
        output["facts"] = [{k: f[k] for k in keys if f.get(k)} for f in movies]
    return output


def summarize(output, recommendation, min_year=None, max_year=None, *, filtered=False):
    rows = output["results"]
    result = dict(status=output["status"], KR=rows[0]["checked"], movies=[])
    for row in rows:
        query = row["query"]
        issues = row.get("watcha", [])
        for issue in issues:
            result.setdefault("watcha", []).append(issue)
        notes = [w for w in row["warnings"] if not issues or not w.startswith(
            ("왓챠 서비스 중단 표시", "왓챠 상태 확인 실패"))]
        if notes:
            result.setdefault("warnings", {})[query] = list(dict.fromkeys(notes))
        if row["status"] != "ok":
            result.setdefault(row["status"], []).append(query)
        if row.get("next_lookup"):
            result.setdefault("next", {})[query] = row["next_page"]
        for film in row["movies"]:
            name = film["shown_key"]
            if query != film["title"]:
                result.setdefault("aliases", {}).setdefault(query, []).append(name)
            result["movies"].append(movie_row(film, recommendation))
    review = {key: val for key, val in output.get("review", {}).items() if val}
    if review:
        result["review"] = review
    # Never send a Coupang-only search to an additional provider for a summary.
    first = rows[0]
    if (not recommendation and len(rows) == 1 and not first.get("watcha") and first["page"] == 1
            and first["status"] == "no_match" and any(s != "쿠팡플레이" for s in first["subscriptions"])):
        info = exact_details(first["query"], with_offers=True)
        if info["status"] == "ok":
            result["identity_only"] = [[m["title"], m["year"], m["source"]] for m in info["movies"]]
            if not filtered and len(info["movies"]) == 1 and "쿠팡플레이" not in first["subscriptions"]:
                film = info["movies"][0]
                offers = film.get("offers")
                codes = {code for code, service in SERVICES.items() if service[0] in first["subscriptions"]}
                if (isinstance(film["year"], int) and (min_year or 1800) <= film["year"] <= (max_year or 2200)
                        and offers and len(codes) == len(first["subscriptions"])
                        and all(isinstance(code, str) and code.strip() and isinstance(mode, str) and mode.strip()
                                and (code.strip().casefold() not in codes or mode in {"RENT", "BUY"})
                                for code, mode in offers)):
                    result["not_listed"] = first["subscriptions"]
        elif info["status"] == "unavailable":
            result["details_failed"] = True
    return result

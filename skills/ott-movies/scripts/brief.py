"""Present exact-title checks without repeating the search context for every film."""
from catalog import movie_details


def summarize(output, recommendation):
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
            fields = [name, film.get("minutes"), film["streaming"]]
            if query != film["title"]:
                result.setdefault("aliases", {}).setdefault(query, []).append(name)
            if recommendation:
                plot = film.get("overview") or ""
                fields.append(plot + ("…" if film.get("overview_truncated") else ""))
            result["movies"].append(fields)
    review = {key: val for key, val in output.get("review", {}).items() if val}
    if review:
        result["review"] = review
    # Never send a Coupang-only search to an additional provider for a summary.
    first = rows[0]
    if (not recommendation and len(rows) == 1 and not first.get("watcha") and first["page"] == 1
            and first["status"] == "no_match" and any(s != "쿠팡플레이" for s in first["subscriptions"])):
        info = movie_details(first["query"])
        if info["status"] == "ok":
            result["identity_only"] = [[m["title"], m["year"], m["source"]] for m in info["movies"]]
        elif info["status"] == "unavailable":
            result["details_failed"] = True
    return result

"""Present exact-title checks without repeating the search context for every film."""
from catalog import movie_details


def summarize(output, recommendation):
    rows = output["results"]
    result = dict(status=output["status"], KR=rows[0]["checked"], movies=[])
    warnings = []
    for row in rows:
        query = row["query"]
        issues = row.get("watcha", [])
        for issue in issues:
            result.setdefault("watcha", []).append(issue)
        warnings.extend(w for w in row["warnings"] if not issues or not w.startswith(
            ("왓챠 서비스 중단 표시", "왓챠 상태 확인 실패")))
        if row["status"] != "ok":
            result.setdefault(row["status"], []).append(query)
        if row.get("next_lookup"):
            result.setdefault("next", {})[query] = row["next_page"]
        for film in row["movies"]:
            name = film["shown_key"]
            fields = [name, film["minutes"], film["streaming"]]
            if query != film["title"]:
                result.setdefault("aliases", {}).setdefault(query, []).append(name)
            if recommendation:
                plot = film.get("overview") or ""
                fields.append(plot + ("…" if film.get("overview_truncated") else ""))
            result["movies"].append(fields)
    if warnings:
        result["warnings"] = list(dict.fromkeys(warnings))
    review = {key: val for key, val in output.get("review", {}).items() if val}
    if review:
        result["review"] = review
    if not recommendation and len(rows) == 1 and not rows[0].get("watcha") and rows[0]["page"] == 1:
        if rows[0]["status"] == "no_match":
            # A film identity alone is never evidence of a subscription.
            info = movie_details(rows[0]["query"])
            if info["status"] == "ok":
                result["identity_only"] = [[m["title"], m["year"], m["source"]] for m in info["movies"]]
            elif info["status"] == "unavailable":
                result["details_failed"] = True
    return result

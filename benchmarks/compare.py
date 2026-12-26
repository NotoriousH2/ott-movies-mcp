"""Compare the public 60-run CSV without any model, private traces or tokenizer.

python benchmarks/compare.py ott-movies-benchmark.csv
"""
import csv
from statistics import mean
import sys

BUCKETS = ("initial", "reload", "question", "movie_args", "movie", "reference_args",
           "reference", "web_args", "web", "answer")
SUITES = {"anchor": 9, "holdout": 24}
VERSIONS = ("v0.7.0", "v0.8.0", "v0.9.0")


def compare(rows):
    groups = {}
    settings = {}
    for row in rows:
        suite, mode, version = row["suite"], row["mode"], row["version"]
        if (mode not in ("skill", "mcp") or version not in VERSIONS
                or suite not in SUITES or int(row["questions"]) != SUITES[suite]):
            raise ValueError("unexpected comparison group")
        context = row["snapshot"], row["model"]
        if not all(context) or settings.setdefault(suite, context) != context:
            raise ValueError("inconsistent snapshot or model")
        parts = [int(row[k]) for k in BUCKETS]
        total = int(row["total"])
        if min(parts) < 0 or not parts[0] or sum(parts) != total:
            raise ValueError("token totals do not match")
        runs = groups.setdefault((suite, mode, version), {})
        index = int(row["run"])
        if index in runs or index not in range(1, 6):
            raise ValueError("unexpected repeat")
        runs[index] = total
    result = []
    for suite in SUITES:
        for mode in ("skill", "mcp"):
            samples = [groups.get((suite, mode, v), {}) for v in VERSIONS]
            if any(len(runs) != 5 for runs in samples):
                raise ValueError("incomplete comparison")
            before, previous, current = [mean(r.values()) for r in samples]
            result.append(dict(suite=suite, mode=mode, baseline=before, previous=previous,
                               current=current, maximum=max(samples[-1].values()),
                               savings=1 - current / before, token_goal=5 * current <= before))
    return result


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as source:
        for item in compare(csv.DictReader(source)):
            print("{suite} {mode} v0.7={baseline:.1f} v0.8={previous:.1f} v0.9={current:.1f} "
                  "max={maximum} savings={savings:.1%} token_goal={token_goal}".format(**item))

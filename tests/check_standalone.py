"""Live check of the copied skill with third-party packages disabled."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

SOURCE = Path(__file__).resolve().parents[1] / "skills/ott-movies"


def check(root):
    skill = root / "ott-movies"
    shutil.copytree(SOURCE, skill, ignore=shutil.ignore_patterns("__pycache__"))
    env = dict(os.environ, OTT_MOVIES_PRIVATE="0", OTT_MOVIES_HOME=str(root / "data"), OTT_MOVIES_CACHE="1")

    def run(*args):
        command = [sys.executable, "-S", "scripts/movies.py", *args]
        result = json.loads(subprocess.check_output(command, cwd=skill, env=env))
        print(args, result["status"])
        return result

    assert run()["status"] == "ask_subscriptions"
    assert run("--profile", "update", "--subscriptions", "넷플릭스", "티빙", "--confirm")["status"] == "saved"
    batch = run("--use-profile", "--titles", "기생충", "올드보이")
    assert len(batch["results"]) == 2 and all(r["movies"] for r in batch["results"])
    page = run("--use-profile", "--cards", "--titles", "기생충", "--years", "2019")
    assert page["status"] == "ok" and Path(page["path"]).is_file()
    rows = run("--use-profile", "--recommendation", "--titles", "인셉션", "멀홀랜드 드라이브", "퍼펙트 블루")
    assert "needs_overview" in rows["review"] and "needs_year" in rows["review"]
    picks = [m for row in rows["results"] for m in row["movies"] if m["year"] and m["overview"]]
    assert picks
    titles = [m["title"] for m in picks]
    page = run("--use-profile", "--cards", "--titles", *titles, "--years", *[str(m["year"]) for m in picks])
    assert page["titles"] == titles and "오늘의 추천 영화" in Path(page["path"]).read_text("utf8")
    assert run("--use-profile", "--page", "2")["movies"]
    cast = run("--use-profile", "--director", "봉준호", "--actor", "송강호", "--compact")
    assert any(f["title"] == "기생충" and "overview" not in f for f in cast["movies"])
    for window in ("new", "ending"):
        result = run("--subscriptions", "넷플릭스", "--window", window, "--days", "3")
        assert result["status"] in {"ok", "no_match"}
        for film in result["movies"]:
            assert result["start"] <= film["dates"]["넷플릭스"] <= result["end"]
    detail = run("--details", "기생충", "--year", "2019")
    assert detail["movies"][0]["directors"]
    count = run("--cache", "status")["entries"]
    assert count > 0 and run("--details", "기생충", "--year", "2019") == detail
    assert run("--cache", "status")["entries"] == count
    assert run("--cache", "clear")["entries"] == 0
    assert run("--profile", "read")["profile"]["subscriptions"] == ["넷플릭스", "티빙"]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with TemporaryDirectory() as folder:
        check(Path(folder))

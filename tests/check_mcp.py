"""Run against the real stdio transport. Add --live for network checks."""
import asyncio
import inspect
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


def check_signature(name, schema):
    parameters = inspect.signature(getattr(server, name)).parameters
    assert set(schema["properties"]) == set(parameters), name
    for key, param in parameters.items():
        spec = schema["properties"][key]
        if param.default is inspect.Parameter.empty:
            assert key in schema.get("required", []), (name, key)
        else:
            assert key not in schema.get("required", []), (name, key)
            assert spec.get("default") == param.default, (name, key)


async def check_private(home):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")],
                                   env={"OTT_MOVIES_HOME": home, "OTT_MOVIES_PRIVATE": "1"})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        assert (await session.call_tool("movie_options", {})).structuredContent["private_mode"]
        for name, args in [("movie_preferences", {"action": "read"}), ("movie_cache", {"action": "clear"}),
                           ("create_movie_page", {"titles": ["달"], "subscriptions": ["티빙"]})]:
            assert (await session.call_tool(name, args)).structuredContent["status"] == "private_mode"
        assert not list(Path(home).iterdir())


async def main(home):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")],
                                   env={"OTT_MOVIES_HOME": home, "OTT_MOVIES_CACHE": "1"})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        init = await session.initialize()
        assert "check_availability_batch" in init.instructions and "create_movie_page" in init.instructions
        tools = await session.list_tools()
        names = {t.name for t in tools.tools}
        assert {"movie_options", "find_movies", "check_availability_batch", "create_movie_page",
                "movie_preferences", "movie_cache", "movie_details"} <= names
        schemas = {t.name: t.inputSchema for t in tools.tools}
        for name, schema in schemas.items():
            check_signature(name, schema)
        assert schemas["find_movies"]["properties"]["title"]["type"] == "string"
        assert schemas["check_availability_batch"]["required"] == ["titles"]
        assert schemas["find_movies"]["properties"]["window"]["anyOf"][0]["enum"] == ["new", "ending"]
        assert schemas["movie_preferences"]["properties"]["confirm"]["default"] is False
        descriptions = {t.name: t.description for t in tools.tools}
        assert "next_lookup" in init.instructions and "partial" in init.instructions
        assert "exclude_more" in descriptions["find_movies"] and "avoid_genres" in descriptions["find_movies"]
        fields = {t.name: set(t.inputSchema["properties"]) for t in tools.tools}
        assert all("shown" in fields[k] for k in ("find_movies", "check_availability_batch", "create_movie_page"))
        assert {"page", "offset", "watched", "prefer_genres", "exclude_more"} <= fields["find_movies"]
        assert {"recommendation", "use_profile", "page"} <= fields["check_availability_batch"]
        assert {"watched", "max_minutes", "avoid_genres"} <= fields["create_movie_page"]
        assert all("brief" in fields[k] for k in ("check_availability_batch", "create_movie_page"))
        assert all({"brief", "clues"} <= fields[k] for k in ("check_availability_batch", "find_movies"))
        assert (await session.get_prompt("movie_night")).messages
        theme = "꿈과 현실의 경계가 모호한 영화"
        prompt = await session.get_prompt("movie_night", arguments={"theme": theme})
        text = prompt.messages[0].content.text
        assert theme in text and "check_availability_batch" in text and "create_movie_page" in text

        followup = "첫 번째와 세 번째 중 한 편만 골라 줘"
        result = await session.get_prompt("movie_night", arguments={"theme": followup})
        assert followup in result.messages[0].content.text
        for instructions in (init.instructions, result.messages[0].content.text):
            assert "카드 번호" in instructions and "한 편" in instructions and "필수 조건" in instructions
            assert "review.needs_overview" in instructions and "review.needs_year" in instructions

        async def call(name, **kwargs):
            result = await session.call_tool(name, kwargs)
            assert not result.isError, result.content
            return result.structuredContent

        options = await call("movie_options")
        assert options["version"] and (await call("find_movies"))["version"] == options["version"]

        async def find(**kwargs):
            return await call("find_movies", **kwargs)

        assert (await call("check_availability_batch", titles=["기생충"]))["status"] == "ask_subscriptions"
        assert (await find(subscriptions=["Netflix with dogs"]))["status"] == "ask_subscriptions"
        plan = await call("movie_preferences", action="update", subscriptions=["Netflix with ads"], confirm=True)
        assert plan["status"] == "saved"
        assert (await call("movie_preferences"))["profile"]["subscriptions"] == ["넷플릭스 광고형"]
        assert (await call("movie_preferences", action="clear", confirm=True))["status"] == "cleared"
        pref = await call("movie_preferences", action="update", watched=["달"], confirm=True)
        assert pref["status"] == "saved"
        assert (await call("movie_preferences"))["profile"]["watched"] == ["달"]
        assert (await call("movie_preferences", action="clear", confirm=True))["status"] == "cleared"

        assert (await find(subscriptions=["티빙"], offset=-1))["status"] == "invalid_filter"
        invalid = await call("check_availability_batch", titles=["달"], subscriptions=["티빙"],
                             recommendation=True, max_minutes=0)
        assert invalid["status"] == "invalid_filter"
        assert (await find())["status"] == "ask_subscriptions"
        assert (await find(brief=True))["status"] == "ask_subscriptions"
        assert (await find(brief=True, clues=["꿈"], compact=True))["status"] == "invalid_filter"
        assert (await call("movie_details", title=" "))["status"] == "invalid_filter"
        assert (await call("movie_cache"))["entries"] == 0
        assert (await find(subscriptions=["티빙"], max_minutes=0))["status"] == "invalid_filter"
        print("MCP initialization, tool schemas, prompt, subscription question and validation OK")
        if "--live" not in sys.argv:
            return
        info = (await call("movie_details", title="기생충", year=2019))["movies"][0]
        assert info["year"] == 2019 and info["directors"] and info["cast"]
        print(info["title"], info["directors"], info["cast"][0], info["certification_kr"])
        assert (await call("movie_cache"))["entries"] == 1
        assert (await call("movie_details", title="기생충", year=2019))["movies"][0] == info
        assert (await call("movie_cache", action="clear"))["entries"] == 0
        batch = await call("check_availability_batch", titles=["기생충", "올드보이", "기생충"],
                           subscriptions=["티빙", "왓챠", "넷플릭스"])
        assert batch["results"][0]["movies"] and batch["results"][0] == batch["results"][2]
        brief = await call("check_availability_batch", titles=["기생충"], brief=True,
                           subscriptions=["티빙", "왓챠", "넷플릭스"])
        match = batch["results"][0]["movies"][0]
        assert brief["movies"][0] == [match["shown_key"], match["minutes"], match["streaming"]]
        page = await call("create_movie_page", titles=["기생충"], years=[2019],
                          subscriptions=["티빙", "왓챠", "넷플릭스"], reasons=["봉준호 감독의 영화"])
        assert page["status"] == "ok" and Path(page["path"]).is_file()
        assert "봉준호 감독의 영화" in Path(page["path"]).read_text("utf8")
        # Simulate the agent's candidates. Availability and years come from the live catalog.
        services = ["넷플릭스", "왓챠", "티빙"]
        candidates = await call("check_availability_batch", subscriptions=services,
                                titles=["인셉션", "멀홀랜드 드라이브", "퍼펙트 블루", "이터널 선샤인"])
        picks = [m for row in candidates["results"] for m in row["movies"]
                 if m.get("overview") and m["year"] and m["streaming"]][:3]
        assert picks
        reviewed = await call("check_availability_batch", subscriptions=services,
                              titles=[picks[0]["title"]], recommendation=True, compact=True)
        assert picks[0]["shown_key"] in reviewed["review"]["needs_overview"]
        cards = await call("create_movie_page", subscriptions=services,
                           titles=[m["title"] for m in picks], years=[m["year"] for m in picks])
        assert cards["titles"] == [m["title"] for m in picks]
        assert "오늘의 추천 영화" in Path(cards["path"]).read_text("utf8")
        print("Mood shortlist", cards["titles"])
        print("Batch", [(r["query"], r["status"]) for r in batch["results"]])
        selected = await find(subscriptions=["티빙", "넷플릭스", "왓챠"], director="봉준호",
                              actor="송강호", compact=True)
        assert any(f["title"] == "기생충" and "overview" not in f and f["matched_people"]
                   for f in selected["movies"])
        assert (await find(subscriptions=["넷플릭스"], page=2))["movies"]
        for window in ("new", "ending"):
            updates = await find(subscriptions=["넷플릭스"], window=window, days=3)
            print(window, updates["status"], [(m["title"], m["dates"]) for m in updates["movies"]])
            assert updates["status"] in ("ok", "no_match")
            for film in updates["movies"]:
                assert updates["start"] <= film["dates"]["넷플릭스"] <= updates["end"]
        if "--features" in sys.argv:
            return
        for service in ["넷플릭스", "왓챠", "티빙", "웨이브", "쿠팡플레이", "애플TV", "아마존 프라임 비디오"]:
            result = await find(subscriptions=[service], max_minutes=180, limit=3)
            print(service, result["status"], [m["title"] for m in result["movies"]], result["warnings"], flush=True)
            assert result["movies"]
            for film in result["movies"]:
                assert list(film["streaming"]) == [service]
                assert 0 < film["minutes"] <= 180
        result = await find(subscriptions=["넷플릭스", "티빙", "왓챠"], title="기생충")
        print("Title search", [(m["title"], m["year"]) for m in result["movies"]])
        assert result["movies"][0]["title"] == "기생충"
        result = await find(subscriptions=["넷플릭스", "티빙"], genres=["코미디"],
                            avoid_genres=["공포"], min_year=2000, max_minutes=110)
        assert result["movies"]
        for m in result["movies"]:
            assert "코미디" in m["genres"] and "공포" not in m["genres"]
            assert m["minutes"] <= 110 and m["year"] >= 2000
        print("Genre, runtime and release year filters OK")


if __name__ == "__main__":
    with TemporaryDirectory() as home:
        asyncio.run(check_private(home))
        asyncio.run(main(home))

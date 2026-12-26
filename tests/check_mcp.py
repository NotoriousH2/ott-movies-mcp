"""Run against the real stdio transport. Add --live for network checks."""
import asyncio
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")])
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        assert {t.name for t in tools.tools} == {"movie_options", "find_movies"}
        assert (await session.get_prompt("movie_night")).messages

        async def find(**kwargs):
            result = await session.call_tool("find_movies", kwargs)
            assert not result.isError, result.content
            return result.structuredContent

        assert (await find())["status"] == "ask_subscriptions"
        assert (await find(subscriptions=["티빙"], max_minutes=0))["status"] == "invalid_filter"
        print("MCP initialization, tool schemas, prompt, subscription question and validation OK")
        if "--live" not in sys.argv:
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
    asyncio.run(main())

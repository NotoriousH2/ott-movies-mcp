<img width="100%" alt="OTT Movies MCP + Skill" src="docs/assets/banner.png">

# OTT Movies MCP

Find movies included in your subscriptions across seven streaming services in South Korea.
Search by title, director, actor, genre or runtime. Compare picks in a local HTML page with
posters, trailers and watch links. No API key or streaming account login is required.

[한국어](README.md) · [Setup in Korean](docs/setup.md) · [Tool reference](docs/mcp.md) · [Changes](CHANGELOG.md)

## Get started

### 1. Install

Copy one prompt into your agent. Both paths require local Python 3.10 or later.

#### A. Skill only

```text
https://github.com/NotoriousH2/ott-movies-mcp/tree/main/skills/ott-movies
Install only the ott-movies skill in this agent. Leave all MCP settings unchanged.
Copy the entire folder. Verify SKILL.md and scripts, including cards.html.
Report the installation path and stop.
```

#### B. Skill and local MCP server

Use an agent that can launch a local stdio process.

```text
https://github.com/NotoriousH2/ott-movies-mcp/blob/main/docs/setup.md
Follow step 1 to install the ott-movies skill and register its local stdio MCP server.
Reuse existing installations. Preserve other servers and settings.
Report the skill path and server registration status and stop.
```

### 2. Restart

Restart your app or terminal session, then open a new conversation.

### 3. Test

Use the test that matches your installation. The subscription question is in Korean.

#### A. Skill test

```text
Run scripts/movies.py from the ott-movies skill with no arguments.
Show me the subscription question.
```

#### B. MCP test

```text
Call find_movies on the ott-movies MCP server with {}.
Show me status and question. If the tool is unavailable, report the error and stop.
Do not fall back to scripts or web search.
```

Check for `ask_subscriptions`, then tell the agent which services you use.

## Try a movie night

```text
I subscribe to Netflix, Watcha and TVING in Korea.
Check La La Land, Whiplash and Begin Again. Make a movie card page for the titles
I can watch and explain what kind of mood each film suits.
```

<img width="100%" alt="Filtering the shortlist by service" src="docs/assets/demo.gif">

Open the returned HTML file in a browser. Select a service to filter the list.
See the [desktop](docs/assets/desktop.png) and [mobile](docs/assets/mobile.png) captures.
The demo uses [JustWatch Korea](https://www.justwatch.com/kr) results from December 26, 2026.

## Search from the skill folder

```sh
python scripts/movies.py --subscriptions Netflix TVING --director "Bong Joon-ho" --actor "Song Kang-ho"
python scripts/movies.py --subscriptions Watcha --titles "Parasite" "Oldboy" --compact
python scripts/movies.py --subscriptions Netflix --window ending --days 7
python scripts/movies.py --subscriptions Netflix Watcha --cards --titles "La La Land" "Whiplash"
```

- Use the returned `next_page` as `--page` to scan more candidates.
- Check the year for remakes. A `similar` match is a spelling suggestion.
- For cards, pass one year and one reason per title with `--years` and `--reasons`.
- The interface and catalog metadata are primarily in Korean. English titles and credited names work where available.

## Coverage and data

Netflix, Watcha, TVING, Wavve, Apple TV and Prime Video use [JustWatch Korea](https://www.justwatch.com/kr).
Coupang Play checks up to 12 candidates per page across six public [Kinolights charts](https://kinolights.com/ranking/coupangplay).
These unofficial sources can miss titles. Availability changes by plan and date.

<img width="100%" alt="How the skill and MCP server share search logic" src="docs/assets/architecture.svg">

The skill and MCP server share a ten-minute cache. Profiles are optional and require confirmation.
Local data defaults to `~/.ott-movies`. Set `OTT_MOVIES_HOME` to use a different directory.
Pages retain titles and recommendation text until you delete the files.
Opening a page loads posters from the external catalog sites.

## License

The [MIT license](LICENSE) covers code and documentation.
Movie artwork and third-party content in the screenshots belong to their respective owners.

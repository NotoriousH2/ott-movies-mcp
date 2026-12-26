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
Compare any existing copy with the source. Report differences and ask before replacing it.
Back up the old folder outside the skill directory before any approved replacement.
Install the entire folder. Report its path and version and stop.
```

#### B. Skill and local MCP server

Use an agent that can launch a local stdio process.

```text
https://github.com/NotoriousH2/ott-movies-mcp/blob/main/docs/setup.md
Follow step 1 to install the ott-movies skill and register its local stdio MCP server.
Compare both installations with the source. Report differences and ask before replacement.
Preserve backups, other servers and settings.
Report the source version, skill path and server registration status and stop.
```

### 2. Restart

Restart your app or terminal session, then open a new conversation.

### 3. Test

Use the test that matches your installation. The subscription question is in Korean.
Check that the returned version matches the source version. If it is missing or different, check the paths and restart.

#### A. Skill test

```text
Run scripts/movies.py from the ott-movies skill with no arguments.
Show me the version and subscription question.
```

#### B. MCP test

```text
Call find_movies on the ott-movies MCP server with {}.
Show me version, status and question. If the tool is unavailable, report the error and stop.
Do not fall back to scripts or web search.
```

Check for `ask_subscriptions`, then tell the agent which services you use.
Use `Netflix with ads` or `Netflix Standard with ads` for the ad-supported plan.

## Try a movie night

```text
Movies where the line between dreams and reality gets blurry
```

If the agent already knows your subscriptions, that one line is enough.
Otherwise it asks which services you use. For this example, the answer was Netflix,
Watcha and TVING in Korea.

The agent picks candidates that fit the mood, verifies subscription availability and
explains its choices. This run turned up Inception, Mulholland Drive and Perfect Blue.
The agent supplies the movie titles and card heading. In a local session, it includes
a link to the cards by default. Ask for text only to skip the file.

## Refine the shortlist

```text
Skip horror and give me two different movies under two hours.
```

In this run the agent found Eternal Sunshine of the Spotless Mind (108 minutes)
and Stay (99 minutes) on Watcha. The first three picks were excluded for this conversation.

```text
Pick just one of those two. I want the warmer story tonight.
```

The agent chose Eternal Sunshine for its focus on a couple's shared memories.
You can also choose in the browser. Each new list opens as a separate local file.
Select **비교** on two cards, then **두 편 비교** to compare them.
**이 영화로 결정** shows just the chosen film. The page keeps this choice in memory
until you switch services or reload the page. The choice stays in the browser.

<img width="100%" alt="Two rounds of recommendations, comparison and a final pick" src="docs/assets/demo.gif">

Open the returned HTML file in a browser. Select a service to filter the list.
See the [desktop](docs/assets/desktop.png) and [mobile](docs/assets/mobile.png) captures.
The demo uses [JustWatch Korea](https://www.justwatch.com/kr) results from December 26, 2026.

## Search from the skill folder

These commands show what the agent can run after interpreting a request. The CLI uses structured filters and titles.

```sh
python scripts/movies.py --subscriptions Netflix TVING --director "Bong Joon-ho" --actor "Song Kang-ho"
python scripts/movies.py --subscriptions Watcha --titles "Parasite" "Oldboy" --brief
python scripts/movies.py --subscriptions Netflix --window ending --days 7
python scripts/movies.py --subscriptions Netflix Watcha --cards --titles "La La Land" "Whiplash"
```

- Use `next_offset` with `--offset` on the same page before moving to `next_page` with `--page`.
- Use `--brief` for batch checks and cards. Batch rows include the title and year, runtime, streaming links and an optional plot for recommendations.
- Keep `reference.md` in the installed skill folder. It covers advanced filters, profiles, setup and troubleshooting.
- Pass previous `shown_key` values to `--shown` for fresh picks. Reset the offset when the list changes.
- Use `--prefer-genres` to rank genres first and `--exclude-more` to extend existing exclusions.
- Check the year for remakes. A `similar` match is a spelling suggestion.
- For cards, pass one year and one reason per title with `--years` and `--reasons`.
- The interface and catalog metadata are primarily in Korean. English titles and credited names work where available.

## Coverage and data

Netflix, Watcha, TVING, Wavve, Apple TV and Prime Video use [JustWatch Korea](https://www.justwatch.com/kr).
Watcha offers are cross-checked against [Watcha](https://watcha.com/) title pages.
A service interruption notice and a failed lookup are reported separately. Other services keep their own links.
Coupang Play checks up to 12 candidates per page across six public [Kinolights charts](https://kinolights.com/ranking/coupangplay).
These unofficial sources can miss titles. Availability changes by plan and date.

<img width="100%" alt="How the skill and MCP server share search logic" src="docs/assets/architecture.svg">

The skill and MCP server share a ten-minute cache. Profiles are optional and require confirmation.
On a shared PC, add `--private` to each skill command or set `OTT_MOVIES_PRIVATE=1` for the server and restart.
Check that `movie_options` returns `private_mode: true`. This disables profiles, caching and HTML creation.
Existing files, chat history and external catalog requests are unaffected.
Local data defaults to `~/.ott-movies`. Set `OTT_MOVIES_HOME` to use a different directory.
Pages retain titles and recommendation text until you delete the files.
Opening a page loads posters from the external catalog sites.

## License

The [MIT license](LICENSE) covers code and documentation.
Movie artwork and third-party content in the screenshots belong to their respective owners.

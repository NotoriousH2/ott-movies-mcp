# MCP로 영화 검색하기

사용자가 “오늘 볼 영화 추천해 줘”라고 요청하면 구독 중인 OTT를 먼저 확인해야 합니다.
같은 도구를 구독 정보가 있을 때와 없을 때 각각 호출해 보겠습니다.

## 1. 구독 정보 확인하기

MCP 클라이언트에서 `find_movies`를 선택합니다.
인자에 빈 객체를 전달합니다.

```json
{}
```

`status`에 `ask_subscriptions`가 반환됩니다.
클라이언트는 `question`을 사용자에게 표시하고 응답을 기다립니다.

| 항목 | 역할 |
| --- | --- |
| `movie_options` 도구 | 구독 질문, 서비스 목록, 지원 장르 조회 |
| `find_movies` 도구 | 구독 정보 확인, 영화 검색과 추천 후보 정렬 |
| `check_availability_batch` 도구 | 여러 영화의 구독 여부 확인 |
| `movie_preferences` 도구 | 구독 정보와 취향 관리 |
| `movie_details` 도구 | 감독, 출연진과 관람 등급 조회 |
| `create_movie_page` 도구 | 추천 이유와 시청 링크를 담은 HTML 저장 |
| `movie_cache` 도구 | 조회 캐시 상태 확인과 삭제 |
| `movie_night` 프롬프트 | 구독 정보를 확인하고 세 편 이내로 추천하도록 모델에 요청 |

## 2. 검색 조건 전달하기

사용자가 넷플릭스와 티빙을 구독하고 있습니다.
이미 본 영화를 제외하고 상영시간이 110분 이내인 코미디를 검색해 보겠습니다.

```json
{
  "subscriptions": ["넷플릭스", "티빙"],
  "genres": ["코미디"],
  "avoid_genres": ["공포"],
  "watched": ["극한직업"],
  "max_minutes": 110,
  "limit": 3
}
```

`movies`에서 각 영화의 `minutes`를 확인합니다.
상영시간이 110분인 영화는 결과에 포함될 수 있습니다.
상영시간 정보가 없는 영화는 이 조건에서 제외됩니다.

| 인자 | 적용 기준 |
| --- | --- |
| `subscriptions` | 구독 서비스 이름 배열. 광고형은 `넷플릭스 광고형`으로 구분 |
| `genres` | 입력한 장르 중 하나 이상 일치 |
| `avoid_genres` | 입력한 장르 중 하나라도 일치하면 제외 |
| `watched` | `듄 (1984)`는 해당 연도만 제외. `듄`은 동명 작품을 모두 제외 |
| `max_minutes` | 상영시간의 상한을 분 단위로 지정 |
| `min_year`, `max_year` | 두 연도를 포함한 개봉연도 범위 |
| `director`, `actor` | 크레딧의 감독과 배우 이름. 두 조건을 지정하면 모두 일치 |
| `exclude_more` | 기존 제외 장르에 이번 요청의 제외 장르를 추가. 명령행에서는 `--exclude-more` 사용 |
| `prefer_genres` | 이번 검색에서 우선할 장르. 다른 장르도 후보에 유지 |
| `shown` | 대화에서 앞서 제시한 제목과 연도 목록. 변경 시 `offset`을 0으로 초기화 |
| `offset` | 같은 페이지의 남은 후보를 보려면 `next_offset`을 우선 사용. 페이지를 바꾸면 0으로 초기화 |
| `page` | 후보 페이지 번호 1부터 50까지. 다음 요청에서 `next_page` 값 사용 |
| `compact` | true이면 줄거리와 대체 제목 생략. 일괄 조회에도 사용 가능 |
| `limit` | 반환할 영화 수의 상한. 기본값은 5, 허용 범위는 1부터 15까지 |

일반 추천에서는 `prefer_genres`에 많이 일치하는 작품을 우선합니다. 그다음 희망 장르 일치 수를 비교합니다.
일치하는 장르 수가 같으면 IMDb 평점이 높은 영화가 먼저 표시됩니다.

## 3. 제목으로 검색하기

`title`에 검색어를 전달합니다.
동명 작품을 구분하기 위해 개봉연도를 2019년으로 지정합니다.

```json
{
  "subscriptions": ["왓챠", "웨이브"],
  "title": "기생충",
  "min_year": 2019,
  "max_year": 2019
}
```

한국어 제목, 원제, 영어 제목을 대조해 일치하는 작품을 먼저 표시합니다.
`match`가 `similar`인 결과는 오타 후보입니다. 일괄 조회에서는 정확히 일치한 작품만 표시합니다.
제목과 개봉연도가 같은 결과는 한 항목으로 합칩니다.

| 응답 필드 | 확인할 내용 |
| --- | --- |
| `title`, `original_title`, `year` | 한국어 제목, 원제, 개봉연도 |
| `genres`, `overview`, `imdb` | 장르, 줄거리 일부, IMDb 평점 |
| `streaming` | 서비스별 시청 링크. 직접 링크를 확인할 수 없으면 출처 링크 |
| `poster_url`, `trailer_url` | 출처에 등록된 포스터와 예고편. 간결한 응답에서는 생략 |
| `sources` | 구독 여부를 확인한 작품 페이지 목록 |

## 4. 쿠팡플레이 작품 번호로 검색하기

쿠팡플레이는 키노라이츠 공개 순위 여섯 곳에서 한 페이지당 최대 12건을 대조합니다.
순위에 없는 작품은 키노라이츠에서 작품 페이지를 검색합니다.
[무비패스, 무비크래쉬](https://kinolights.com/season/145733)의 작품 번호는 145733입니다.

```json
{
  "subscriptions": ["쿠팡플레이"],
  "kinolights_ids": [145733]
}
```

작품 번호를 지정하면 해당 페이지에서 영화 여부와 정액제 제공 여부를 확인합니다.
한 번에 최대 12개의 번호를 전달할 수 있습니다.

## 5. 응답 상태 확인하기

조회 결과가 비어 있을 때는 `status`와 `warnings`를 확인합니다.

| 상태 | 처리 방법 |
| --- | --- |
| `ask_subscriptions` | 구독 목록을 확인하고 지원하지 않는 서비스는 `unknown`에서 확인 |
| `invalid_filter` | 장르, 연도 범위, 상영시간, 결과 수 등 입력값 확인 |
| `ok` | 영화 목록과 조회일 확인 |
| `no_match` | 조회 범위와 입력한 검색 조건 확인 |
| `partial` | 조회에 성공한 출처의 결과와 실패한 출처를 구분해 안내 |
| `unavailable` | 요청한 출처에 연결할 수 있는지 확인 후 다시 시도 |

`checked`는 한국 시간 기준 조회일입니다.
일부 상세 페이지 조회에 실패하면 `ok`나 `no_match`에도 경고가 포함될 수 있습니다.

## 6. 외부로 전달하는 정보

영화 검색에는 별도 API 키가 필요하지 않습니다.
서버는 OTT 계정에 로그인하거나 실제 이용권을 조회하지 않습니다.

| 처리 위치 | 사용 정보 |
| --- | --- |
| JustWatch | 서비스 코드, 제목이나 인물 이름, 희망 장르, 연도 범위, 상영시간 |
| 키노라이츠 | 공개 순위 여섯 곳과 작품별 상세 페이지 주소 |
| 로컬 서버 | 이미 본 영화와 제외 장르를 이용한 필터링 |

스킬은 현재 대화에서 전달받은 구독 정보를 사용합니다.
스킬과 MCP 서버는 같은 실행 계정에서 [영화 조회 캐시](#11-영화-조회-캐시-관리하기)를 공유합니다.

## 7. 여러 영화의 구독 여부 확인하기

`check_availability_batch`에 제목을 최대 12개까지 전달합니다.

```json
{"subscriptions": ["티빙", "왓챠"], "titles": ["기생충", "올드보이"]}
```

`results`에는 입력 순서대로 각 제목의 검색 결과가 저장됩니다.
띄어쓰기와 문장부호를 정리한 한국어 제목 또는 원제가 일치하는 작품을 확인합니다.
동명 작품의 개봉연도와 각 결과의 `status`를 확인하세요.

```sh
python skills/ott-movies/scripts/movies.py --subscriptions 티빙 왓챠 --titles 기생충 올드보이
```

중복 제목은 한 번 조회합니다. 쿠팡플레이는 `kinolights_ids`로 작품 번호를 함께 지정할 수 있습니다.

## 8. 개인 취향 저장하기

사용자가 저장에 동의하면 `movie_preferences`로 구독 서비스와 취향을 기록합니다.

```json
{"action":"update","subscriptions":["티빙"],"genres":["SF"],"watched":["컨택트"],"confirm":true}
```

| 작업 | 동작 |
| --- | --- |
| `read` | 로컬 기록 조회 |
| `update` | 지정한 항목만 교체. 빈 배열로 목록 초기화 |
| `append` | 목록에 중복 없이 추가 |
| `clear` | 전체 기록 삭제 |

### 동명 작품의 평가

기존 기록도 끝의 괄호 안 숫자 네 자리를 개봉연도로 해석합니다.
같은 제목에 좋아요와 싫어요를 모두 저장하려면 각 작품의 연도를 적습니다.

저장과 삭제에는 `confirm`이 필요합니다.
기록은 실행 계정의 `~/.ott-movies/preferences.json`에 평문으로 저장됩니다.
공용 장비에서는 사용자마다 `OTT_MOVIES_HOME`을 별도 폴더로 지정하세요.

## 저장한 조건으로 추천받기

`find_movies`에 `use_profile`을 true로 지정하면 이번에 생략한 구독, 장르, 제외 장르와 상영시간을 적용합니다.
이미 본 영화와 좋아하거나 싫어한 영화는 추천 대상에서 제외합니다.
제목 검색과 일반 일괄 조회에는 저장된 구독 목록만 적용합니다.
일괄 추천은 `recommendation=true` 또는 `--recommendation`을 추가합니다.
이때 후보 제목과 함께 선호 장르와 상영시간 상한이 JustWatch에 전달됩니다.
추천 카드에는 `use_profile=true`만으로 저장한 조건을 적용합니다.

```sh
python skills/ott-movies/scripts/movies.py --profile update --subscriptions 티빙 --genres SF --confirm
python skills/ott-movies/scripts/movies.py --profile append --watched 컨택트 --confirm
python skills/ott-movies/scripts/movies.py --use-profile
python skills/ott-movies/scripts/movies.py --profile read
```

검색은 기록을 변경하지 않습니다.
삭제 요청에만 `--profile clear --confirm`을 사용합니다.

## 9. 신규 등록작과 종료 예정작 조회하기

`find_movies`에 기간을 지정하면 서비스별 날짜가 확인된 작품을 조회합니다.

```json
{"subscriptions":["넷플릭스"],"window":"ending","days":7}
```

| 조건 | 조회 범위 | 정렬 |
| --- | --- | --- |
| `new` | 오늘을 포함한 최근 기간 | 최근 등록순 |
| `ending` | 오늘부터 지정한 기간 | 종료일이 가까운 순 |

한국 날짜 기준으로 1일부터 14일까지 지정할 수 있습니다. 기본값은 7일입니다.
영화마다 `dates`에서 서비스 이름과 날짜를 확인합니다.

```sh
python skills/ott-movies/scripts/movies.py --subscriptions 넷플릭스 --window new --days 3
```

JustWatch의 신규 목록은 날짜별로, 종료 예정 목록은 전체에서 페이지당 최대 60편을 조회합니다.
신규 날짜는 구독 상품이 목록에 등록된 날짜로 실제 서비스 최초 공개일과 다를 수 있습니다.
쿠팡플레이는 키노라이츠 상세 페이지에서 시작일 또는 종료일이 확인된 작품만 표시합니다.

## 10. 영화 상세 정보 조회하기

`movie_details`에 한국어 제목이나 원제를 전달합니다.
특정 연도에 개봉한 영화는 `year`를 함께 지정합니다.

```json
{"title":"기생충","year":2019}
```

```sh
python skills/ott-movies/scripts/movies.py --details 기생충 --year 2019
```

| 항목 | 내용 |
| --- | --- |
| `directors`, `cast` | 감독과 주요 출연진 최대 10명의 이름 및 배역 |
| `certification_kr` | 한국 관람 등급. 자료가 없으면 null |
| `poster_url`, `trailer_url` | 확인한 포스터와 YouTube 예고편 주소. 없으면 해당 필드 생략 |
| `original_release`, `countries` | 최초 개봉일과 제작 국가 코드 |
| `source`, `ids` | JustWatch 출처와 외부 영화 식별자 |

구독 정보 없이 JustWatch 한국 검색 결과 최대 12편에서 제목이 일치하는 영화를 찾습니다.
구독으로 시청할 수 있는지는 `find_movies`에서 확인합니다.

## 11. 영화 조회 캐시 관리하기

동일한 조건으로 검색하면 저장한 영화 정보를 최대 10분간 재사용합니다.
스킬과 MCP 서버에서 같은 저장 폴더를 사용하면 프로세스를 종료한 뒤에도 캐시를 읽을 수 있습니다.

| 작업 | MCP 도구 `movie_cache`의 `action` | 스킬 명령행 옵션 |
| --- | --- | --- |
| 저장된 항목 수와 유효 시간 확인 | `status` | `--cache status` |
| 영화 조회 캐시 비우기 | `clear` | `--cache clear` |

```sh
python skills/ott-movies/scripts/movies.py --cache status
```

### 저장 범위

- 기본 위치는 `~/.ott-movies/catalog.sqlite3`입니다.
- 검색 결과에는 작품과 제공 서비스 정보가 포함됩니다. 취향과 시청 기록은 별도로 관리합니다.
- 최대 80건을 저장하고 만료된 항목은 다음 캐시 접근 시 정리합니다.
- 실패한 요청과 빈 결과는 저장하지 않습니다.
- 실행 환경에서 `OTT_MOVIES_CACHE=0`을 지정하면 조회 결과를 읽거나 저장하지 않습니다.

캐시를 비우면 다음 검색에서 외부 서비스에 다시 요청합니다.
프로필에 저장한 구독 정보와 시청 기록은 유지됩니다.

## 12. 추천 화면 만들기

사용자가 “꿈과 현실의 경계가 모호한 영화”라고 말하면 에이전트가 문장의 의미를 해석합니다.
MCP 프롬프트 `movie_night`의 `theme`에도 같은 문장을 전달할 수 있습니다.

1. 구독 정보를 모르면 이용하는 OTT를 묻습니다.
2. 에이전트가 후보를 골라 `check_availability_batch`로 확인합니다.
3. 줄거리와 조건을 대조한 뒤 확인된 작품을 골라 `create_movie_page`를 호출합니다.

## 추천 도구에 전달하는 값

다음은 검색 후 에이전트가 채우는 인자입니다. `heading`은 생략하면 “오늘의 추천 영화”를 사용합니다.

```json
{
  "subscriptions": ["넷플릭스", "왓챠", "티빙"],
  "titles": ["인셉션", "멀홀랜드 드라이브", "퍼펙트 블루"],
  "years": [2010, 2001, 1998],
  "heading": "꿈과 현실의 경계가 모호한 영화",
  "reasons": [
    "꿈에서 깨어난 뒤에도 현실인지 의심하게 됩니다.",
    "같은 얼굴과 장소가 어느 순간 낯설게 느껴집니다.",
    "촬영장과 일상의 경계가 흐려지면서 긴장감이 높아집니다."
  ]
}
```

영화별 구독 여부를 확인한 뒤 `path`에 HTML을 저장합니다.
`partial`에서는 확인한 영화가 있어야 파일을 만듭니다. `path`와 `warnings`를 함께 확인합니다.
`skipped`는 제외된 제목과 사유를 담습니다. 동명 작품만 있다면 `ask_year`를 반환합니다.

기본 폴더는 서버를 실행한 기기의 `~/.ott-movies/pages`입니다.
포스터는 브라우저가 JustWatch나 키노라이츠에서 읽습니다.
제목과 추천 이유는 파일에 남습니다. 캐시를 지워도 유지되므로 필요가 없으면 파일을 직접 삭제하세요.

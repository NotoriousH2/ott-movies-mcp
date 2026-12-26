# 변경 내역

## v0.6.0

- 앞서 소개한 작품을 제외하고 다른 영화를 추천합니다. 소개한 영화는 시청 기록에 남기지 않습니다.
- 이번에 보고 싶은 장르를 우선하고 피하고 싶은 장르는 기존 제외 조건에 추가할 수 있습니다.
- 대화에서 직전에 추천한 두 편을 비교하거나 한 편을 고를 수 있습니다.
- [추천 카드](README.md#카드에서-직접-고르기)에서 두 영화를 나란히 보고 시청할 작품을 선택할 수 있습니다.

## v0.5.0

- `듄 (1984)`처럼 연도를 붙여 시청 기록과 평가에서 동명 작품을 구분합니다.
- 추천 검색, 일괄 추천과 카드에 같은 제외 조건을 적용합니다. 직접 조회는 시청한 영화도 보여 줍니다.
- `next_offset`으로 같은 페이지에 남은 후보를 조회합니다. 일부 조회 실패는 카드에도 표시합니다.
- 합성 영화 평가와 스킬 단독 실행, MCP 연결을 Linux와 Windows에서 자동 검사합니다.

## v0.4.1

- 분위기만 말하면 에이전트가 영화 후보를 정하고 구독 여부를 확인합니다.
- 로컬 환경에서는 추천 답변에 카드 링크를 함께 제공합니다. 글로만 요청하면 파일을 만들지 않습니다.
- [사용 예시](README.md#사용-예시)에서 대화와 실제 추천 화면을 확인할 수 있습니다.

## v0.4.0

- [#13](https://github.com/NotoriousH2/ott-movies-mcp/pull/13) 티켓 로고, 배너, 공유용 이미지와 검색 구조도를 추가했습니다.
- [#14](https://github.com/NotoriousH2/ott-movies-mcp/pull/14) 추천 화면에서 서비스를 전환하는 데모와 데스크톱, 모바일 화면을 추가했습니다.
- [영어 README](README.en.md)에서 설치 방법과 사용 예시를 확인할 수 있습니다.

## v0.3.0

- [#11](https://github.com/NotoriousH2/ott-movies-mcp/pull/11) 포스터와 예고편을 영화 검색 결과와 상세 정보에 연결했습니다.
- [#12](https://github.com/NotoriousH2/ott-movies-mcp/pull/12) 스킬의 `--cards`와 MCP의 `create_movie_page`로 로컬 추천 화면을 만들 수 있습니다.

## v0.2.0

- [#6](https://github.com/NotoriousH2/ott-movies-mcp/pull/6) 영어 제목과 원제를 대조하고 오타 후보를 구분합니다.
- [#7](https://github.com/NotoriousH2/ott-movies-mcp/pull/7) 다음 페이지에서 추가 후보를 찾을 수 있습니다.
- [#8](https://github.com/NotoriousH2/ott-movies-mcp/pull/8) 감독과 배우를 함께 지정할 수 있습니다.
- [#9](https://github.com/NotoriousH2/ott-movies-mcp/pull/9) 쿠팡플레이 검색 범위를 공개 순위 여섯 곳으로 넓혔습니다.
- [#10](https://github.com/NotoriousH2/ott-movies-mcp/pull/10) `compact`로 줄거리와 대체 제목을 생략할 수 있습니다.

## 초기 버전

- 한국 OTT 7곳에서 구독 영화를 검색하고 여러 제목의 제공 여부를 확인합니다.
- 취향과 시청 기록을 로컬에 저장하고 신규 등록작과 종료 예정작을 조회합니다.
- 영화 상세 정보와 검색 결과 캐시를 관리합니다.

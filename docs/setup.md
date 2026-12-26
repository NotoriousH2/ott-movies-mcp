# OTT 영화 검색 환경 설정

Python 3.10 이상과 Git을 사용합니다.
에이전트가 지원하는 항목을 선택해 설치합니다.

| 지원 기능 | 설치 항목 |
| --- | --- |
| Agent Skills와 로컬 Python 실행 | 스킬 폴더 |
| 로컬 MCP 서버 실행(`stdio`) | MCP 서버 |
| 두 기능 모두 지원 | 스킬 폴더와 MCP 서버 |

## 1. 설치

```sh
git clone https://github.com/NotoriousH2/ott-movies-mcp.git
cd ott-movies-mcp
```

### 에이전트 스킬 설치하기

에이전트의 사용자 또는 프로젝트 스킬 폴더에 [ott-movies](../skills/ott-movies) 폴더 전체를 복사합니다.

- 이미 설치한 경우 아래 절차에 따라 원본과 설치본 비교
- `ott-movies` 안에 `SKILL.md`와 `reference.md`, `scripts/` 전체가 있는지 확인
- 추천 화면에 필요한 `scripts/cards.py`와 `scripts/cards.html` 확인

스킬만 설치할 때는 서버 등록을 생략하고 [재시작](#2-재시작) 단계로 이동합니다.

### 기존 설치본 확인하기

설치한 스킬 폴더에서 `python -B -S scripts/movies.py --version`을 실행합니다.
이전 버전이면 `--help`에서 `--shown`, `--prefer-genres`, `--exclude-more`를 찾습니다.
구독 질문만으로는 새 기능을 사용할 수 있는지 알 수 없습니다.

1. 배포 파일을 기준으로 비교합니다. `__pycache__`와 가상환경, 사용자 데이터는 비교에서 제외합니다.
   버전이 같아도 직접 수정하거나 추가한 파일이 있을 수 있습니다.
2. 파일이 같으면 그대로 사용합니다. 다르면 경로와 차이를 확인하고 교체 여부를 결정합니다.
3. 교체에 동의하면 기존 폴더를 스킬 검색 경로 밖에 백업한 뒤 새 폴더 전체를 설치합니다.
   직접 수정한 파일은 따로 보관합니다. 검증에 실패하면 백업한 폴더를 복원합니다.
4. MCP도 사용하면 등록된 `server.py`와 같은 저장소의 스킬도 확인합니다.
   서버를 바꿀 때는 기존 설정과 저장소를 보존하고 새 경로에 설치한 뒤 해당 서버의 경로만 변경합니다.

취향을 저장한 폴더는 교체 대상에서 제외합니다. 직접 지정한 `OTT_MOVIES_HOME`도 유지합니다.

### MCP 서버 등록하기

서버 경로와 설치본이 모두 일치하면 이 절을 생략합니다.
처음 등록하거나 서버를 교체할 때는 새 저장소에 가상환경을 만들고 의존성을 설치합니다.
아래 명령으로 확인한 두 경로를 각각 `command`와 `args`에 반영합니다.

#### Windows PowerShell

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
(Resolve-Path .venv/Scripts/python.exe).Path
(Resolve-Path server.py).Path
```

#### macOS, Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf '%s\n' "$PWD/.venv/bin/python" "$PWD/server.py"
```

#### 서버 설정

| 항목 | 값 |
| --- | --- |
| 서버 이름 | `ott-movies` |
| 통신 방식 | `stdio` |
| 실행 명령(`command`) | 첫 번째 경로인 가상환경의 Python 실행 파일 |
| 인자(`args`) | 두 번째 경로인 [서버 파일](../server.py)의 절대 경로 |

`mcpServers` 형식을 사용하는 클라이언트의 설정 예시입니다.
두 경로를 위에서 확인한 값으로 바꾸고 기존 서버 목록에 추가합니다.

```json
{
  "mcpServers": {
    "ott-movies": {
      "command": "/path/to/ott-movies-mcp/.venv/bin/python",
      "args": ["/path/to/ott-movies-mcp/server.py"]
    }
  }
}
```

프로젝트 폴더를 이동한 경우 새 경로로 서버를 등록합니다.

## 2. 재시작

설치를 마치면 사용 중인 클라이언트를 재시작합니다.

| 환경 | 재시작 방법 |
| --- | --- |
| 데스크톱 앱 | 앱을 완전히 종료한 뒤 다시 실행 |
| CLI | 실행 중인 세션을 종료한 뒤 터미널에서 에이전트를 다시 실행 |
| IDE 확장 | 확장 또는 IDE 재시작 |

## 3. 연결 테스트

새 대화에서 설치 방법에 맞는 테스트를 실행합니다.

- [스킬 테스트](../README.md#a-스킬-테스트)에서는 검색 스크립트가 반환한 구독 질문을 확인합니다.
- [MCP 연결 테스트](../README.md#b-mcp-연결-테스트)에서는 `find_movies`의 호출 기록을 확인합니다.

| 확인 항목 | 기대 결과 |
| --- | --- |
| `version` | 설치한 배포본의 버전 |
| `status` | `ask_subscriptions` |
| `question` | 구독 중인 OTT를 묻는 질문 |

버전이 누락되거나 다르면 앱이 읽은 스킬과 서버의 실행 경로를 다시 확인합니다.
도구가 보이지 않으면 서버 등록 상태와 실행 경로를 확인합니다.
설정을 수정한 경우 클라이언트를 재시작한 후 테스트를 반복합니다.

연결을 확인한 뒤 [영화 추천 예제](../README.md#사용-예시)를 실행합니다.
실제 영화 정보를 조회할 때는 인터넷 연결이 필요합니다.

## 개발자 테스트

아래 테스트는 별도 프로세스에서 실행합니다.
현재 대화의 도구 연결은 [연결 테스트](#3-연결-테스트)에서 확인합니다.

프로젝트 폴더에서 가상환경을 활성화합니다.

| 환경 | 명령 |
| --- | --- |
| Windows PowerShell | `.venv/Scripts/Activate.ps1` |
| macOS, Linux | `source .venv/bin/activate` |

영화 선택 조건과 MCP 서버 연결을 각각 확인합니다.

```sh
python -m unittest discover -s tests -v
python tests/check_mcp.py
```

첫 번째 테스트는 예제 데이터로 대여 작품 제외와 중복 처리를 확인합니다.
[추천 평가 사례](../tests/test_recommendations.py)는 이미 해석한 조건을 검색과 일괄 조회, 카드에 적용합니다.
제목, 연도, 정렬 순서와 누락을 검사합니다. 대화 해석과 만족도는 평가에서 제외합니다.
두 번째 테스트는 서버를 실행하고 구독 정보가 없는 상태에서 검색 도구를 호출합니다.

실제 서비스에서 제공하는 영화로 검색 조건을 확인하려면 다음 명령을 실행합니다.

```sh
python tests/check_mcp.py --live
```

서비스마다 영화 제목이 최대 세 편씩 출력됩니다.
실시간 테스트 결과는 조회 시점과 외부 사이트의 응답에 따라 달라집니다.

## 자동 검사 범위

GitHub Actions는 main 대상 PR과 main 푸시에서 단위 테스트와 MCP 연결을 확인합니다.
Linux와 Windows에서 Python 3.10과 3.13을 사용합니다.
영화 제공처에 연결하는 실시간 검사는 수동으로 실행합니다.

## 카드 화면 검사

브라우저 검사는 개발용 선택 사항입니다. Playwright와 Chromium을 설치한 환경에서 실행합니다.

```sh
python tests/check_cards_browser.py
```

이미 설치한 브라우저를 사용하려면 실행 파일의 경로를 인자로 전달합니다.
합성 영화로 두 편 비교, 선택 취소, 서비스 변경과 모바일 화면을 확인합니다.

## 스킬 단독 실행 테스트

스킬 폴더만 임시 경로에 복사해 실제 영화 정보를 조회합니다.
각 명령은 외부 패키지 로딩을 비활성화한 별도 Python 프로세스에서 실행합니다.

```sh
python tests/check_standalone.py
```

캐시를 비운 뒤 임시 프로필에 저장한 구독 정보가 유지되는지 확인합니다.

## 스킬 배포 파일 만들기

저장소 루트에서 배포할 커밋을 확인합니다. 작업 폴더의 `LICENSE`는 해당 커밋과 같아야 합니다.

```sh
git -c core.autocrlf=false archive --format=zip --prefix=ott-movies/ --add-file=LICENSE --output=ott-movies-skill.zip HEAD:skills/ott-movies
```

새 폴더에 압축을 풀고 `ott-movies`에서 `python -S scripts/movies.py`를 실행합니다.
버전과 구독 질문을 확인합니다.

## 명령행에서 실행하기

Python CLI는 독립적으로 사용할 수 있습니다.
인자를 생략하면 구독 질문과 지원 서비스, 장르 목록이 출력됩니다.

```sh
python skills/ott-movies/scripts/movies.py
```

왓챠와 티빙에서 상영시간이 110분 이내인 코미디 영화를 검색합니다.

```sh
python skills/ott-movies/scripts/movies.py --subscriptions 왓챠 티빙 --genres 코미디 --max-minutes 110
```

`movies`의 각 항목에서 상영시간과 시청 링크를 확인합니다.
[응답 상태](mcp.md#5-응답-상태-확인하기)는 `status`에 표시됩니다.

## 추천 화면 열기

대화에서는 원하는 분위기만 말해도 됩니다.
아래는 에이전트가 검색 후 실행하는 명령을 직접 확인할 때 사용하는 예시입니다.

```sh
python scripts/movies.py --subscriptions 왓챠 티빙 --titles 인셉션 "멀홀랜드 드라이브" "퍼펙트 블루"
python scripts/movies.py --subscriptions 왓챠 티빙 --cards --titles 인셉션 "멀홀랜드 드라이브" --years 2010 2001
```

첫 번째 명령은 후보별 구독 여부와 개봉연도를 확인합니다.
두 번째 명령은 구독에 포함된 작품으로 HTML 파일을 만듭니다.
`path`에 표시된 파일을 브라우저에서 엽니다.
제목마다 다른 추천 이유를 표시하려면 `--reasons "첫 번째 이유" "두 번째 이유"`를 추가하세요.

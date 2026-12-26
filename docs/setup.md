# OTT 영화 검색 환경 설정

## 1. 설치

Python 3.10 이상과 Git을 사용합니다.
Codex에 서버를 등록하려면 Codex CLI가 필요합니다.

```sh
git clone https://github.com/NotoriousH2/ott-movies-mcp.git
cd ott-movies-mcp
```

### Codex 스킬 설치하기

스킬은 사용자의 요청을 검색 조건으로 변환하고 영화별로 추천 이유를 작성합니다.
Codex 사용자 폴더에 스킬을 복사합니다.

#### Windows PowerShell

```powershell
$skills = Join-Path $HOME ".codex/skills"
New-Item -ItemType Directory -Force $skills | Out-Null
if (!(Test-Path "$skills/ott-movies")) {
    Copy-Item -Recurse skills/ott-movies $skills
}
```

#### macOS, Linux

```sh
mkdir -p ~/.codex/skills
if [ ! -e ~/.codex/skills/ott-movies ]; then
    cp -R skills/ott-movies ~/.codex/skills/
fi
```

같은 이름의 폴더가 있으면 복사를 생략합니다.

### MCP 서버 등록하기

먼저 `codex mcp get ott-movies`로 등록 상태를 확인합니다.
이미 등록된 서버의 실행 경로가 올바르면 등록 명령을 생략합니다.

#### Windows PowerShell

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$server = (Resolve-Path server.py).Path
codex.cmd mcp add ott-movies -- $python $server
codex.cmd mcp get ott-movies
```

#### macOS, Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
codex mcp add ott-movies -- "$PWD/.venv/bin/python" "$PWD/server.py"
codex mcp get ott-movies
```

`command`에는 가상환경의 Python 경로가 표시됩니다.
`args`에는 [서버 파일](../server.py)의 절대 경로가 표시됩니다.

프로젝트 폴더를 이동한 경우 새 경로로 서버를 등록합니다.

## 2. 재시작

등록한 MCP 서버 설정을 적용하려면 사용 중인 클라이언트를 재시작합니다.

| 환경 | 재시작 방법 |
| --- | --- |
| Codex 앱 | 앱을 완전히 종료한 뒤 다시 실행 |
| Codex CLI | 실행 중인 세션을 종료한 뒤 터미널에서 `codex` 실행 |
| IDE 확장 | 확장 또는 IDE 재시작 |

## 3. 연결 테스트

재시작 후 새 대화에서 [연결 테스트 프롬프트](../README.md#3-연결-테스트)를 실행합니다.
도구 호출 기록에서 `ott-movies` 서버의 `find_movies`가 실행됐는지 확인합니다.

| 확인 항목 | 기대 결과 |
| --- | --- |
| `status` | `ask_subscriptions` |
| `question` | 구독 중인 OTT를 묻는 질문 |

도구가 보이지 않으면 서버 등록 상태와 실행 경로를 확인합니다.
설정을 수정한 경우 클라이언트를 재시작한 후 테스트를 반복합니다.

연결을 확인한 뒤 [영화 추천 예제](../README.md#사용-예시)를 실행합니다.
실제 영화 정보를 조회할 때는 인터넷 연결이 필요합니다.

## 다른 MCP 클라이언트

서버는 표준 입출력 방식인 `stdio`로 통신합니다.
클라이언트의 설정에 맞게 두 경로를 지정합니다.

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

## 개발자 테스트

아래 테스트는 별도 프로세스에서 실행합니다.
현재 Codex 대화의 도구 연결은 [연결 테스트](#3-연결-테스트)에서 확인합니다.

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
두 번째 테스트는 서버를 실행하고 구독 정보가 없는 상태에서 검색 도구를 호출합니다.

실제 서비스에서 제공하는 영화로 검색 조건을 확인하려면 다음 명령을 실행합니다.

```sh
python tests/check_mcp.py --live
```

서비스마다 영화 제목이 최대 세 편씩 출력됩니다.
실시간 테스트 결과는 조회 시점과 외부 사이트의 응답에 따라 달라집니다.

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

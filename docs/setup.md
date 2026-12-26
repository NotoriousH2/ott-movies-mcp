# OTT 영화 검색 환경 설정

Python 3.10 이상과 Git을 사용합니다.
영화 정보를 조회할 때는 인터넷 연결이 필요합니다.

```sh
git clone https://github.com/NotoriousH2/ott-movies-mcp.git
cd ott-movies-mcp
```

## 1. 명령행에서 실행하기

Python 표준 라이브러리만으로 영화 검색을 실행할 수 있습니다.
인자를 지정하지 않고 실행해 보겠습니다.

```sh
python skills/ott-movies/scripts/movies.py
```

`question`에 구독 정보를 묻는 질문이 출력됩니다.
`services`와 `genres`에서 선택할 수 있는 항목을 확인합니다.

왓챠와 티빙에서 상영시간이 110분 이내인 코미디 영화를 검색합니다.

```sh
python skills/ott-movies/scripts/movies.py --subscriptions 왓챠 티빙 --genres 코미디 --max-minutes 110
```

`movies`의 각 항목에서 상영시간과 시청 링크를 확인합니다.
[응답 상태](mcp.md#5-응답-상태-확인하기)는 `status`에 표시됩니다.

## 2. Codex 스킬 설치하기

스킬은 사용자의 요청을 검색 조건으로 변환하고 영화별로 추천 이유를 작성합니다.
Codex 사용자 폴더에 스킬을 복사합니다.

### Windows PowerShell

```powershell
$skills = Join-Path $HOME ".codex/skills"
New-Item -ItemType Directory -Force $skills | Out-Null
if (!(Test-Path "$skills/ott-movies")) {
    Copy-Item -Recurse skills/ott-movies $skills
}
```

### macOS, Linux

```sh
mkdir -p ~/.codex/skills
if [ ! -e ~/.codex/skills/ott-movies ]; then
    cp -R skills/ott-movies ~/.codex/skills/
fi
```

같은 이름의 폴더가 있으면 복사를 생략합니다.
설치 후 새 대화에서 [영화 추천 예제](../README.md#사용-예시)를 실행합니다.

## 3. MCP 서버 등록하기

MCP를 사용하면 클라이언트에서 영화 검색 함수를 도구로 호출할 수 있습니다.
Codex CLI로 로컬 서버를 등록해 보겠습니다.

### Windows PowerShell

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$server = (Resolve-Path server.py).Path
codex.cmd mcp add ott-movies -- $python $server
codex.cmd mcp get ott-movies
```

### macOS, Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
codex mcp add ott-movies -- "$PWD/.venv/bin/python" "$PWD/server.py"
codex mcp get ott-movies
```

`command`에는 가상환경의 Python 경로가 표시됩니다.
`args`에는 [서버 파일](../server.py)의 절대 경로가 표시됩니다.

현재 대화에서 `find_movies`를 호출할 수 없으면 MCP 설정을 다시 불러오거나 클라이언트를 재시작합니다.
같은 대화에서 검색을 계속하려면 [명령행에서 실행](#1-명령행에서-실행하기)할 수 있습니다.

프로젝트 폴더를 이동한 경우 새 경로로 서버를 등록합니다.
같은 이름의 서버를 사용 중이면 등록 전에 실행 경로를 확인하세요.

### 다른 MCP 클라이언트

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

## 4. 테스트 실행하기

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

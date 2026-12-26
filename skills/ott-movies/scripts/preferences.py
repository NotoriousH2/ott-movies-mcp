"""Optional local settings shared by the CLI and the local MCP server."""
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Any, Literal

from catalog import key, GENRES, SERVICES
from catalog_cache import directory, private_mode, private_notice

ALIASES = {key(alias): code for code, (name, _, *aliases) in SERVICES.items()
           for alias in [code, name, *aliases]}
GENRE_NAMES = {key(s): name for code, name in GENRES.items() for s in (code, name)}
GENRE_NAMES.update({"애니": "애니메이션", "스릴": "스릴러", "멜로": "로맨스",
                    "호러": "공포", "다큐": "다큐멘터리", "코메디": "코미디"})
LOCK = Lock()


def film_key(value):
    """Only a trailing parenthesized year qualifies a title."""
    match = re.fullmatch(r"(.+?)\s*\(([0-9]{4})\)", value.strip())
    if match and key(match[1]) and 1800 <= int(match[2]) <= 2200:
        return key(match[1]), int(match[2])
    return key(value), None


def normalize(field, values):
    if field == "max_minutes":
        if type(values) is not int or values < 1:
            raise ValueError
        return values
    if field not in ("subscriptions", "genres", "avoid_genres", "watched", "liked", "disliked"):
        raise ValueError
    if not isinstance(values, list):
        raise ValueError
    result = {}
    for item in values:
        if not isinstance(item, str) or not key(item) or len(item) > 160:
            raise ValueError
        if field == "subscriptions":
            item = SERVICES[ALIASES[key(item)]][0]
        elif field in ("genres", "avoid_genres"):
            item = GENRE_NAMES[key(item)]
        identity = film_key(item) if field in ("watched", "liked", "disliked") else key(item)
        result[identity] = item.strip()
    return list(result.values())


def validate(data, *, check_overlap=False):
    if not isinstance(data, dict):
        raise ValueError
    profile = {field: normalize(field, values) for field, values in data.items()}
    for a, b in [("genres", "avoid_genres"), ("liked", "disliked")]:
        identity = film_key if a == "liked" else key
        left = set(map(identity, profile.get(a, [])))
        right = set(map(identity, profile.get(b, [])))
        if check_overlap and a == "liked" and any((name, None) in other for group, other in
                                ((left, right), (right, left)) for name, _ in group):
            raise ValueError
        if left & right:
            raise ValueError
    return profile


def movie_preferences(action: Literal["read", "update", "append", "clear"] = "read",
                      subscriptions: list[str] | None = None, genres: list[str] | None = None,
                      avoid_genres: list[str] | None = None, max_minutes: int | None = None,
                      watched: list[str] | None = None, liked: list[str] | None = None,
                      disliked: list[str] | None = None, confirm: bool = False) -> dict[str, Any]:
    """사용자가 요청한 로컬 취향만 조회합니다. 저장과 삭제는 사용자 동의 후 confirm=true로 호출합니다.
    update는 전달한 항목을 교체하고 append는 목록에 추가합니다. clear는 전체 프로필을 삭제합니다.
    """
    if private_mode():
        return private_notice()
    fields = {k: v for k, v in locals().items() if k not in ("action", "confirm") and v is not None}
    if action not in ("read", "update", "append", "clear") or bool(fields) != (action in ("update", "append")):
        return dict(status="invalid_filter", message="작업과 저장할 항목을 확인하세요.")
    if action != "read" and not confirm:
        return dict(status="confirmation_required")
    path = directory() / "preferences.json"
    tmp = None
    with LOCK:
        try:
            if action == "clear":
                path.unlink(missing_ok=True)
                return dict(status="cleared")
            data = validate(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}
            if action == "read":
                return dict(status="ok", profile=data)
            if action == "append":
                fields = {k: data.get(k, []) + v if isinstance(v, list) else v for k, v in fields.items()}
            profile = validate({**data, **fields}, check_overlap=bool({"liked", "disliked"} & fields.keys()))
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as f:
                tmp = Path(f.name)
                json.dump(profile, f, ensure_ascii=False, indent=2)
            tmp.replace(path)
            return dict(status="saved", updated=list(fields))
        except (ValueError, KeyError, TypeError, OSError):
            return dict(status="profile_error", message="저장 항목, 파일 형식과 접근 권한을 확인하세요.")
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

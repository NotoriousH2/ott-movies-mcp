"""Render a verified shortlist as a local, self-contained HTML document."""
from datetime import datetime
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from catalog import SERVICES
from catalog_cache import directory

BADGES = {"넷플릭스": ("N", "red"), "넷플릭스 광고형": ("N", "red"), "왓챠": ("W", "pink"),
          "티빙": ("T", "red"), "웨이브": ("W", "blue"), "쿠팡플레이": ("C", "sky"),
          "애플TV": ("tv", "white"), "아마존 프라임 비디오": ("P", "sky")}
DOMAINS = {s[0]: s[1] for s in SERVICES.values()}


def safe(url, *hosts):
    try:
        parts = urlsplit(url or "")
        if parts.scheme == "https" and not parts.username and not parts.password and "\\" not in url:
            if any(parts.hostname == h or (parts.hostname or "").endswith("." + h) for h in hosts):
                return escape(url, quote=True)
    except ValueError:
        pass
    return ""


def anchor(url, label, style="", accessible=""):
    description = f' aria-label="{escape(accessible)}"' if accessible else ""
    return f'<a class="{style}" href="{url}" rel="noreferrer" target="_blank"{description}>{label}</a>'


def card(film, index, reason):
    title = escape(film["title"])
    poster = safe(film.get("poster_url"), "images.justwatch.com", "file.kinolights.com")
    visual = f'<div class="missing">{title}</div>'
    if poster:
        visual += (f'<img class="blur" alt="" src="{poster}">'
                   f'<img class="poster" alt="{title} 포스터" src="{poster}">')
    trailer = safe(film.get("trailer_url"), "www.youtube.com")
    identity = f'{film["title"]} ({film.get("year") or "연도 미확인"})'
    preview = anchor(trailer, '<span aria-hidden="true">▶</span> 예고편', "trailer",
                     f"예고편 · {identity}") if trailer else ""
    rating = film.get("imdb")
    score = f'<span class="score">&#9733; <b>{float(rating):.1f}</b> IMDb</span>' if rating else ""
    details = [str(film["year"]) if film["year"] else "", " / ".join(film["genres"][:4]),
               f'{film["minutes"]}분' if film["minutes"] else "상영시간 미확인"]
    label_year = escape(details[0] or "연도 미확인")
    meta = " ・ ".join(escape(s) for s in details if s)
    age = str(film.get("certification_kr") or "")
    age = f'<small>{escape(age)}</small>' if age else ""
    links, services, sources = [], [], []
    for name, link in film["streaming"].items():
        if name not in BADGES:
            continue
        label, color = BADGES[name]
        services.append(name)
        url = safe(link, DOMAINS[name])
        suffix = ""
        if not url:
            url = safe(link, "www.justwatch.com", "kinolights.com")
            suffix = " 정보"
        if url:
            links.append(anchor(url, f'<i class="{color}">{label}</i>{name}{suffix}', "watch",
                                f"{name}{suffix} · {identity}"))
    for source in film["sources"]:
        url = safe(source, "www.justwatch.com", "kinolights.com")
        if url:
            provider = "JustWatch" if "justwatch.com/" in url else "키노라이츠"
            sources.append(anchor(url, f"{provider} ↗", accessible=f"{provider} · {identity}"))
    text = escape(reason or "구독 중인 " + ", ".join(services) + "에서 볼 수 있어요.")
    return f"""
    <article data-services="{'|'.join(services)}">
      <div class="art">{visual}<strong>{index:02d}</strong>{score}{preview}
        <button hidden class="toggle" aria-pressed="false" aria-label="{index}번 {title} {label_year} 비교">＋ 비교</button>
      </div>
      <div class="body"><h2>{title}{age}</h2><div class="meta">{meta}</div>
        <p>{text}</p><div class="links">{''.join(links)}</div>
        <button hidden class="choose" aria-label="{index}번 {title} {label_year} 선택">이 영화로 결정</button>
        <div class="source">{' &nbsp; '.join(sources)}</div>
      </div>
    </article>"""


def save_page(entries, heading, checked, warnings):
    services = dict.fromkeys(s for film, _ in entries for s in film["streaming"] if s in BADGES)
    filters = "".join(f'<button type="button" aria-pressed="false">{s}</button>' for s in services)
    cards = "".join(card(f, i, reason) for i, (f, reason) in enumerate(entries, 1))
    notes = "".join(f"<div>{escape(s)}</div>" for s in dict.fromkeys(warnings))
    template = Path(__file__).with_name("cards.html").read_text(encoding="utf8")
    html = template.replace("@@CONTENT@@", f"""
    <header><div class="brand"><svg width="39" height="34" viewBox="0 0 48 38" aria-hidden="true">
    <g transform="rotate(-12 24 19)"><path fill="#ff5339" fill-rule="evenodd"
    d="M6 5h36a3 3 0 0 1 3 3v6a5 5 0 0 0 0 10v6a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-6a5 5 0 0 0 0-10V8a3 3 0 0 1 3-3M17 12v14l12-7z"/>
    <path d="M35 6v27" stroke="#170f14" stroke-width="2" stroke-dasharray="2 3"/></g></svg>
    OTT Movies</div><time>{escape(checked.replace('-', '.'))} &nbsp; / &nbsp; KR</time></header>
    <div class="intro"><h1 tabindex="-1">{escape(heading)}</h1>
    <nav aria-label="구독 서비스"><button type="button" aria-pressed="true">전체</button>{filters}</nav></div>
    <div hidden class="tools">
      <span id="hint" role="status"></span>
      <button id="home" hidden>목록으로</button><button id="reset">목록으로</button><button id="compare" disabled>두 편 비교</button>
    </div>
    <main>{cards}</main>
    <footer><output aria-live="polite">{len(entries)}편</output> · 한국 구독 기준
    <div>요금제와 제공 기간에 따라 시청 가능 여부가 달라질 수 있습니다.</div>{notes}</footer>""")
    folder = directory() / "pages"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    prefix = datetime.now().strftime("movies-%Y%m%d-")
    with NamedTemporaryFile(mode="w", delete=False, dir=folder, prefix=prefix,
                            encoding="utf8", suffix=".html") as page:
        page.write(html)
    return Path(page.name).resolve()

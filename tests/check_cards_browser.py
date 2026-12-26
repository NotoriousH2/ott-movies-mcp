"""Optional Playwright check with a local fixture and no catalog calls."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from cards import save_page
from catalog import movie


def check(page, url):
    for width in (320, 390, 768, 1220):
        page.set_viewport_size(dict(width=width, height=860))
        page.goto(url)
        toggles = page.locator(".toggle")
        toggles.nth(0).click()
        toggles.nth(2).click()
        assert toggles.nth(1).is_disabled()
        page.keyboard.press("Tab")
        assert page.locator(".quick:focus-visible").count() == 1
        assert page.get_by_role("button", name="두 편 비교 바로가기", exact=True).count() == 1
        page.keyboard.press("Enter")
        assert page.locator("article:visible strong").all_text_contents() == ["01", "03"]
        assert "상영시간 미확인" in page.locator("main").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="3번 달 2020 선택").click()
        assert page.locator("article:visible strong").all_text_contents() == ["03"]
        page.keyboard.press("Tab")
        assert page.locator("#home:focus").count() == 1
        page.keyboard.press("Enter")
        assert page.locator('.toggle[aria-pressed=true]').count() == 2
        page.locator("#compare").click()
        page.get_by_role("button", name="3번 달 2020 선택").click()
        page.locator("#reset").click()
        page.locator("#reset").click()
        page.get_by_role("button", name="티빙", exact=True).click()
        assert page.locator("article:visible").count() == 2
        assert not page.locator('.toggle[aria-pressed=true]').count()
        assert page.locator("#compare").is_disabled()
        assert not page.locator(".quick").count()
        for year in (1984, 2020):
            assert page.get_by_role("link", name=f"티빙 정보 · 달 ({year})", exact=True).count() == 1
        print(width, "OK")


if __name__ == "__main__":
    with TemporaryDirectory() as home, patch.dict(os.environ, OTT_MOVIES_HOME=home), sync_playwright() as pw:
        films = [(movie("달", None, year, minutes, [], "", 7, {provider: None},
                        "https://www.justwatch.com/kr/sample"), "테스트")
                 for year, minutes, provider in [(1984, None, "tvk"), (1999, 90, "nfx"), (2020, 80, "tvk")]]
        path = save_page(films, "추천 영화", "2026-01-01", [])
        browser = pw.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
        try:
            check(browser.new_page(), path.as_uri())
        finally:
            browser.close()

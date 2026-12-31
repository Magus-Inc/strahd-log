"""Search engines cut off or ignore a <title> of 70 characters or more (Bing site scan, 2026-12-31).
The site name after a page's own title shortens, then goes, so the page title is never reworded."""
import html
import re

import build

TITLE = re.compile(r"<head>.*?<title>(.*?)</title>", re.S)


def title_of(page):
    found = TITLE.search(page.read_text(encoding="utf-8"))
    return html.unescape(found.group(1)).strip() if found else None


def test_a_short_title_keeps_the_whole_site_name():
    assert build.page_title("First Night") == f"First Night | {build.SITE_TITLE}"


def test_the_site_name_shortens_then_goes_as_the_title_grows():
    full = 69 - len(f" | {build.SITE_TITLE}")
    short = 69 - len(f" | {build.SHORT_SITE_TITLE}")
    assert build.page_title("x" * full) == f"{'x' * full} | {build.SITE_TITLE}"
    assert build.page_title("x" * (full + 1)) == f"{'x' * (full + 1)} | {build.SHORT_SITE_TITLE}"
    assert build.page_title("x" * short) == f"{'x' * short} | {build.SHORT_SITE_TITLE}"
    assert build.page_title("x" * (short + 1)) == "x" * (short + 1)


def test_every_real_page_title_is_under_70_characters(real_build):
    titles = {p.relative_to(real_build.out).as_posix(): title_of(p) for p in real_build.out.rglob("*.html")}
    assert any(path.startswith("posts/") for path in titles)
    assert {path: t for path, t in titles.items() if not t or len(t) >= 70} == {}


def test_real_posts_keep_their_own_title_whole_and_first(real_build):
    for post in real_build.posts:
        title = title_of(real_build.out / "posts" / post.slug / "index.html")
        assert title == post.title or title.startswith(f"{post.title} | "), title

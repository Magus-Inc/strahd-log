"""Fixes from the Modern Web Guidance audit that Chris picked on 2026-12-15 (fixes 4 to 9; the pictures
are in test_pictures.py, the heading names in test_heading_links.py)."""
import json
import re

from build import ROOT


def main_page(real_build, rel="index.html") -> str:
    return (real_build.out / rel).read_text(encoding="utf-8")


def test_the_phone_menu_is_a_button_and_a_native_popover(real_build):
    # Was a hidden checkbox: read out as "checkbox, Show the menu", and Esc or a tap outside left it open.
    html = main_page(real_build)
    nav = re.search(r'<nav class="site-nav" aria-label="Main">(.*?)</nav>', html, re.S).group(1)
    button = re.search(r"<button\b[^>]*>", nav).group(0)
    assert 'popovertarget="site-menu"' in button and 'aria-controls="site-menu"' in button and 'type="button"' in button
    assert re.search(r'<div id="site-menu" class="site-menu" popover="auto">\s*<a href="/"', nav)  # right after its button
    assert 'type="checkbox"' not in html and "menu-toggle" not in html
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert "menu-toggle" not in css
    assert ".site-menu[popover]:not(:popover-open) { display: none; }" in css
    assert "@supports not selector(:popover-open)" in css  # older browsers keep the links in the bar


def test_blog_pages_are_prefetched_when_a_reader_starts_to_open_a_link(real_build):
    for rel in ("index.html", "posts/the-beacon-of-argynvostholt/index.html", "wiki/argynvost/index.html"):
        rules = re.search(r'<script type="speculationrules">(.*?)</script>', main_page(real_build, rel), re.S)
        rules = json.loads(rules.group(1))
        assert list(rules) == ["prefetch"]  # never prerender: that would count visits nobody made
        rule = rules["prefetch"][0]
        assert rule["eagerness"] == "moderate"
        assert {"href_matches": "/*"} in rule["where"]["and"]
        assert {"not": {"href_matches": "/*.*"}} in rule["where"]["and"]  # not the feed, PDFs or the index


def test_text_follows_the_readers_text_size_setting():
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    body = re.search(r"\nbody \{(.*?)\}", css, re.S).group(1)
    assert "font: 1.125rem/1.65" in body and not re.search(r"font:[^;]*px", body)


def test_every_page_has_one_h1(real_build):
    for path in real_build.out.rglob("index.html"):
        html = path.read_text(encoding="utf-8")
        if 'http-equiv="refresh"' in html:  # an old address that forwards to its new page
            continue
        main = re.search(r"<main\b.*?</main>", html, re.S)
        assert main and len(re.findall(r"<h1\b", main.group(0))) == 1, path.relative_to(real_build.out)
    home = main_page(real_build)
    assert '<h1 class="visually-hidden">' in home


def test_the_shared_script_is_one_cached_deferred_file(real_build):
    """Fix 6: the search panel, section links, votes and picture viewer (about 26 KB) were inlined in
    every page, so each page view downloaded them again. They are one file now, cached by the browser
    and renamed by its fingerprint (?v=) when it changes, so a new build is picked up at once."""
    import hashlib
    import shutil
    import subprocess
    script = (real_build.out / "site.js").read_text(encoding="utf-8")
    version = hashlib.sha256(script.encode("utf-8")).hexdigest()[:10]
    for rel in ("index.html", "posts/the-beacon-of-argynvostholt/index.html", "wiki/argynvost/index.html",
                "search/index.html", "map/index.html", "404.html"):
        html = main_page(real_build, rel)
        head = html.split("</head>", 1)[0]
        assert f'<script src="/site.js?v={version}" defer></script>' in head, rel
        for shared in ("ZOOMABLE", "a.heading-link", "var SearchMatch", "[data-search-open]", "[data-vote]"):
            assert shared not in html, (rel, shared)
    for shared in ("ZOOMABLE", "a.heading-link", "var SearchMatch", "[data-search-open]", "[data-vote]"):
        assert shared in script, shared
    assert "{{" not in script and "{%" not in script  # rendered, not the template
    node = shutil.which("node")
    if node:  # the file parses as JavaScript
        subprocess.run([node, "--check", str(real_build.out / "site.js")], check=True, capture_output=True)


def test_the_phone_menu_closes_when_the_window_widens():
    script = (ROOT / "templates" / "site.js").read_text(encoding="utf-8")
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert 'matchMedia("(min-width: 720px)")' in script and "hidePopover()" in script
    assert "@media (max-width: 719px)" in css  # the phone layout that the script's width mirrors

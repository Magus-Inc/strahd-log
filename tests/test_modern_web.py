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

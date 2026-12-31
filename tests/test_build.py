import json
import os
import re
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

import build
import yaml

ROOT = Path(build.__file__).resolve().parent

ATOM = "{http://www.w3.org/2005/Atom}"


def write_post(folder: Path, name: str, front: str, body: str = "Body.\n") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(f"---\n{front}---\n\n{body}", encoding="utf-8")


@pytest.fixture
def content(tmp_path):
    folder = tmp_path / "content"
    write_post(folder, "2024-01-09-first.md",
               "title: First Night\ndate: '2024-01-09T21:00:00-06:00'\nslug: first\ntags: [Barovia]\n",
               "## Arrival\n\n* **Mist:** thick\n\n> A quote\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\n"
               "![Icon](/favicon.svg)\n")
    write_post(folder, "2024-02-13-second.md",
               "title: 'Second: Wolves'\ndate: '2024-02-13T21:00:00-06:00'\ntagline: Wolves love them\n"
               "tags: [Barovia, Wolves]\n")
    write_post(folder, "2026-09-01-third.md", "title: Third & Last\ndate: '2026-09-01T17:00:00-05:00'\n")
    return folder


def test_split_front_matter():
    meta, body = build.split_front_matter("---\ntitle: 'A: B'\ntags: [x]\n---\n\nHello\n")
    assert meta == {"title": "A: B", "tags": ["x"]}
    assert body.strip() == "Hello"
    assert build.split_front_matter("No front matter") == ({}, "No front matter")


def test_parse_post_reads_fields_and_defaults_slug(content):
    post = build.parse_post(content / "2026-09-01-third.md")
    assert post.slug == "third"  # from the file name
    assert post.date == datetime.fromisoformat("2026-09-01T17:00:00-05:00")
    assert post.tags == [] and post.tagline == ""


def test_parse_post_requires_title(tmp_path):
    write_post(tmp_path, "2024-01-01-x.md", "date: '2024-01-01'\n")
    with pytest.raises(ValueError, match="title"):
        build.parse_post(tmp_path / "2024-01-01-x.md")


def test_build_writes_pages_feed_and_links(content, tmp_path):
    out = tmp_path / "public"
    posts = build.build(content, out, site_url="https://log.example")
    assert [p.slug for p in posts] == ["third", "second", "first"]

    for slug in ("first", "second", "third"):
        assert (out / "posts" / slug / "index.html").is_file()
    assert (out / "style.css").is_file()

    home = (out / "index.html").read_text(encoding="utf-8")
    assert home.index("Third &amp; Last") < home.index("Second: Wolves") < home.index("First Night")
    assert ">Latest<" in home and "September 1, 2026" in home
    assert 'id="y2024"' in home  # older sessions grouped by year
    assert "Wolves love them" in (out / "posts" / "second" / "index.html").read_text(encoding="utf-8")

    middle = (out / "posts" / "second" / "index.html").read_text(encoding="utf-8")
    assert 'href="/posts/first/"' in middle and 'href="/posts/third/"' in middle
    newest = (out / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    assert 'href="/posts/second/"' in newest and "Next &rarr;" not in newest

    first = (out / "posts" / "first" / "index.html").read_text(encoding="utf-8")
    assert '<h2 id="arrival" aria-labelledby="arrival-name"><span id="arrival-name">Arrival</span><a class="heading-link" href="#arrival"' in first and "<blockquote>" in first and "<table>" in first

    tags = (out / "tags" / "index.html").read_text(encoding="utf-8")
    assert 'id="barovia"' in tags and 'id="wolves"' in tags

    feed = ET.parse(out / "feed.xml").getroot()
    assert feed.tag == f"{ATOM}feed"
    entries = feed.findall(f"{ATOM}entry")
    assert [e.find(f"{ATOM}title").text for e in entries] == ["Third & Last", "Second: Wolves", "First Night"]
    assert entries[0].find(f"{ATOM}link").get("href") == "https://log.example/posts/third/"
    assert feed.find(f"{ATOM}updated").text == "2026-09-01T17:00:00-05:00"


@pytest.fixture
def real_site(real_build):
    """The whole blog, built from the repo's own posts, wiki and map (once per run, conftest.py)."""
    return real_build.out


def test_every_link_and_image_on_the_real_site_resolves(real_site):
    missing = set()
    for page in real_site.rglob("*.html"):
        html = re.sub(r"<script.*?</script>", "", page.read_text(encoding="utf-8"), flags=re.S)
        for url in re.findall(r'\b(?:href|src)="(/[^"#?]*)', html):
            target = real_site / url.lstrip("/")
            if url.endswith("/") or target.is_dir():
                target = target / "index.html"
            if not target.exists():
                missing.add(f"{page.relative_to(real_site).as_posix()} -> {url}")
    assert not missing, sorted(missing)[:20]


def test_schlopkht_page_features_the_picture_readers_voted_for(real_site):
    # 2026-10-31 the reader vote among six pictures picked picture 6; it is now his only picture.
    html = (real_site / "wiki" / "schlopkht" / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'src="(/images/schlopkht-ai(?:-\d)?\.jpg)"', html) == ["/images/schlopkht-ai-6.jpg"]
    assert "data-vote=" not in html
    assert "AI-generated" in html


def test_ai_disclaimers_on_the_real_site_are_quiet_credits(real_site):
    pages = [real_site / "wiki" / "schlopkht" / "index.html",
             *(p for p in (real_site / "posts").rglob("index.html") if "AI-generated" in p.read_text(encoding="utf-8"))]
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert '<p class="ai-credit">AI-generated' in html, page
        assert "<em>AI-generated" not in html, page


def test_post_npc_art_links_to_the_wiki_and_its_credit_names_who_it_is(real_site):
    html = (real_site / "posts" / "barovia-barovia" / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<a class="ai-picture" href="/wiki/ismark-kolyanovich/"[^>]*><img [^>]*ismark-kolyanovich-ai.jpg', html)
    assert 'AI-generated image of <a class="wiki-link" href="/wiki/ismark-kolyanovich/">Ismark Kolyanovich</a>' in html


def test_every_ai_picture_in_a_post_links_to_a_wiki_page(real_site):
    for page in (real_site / "posts").rglob("index.html"):
        html = page.read_text(encoding="utf-8")
        for img in re.findall(r'(?:<a [^>]*>)?<img [^>]*src="[^"]*-ai(?:-\d+|-portrait)?\.(?:jpe?g|png|webp)"', html):
            assert img.startswith('<a class="ai-picture" href="/wiki/'), (page, img)


def test_no_images_on_links_that_expire(real_site):
    # Discord attachment links carry an expiry (ex=...) and stop working, so their images go in static/.
    expiring = {page.relative_to(real_site).as_posix()
                for page in real_site.rglob("*.html")
                if re.search(r'src="https://cdn\.discordapp\.com/attachments/[^"]*\bex=', page.read_text(encoding="utf-8"))}
    assert not expiring, sorted(expiring)


def test_every_image_in_posts_and_wiki_has_alt_text(real_site):
    bare = set()
    for page in [*real_site.glob("posts/*/index.html"), *real_site.glob("wiki/*/index.html")]:
        html = re.sub(r"<script\b[^>]*>.*?</script>", "", page.read_text(encoding="utf-8"), flags=re.S)  # search cards are built in a script
        for img in re.findall(r"<img\b[^>]*>", html):
            if not re.search(r'\balt="[^"]', img) and "aria-hidden" not in img and "deck" not in img:
                bare.add(f"{page.relative_to(real_site).as_posix()}: {img[:120]}")
    assert not bare, sorted(bare)


def latest_card(index_html: str) -> str:
    return re.search(r'<li class="card session-card latest">.*?</li>', index_html, re.S).group(0)


def build_with_style(content, tmp_path, settings: str) -> Path:
    style = tmp_path / "post-style.yaml"
    style.write_text(settings, encoding="utf-8")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example", style_file=style)
    return out


def chronicle_card(index_html: str, slug: str) -> str:
    """The chronicle card that links to /posts/<slug>/."""
    for card in re.findall(r'<li class="card session-card">.*?</li>', index_html, re.S):
        if f"/posts/{slug}/" in card:
            return card
    raise AssertionError(f"no card for {slug}")


def test_tagline_looks_plain_and_cards_skip_it_when_not_set(content, tmp_path):
    out = build_with_style(content, tmp_path, "")
    post = (out / "posts" / "second" / "index.html").read_text(encoding="utf-8")
    assert '<p class="lede tagline tagline-plain">Wolves love them</p>' in post
    assert "card-tagline" not in chronicle_card((out / "index.html").read_text(encoding="utf-8"), "second")


@pytest.mark.parametrize("look", ["subtitle", "quote", "hand"])
def test_tagline_look_setting_marks_the_line_under_the_title(content, tmp_path, look):
    """Chris (2026-11-02): the tagline looked like ordinary text; the look is a post-style setting."""
    out = build_with_style(content, tmp_path, f"tagline-look: {look}\n")
    post = (out / "posts" / "second" / "index.html").read_text(encoding="utf-8")
    assert f'<p class="lede tagline tagline-{look}">Wolves love them</p>' in post
    assert f".tagline-{look}" in (out / "style.css").read_text(encoding="utf-8")


def test_chronicle_cards_show_the_tagline_above_the_teaser(content, tmp_path):
    out = build_with_style(content, tmp_path, "card-tagline: above-teaser\n")
    index = (out / "index.html").read_text(encoding="utf-8")
    card = chronicle_card(index, "second")
    assert card.index('<p class="card-tagline">Wolves love them</p>') < card.index('class="teaser"')
    assert "card-tagline" not in chronicle_card(index, "first")  # no tagline, nothing extra
    assert ".card-tagline" in (out / "style.css").read_text(encoding="utf-8")


def test_chronicle_cards_can_show_the_tagline_instead_of_the_teaser(content, tmp_path):
    out = build_with_style(content, tmp_path, "card-tagline: instead\n")
    index = (out / "index.html").read_text(encoding="utf-8")
    card = chronicle_card(index, "second")
    assert '<p class="card-tagline">Wolves love them</p>' in card and 'class="teaser"' not in card
    assert 'class="teaser"' in chronicle_card(index, "first")  # a post without a tagline keeps its teaser


def test_newest_session_is_the_first_card_not_a_separate_box(content, tmp_path):
    """Chris (2026-11-02): no "latest session" box; the newest session leads the chronicle list."""
    index = (build_with_style(content, tmp_path, "") / "index.html").read_text(encoding="utf-8")
    assert '<section class="hero"' not in index
    cards = re.findall(r'<li class="card session-card[^"]*">.*?</li>', index, re.S)
    assert len(cards) == 3 and "/posts/third/" in cards[0]
    assert 'class="card session-card latest"' in cards[0] and ">Latest<" in cards[0]
    assert ">Latest<" not in "".join(cards[1:])


def test_duplicate_slugs_fail(tmp_path):
    write_post(tmp_path, "2024-01-01-a.md", "title: A\ndate: '2024-01-01'\nslug: same\n")
    write_post(tmp_path, "2024-01-02-b.md", "title: B\ndate: '2024-01-02'\nslug: same\n")
    with pytest.raises(ValueError, match="duplicate"):
        build.load_posts(tmp_path)


def test_normalize_base_path():
    assert build.normalize_base_path("") == "/"
    assert build.normalize_base_path("/") == "/"
    assert build.normalize_base_path("strahd-log") == "/strahd-log/"
    assert build.normalize_base_path("/strahd-log") == "/strahd-log/"


def site_links(out: Path) -> list[str]:
    links = []
    for page in out.rglob("*.html"):
        text = re.sub(r"<script\b[^>]*>.*?</script>", "", page.read_text(encoding="utf-8"), flags=re.S)
        links += re.findall(r'(?:href|src)="([^"]*)"', text)
    return links


@pytest.mark.parametrize("base", ["/", "/strahd-log/"])
def test_every_internal_link_respects_base_path(content, tmp_path, base):
    out = tmp_path / "public"
    build.build(content, out, site_url="https://example.github.io", base_path=base)
    internal = [l for l in site_links(out) if not l.startswith(("http://", "https://", "#", "mailto:"))]
    assert internal, "expected some internal links"
    for link in internal:
        assert link.startswith(base), link
        target = out / link[len(base):].split("#")[0].split("?")[0]
        assert target.exists() or (target / "index.html").exists(), link

    feed = ET.parse(out / "feed.xml").getroot()
    root = "https://example.github.io" + base
    assert feed.find(f"{ATOM}id").text == root
    assert feed.find(f"{ATOM}entry").find(f"{ATOM}link").get("href") == root + "posts/third/"


def test_base_path_from_environment(content, tmp_path, monkeypatch):
    monkeypatch.setenv("BASE_PATH", "strahd-log")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://example.github.io")
    assert 'href="/strahd-log/style.css?v=' in (out / "index.html").read_text(encoding="utf-8")


def test_post_images_follow_base_path_and_are_absolute_in_feed(content, tmp_path):
    out = tmp_path / "public"
    build.build(content, out, site_url="https://example.github.io", base_path="/strahd-log/")
    page = (out / "posts" / "first" / "index.html").read_text(encoding="utf-8")
    assert '<img alt="Icon" src="/strahd-log/favicon.svg"' in page
    feed = (out / "feed.xml").read_text(encoding="utf-8")
    assert "https://example.github.io/strahd-log/favicon.svg" in feed


def test_tags_page_and_menu_link_only_when_posts_have_tags(tmp_path):
    write_post(tmp_path / "content", "2024-01-09-a.md", "title: A\ndate: '2024-01-09'\n")
    out = tmp_path / "public"
    build.build(tmp_path / "content", out, site_url="https://log.example")
    home = (out / "index.html").read_text(encoding="utf-8")
    assert not (out / "tags").exists() and 'href="/tags/"' not in home
    # The feed is still built, and linked from the footer rather than the menu.
    assert (out / "feed.xml").is_file()
    nav = home[home.index('<nav class="site-nav"'):home.index("</nav>")]
    assert "feed.xml" not in nav and "Tags" not in nav
    assert 'href="/feed.xml">Follow new sessions' in home[home.index("site-footer"):]


def test_tags_page_and_menu_link_appear_with_tags(content, tmp_path):
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    assert (out / "tags" / "index.html").is_file() and 'href="/tags/"' in (out / "index.html").read_text(encoding="utf-8")


def test_folded_post_keeps_its_old_address(tmp_path):
    root = tmp_path
    write_post(root / "content" / "posts", "2026-02-03-welcome.md", "title: Welcome Back\ndate: '2026-02-03'\n")
    (root / "data").mkdir()
    (root / "data" / "redirects.yaml").write_text("posts:\n  2026-02-03-notebook: 2026-02-03-welcome\n", encoding="utf-8")
    out = root / "public"
    build.build(root / "content" / "posts", out, site_url="https://x.example", base_path="/strahd-log/")
    stub = (out / "posts" / "notebook" / "index.html").read_text(encoding="utf-8")
    assert "url=/strahd-log/posts/welcome/" in stub and "Welcome Back" in stub
    assert not (out / "_redirects").exists()  # only GitHub Pages hosts the site; it ignores that file


def test_folded_wiki_page_keeps_its_old_address(tmp_path):
    root = tmp_path
    write_post(root / "content" / "posts", "2026-02-03-welcome.md", "title: Welcome Back\ndate: '2026-02-03'\n")
    (root / "content" / "wiki").mkdir(parents=True)
    (root / "content" / "wiki" / "zorya.md").write_text("---\ntitle: Zorya\ntype: creature\n---\n", encoding="utf-8")
    (root / "data").mkdir()
    (root / "data" / "redirects.yaml").write_text("wiki:\n  zora: zorya\n", encoding="utf-8")
    out = root / "public"
    build.build(root / "content" / "posts", out, site_url="https://x.example", base_path="/strahd-log/")
    stub = (out / "wiki" / "zora" / "index.html").read_text(encoding="utf-8")
    assert "url=/strahd-log/wiki/zorya/" in stub and "Zorya" in stub
    assert not (out / "_redirects").exists()


def test_redirect_to_an_unknown_post_fails(tmp_path):
    write_post(tmp_path / "content" / "posts", "2026-02-03-a.md", "title: A\ndate: '2026-02-03'\n")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "redirects.yaml").write_text("posts:\n  old: 2026-02-03-missing\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown post"):
        build.build(tmp_path / "content" / "posts", tmp_path / "public", site_url="https://x.example")


def test_custom_domain_lands_in_the_output(content, tmp_path):
    out = tmp_path / "public"
    build.build(content, out, site_url="https://owlbear.dicelore.quest")
    assert (out / "CNAME").read_text(encoding="utf-8").strip() == "owlbear.dicelore.quest"


def test_page_view_counter_only_when_configured(content, tmp_path, monkeypatch):
    monkeypatch.delenv("GOATCOUNTER", raising=False)
    build.build(content, tmp_path / "plain", site_url="https://log.example")
    assert "goatcounter" not in (tmp_path / "plain" / "index.html").read_text(encoding="utf-8")

    monkeypatch.setenv("GOATCOUNTER", "owlbear")
    build.build(content, tmp_path / "counted", site_url="https://log.example", base_path="/strahd-log/")
    for page in ("index.html", "posts/first/index.html", "404.html"):
        html = (tmp_path / "counted" / page).read_text(encoding="utf-8")
        assert "https://owlbear.goatcounter.com/count?p=" in html
        assert 'base = "/strahd-log/"' in html
        assert "gc.zgo.at" not in html  # the counter script is ours, not GoatCounter's


def test_page_view_counter_rejects_a_bad_code(content, tmp_path, monkeypatch):
    monkeypatch.setenv("GOATCOUNTER", "owlbear.goatcounter.com/x")
    with pytest.raises(ValueError, match="GOATCOUNTER"):
        build.build(content, tmp_path / "public")


def test_google_analytics_only_when_configured(content, tmp_path, monkeypatch):
    """Google Analytics 4 runs beside GoatCounter (Chris, 2026-11-04), turned on only by the publish
    workflow's GOOGLE_ANALYTICS measurement id, so local builds and previews never count."""
    monkeypatch.delenv("GOOGLE_ANALYTICS", raising=False)
    monkeypatch.setenv("GOATCOUNTER", "owlbear")
    build.build(content, tmp_path / "plain", site_url="https://log.example")
    plain = (tmp_path / "plain" / "index.html").read_text(encoding="utf-8")
    assert "googletagmanager" not in plain and "gtag(" not in plain
    assert "https://owlbear.goatcounter.com/count?p=" in plain

    monkeypatch.setenv("GOOGLE_ANALYTICS", "G-TEST123AB")
    build.build(content, tmp_path / "both", site_url="https://log.example")
    for page in ("index.html", "posts/first/index.html", "wiki/index.html", "404.html"):
        html = (tmp_path / "both" / page).read_text(encoding="utf-8")
        head = html.split("</head>")[0]
        assert '<script async src="https://www.googletagmanager.com/gtag/js?id=G-TEST123AB"></script>' in head, page
        assert 'gtag("config", "G-TEST123AB")' in head, page
        assert "https://owlbear.goatcounter.com/count?p=" in html, page  # GoatCounter stays as it was


def test_google_analytics_can_run_without_goatcounter(content, tmp_path, monkeypatch):
    monkeypatch.delenv("GOATCOUNTER", raising=False)
    monkeypatch.setenv("GOOGLE_ANALYTICS", "G-TEST123AB")
    build.build(content, tmp_path / "public", site_url="https://log.example")
    html = (tmp_path / "public" / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    assert "googletagmanager.com/gtag/js" in html and "goatcounter" not in html
    assert 'gtag("event", "read_" + step' in html  # the reading events still go to Google


@pytest.mark.parametrize("bad", ["UA-12345-1", "G-abc def", "G-X\"><script>", "https://g.co/G-1"])
def test_google_analytics_rejects_a_bad_id(content, tmp_path, monkeypatch, bad):
    monkeypatch.setenv("GOOGLE_ANALYTICS", bad)
    with pytest.raises(ValueError, match="GOOGLE_ANALYTICS"):
        build.build(content, tmp_path / "public")


def test_read_and_vote_events_also_go_to_google_analytics(content, tmp_path, monkeypatch):
    monkeypatch.setenv("GOATCOUNTER", "owlbear")
    monkeypatch.setenv("GOOGLE_ANALYTICS", "G-TEST123AB")
    static = tmp_path / "static"
    folder = static / "slides" / "2026-09-01-third"
    (folder / "gemini").mkdir(parents=True)
    for name in ("01.webp", "gemini/01.webp"):
        (folder / name).write_bytes(b"")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example", slides_static=static)
    html = (out / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    reading = html.split("// Reading:")[1].split("</script>")[0]
    assert '"/read" + path' in reading and 'gtag("event", "read_" + step' in reading
    script = (out / "site.js").read_text(encoding="utf-8")  # votes live in the shared script
    assert 'gtag("event", "vote"' in script and '"/vote" + path' in script


def test_sitemap_lists_every_page_worth_finding(content, tmp_path):
    """Search engines (Chris, 2026-11-04): sitemap.xml lists the home page, every post, the wiki and
    each wiki page, the map and tags pages, at their full addresses; never search, 404 or forwarding pages."""
    import xml.etree.ElementTree as ET
    out = tmp_path / "public"
    posts = build.build(content, out, site_url="https://log.example", base_path="/strahd-log/")
    tree = ET.fromstring((out / "sitemap.xml").read_text(encoding="utf-8"))
    assert tree.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset"
    urls = [u.text for u in tree.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    root = "https://log.example/strahd-log/"
    assert urls[0] == root
    assert {root + p.path for p in posts} <= set(urls)
    assert root + "wiki/" in urls and root + "tags/" in urls
    assert len(urls) == len(set(urls))
    assert not any(u.endswith(("search/", "404.html")) for u in urls)
    for url in urls:  # every listed address is a real page in the build
        page = out / url.removeprefix(root) / "index.html"
        assert page.is_file(), url


def _git(repo, *args, when=None):
    import subprocess
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    if when:
        env |= {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    subprocess.run(["git", "-C", str(repo), *args], check=True, env=env, capture_output=True)


def test_sitemap_gives_each_page_the_day_its_words_last_changed(content, tmp_path):
    """Google crawls a new site slowly (Chris, 2026-12-08: 355 pages "Discovered - currently not
    indexed"). <lastmod> tells it which pages changed; it trusts the dates only when they are true, so
    each page gets the last commit to its own file (a post's .md), and the home and tags pages the
    newest post."""
    import xml.etree.ElementTree as ET
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "posts", when="2026-01-02T10:00:00+00:00")
    third = content / "2026-09-01-third.md"
    third.write_text(third.read_text(encoding="utf-8") + "\nMore.\n", encoding="utf-8")
    _git(tmp_path, "commit", "-qam", "edit", when="2026-03-04T10:00:00+00:00")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    tree = ET.fromstring((out / "sitemap.xml").read_text(encoding="utf-8"))
    dates = {u.find(ns + "loc").text: getattr(u.find(ns + "lastmod"), "text", None) for u in tree}
    assert dates["https://log.example/posts/first/"] == "2026-01-02"
    assert dates["https://log.example/posts/third/"] == "2026-03-04"
    assert dates["https://log.example/"] == dates["https://log.example/tags/"] == "2026-03-04"


def test_sitemap_leaves_out_dates_it_cannot_know(content, tmp_path):
    """No history (not a git checkout, or a shallow one where every file looks changed in the last
    commit): no <lastmod> at all, since a wrong date teaches Google to ignore them."""
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    assert "<lastmod>" not in (out / "sitemap.xml").read_text(encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "posts")
    clone = tmp_path / "clone"
    import subprocess
    subprocess.run(["git", "clone", "-q", "--depth", "1", tmp_path.as_uri(), str(clone)], check=True, capture_output=True)
    assert build.last_changed([clone / "content" / "2026-09-01-third.md"]) == {}


def test_last_changed_skips_files_outside_the_repo_and_reads_any_name(tmp_path):
    """A file outside the checkout (an overridden data folder) must not cost the others their dates,
    and names with accents still match."""
    repo = tmp_path / "repo"
    (repo / "wiki").mkdir(parents=True)
    accented = repo / "wiki" / "zoë.md"
    accented.write_text("x", encoding="utf-8")
    (repo / "a.md").write_text("x", encoding="utf-8")
    outside = tmp_path / "outside.md"
    outside.write_text("x", encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "one", when="2026-05-06T10:00:00+00:00")
    days = build.last_changed([accented, repo / "a.md", outside])
    assert days == {accented.resolve(): "2026-05-06", (repo / "a.md").resolve(): "2026-05-06"}


def test_sitemap_dates_wiki_pages_from_their_own_files():
    """Wiki pages carry their file, so the sitemap can date them."""
    import wiki
    pages = wiki.load_wiki(ROOT / "content" / "wiki", build.split_front_matter)
    assert pages and all(p.file and p.file.is_file() for p in pages)


def test_publish_workflow_checks_out_full_history_for_sitemap_dates():
    """The sitemap dates come from git history, so the publish build needs all of it."""
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8"))
    checkout = next(s for s in data["jobs"]["build"]["steps"] if str(s.get("uses", "")).startswith("actions/checkout"))
    assert checkout["with"].get("fetch-depth") == 0


def test_robots_txt_points_search_engines_at_the_sitemap(content, tmp_path):
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    robots = (out / "robots.txt").read_text(encoding="utf-8")
    assert "User-agent: *" in robots and "Disallow: /\n" not in robots
    assert "Sitemap: https://log.example/sitemap.xml" in robots


def test_posts_describe_themselves_to_search_engines(content, tmp_path):
    """Each post carries schema.org BlogPosting data (headline, date, address, and its picture when it has one) so Google can
    show it as an article; the home page names the site."""
    import json
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    html = (out / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    data = json.loads(block.group(1))
    assert data["@context"] == "https://schema.org" and data["@type"] == "BlogPosting"
    assert data["mainEntityOfPage"] == data["url"] == "https://log.example/posts/third/"
    assert data["headline"] and data["datePublished"].startswith("2026-09-01")
    assert data["description"] and "image" not in data  # no picture in this post: no image (test_share.py)
    assert data["publisher"]["name"] == build.SITE_TITLE
    home = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',
                                (out / "index.html").read_text(encoding="utf-8"), re.S).group(1))
    assert home["@type"] == "WebSite" and home["url"] == "https://log.example/" and home["name"] == build.SITE_TITLE
    wiki_index = (out / "wiki" / "index.html").read_text(encoding="utf-8")
    assert "application/ld+json" not in wiki_index


def test_note_paragraphs_become_table_notes_in_the_margin():
    import article
    html = article.margin_notes("<p>We ran.</p><p>Note: [Meta details] The table laughed.</p><p>Not a Note: here</p>")
    assert html == ('<p>We ran.</p><aside class="margin-note" aria-label="From the table"><p>The table laughed.</p></aside>'
                    "<p>Not a Note: here</p>")


def test_find_slides_matches_the_post_file_name(content, tmp_path):
    posts = build.load_posts(content)
    folder = tmp_path / "static" / "slides" / "2026-09-01-third"
    folder.mkdir(parents=True)
    for name in ("02.webp", "01.webp", "deck.pdf", "notes.txt"):
        (folder / name).write_bytes(b"")
    build.find_slides(posts, tmp_path / "static")
    third = next(p for p in posts if p.slug == "third")
    assert third.slides == ["slides/2026-09-01-third/01.webp", "slides/2026-09-01-third/02.webp"]
    assert third.slides_pdf == "slides/2026-09-01-third/deck.pdf"
    assert all(not p.slides for p in posts if p is not third)


def test_a_second_deck_lives_in_a_subfolder_with_its_own_label(content, tmp_path):
    posts = build.load_posts(content)
    folder = tmp_path / "static" / "slides" / "2026-09-01-third"
    (folder / "gemini").mkdir(parents=True)
    for name in ("01.webp", "02.webp", "gemini/01.webp", "gemini/deck.pdf"):
        (folder / name).write_bytes(b"")
    (folder / "label.txt").write_text("NotebookLM\n", encoding="utf-8")
    (folder / "gemini" / "label.txt").write_text("Gemini\n", encoding="utf-8")
    build.find_slides(posts, tmp_path / "static")
    third = next(p for p in posts if p.slug == "third")
    assert [(d.label, d.key) for d in third.decks] == [("NotebookLM", "notebooklm"), ("Gemini", "gemini")]
    assert third.decks[1].slides == ["slides/2026-09-01-third/gemini/01.webp"]
    assert third.decks[1].pdf == "slides/2026-09-01-third/gemini/deck.pdf"


def test_second_line_of_label_txt_is_the_decks_subheading(content, tmp_path):
    posts = build.load_posts(content)
    folder = tmp_path / "static" / "slides" / "2026-09-01-third"
    (folder / "b").mkdir(parents=True)
    for name in ("01.webp", "b/01.webp"):
        (folder / name).write_bytes(b"")
    (folder / "label.txt").write_text("The Chronicle\nThe straight story of the fight\n", encoding="utf-8")
    (folder / "b" / "label.txt").write_text("Drowning Shadows\n", encoding="utf-8")
    build.find_slides(posts, tmp_path / "static")
    third = next(p for p in posts if p.slug == "third")
    assert [(d.label, d.key, d.note) for d in third.decks] == [
        ("The Chronicle", "the-chronicle", "The straight story of the fight"), ("Drowning Shadows", "drowning-shadows", "")]


def test_vote_buttons_count_through_goatcounter_without_cookies(content, tmp_path, monkeypatch):
    monkeypatch.setenv("GOATCOUNTER", "owlbear")
    static = tmp_path / "static"
    folder = static / "slides" / "2026-09-01-third"
    (folder / "gemini").mkdir(parents=True)
    for name in ("01.webp", "gemini/01.webp"):
        (folder / name).write_bytes(b"")
    (folder / "gemini" / "label.txt").write_text("Gemini", encoding="utf-8")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example", slides_static=static)
    html = (out / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    assert html.count('data-vote="') == 2
    script = (out / "site.js").read_text(encoding="utf-8")  # votes live in the shared script
    assert "https://owlbear.goatcounter.com/count?e=true" in script and '"/vote" + path' in script
    assert "document.cookie" not in html + script
    single = (out / "posts" / "second" / "index.html").read_text(encoding="utf-8")
    assert 'data-vote="' not in single


def test_posts_count_readers_through_goatcounter_events(content, tmp_path, monkeypatch):
    """Did anyone read it? Posts send started / halfway / finished events, each at most once per visit."""
    monkeypatch.setenv("GOATCOUNTER", "owlbear")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    html = (out / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    minutes = re.search(r"(\d+) min read", html).group(1)
    assert f'data-read-minutes="{minutes}"' in html  # "finished" needs half the shown reading time
    assert '"/read" + path' in html and "e=true" in html
    for step in ('"started"', '"halfway"', '"finished"'):
        assert step in html
    assert "visibilitychange" in html  # only time with the tab in front counts
    script = html.split("// Reading:")[1].split("</script>")[0]
    assert "cookie" not in script and "localStorage" not in script  # nothing kept in the browser
    home = (out / "index.html").read_text(encoding="utf-8")
    assert '"/read" + path' not in home  # posts only


def test_read_events_stay_off_without_the_counter(content, tmp_path, monkeypatch):
    monkeypatch.delenv("GOATCOUNTER", raising=False)
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    html = (out / "posts" / "third" / "index.html").read_text(encoding="utf-8")
    assert '"/read" + path' not in html


def test_wiki_page_with_two_ai_pictures_gets_a_vote(content, tmp_path, monkeypatch):
    monkeypatch.setenv("GOATCOUNTER", "owlbear")
    wiki_dir = tmp_path / "wiki"
    wiki_dir.mkdir()
    (wiki_dir / "ismark.md").write_text(
        "---\ntitle: Ismark\ntype: npc\n---\n\n![Ismark in a tavern](/images/ismark-ai.jpg)\n\n"
        "![Ismark in a tavern](/images/ismark-ai-2.jpg)\n\n*AI-generated images.*\n", encoding="utf-8")
    (wiki_dir / "izek.md").write_text(
        "---\ntitle: Izek\ntype: npc\n---\n\n![Izek](/images/izek-ai.jpg)\n", encoding="utf-8")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example", wiki_dir=wiki_dir)
    ismark = (out / "wiki" / "ismark" / "index.html").read_text(encoding="utf-8")
    assert ismark.count('data-vote="') == 2 and "goatcounter.com/count" in ismark
    assert 'data-vote="' not in (out / "wiki" / "izek" / "index.html").read_text(encoding="utf-8")


def test_bot_corpus_lists_posts_oldest_first_without_player_names(content, tmp_path):
    wiki_dir = tmp_path / "wiki"
    wiki_dir.mkdir()
    (wiki_dir / "malron.md").write_text("---\ntitle: Malron\ntype: character\nplayer: Chris\n"
                                         "summary: A cleric.\n---\n\nPriest of Lathander.\n", encoding="utf-8")
    write_post(content, "2026-09-08-fourth.md", "title: Fourth\ndate: '2026-09-08T17:00:00-05:00'\n",
               "## At a Glance:\n\n* **Wolves:** Malron *wins*.\n\nWe met wolves.\n")
    out = tmp_path / "public"
    build.build(content, out, site_url="https://example.org", wiki_dir=wiki_dir)
    corpus = json.loads((out / "bot" / "corpus.json").read_text(encoding="utf-8"))
    assert [p["date"] for p in corpus["posts"]] == ["2024-01-09", "2024-02-13", "2026-09-01", "2026-09-08"]
    last = corpus["posts"][-1]
    assert last["url"] == "https://example.org/posts/fourth/"
    assert last["glance"] == ["Wolves: Malron wins."]
    assert last["wiki"] == ["malron"]
    assert "We met wolves." in last["text"]
    assert corpus["wiki"][0]["summary"] == "A cleric."
    assert "Chris" not in json.dumps(corpus)


def test_footer_license_line_is_clean_and_names_no_one(content, tmp_path):
    out = tmp_path / "public"
    build.build(content, out, site_url="https://log.example")
    page = (out / "index.html").read_text(encoding="utf-8")
    legal = re.findall(r'<p class="legal">(.*?)</p>', page, re.S)[-1]
    assert legal.endswith("The site&rsquo;s code is all rights reserved.")
    # Every entity is whole ("&rsquo;", never a stray "rsquo;"), and real names stay off the site's pages.
    assert not re.search(r"(?<!&)\b(?:rsquo|copy|amp);", page)
    assert "O&rsquo;Toole" not in page and "Christopher" not in page


def test_full_screen_slides_use_the_whole_screen_and_fade_their_controls():
    css = (build.ROOT / "static" / "style.css").read_text(encoding="utf-8")
    script = (build.ROOT / "templates" / "post.html").read_text(encoding="utf-8")
    # The slide may fill the screen: dots sit over its bottom edge instead of below it.
    assert "max-height: 100dvh" in css
    assert re.search(r"\.deck\.open \.deck-dots \{[^}]*position: absolute", css)
    # Dots, close button and arrows fade out once quiet, and come back on each slide change.
    assert re.search(r"\.deck\.open\.quiet \.deck-dots,[^{]*\.deck\.open\.quiet \.deck-close[^{]*\{[^}]*opacity: 0", css)
    assert "QUIET_AFTER = 2000" in script and "wake()" in script
    # Where the browser allows it, its own bars are hidden too, and leaving that closes the view.
    assert "requestFullscreen" in script and "fullscreenchange" in script
    # A rotation re-fits the open slide.
    assert 'addEventListener("resize"' in script


def test_closing_full_screen_slides_returns_to_the_strip():
    # Chris: after leaving a full-screen slide he was often further down the page.
    template = (build.ROOT / "templates" / "post.html").read_text(encoding="utf-8")
    assert 'frame.scrollIntoView({block: "center"})' in template and "returnUntil" in template


# --- list badges: which sessions have slides and which wiki pages have pictures -----------------

def test_slide_count_adds_up_every_deck(content, tmp_path):
    posts = build.load_posts(content)
    folder = tmp_path / "static" / "slides" / "2026-09-01-third"
    (folder / "gemini").mkdir(parents=True)
    for name in ("01.webp", "02.webp", "gemini/01.webp"):
        (folder / name).write_bytes(b"")
    build.find_slides(posts, tmp_path / "static")
    by_slug = {p.slug: p for p in posts}
    assert by_slug["third"].slide_count == 3
    assert by_slug["first"].slide_count == 0


def test_wiki_page_counts_its_pictures():
    import wiki
    page = wiki.WikiPage(slug="aera", title="Aera", body_md=(
        "## Description\n\n![Aera with Zorya](/images/aera-ai-portrait.jpg)\n\nText.\n\n"
        "![Second look](/images/aera-2.jpg)\n\n[not a picture](/wiki/zorya/)\n"))
    assert page.pictures == ["/images/aera-ai-portrait.jpg", "/images/aera-2.jpg"]
    assert wiki.WikiPage(slug="grom", title="Grom", body_md="No art yet.\n").pictures == []


@pytest.fixture
def badge_site(tmp_path):
    """Three sessions (the newest and the oldest have slides) and three wiki pages: one with a picture,
    one with none, one whose picture file is missing."""
    from PIL import Image
    root = tmp_path
    posts = root / "content" / "posts"
    write_post(posts, "2026-01-01-old.md", "title: Old Deck\ndate: '2026-01-01'\ntags: [Barovia]\n", "Aera ran.\n")
    write_post(posts, "2026-02-01-plain.md", "title: No Deck\ndate: '2026-02-01'\ntags: [Barovia]\n", "Aera hid.\n")
    write_post(posts, "2026-03-01-new.md", "title: New Deck\ndate: '2026-03-01'\n", "Aera fought.\n")
    wiki_dir = root / "content" / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "aera.md").write_text("---\ntitle: Aera\ntype: character\nsummary: Wood-elf Rogue\n---\n\n"
                                      "![Aera](/images/aera.jpg)\n\n![Aera again](/images/aera-2.jpg)\n", encoding="utf-8")
    (wiki_dir / "grom.md").write_text("---\ntitle: Grom\ntype: character\n---\n\nNo art yet.\n", encoding="utf-8")
    (wiki_dir / "solo.md").write_text("---\ntitle: Solo\ntype: npc\n---\n\n![Solo](/images/solo.jpg)\n", encoding="utf-8")
    (wiki_dir / "lost.md").write_text("---\ntitle: Lost\ntype: npc\n---\n\n![Gone](/images/gone.jpg)\n", encoding="utf-8")
    static = root / "static"
    (static / "images").mkdir(parents=True)
    Image.new("RGB", (800, 1000), "red").save(static / "images" / "aera.jpg")
    Image.new("RGB", (800, 1000), "blue").save(static / "images" / "aera-2.jpg")
    Image.new("RGB", (600, 400), "green").save(static / "images" / "solo.jpg")
    for name, count in (("2026-01-01-old", 2), ("2026-03-01-new", 3)):
        (static / "slides" / name).mkdir(parents=True)
        for i in range(count):
            (static / "slides" / name / f"0{i + 1}.webp").write_bytes(b"")
    out = root / "public"
    build.build(posts, out, site_url="https://x.example", wiki_dir=wiki_dir, slides_static=static)
    return out


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def card_for(html: str, title: str) -> str:
    return next(c for c in re.findall(r'<li class="card[^"]*".*?</li>', html, re.S) if f">{title}<" in c)


def test_home_cards_mark_sessions_with_slides(badge_site):
    home = read(badge_site / "index.html")
    old = card_for(home, "Old Deck")
    assert '<span class="slides-tag"' in old and "2 slides" in old and "<svg" in old
    assert "slides-tag" not in card_for(home, "No Deck")


def test_latest_session_card_shows_its_slides(badge_site):
    hero = latest_card(read(badge_site / "index.html"))
    assert "New Deck" in hero and "3 slides" in hero and "slides-tag" in hero


def test_tags_page_and_appears_in_list_mark_sessions_with_slides(badge_site):
    tags = read(badge_site / "tags" / "index.html")
    old_row = next(li for li in tags.split("<li>") if "Old Deck" in li)
    plain_row = next(li for li in tags.split("<li>") if "No Deck" in li)
    assert "2 slides" in old_row and "slides-tag" not in plain_row
    appears = read(badge_site / "wiki" / "aera" / "index.html").split('class="appears-in"')[1]
    assert "3 slides" in appears and "2 slides" in appears


def test_one_slide_is_singular(content, tmp_path):
    static = tmp_path / "static"
    (static / "slides" / "2026-09-01-third").mkdir(parents=True)
    (static / "slides" / "2026-09-01-third" / "01.webp").write_bytes(b"")
    (static / "slides" / "2024-02-13-second").mkdir(parents=True)
    (static / "slides" / "2024-02-13-second" / "01.webp").write_bytes(b"")
    build.build(content, tmp_path / "public", site_url="https://x.example", slides_static=static)
    card = card_for(read(tmp_path / "public" / "index.html"), "Second: Wolves")
    assert "1 slide<" in card


def test_wiki_cards_show_a_thumbnail_of_the_first_picture(badge_site):
    from PIL import Image
    index = read(badge_site / "wiki" / "index.html")
    aera = card_for(index, "Aera")
    assert 'class="pic-thumb"' in aera and 'src="/images/thumbs/aera.webp"' in aera
    assert 'loading="lazy"' in aera and 'alt="Aera"' in aera  # its picture's description (2026-12-31)
    assert "2 pictures" in aera  # the count, for screen readers and as the corner number
    assert "pic-thumb" not in card_for(index, "Grom")
    assert "pic-thumb" not in card_for(index, "Lost")  # its picture file is missing: no broken image
    with Image.open(badge_site / "images" / "thumbs" / "aera.webp") as thumb:
        assert max(thumb.size) <= 240 and thumb.size[0] < thumb.size[1]


def test_search_index_carries_slides_and_thumbnails(badge_site):
    entries = {e["t"]: e for e in json.loads(read(badge_site / "search-index.json"))}
    assert entries["Old Deck"]["s"] == 2 and "s" not in entries["No Deck"]
    assert entries["Aera"]["p"] == "images/thumbs/aera.webp" and entries["Aera"]["n"] == 2
    assert "p" not in entries["Grom"] and "p" not in entries["Lost"]


def test_search_and_map_pages_draw_the_badges():
    search = (build.ROOT / "templates" / "_search_results.js").read_text(encoding="utf-8")  # the search page's and panel's cards
    assert "slides-tag" in search and "pic-thumb" in search
    assert "slides-tag" in (build.ROOT / "templates" / "map.html").read_text(encoding="utf-8")


def test_badges_are_styled_for_phone_and_desktop():
    css = (build.ROOT / "static" / "style.css").read_text(encoding="utf-8")
    for selector in (".slides-tag", ".pic-badge", ".pic-thumb", ".pic-count", ".wiki-card.has-pic"):
        assert selector in css


def test_stylesheet_link_changes_when_the_css_changes(content, tmp_path):
    """Phones keep style.css for up to 10 minutes; a new link makes them fetch the new one at once."""
    import hashlib
    out = tmp_path / "public"
    build.build(content, out, site_url="https://x.example")
    digest = hashlib.sha256((build.ROOT / "static" / "style.css").read_bytes()).hexdigest()[:10]
    assert f'href="/style.css?v={digest}"' in read(out / "index.html")


def test_badge_icons_stay_small_even_without_the_stylesheet():
    """An old cached stylesheet must not turn an icon into a big black box."""
    for name in ("_badges.html", "_search_results.js", "_search_panel.html", "base.html", "map.html"):
        text = (build.ROOT / "templates" / name).read_text(encoding="utf-8")
        for svg in re.findall(r'<svg class="badge-icon"[^>]*>', text):
            assert 'width="14"' in svg and 'height="14"' in svg and 'fill="none"' in svg and 'stroke="currentColor"' in svg


def test_tapping_a_thumbnail_opens_the_page():
    """The thumbnail sits over the card's whole-card link, so it must let taps through to it."""
    css = (build.ROOT / "static" / "style.css").read_text(encoding="utf-8")
    rule = re.search(r"\n\.pic-badge \{([^}]*)\}", css).group(1)
    assert "pointer-events: none" in rule


def test_picture_count_shows_under_the_thumbnail_only_for_two_or_more(badge_site):
    index = read(badge_site / "wiki" / "index.html")
    aera = card_for(index, "Aera")
    thumb_box = re.search(r'<span class="pic-thumb">(.*?)</span>', aera, re.S).group(1)
    assert "pic-count" not in thumb_box  # not over the picture
    assert re.search(r"<span class=\"pic-thumb\">.*?</span><span class=\"pic-count\"[^>]*>.*?2</span>", aera, re.S)
    solo = card_for(index, "Solo")
    assert 'class="pic-thumb"' in solo and "pic-count" not in solo


def test_search_shows_the_picture_count_only_for_two_or_more():
    search = (build.ROOT / "templates" / "_search_results.js").read_text(encoding="utf-8")
    assert "h.e.n > 1" in search


def test_picture_count_is_the_icon_and_number_only(badge_site):
    aera = card_for(read(badge_site / "wiki" / "index.html"), "Aera")
    count = re.search(r'<span class="pic-count"([^>]*)>(.*?)</span>', aera, re.S)
    assert 'aria-label="2 pictures"' in count.group(1)
    assert re.fullmatch(r"<svg[^>]*>.*</svg>2", count.group(2), re.S)  # no word, just icon and number
    search = (build.ROOT / "templates" / "_search_results.js").read_text(encoding="utf-8")
    assert "PICTURE_ICON + h.e.n + \"</span>\"" in search


def test_real_map_and_wiki_share_session_numbers(real_site):
    """Map markers carry the same session numbers as the wiki citations, and every session is on the map."""
    posts = sorted(build.load_posts(build.ROOT / "content" / "posts"), key=lambda p: (p.date, p.slug))
    number = {p.slug: i for i, p in enumerate(posts, 1)}
    map_page = (real_site / "map" / "index.html").read_text(encoding="utf-8")
    listed = dict((s, int(n)) for n, s in re.findall(r'class="num" href="[^"]+"[^>]*>(\d+)</a><a href="/posts/([^"]+)/"', map_page))
    assert listed and all(number[s] == n for s, n in listed.items())
    assert listed == number  # Skeletal Rider sits at Tser Pool (Chris, 2026-11-01)
    last = max(listed.values())
    assert f'max="{last}" value="{last}"' in map_page
    # The slider's "Session N" line can name every session up to the last on the map, by number.
    data = json.loads(re.search(r"var data = (.*);\n", map_page).group(1))
    assert len(data["legs"]) >= last and data["legs"][number["skeletal-rider"] - 1]["u"] == "posts/skeletal-rider/"
    # Wiki pages cite by the same number, and no "(Post Title)" bracket is left in a page's text.
    icon = (real_site / "wiki" / "icon-of-dawns-grace" / "index.html").read_text(encoding="utf-8")
    prose = icon.split('<div class="prose">', 1)[1].split("</div>", 1)[0]
    cites = re.findall(r'<a class="cite" href="/posts/([^"]+)/"[^>]*>(\d+)</a>', prose)
    assert cites and all(number[s] == int(n) for s, n in cites)
    left = [p.relative_to(real_site).as_posix() for p in (real_site / "wiki").rglob("index.html")
            if re.search(r'\(<a href="/posts/', p.read_text(encoding="utf-8").split('<div class="prose">', 1)[-1].split("</div>", 1)[0])]
    assert left == []


def test_place_card_close_button_stays_in_view_while_the_card_scrolls():
    """Chris 2026-11-01: on a phone the card's X scrolled away with a long session list."""
    css = (build.ROOT / "static" / "style.css").read_text(encoding="utf-8")
    rule = re.search(r"\n\.place-close \{([^}]*)\}", css).group(1)
    assert "position: sticky" in rule and "top: 0" in rule and "z-index" in rule
    assert "position: absolute" not in rule


@pytest.fixture
def picture_site(tmp_path):
    """Two posts with pictures (one names its feature picture) and one without."""
    from PIL import Image
    root = tmp_path / "site"
    posts = root / "content" / "posts"
    write_post(posts, "2026-01-01-one.md", "title: One Picture\ndate: '2026-01-01'\n",
               "## Story\n\nWe walked.\n\n![A misty road](/images/road.jpg)\n")
    write_post(posts, "2026-02-01-two.md", "title: Two Pictures\ndate: '2026-02-01'\nfeature: hag.jpg\n",
               "## Story\n\nWe ran.\n\n![A crow](/images/crow.jpg)\n\nThen we fought.\n\n![The hag](/images/hag.jpg)\n")
    write_post(posts, "2026-03-01-none.md", "title: No Picture\ndate: '2026-03-01'\n", "## Story\n\nWe slept.\n")
    static = root / "static"
    (static / "images").mkdir(parents=True)
    Image.new("RGB", (1200, 900), "gray").save(static / "images" / "road.jpg")
    Image.new("RGB", (800, 1000), "black").save(static / "images" / "crow.jpg")
    Image.new("RGB", (800, 1000), "green").save(static / "images" / "hag.jpg")
    out = root / "public"
    build.build(posts, out, site_url="https://x.example", wiki_dir=root / "content" / "wiki", slides_static=static)
    return out


def test_home_cards_show_the_posts_feature_picture(picture_site):
    """Idea 1 of the blog review (Chris, 2026-11-04): each session card shows its feature picture."""
    from PIL import Image
    home = read(picture_site / "index.html")
    one = card_for(home, "One Picture")
    assert 'class="card-pic"' in one and 'src="/images/cards/post-one.webp"' in one
    # the picture's own description: the title beside it does not say what it shows (2026-12-31)
    assert 'alt="A misty road"' in one and 'loading="lazy"' in one
    two = card_for(home, "Two Pictures")
    assert 'src="/images/cards/post-two.webp"' in two and 'alt="The hag"' in two
    with Image.open(picture_site / "images" / "cards" / "post-two.webp") as pic:
        assert pic.getpixel((pic.width // 2, pic.height // 2))[1] > 100  # the green hag, not the black crow
        assert pic.width <= build.CARD_PIC_WIDTH
    assert "card-pic" not in card_for(home, "No Picture")


def test_card_pictures_are_styled_to_sit_on_top_of_the_card():
    css = (build.ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.card-pic\s*\{[^}]*aspect-ratio", css)
    assert re.search(r"\.card-pic img\s*\{[^}]*object-fit:\s*cover", css)


def test_card_pictures_follow_the_base_path_and_load_the_first_one_first(picture_site, tmp_path):
    posts = picture_site.parent / "content" / "posts"
    out = tmp_path / "preview"
    build.build(posts, out, site_url="https://x.example", base_path="/pr-preview/pr-1/",
                wiki_dir=picture_site.parent / "content" / "wiki", slides_static=picture_site.parent / "static")
    home = read(out / "index.html")
    assert 'src="/pr-preview/pr-1/images/cards/post-one.webp"' in card_for(home, "One Picture")
    # The newest card with a picture sits above the fold: fetched at once, the rest lazily.
    first = re.findall(r'<div class="card-pic"><img [^>]*>', home)
    assert 'loading="eager"' in first[0] and all('loading="lazy"' in tag for tag in first[1:])


def test_card_picture_of_a_see_through_png_sits_on_the_dark_background(tmp_path):
    from PIL import Image
    posts = tmp_path / "content" / "posts"
    write_post(posts, "2026-01-01-ghost.md", "title: Ghost\ndate: '2026-01-01'\nfeature: missing.jpg\n",
               "## Story\n\nBoo.\n\n![A ghost](/images/ghost.png)\n")
    static = tmp_path / "static"
    (static / "images").mkdir(parents=True)
    Image.new("RGBA", (400, 300), (255, 255, 255, 0)).save(static / "images" / "ghost.png")
    out = tmp_path / "public"
    build.build(posts, out, site_url="https://x.example", wiki_dir=tmp_path / "content" / "wiki", slides_static=static)
    # A feature name that matches no picture falls back to the first picture.
    with Image.open(out / "images" / "cards" / "post-ghost.webp") as pic:
        assert sum(pic.convert("RGB").getpixel((10, 10))) < 150  # dark, not white or garbage


def test_small_copy_makes_a_webp_no_wider_than_asked(tmp_path):
    from PIL import Image
    source = tmp_path / "big.png"
    Image.new("RGBA", (1200, 1600), (200, 30, 60, 128)).save(source)
    rel = build.small_copy(source, tmp_path / "out", 400)
    assert rel == "images/small/big-400.webp"
    with Image.open(tmp_path / "out" / rel) as image:
        assert image.format == "WEBP" and image.size == (400, 533) and image.mode == "RGB"


def test_small_copy_never_makes_a_picture_bigger(tmp_path):
    from PIL import Image
    source = tmp_path / "little.jpg"
    Image.new("RGB", (300, 200), "red").save(source)
    with Image.open(tmp_path / "out" / build.small_copy(source, tmp_path / "out", 800)) as image:
        assert image.size == (300, 200)


def test_start_pictures_with_the_same_name_get_their_own_copies(tmp_path):
    """images/full/x.jpg and images/x.png must not overwrite one small copy (review, 2026-11-04)."""
    from types import SimpleNamespace
    from PIL import Image
    static = tmp_path / "static"
    (static / "images" / "full").mkdir(parents=True)
    Image.new("RGB", (900, 600), "red").save(static / "images" / "x.png")
    Image.new("RGB", (900, 600), "blue").save(static / "images" / "full" / "x.jpg")
    page = SimpleNamespace(small={}, hero="images/x.png", chapters=[SimpleNamespace(picture="images/full/x.jpg")],
                           party=[])
    build.make_start_pictures(page, static, tmp_path / "out")
    files = [f for copies in page.small.values() for f, _ in copies]
    assert len(files) == len(set(files)) == 3
    with Image.open(tmp_path / "out" / page.small["images/x.png"][0][0]) as image:
        assert image.getpixel((5, 5))[0] > 200  # still the red one


def test_a_tall_feature_picture_card_stays_at_most_twice_as_tall_as_wide(tmp_path):
    from PIL import Image
    with Image.new("RGB", (1000, 5000), "red") as image:
        assert build.flat_rgb(image, build.CARD_PIC_WIDTH, build.CARD_PIC_WIDTH * 2).size == (256, 1280)


def test_sitemap_lists_every_real_page(real_build):
    """Every page the real build writes is in sitemap.xml, so a new kind of page can't be left out
    again (Start here was, until 2026-11-15). Only search, 404 and forwarding pages stay out."""
    import re
    sitemap = (real_build.out / "sitemap.xml").read_text(encoding="utf-8")
    listed = set(re.findall(r"<loc>(.*?)</loc>", sitemap))
    pages = set()
    for page in real_build.out.rglob("index.html"):
        if 'http-equiv="refresh"' in page.read_text(encoding="utf-8"):
            continue  # a forwarding page from an old address
        path = page.parent.relative_to(real_build.out).as_posix()
        pages.add(real_build.site_url + "/" + ("" if path == "." else path + "/"))
    pages.discard(real_build.site_url + "/search/")
    assert sorted(pages - listed) == []
    assert sorted(listed - pages) == []

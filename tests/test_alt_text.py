"""Every picture says what it shows (Chris, 2026-12-31: Bing listed 54 home page pictures with no
alt text, the session cards; then the wiki index and Start here: "lets fix all alt tags for images on
all pages please").

A picture's alt text is what a screen reader reads and what a search engine indexes, and on article
pages it is also the hover tooltip. No picture on the site has an empty alt: home cards read their
feature picture's description, Start here chapters the wiki's, and wiki thumbnails and party faces
the description their page gives that picture (else the page's title, `WikiPage.alt_for`).
"""
from html.parser import HTMLParser

import pytest

import build
import start

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Pictures(HTMLParser):
    """Collects every <img> as [src, alt or None, inside aria-hidden, words of the link it sits in]."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []  # open tags, and whether each hides from screen readers
        self.links: list[list[str]] = []  # words of each open link, innermost last
        self.found: list[list] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "img":
            hidden = any(h for _, h in self.stack)
            self.found.append([attrs.get("src", ""), attrs.get("alt"), hidden, self.links[-1] if self.links else None])
            return
        if tag in VOID:
            return
        self.stack.append((tag, attrs.get("aria-hidden") == "true"))
        if tag == "a":
            self.links.append([])

    def handle_endtag(self, tag):
        if tag in VOID or not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, _ = self.stack.pop()
            if t == "a" and self.links:
                self.links.pop()
            if t == tag:
                break

    def handle_data(self, data):
        for link in self.links:
            link.append(data)


def pictures_in(html: str) -> list[tuple[str, str | None, bool, str]]:
    """(src, alt, hidden, link words) for every picture; link words are "" outside a link."""
    parser = Pictures()
    parser.feed(html)
    return [(src, alt, hidden, " ".join(words).strip() if words is not None else "")
            for src, alt, hidden, words in parser.found]


def problems(html: str) -> list[str]:
    bad = []
    for src, alt, _, _ in pictures_in(html):
        if alt is None:
            bad.append(f"{src}: no alt attribute")
        elif not alt.strip():
            bad.append(f"{src}: empty alt")
    return bad


def test_problems_finds_a_card_picture_with_no_description():
    html = '<li class="card"><div class="card-pic"><img src="/images/cards/post-x.webp" alt=""></div>' \
           '<h4><a href="/posts/x/">Barovia, Barovia</a></h4></li>'
    assert problems(html) == ["/images/cards/post-x.webp: empty alt"]


def test_problems_finds_a_picture_with_no_alt_at_all():
    assert problems('<p><img src="/images/a.jpg"></p>') == ["/images/a.jpg: no alt attribute"]


def test_problems_finds_empty_alt_even_beside_a_name():
    html = ('<a href="/wiki/malron/"><img src="/images/small/malron-400.webp" alt=""><strong>Malron</strong></a>'
            '<span aria-hidden="true"><img src="/images/thumbs/aera.webp" alt=""></span>')
    assert problems(html) == ["/images/small/malron-400.webp: empty alt", "/images/thumbs/aera.webp: empty alt"]


def test_alt_for_reads_the_pages_own_description_else_its_title():
    import wiki
    page = wiki.WikiPage(slug="aera", title="Aera Emberwind",
                         body_md="![Aera &amp; her bow, in green](/images/aera-ai.jpg)\n\n![](/images/aera-2.jpg)")
    assert page.alt_for("/images/aera-ai.jpg") == "Aera & her bow, in green"
    assert page.alt_for("/images/aera-2.jpg") == "Aera Emberwind"


def test_wiki_index_thumbnails_describe_their_picture(real_build):
    html = (real_build.out / "wiki" / "index.html").read_text(encoding="utf-8")
    thumbs = [alt for src, alt, _, _ in pictures_in(html) if "/images/thumbs/" in src]
    assert len(thumbs) >= 100 and all(alt and alt.strip() for alt in thumbs)
    assert any(alt.startswith("Ismark") for alt in thumbs)


def test_every_picture_on_the_real_site_says_what_it_shows(real_build):
    bad = []
    for page in sorted(real_build.out.rglob("*.html")):
        rel = page.relative_to(real_build.out).as_posix()
        bad += [f"{rel}: {p}" for p in problems(page.read_text(encoding="utf-8"))]
    assert not bad, "pictures with no description:\n" + "\n".join(bad[:40])


def test_home_cards_describe_their_feature_picture(real_build):
    """The card's picture reads the same description as the picture in the post itself."""
    html = (real_build.out / "index.html").read_text(encoding="utf-8")
    cards = [(src, alt) for src, alt, _, _ in pictures_in(html) if "/images/cards/" in src]
    assert len(cards) >= 50
    by_card = {p.card_pic: p.card_alt for p in real_build.posts if p.card_pic}
    for src, alt in cards:
        assert alt == by_card[src.lstrip("/")], src
    ismark = next(p for p in real_build.posts if p.slug.startswith("barovia-barovia"))
    assert ismark.card_alt.startswith("Ismark")


def test_make_card_pictures_keeps_the_feature_pictures_description(tmp_path):
    from PIL import Image
    static, out = tmp_path / "static", tmp_path / "out"
    (static / "images").mkdir(parents=True)
    Image.new("RGB", (40, 30), "red").save(static / "images" / "a.jpg")
    Image.new("RGB", (40, 30), "blue").save(static / "images" / "b.jpg")
    post = build.Post(slug="x", title="X", date=None, body_md="![First one](/images/a.jpg)\n\n"
                      "words\n\n![The feature, &amp; more](/images/b.jpg)", feature="b.jpg")
    build.make_card_pictures([post], static, out)
    assert post.card_pic == "images/cards/post-x.webp"
    assert post.card_alt == "The feature, & more"


def test_start_chapters_describe_their_picture(real_build):
    html = (real_build.out / "start" / "index.html").read_text(encoding="utf-8")
    chapters = [alt for src, alt, _, link in pictures_in(html) if "/images/small/" in src and not link]
    assert len(chapters) >= 6
    assert all(alt and alt.strip() for alt in chapters)


def test_chapter_picture_takes_the_wiki_pictures_description():
    class Page:
        body_md = "![Durst Manor looming out of the mist](/images/durst-manor-ai.jpg)\n\ntext"
    assert start.picture_alt("images/durst-manor-ai.jpg", [Page()]) == "Durst Manor looming out of the mist"
    assert start.picture_alt("images/nowhere.jpg", [Page()]) == ""


@pytest.mark.parametrize("bad", ['<img src="/a.jpg" alt="  ">'])
def test_blank_alt_counts_as_empty(bad):
    assert problems(bad)


def test_no_template_or_script_writes_an_empty_alt():
    """Pictures the browser adds (search result thumbnails) need alt text too; they use the result's title."""
    from pathlib import Path
    templates = Path(__file__).resolve().parent.parent / "templates"
    found = [f.name for f in templates.iterdir() if f.is_file() and 'alt=""' in f.read_text(encoding="utf-8")]
    assert not found
    assert "alt=\"' + esc(h.e.t) + '\"" in (templates / "_search_results.js").read_text(encoding="utf-8")

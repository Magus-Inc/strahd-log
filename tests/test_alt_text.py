"""Every picture says what it shows (Chris, 2026-12-31: Bing listed 54 home page pictures with no
alt text, the session cards).

A picture's alt text is what a screen reader reads and what a search engine indexes, and on article
pages it is also the hover tooltip. An empty alt (alt="") is kept only where words beside the picture
already name what it shows, so a description would only repeat them:

- inside a link whose own words name it (Start here's party faces, above each name), or
- inside something hidden from screen readers (aria-hidden, the home page's row of party faces), or
- a small face or thumbnail (images/thumbs/) on a card whose title is that page's name (the wiki index).

Home page cards and Start here's chapter pictures show a scene the card's title does not name (the
card "Barovia, Barovia" shows Ismark), so they carry the feature picture's own description.
"""
from html.parser import HTMLParser

import pytest

import build
import start

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
NAMED_BESIDE = "/images/thumbs/"  # faces and list-card thumbnails, shown beside the page's own name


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
    for src, alt, hidden, link_words in pictures_in(html):
        if alt is None:
            bad.append(f"{src}: no alt attribute")
        elif not alt.strip() and not (hidden or link_words or NAMED_BESIDE in src):
            bad.append(f"{src}: empty alt, and nothing beside it names what it shows")
    return bad


def test_problems_finds_a_card_picture_with_no_description():
    html = '<li class="card"><div class="card-pic"><img src="/images/cards/post-x.webp" alt=""></div>' \
           '<h4><a href="/posts/x/">Barovia, Barovia</a></h4></li>'
    assert problems(html) == ["/images/cards/post-x.webp: empty alt, and nothing beside it names what it shows"]


def test_problems_finds_a_picture_with_no_alt_at_all():
    assert problems('<p><img src="/images/a.jpg"></p>') == ["/images/a.jpg: no alt attribute"]


def test_problems_allows_empty_alt_where_words_beside_it_name_it():
    html = ('<a href="/wiki/malron/"><img src="/images/small/malron-400.webp" alt=""><strong>Malron</strong></a>'
            '<span aria-hidden="true"><img src="/images/small/aera-400.webp" alt=""></span>'
            '<li><a href="/wiki/olfin/">Olfin</a><span class="pic-thumb"><img src="/images/thumbs/olfin.webp" alt="">'
            '</span></li>')
    assert problems(html) == []


def test_problems_does_not_count_a_closed_link_as_words_beside_a_later_picture():
    html = '<a href="/x/">Words</a><div><img src="/images/small/castle-800.webp" alt=""></div>'
    assert problems(html) == ["/images/small/castle-800.webp: empty alt, and nothing beside it names what it shows"]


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

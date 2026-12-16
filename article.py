"""Reading aids for a rendered session post: reading time, table of contents, the "At a Glance"
callout, a short teaser for the session cards, and who was at the table.

Every function takes the post's rendered HTML (after wiki links are added) and returns either a
value or new HTML; none of them change the Markdown the players wrote.
"""

from __future__ import annotations

import html as htmllib
import re
from dataclasses import dataclass
from pathlib import Path

import wiki

WORDS_PER_MINUTE = 230
GLANCE = re.compile(r"at a glance", re.I)


def reading_minutes(html: str) -> int:
    return max(1, round(len(wiki.plain_text(html).split()) / WORDS_PER_MINUTE))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def add_heading_ids(html: str) -> tuple[str, list[dict]]:
    """Give every h2 and h3 an id; return (html, [{level, id, text}]) for a table of contents."""
    toc, used = [], set()

    def name(m: re.Match) -> str:
        level, attrs, inner = int(m.group(1)), m.group(2), m.group(3)
        text = wiki.plain_text(inner).rstrip(":").strip()
        anchor = slug(text)
        base, n = anchor, 2
        while anchor in used:
            anchor, n = f"{base}-{n}", n + 1
        used.add(anchor)
        toc.append({"level": level, "id": anchor, "text": text})
        if "id=" in attrs:
            return m.group(0)
        return f'<h{level}{attrs} id="{anchor}">{inner}</h{level}>'

    return re.sub(r"<h([23])([^>]*)>(.*?)</h\1>", name, html, flags=re.S), toc


def glance_items(html: str) -> list[str]:
    """The <li> contents of the list right after an "At a Glance" heading, as HTML."""
    m = re.search(r"<h[1-6][^>]*>(?:(?!</h).)*at a glance(?:(?!</h).)*</h[1-6]>\s*<ul>(.*?)</ul>", html, re.I | re.S)
    if not m:
        return []
    return [li.strip() for li in re.findall(r"<li>(.*?)</li>", m.group(1), re.S)]


def wrap_glance(html: str) -> str:
    """Put the "At a Glance" heading and its list in a callout box."""
    return re.sub(r"(<h[1-6][^>]*>(?:(?!</h).)*at a glance(?:(?!</h).)*</h[1-6]>\s*<ul>.*?</ul>)",
                  r'<aside class="callout glance">\1</aside>', html, count=1, flags=re.I | re.S)


NOTE = re.compile(r"<p>(?:<strong>)?Note:\s*(?:</strong>)?\s*(.*?)(?:</strong>)?</p>", re.S)


def margin_notes(html: str) -> str:
    """Turn each "Note:" paragraph into a table note, written in a second hand beside Malron's
    journal: what was said at the table, curated by Chris, as against what happened in Barovia."""
    def note(m: re.Match) -> str:
        text = m.group(1).strip()
        text = re.sub(r"^\[Meta details\]\s*", "", text)
        if text.startswith("[") and text.endswith("]"):
            text = text[1:-1].strip()
        text = re.sub(r"^Meta details:\s*", "", text)
        return f'<aside class="margin-note" aria-label="From the table"><p>{text}</p></aside>'
    return NOTE.sub(note, html)


@dataclass
class Deck:
    """One slide deck for a session: its label (empty when it is the only one), a short key for votes,
    root-relative image paths in order, the PDF if there is one, and a short subheading on its style."""
    label: str
    key: str
    slides: list[str]
    pdf: str = ""
    note: str = ""


def add_deck(html: str, slides: list[str], pdf: str = "") -> str:
    """Put the session's slide deck (root-relative image paths, in order) right after the "At a
    Glance" callout, or before the first section heading when there is none: a strip that swipes on a phone, with a link
    to the PDF when there is one."""
    return add_decks(html, [Deck("", "main", slides, pdf)] if slides else [])


def deck_body(deck: Deck, labelled: bool, lead: bool = False) -> str:
    """The slide strip. With lead (the first deck, above the story) the first slide fills a phone's first
    screen, so it loads first (fetchpriority="high"), never lazily; the slides beside it wait off screen
    (loading="lazy", fetchpriority="low"), as Modern Web Guidance's optimize-image-priority asks."""
    n = len(deck.slides)
    name = f"{deck.label} slide" if labelled else "Slide"
    def load(i: int) -> str:
        if i == 1 and lead:
            return 'fetchpriority="high"'
        return 'loading="lazy" fetchpriority="low"' if i > 1 else 'loading="lazy"'
    items = "".join(f'<li><img src="/{escape(src)}" alt="{escape(name)} {i} of {n}" {load(i)} decoding="async"></li>'
                    for i, src in enumerate(deck.slides, 1))
    # No slide count or hint under the strip (Chris: not needed); only the PDF link, when there is one.
    meta = f'<p class="deck-meta"><a href="/{escape(deck.pdf)}" download>Download PDF</a></p>\n' if deck.pdf else ""
    return f'<div class="deck-frame"><ol class="deck-strip">{items}</ol></div>\n{meta}'


def add_decks(html: str, decks: list[Deck], at: str = "above-story") -> str:
    """Put the session's slides after the glance callout (see add_deck), or with at="after-story" where
    the story ends and the recap lists start, or with at="end" last of all (the post style's slides
    setting). With more than one deck they follow one another, each with its label and a button to
    vote for it as the favorite."""
    decks = [d for d in decks if d.slides]
    if not decks:
        return html
    lead = at == "above-story"
    if len(decks) == 1:
        block = ('<section class="deck" aria-label="Session slides">\n<h2>The Slides</h2>\n'
                 f'{deck_body(decks[0], False, lead)}</section>\n')
    else:
        parts = "".join(
            f'<div class="deck" aria-label="{escape(d.label)} slides">\n<p class="deck-label">{escape(d.label)}</p>\n'
            + (f'<p class="deck-note">{escape(d.note)}</p>\n' if d.note else '')
            + f'{deck_body(d, True, lead and d is decks[0])}<p class="deck-vote"><button type="button" data-vote="{escape(d.key)}" '
            f'data-label="{escape(d.label)}">Vote for {escape(d.label)}</button></p>\n</div>\n' for d in decks)
        block = ('<section class="decks vote-group" aria-label="Session slides">\n<h2>The Slides</h2>\n'
                 f'<p class="deck-intro">This session has {len(decks)} slide decks. Look through them and vote for your '
                 f'favorite.</p>\n{parts}<p class="vote-status" role="status" hidden></p>\n</section>\n')
    if at == "end":
        return html.rstrip("\n") + "\n" + block
    if at == "after-story" and "<!--story-end-->" in html:
        where = html.index("<!--story-end-->")
        return html[:where] + block + html[where:]
    m = re.search(r'<aside class="callout glance">.*?</aside>\n?', html, re.S)
    if m:
        at = m.end()
    elif "<!--story-->" in html:  # where the story starts when the post style drops its heading
        at = html.index("<!--story-->")
    else:
        h2 = re.search(r"<h2[ >]", html)
        at = h2.start() if h2 else 0
    return html[:at] + block + html[at:]


AI_PICTURE = r'<p><img [^>]*src="[^"]*-ai(?:-\d+)?\.(?:jpe?g|png|webp)"[^>]*></p>'
SRC = r'src="([^"]+)"'
AI_PICTURES = re.compile(rf"(?:{AI_PICTURE}\s*){{2,}}")


def add_image_votes(html: str) -> str:
    """Two or more AI pictures in a row (name-ai.jpg, name-ai-2.jpg, ...) are takes on the same subject:
    give each a button so readers can vote for their favorite. Three or more sit in a grid."""
    def group(match: re.Match) -> str:
        pictures = [re.sub(r"^<p>|</p>$", "", pic) for pic in re.findall(AI_PICTURE, match.group(0))]
        grid = len(pictures) > 2  # three or more go in a grid; tap one to see it full size
        if grid:
            pictures = [f'<a href="{re.search(SRC, pic).group(1)}">{pic}</a>' for pic in pictures]
        figures = "".join(
            f'<figure>{pic}<figcaption><button type="button" data-vote="image-{i}" '
            f'data-label="picture {i}">Vote for this one</button></figcaption></figure>\n'
            for i, pic in enumerate(pictures, 1))
        cls = "vote-group image-vote image-grid" if grid else "vote-group image-vote"
        intro = "Which picture fits best? Tap one to see it larger, and vote for your favorite." if grid \
            else "Which picture fits best? Vote for your favorite."
        return (f'<div class="{cls}">\n<p class="vote-intro">{intro}</p>\n'
                f'{figures}<p class="vote-status" role="status" hidden></p>\n</div>\n')
    return AI_PICTURES.sub(group, html)


AI_CREDIT = re.compile(r"<p><em>(AI-generated\b(?:(?!</p>).)*?)</em></p>", re.S)


def ai_credits(html: str) -> str:
    """The italic "AI-generated ..." line under a picture becomes a small, gray credit (.ai-credit)."""
    return AI_CREDIT.sub(r'<p class="ai-credit">\1</p>', html)


WIKI_PICTURE = re.compile(r"!\[[^\]]*\]\((/images/[^)\s]+)")
LONE_PICTURE = re.compile(r'<p>(<img [^>]*src="([^"]+)"[^>]*>)</p>(\s*<p class="ai-credit">AI-generated images?)\b')


def name_ai_subjects(html: str, title: str) -> str:
    """On a wiki page, an AI credit that doesn't yet say what it shows names the page:
    "AI-generated image of The Flesh Golem (Google Gemini)." (Chris, 2026-11-04)."""
    return re.sub(r'(<p class="ai-credit">AI-generated (?:image|images|portrait))(?! of )',
                  lambda m: f"{m.group(1)} of {escape(title)}", html)


def ai_picture_owners(pages: list[wiki.WikiPage]) -> dict[str, wiki.WikiPage]:
    """Each AI picture (name-ai.jpg, name-ai-2.jpg, name-ai-portrait.jpg) maps to the wiki page that
    shows it. The file name need not match the slug, so the wiki page's own pictures decide."""
    owners: dict[str, wiki.WikiPage] = {}
    for page in pages:
        for src in WIKI_PICTURE.findall(page.body_md):
            if re.search(r"-ai(?:-\d+|-portrait)?\.\w+$", src):
                owners.setdefault(src, page)
    return owners


def link_ai_pictures(html: str, owners: dict[str, wiki.WikiPage]) -> str:
    """In a post, an AI picture of someone or somewhere in the wiki links to that wiki page, and the
    credit under it names what is pictured: "AI-generated image of <a>Ismark Kolyanovich</a> (...)"."""
    def one(match: re.Match) -> str:
        page = owners.get(match.group(2))
        if page is None:
            return match.group(0)
        href = f"/{page.path}"
        return (f'<p><a class="ai-picture" href="{href}" title="{escape(page.title)} in the wiki">'
                f'{match.group(1)}</a></p>{match.group(3)} of '
                f'<a class="wiki-link" href="{href}">{escape(page.title)}</a>')
    return LONE_PICTURE.sub(one, html)


def teaser(html: str, limit: int = 150) -> str:
    """One or two plain-text lines for a session card: the first glance bullet, else the first paragraph."""
    items = glance_items(html)
    if items:
        text = wiki.plain_text(items[0])
    else:
        m = re.search(r"<p>(.*?)</p>", html, re.S)
        text = wiki.plain_text(m.group(1)) if m else wiki.plain_text(html)
    text = re.sub(r"^[^:]{1,40}:\s*", "", text)  # "Reunion: Liren and Gumbo rise..." -> "Liren and Gumbo rise..."
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…"


def cast(post_mentions: set[str], pages: list[wiki.WikiPage]) -> list[wiki.WikiPage]:
    """Player characters this post mentions, for the cast pills. The DM is never in the cast."""
    return sorted((p for p in pages if p.type == "character" and not p.dm and p.slug in post_mentions), key=lambda p: p.title)


def escape(text: str) -> str:
    return htmllib.escape(text, quote=True)


def hover_titles(html: str) -> str:
    """A picture's description (its alt text) also shows as a tooltip on mouse hover (Chris, 2026-11-04)."""
    def add(m: re.Match) -> str:
        tag, alt = m.group(0), m.group(1)
        if not alt or re.search(r'\btitle="', tag):
            return tag
        return re.sub(r"\s*/?>$", f' title="{alt}">', tag)
    return re.sub(r'<img\b[^>]*\balt="([^"]*)"[^>]*>', add, html)


def full_size(html: str, static_dir: Path) -> str:
    """Give each picture that has a bigger copy in static/images/full/ a data-full address, which the
    picture viewer loads only when a reader opens it (Chris, 2026-11-02). Pages keep the small file."""
    def add(m: re.Match) -> str:
        name = m.group(2)
        if not (static_dir / "images" / "full" / name).is_file():
            return m.group(0)
        return f'{m.group(1)} data-full="/images/full/{name}">'
    return re.sub(r'(<img\b[^>]*\bsrc="/images/([^"/]+)"[^>]*?)\s*/?>', add, html)

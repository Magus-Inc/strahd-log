"""The campaign wiki: characters, NPCs, places, items and factions, one Markdown file each.

content/wiki/<slug>.md has YAML front matter (title, type, aliases, summary, player, people, narrator, dm, source,
obsidian_portal_url, sources, link_by_hand) and a Markdown body. The build links the first mention of any page's title or
alias in each post and wiki page, and lists on every wiki page the posts that mention it.
"""

from __future__ import annotations

import html as htmllib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

import sources as source_list

# Display order and headings for the wiki index.
TYPES = {
    "character": "Player characters",
    "npc": "People",
    "creature": "Creatures",
    "place": "Places",
    "item": "Items",
    "faction": "Factions",
    "deity": "Deities",
    "other": "Lore and events",
}
# One-word label for search results.
LABELS = {
    "character": "Player character", "npc": "Person", "creature": "Creature", "place": "Place",
    "item": "Item", "faction": "Faction", "deity": "Deity", "other": "Lore",
}


def label(page: "WikiPage") -> str:
    """The search label: the DM's page sits with the player characters but is not one."""
    return "Dungeon Master" if page.dm else LABELS[page.type]

# The note tools/wiki_from_extract.py puts above compiled facts; left out of the search index.
LOG_NOTE = "From the adventure log Compiled from the session posts. Each line links to the session it comes from."

# Tags whose text is never auto-linked: existing links, headings, code.
SKIP_TAGS = {"a", "h1", "h2", "h3", "h4", "h5", "h6", "code", "pre", "script", "style"}


PICTURE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
PICTURE_ALT = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)")


@dataclass
class WikiPage:
    slug: str
    title: str
    type: str = "other"
    aliases: list[str] = field(default_factory=list)
    summary: str = ""
    player: str = ""
    former: bool = False  # a player character no longer played
    narrator: bool = False  # writes the log, so is at every session even when no post names him
    # Real people in the role, each with the sessions they had it (post slugs; "from" defaults to the
    # first session, "to" to the latest): a DM handoff, or a PC whose player changes. Shown in the facts box.
    people: list[dict] = field(default_factory=list)
    # The room's key in the Curse of Strahd book (K67): table talk, so it shows only in the facts box.
    book_room: str = ""
    dm: bool = False  # the Dungeon Master: listed with the player characters, never in a post's cast or party
    source: str = ""
    obsidian_portal_url: str = ""
    # What the page was written from, as reference ids or public links (sources.py); never shown.
    sources: list[str] = field(default_factory=list)
    # The title is never linked automatically, and posts link this page by hand; its aliases still
    # link as usual. For a title another page shares (two people named Bianca), or one a recap list
    # names in passing ("Arabelle's prophecy") where the story never does.
    link_by_hand: bool = False
    file: Path | None = None  # content/wiki/<slug>.md, for the sitemap's last-changed date
    body_md: str = ""
    html: str = ""
    mentioned_in: list = field(default_factory=list)  # posts, newest first
    # Posts the page cites only because someone told us of it there (Madam Eva's errand at Tser Pool
    # for the camp by Vallaki): still cited, but not counted as a session the page was seen in.
    heard_of_in: list[str] = field(default_factory=list)
    cited_html: str = ""  # html with "(Session Title)" links as session numbers, set by the build
    top_picture: str = ""  # the first picture and its caption, when the wiki layout puts it at the top
    facts: list = field(default_factory=list)  # the facts box (wikistyle.facts), when the layout has one
    thumb: str = ""  # small copy of the first picture for list cards (images/thumbs/...), set by the build
    thumb_alt: str = ""  # that picture's description (alt_for), the thumbnail's alt text, set with thumb

    @property
    def path(self) -> str:
        return f"wiki/{self.slug}/"

    @property
    def pictures(self) -> list[str]:
        """Images in the page's own text, in order; list pages badge a page that has any."""
        return PICTURE.findall(self.body_md)

    def alt_for(self, src: str) -> str:
        """The description the page's text gives one of its pictures, else the page's title, so a
        thumbnail or face of it always has alt text (Chris, 2026-12-31: "fix all alt tags")."""
        for alt, found in PICTURE_ALT.findall(self.body_md):
            if found == src and alt.strip():
                return htmllib.unescape(alt).strip()
        return self.title

    @property
    def real_names(self) -> list[str]:
        """Every real person this page names in its facts: the player, and anyone in `people`."""
        return [n for n in [self.player, *(p["name"] for p in self.people)] if n]

    @property
    def names(self) -> list[str]:
        """The names the build links automatically (and that no two pages may share)."""
        return list(self.aliases) if self.link_by_hand else [self.title, *self.aliases]


def parse_wiki_page(path: Path, split_front_matter) -> WikiPage:
    meta, body = split_front_matter(path.read_text(encoding="utf-8"))
    if "title" not in meta:
        raise ValueError(f"{path.name}: front matter has no title")
    kind = str(meta.get("type") or "other").lower()
    if kind not in TYPES:
        raise ValueError(f"{path.name}: unknown type {kind!r} (use one of {', '.join(TYPES)})")
    aliases = meta.get("aliases") or []
    heard = meta.get("heard_of_in") or []
    if isinstance(heard, str):
        heard = [heard]
    if isinstance(aliases, str):
        aliases = [a.strip() for a in aliases.split(",") if a.strip()]
    people = []
    for person in meta.get("people") or []:
        if not isinstance(person, dict) or not person.get("name"):
            raise ValueError(f"{path.name}: every entry under people needs a name")
        unknown = set(person) - {"name", "from", "to"}
        if unknown:
            raise ValueError(f"{path.name}: people: unknown key {sorted(unknown)[0]} (use name, from, to)")
        people.append({k: str(v) for k, v in person.items()})
    return WikiPage(
        slug=str(meta.get("slug") or path.stem),
        title=str(meta["title"]),
        type=kind,
        aliases=[str(a) for a in aliases],
        summary=str(meta.get("summary") or ""),
        player=str(meta.get("player") or ""),
        former=bool(meta.get("former")),
        narrator=bool(meta.get("narrator")),
        dm=bool(meta.get("dm")),
        book_room=str(meta.get("book_room") or ""),
        people=people,
        source=str(meta.get("source") or ""),
        obsidian_portal_url=str(meta.get("obsidian_portal_url") or ""),
        sources=source_list.parse_sources(meta.get("sources"), path.name),
        link_by_hand=bool(meta.get("link_by_hand")),
        heard_of_in=[str(h) for h in heard],
        body_md=body,
        file=path,
    )


def load_wiki(wiki_dir: Path, split_front_matter) -> list[WikiPage]:
    if not wiki_dir.is_dir():
        return []
    pages = [parse_wiki_page(p, split_front_matter) for p in sorted(wiki_dir.glob("*.md"))]
    slugs = [p.slug for p in pages]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    if dupes:
        raise ValueError(f"duplicate wiki slugs: {', '.join(sorted(dupes))}")
    seen: dict[str, str] = {}
    for page in pages:
        for name in page.names:
            other = seen.setdefault(name, page.slug)
            if other != page.slug:
                raise ValueError(f"wiki name {name!r} is used by both {other} and {page.slug}")
    return sorted(pages, key=lambda p: p.title.lower())


# An HTML tag, allowing ">" inside quoted attribute values.
TAG = re.compile(r"""(<(?:[^>"']|"[^"]*"|'[^']*')*>)""")
# Markdown's smarty extension turns ' into &rsquo; and & into &amp;; a name written either way
# should match text written either way.
APOSTROPHES = "(?:'|’|‘|&rsquo;|&lsquo;|&#8217;|&#39;)"
AMPERSAND = "(?:&amp;|&)"


def fold(name: str) -> str:
    """A name as text, with curly apostrophes straightened: the key names are matched under."""
    return htmllib.unescape(name).replace("’", "'").replace("‘", "'")


def phrase_key(text: str) -> str:
    """Phrases match with a small or capital first letter ("the castle", "The castle")."""
    return text[:1].lower() + text[1:]


def load_phrases(path: Path, pages: list[WikiPage]) -> dict[str, list[str]]:
    """data/described-places.yaml: page slug -> phrases that can only mean that place."""
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    phrases = data.get("phrases") or {}
    slugs = {p.slug for p in pages}
    seen: dict[str, str] = {}
    for slug, texts in phrases.items():
        if slug not in slugs:
            raise ValueError(f"{path.name}: no wiki page {slug!r}")
        for text in texts:
            key = phrase_key(fold(str(text)))
            if key in seen:
                raise ValueError(f"{path.name}: {text!r} is listed twice ({seen[key]}, {slug})")
            seen[key] = slug
    return {slug: [str(t) for t in texts] for slug, texts in phrases.items()}


def load_exact_names(path: Path) -> set[str]:
    """data/name-case.yaml `exact:`: names that link only as written, never in small letters."""
    if not path.exists():
        return set()
    return {str(n) for n in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("exact") or []}


def name_pattern(name: str) -> str:
    parts = []
    for ch in name:
        parts.append(APOSTROPHES if ch == "'" else AMPERSAND if ch == "&" else re.escape(ch))
    return "".join(parts)


def loose_name(name: str) -> bool:
    """A name that links in small letters too: two or more words ("dream pastries"; "The Windmill" counts "The",
    so it links as "the windmill" but never as a bare "windmill"). A lone word ("Rose", "Thorn", "Manor") is
    an ordinary word in small letters, so it links only as written."""
    words = re.findall(r"[^\W\d_]+", name)
    return len(words) >= 2 and any(w[:1].isupper() for w in words)


def loose_pattern(name: str) -> str:
    """name_pattern with every word's first letter in either case."""
    out, start = [], True
    for ch in name:
        if start and ch.isalpha() and ch.lower() != ch.upper():
            out.append(f"[{ch.upper()}{ch.lower()}]")
        else:
            out.append(name_pattern(ch))
        start = not ch.isalnum() and ch not in "'’"
    return "".join(out)


class Linker:
    """Finds wiki names in rendered HTML and links the first mention of each page."""

    def __init__(self, pages: list[WikiPage], phrases: dict[str, list[str]] | None = None,
                 exact: set[str] | frozenset = frozenset()):
        self.by_name = {fold(name): page for page in pages for name in page.names}
        by_slug = {p.slug: p for p in pages}
        # Names that also link in small letters (Chris, 2026-11-03: "the flesh golem", "dream pastries"):
        # see loose_name. Two pages whose names differ only in case keep to the case they are written in.
        exact = {fold(e) for e in exact}
        lowered: dict[str, set[str]] = {}
        for name in self.by_name:
            lowered.setdefault(name.lower(), set()).add(name)
        # A name links loosely only if it may, and no other name (exact or not) differs from it only in case.
        loose = {n for n in self.by_name if loose_name(n) and n not in exact and len(lowered[n.lower()]) == 1}
        self.by_lower = {n.lower(): self.by_name[n] for n in loose}
        names = sorted(self.by_name, key=len, reverse=True)  # longest first: "Rose Durst" before "Rose"
        groups = [f"(?P<n>{'|'.join(loose_pattern(n) if n in loose else name_pattern(n) for n in names)})"] if names else []
        # Phrases (data/described-places.yaml) name a place without its name: "the [castle]" links "castle"
        # where it follows "the". The words around the brackets are only looked at, never matched, so a
        # name that starts there still wins ("the Abbey of St. Markovia") and a name inside them still
        # links ("the tower at Lake Baratok"). A phrase also matches with a capital first letter.
        self.phrase_pages: list[WikiPage] = []
        found = []
        for slug, texts in (phrases or {}).items():
            for text in texts:
                before, words, after = re.fullmatch(r"([^\[]*)\[([^\]]+)\](.*)", text).groups() \
                    if "[" in text else ("", text, "")
                if re.search(r"['&]", before):
                    raise ValueError(f"phrase {text!r}: no apostrophe or ampersand before the brackets")
                first = lambda s: f"[{s[0].upper()}{s[0].lower()}]" + name_pattern(s[1:])  # noqa: E731
                ahead = f"(?={name_pattern(after)}(?!\\w))" if after else ""
                pattern = (f"(?<={first(before)}){name_pattern(words)}" if before else first(words)) + ahead
                found.append((len(words), len(self.phrase_pages), pattern))
                self.phrase_pages.append(by_slug[slug])
        groups += [f"(?P<p{i}>{pattern})" for _, i, pattern in sorted(found, reverse=True)]
        self.pattern = re.compile(rf"(?<!\w)(?:{'|'.join(groups)})(?!\w)") if groups else None
        self.by_href = {f"/wiki/{p.slug}/": p for p in pages}

    def page_of(self, match: re.Match) -> WikiPage:
        """The page a matched name or phrase names."""
        if match.lastgroup == "n":
            name = fold(match.group(0))
            return self.by_name.get(name) or self.by_lower[name.lower()]
        return self.phrase_pages[int(match.lastgroup[1:])]

    def link(self, html: str, self_slug: str | None = None, each_section: str | None = None) -> tuple[str, set[str]]:
        """Return (html with first mentions linked, slugs of every page mentioned). With each_section,
        a pattern for the tags that start a section (headings), the first mention in every section
        links, so a reader who jumps to a section finds the links there."""
        if self.pattern is None:
            return html, set()
        if each_section:
            parts = re.split(f"(?={each_section})", html)
            done = [self.link(part, self_slug) for part in parts]
            return "".join(h for h, _ in done), set().union(*(m for _, m in done))
        mentioned: set[str] = set()
        # Pages the author already linked by hand count as mentioned and are not linked again.
        for href in re.findall(r'href="(/wiki/[^"#]+/)"', html):
            if href in self.by_href:
                mentioned.add(self.by_href[href].slug)
        linked = set(mentioned)
        out, skip_depth = [], 0
        for token in TAG.split(html):
            if token.startswith("<"):
                m = re.match(r"<(/?)([a-zA-Z0-9]+)", token)
                if m and m.group(2).lower() in SKIP_TAGS and not token.endswith("/>"):
                    skip_depth += -1 if m.group(1) else 1
                    skip_depth = max(skip_depth, 0)
                out.append(self.style_hand_link(token))
                continue

            def replace(match: re.Match) -> str:
                text = match.group(0)
                page = self.page_of(match)
                if page.slug == self_slug:
                    return text
                mentioned.add(page.slug)
                if skip_depth or page.slug in linked:
                    return text
                linked.add(page.slug)
                title = htmllib.escape(page.summary or page.title, quote=True)
                return f'<a class="wiki-link" href="/wiki/{page.slug}/" title="{title}">{text}</a>'

            out.append(self.pattern.sub(replace, token))
        return "".join(out), mentioned

    def style_hand_link(self, tag: str) -> str:
        """A link written by hand to a wiki page ("the [werewolves' cave](/wiki/lake-baratok-cave/)") looks
        like the automatic ones: gold, with the page's summary on hover. Classed links (map sprites) stay."""
        m = re.fullmatch(r'<a href="(/wiki/[^"#]+/)">', tag)
        page = self.by_href.get(m.group(1)) if m else None
        if page is None:
            return tag
        title = htmllib.escape(page.summary or page.title, quote=True)
        return f'<a class="wiki-link" href="{m.group(1)}" title="{title}">'


    def anchor(self, match: re.Match) -> str:
        page = self.page_of(match)
        title = htmllib.escape(page.summary or page.title, quote=True)
        return f'<a class="wiki-link" href="/wiki/{page.slug}/" title="{title}">{match.group(0)}</a>'


# Reference lists whose entries start with a bold name: Key Locations, Encounters, Loot, Notable NPCs.
# A section starts at its heading, or in older posts at a bold "Notable NPCs:" line, and runs to the next
# heading or bold "Something:" line that starts a paragraph.
ENTRY_SECTIONS = r"(?:Key Locations|Encounters|Loot|Notable NPCs)"
NPC_SECTION = re.compile(rf"(<h([23])[^>]*>[^<]*{ENTRY_SECTIONS}[^<]*</h\2>|<p><strong>{ENTRY_SECTIONS}:?</strong>)"
                         r"(.*?)(?=<h[23][ >]|<p><strong>[^<]*:</strong>|$)", re.S | re.I)


def link_npc_names(html: str, linker: Linker) -> str:
    """In a post's reference lists (Key Locations, Encounters, Loot, Notable NPCs), link every bold
    entry name to its wiki page, even when the story already linked an earlier mention: the lists are
    where readers look someone up. Everywhere else only the first mention links."""
    if linker.pattern is None:
        return html

    def strong(m: re.Match) -> str:
        inner = m.group(1)
        if "<" in inner:  # already linked, or other markup: leave it
            return m.group(0)
        return "<strong>" + linker.pattern.sub(linker.anchor, inner) + "</strong>"

    return NPC_SECTION.sub(lambda m: m.group(1) + re.sub(r"<strong>(.*?)</strong>", strong, m.group(3), flags=re.S), html)

# A session reference as the wiki writes it: "(Title)" or "(Title, Title; Title)", each a link to a post,
# with nothing else inside the brackets. The space before the bracket goes too, so the marker hugs the word.
POST_LINK = r'<a href="/posts/([^"/]+)/">([^<]*)</a>'
# A short note after the links, such as a date ("..., February 2025"), stays behind in brackets.
CITATION = re.compile(rf" ?\(({POST_LINK}(?:[,;] {POST_LINK})*)(?:, ([^()<>]{{1,40}}))?\)")


def cite_sessions(html: str, marker, sep: str = "") -> tuple[str, list[str]]:
    """Turn bracketed session links into small markers: marker(post slug, plain title) -> HTML.

    Returns the new HTML and the cited post slugs in the order first cited."""
    cited: list[str] = []

    def replace(match: re.Match) -> str:
        parts = []
        for slug, title in re.findall(POST_LINK, match.group(1)):
            if slug not in cited:
                cited.append(slug)
            parts.append(marker(slug, htmllib.unescape(title)))
        note = match.group(match.re.groups) or ""  # the last group: the note after the links
        return sep.join(parts) + (f" ({note})" if note else "")

    return CITATION.sub(replace, html), cited


def plain_text(html: str) -> str:
    """Rendered HTML -> plain text for the search index."""
    text = re.sub(r"</?(?:p|li|ul|ol|h[1-6]|br|div|tr|td|th|blockquote|aside|table)[^>]*>", " ", html)
    text = TAG.sub("", text)
    return unicodedata.normalize("NFC", re.sub(r"\s+", " ", htmllib.unescape(text)).strip())

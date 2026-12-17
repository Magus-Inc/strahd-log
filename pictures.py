"""Pictures load fast and keep their place (Modern Web Guidance audit, Chris picked fixes 1 to 3 on
2026-12-15).

`improve` runs on every page the build writes, after the page is laid out. For each picture in <main>
whose file is on the site it:

- writes the file's width and height, so the page doesn't jump while pictures arrive (layout shift);
- gives the first large picture near the top (the wiki picture in its facts box) fetchpriority="high",
  and every picture after it, or after the first phone screen of text, loading="lazy", leaving alone
  any loading or fetchpriority a template set (the slides set their own, article.deck_body);
- offers smaller WebP copies (800 and 1200 px wide, and one at full width when the file is a JPEG or
  PNG) in a srcset, so a phone downloads a picture its screen can show. The src stays the original, so
  link previews, the wiki's picture list and the picture viewer's data-full are unchanged.

Thumbnails, cards and the other small copies (images/thumbs, cards, small) and pictures whose template
already gave a srcset, width or height are left alone. The copies go in images/sized/<name>-<width>.webp, made once per build.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

WIDTHS = (800, 1200)  # px; a phone at 2x shows a 23rem-wide picture with the 800 copy, at 3x the 1200
LARGE = 400  # px; a smaller first picture (a face, a thumbnail) is not the page's main picture
FOLD = 600  # characters of text before a picture: past about this many it starts below a phone's first screen
SIZES = "(min-width: 49rem) 46rem, calc(100vw - 2.5rem)"  # the reading column (.prose, .infobox: 46rem)
SKIP = ("images/thumbs/", "images/cards/", "images/small/", "images/sized/", "images/share/")
RASTER = (".jpg", ".jpeg", ".png", ".webp")
QUALITY = 78  # as the other WebP copies (build.small_copy)

MAIN = re.compile(r"(<main\b[^>]*>)(.*)(</main>)", re.S)
SCRIPT = re.compile(r"(<script\b.*?</script>)", re.S)
IMG = re.compile(r"<img\b[^>]*>")
TAG = re.compile(r"<[^>]+>")


def attr(tag: str, name: str) -> str | None:
    m = re.search(rf'\s{name}="([^"]*)"', tag)
    return m.group(1) if m else None


def add(tag: str, text: str) -> str:
    """The tag with ` text` before its end."""
    return re.sub(r"\s*/?>$", f" {text}>", tag)


@dataclass
class Site:
    """Where the built site is (its pictures are already copied there) and its base path ("/")."""
    out_dir: Path
    base: str = "/"
    sizes: dict = field(default_factory=dict)   # rel -> (width, height) or None
    copies: dict = field(default_factory=dict)  # rel -> [(rel copy, width), ...] smallest first

    def rel(self, src: str) -> str | None:
        if not src.startswith(self.base) or src.startswith("//"):
            return None
        rel = src[len(self.base):].split("?")[0].split("#")[0]
        return rel if (self.out_dir / rel).is_file() else None

    def size(self, rel: str) -> tuple[int, int] | None:
        if rel not in self.sizes:
            self.sizes[rel] = None
            if rel.lower().endswith(RASTER):
                from PIL import Image, ImageOps  # only the build needs it
                try:
                    with Image.open(self.out_dir / rel) as image:
                        self.sizes[rel] = ImageOps.exif_transpose(image).size
                except OSError:
                    pass
        return self.sizes[rel]

    def sized(self, rel: str, width: int) -> list[tuple[str, int]]:
        """Smaller WebP copies of a picture width px wide, plus a full-width one unless it is WebP
        already (then the file itself), smallest first. Empty for pictures that need none."""
        if rel in self.copies:
            return self.copies[rel]
        made: list[tuple[str, int]] = []
        if rel.startswith(("images/", "slides/")) and not rel.startswith(SKIP) and width > WIDTHS[0]:
            import build  # flat_rgb lays see-through parts on the site's background, as other copies
            from PIL import Image
            name = rel.rsplit(".", 1)[0].replace("/", "-")
            wanted = [w for w in WIDTHS if w < width] + ([] if rel.lower().endswith(".webp") else [width])
            with Image.open(self.out_dir / rel) as image:
                for w in wanted:
                    copy = f"images/sized/{name}-{w}.webp"
                    (self.out_dir / copy).parent.mkdir(parents=True, exist_ok=True)
                    build.flat_rgb(image.copy(), w, w * 4).save(self.out_dir / copy, "WEBP", quality=QUALITY)
                    made.append((copy, w))
            if rel.lower().endswith(".webp"):
                made.append((rel, width))
        self.copies[rel] = made
        return made


def improve(page: str, site: Site) -> str:
    m = MAIN.search(page)
    if not m:
        return page
    lead = False
    text = 0  # characters of text seen so far in <main>

    def one(tag: str) -> str:
        nonlocal lead
        src = attr(tag, "src")
        rel = site.rel(src) if src else None
        size = site.size(rel) if rel else None
        if not size:
            return tag
        width, height = size
        own_size = attr(tag, "srcset") is not None or attr(tag, "width") is not None or attr(tag, "height") is not None
        if not own_size:  # a template that sized a picture itself (the map teaser) chose that file on purpose
            tag = add(tag, f'width="{width}" height="{height}"')
            copies = site.sized(rel, width)
            if copies:
                srcset = ", ".join(f"{site.base}{c} {w}w" for c, w in copies)
                tag = add(tag, f'srcset="{srcset}" sizes="{SIZES}"')
        loading, priority = attr(tag, "loading"), attr(tag, "fetchpriority")
        if priority == "high" or loading == "eager":
            lead = True
        elif loading is None and priority is None:
            if not lead and width >= LARGE and text < FOLD:
                tag = add(tag, 'fetchpriority="high"')
                lead = True
            elif lead or text >= FOLD:
                tag = add(tag, 'loading="lazy"')
        return tag

    out = []
    for i, part in enumerate(SCRIPT.split(m.group(2))):
        if i % 2:
            out.append(part)
            continue
        at = 0
        for img in IMG.finditer(part):
            text += len(" ".join(TAG.sub(" ", part[at:img.start()]).split()))
            out.append(part[at:img.start()])
            out.append(one(img.group(0)))
            at = img.end()
        out.append(part[at:])
        text += len(" ".join(TAG.sub(" ", part[at:]).split()))
    return page[:m.start(2)] + "".join(out) + page[m.end(2):]

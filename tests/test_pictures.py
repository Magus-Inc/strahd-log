"""Pictures load fast and keep their place (pictures.py; Modern Web Guidance audit, Chris picked fixes
1 to 3 on 2026-12-15): width and height on every picture, the top picture loaded first and the rest
lazily, and smaller WebP copies for phones."""
import re

from PIL import Image

import article
import pictures


def picture(path, size=(1600, 900), kind="JPEG"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (90, 20, 30)).save(path, kind)


def page(main: str) -> str:
    return f"<html><body><header><img src=\"/images/logo.jpg\"></header><main>{main}</main></body></html>"


def tags(html: str) -> list[str]:
    main = re.search(r"<main\b.*?</main>", html, re.S)
    return re.findall(r"<img\b[^>]*>", main.group(0)) if main else []


def test_pictures_get_their_width_and_height(tmp_path):
    picture(tmp_path / "images" / "a-ai.jpg", (720, 1080))
    out = pictures.improve(page('<p><img src="/images/a-ai.jpg" alt="A"></p>'), pictures.Site(tmp_path))
    assert 'width="720" height="1080"' in tags(out)[0]


def test_only_pictures_in_main_change(tmp_path):
    picture(tmp_path / "images" / "logo.jpg", (900, 300))
    out = pictures.improve(page("<p>Text</p>"), pictures.Site(tmp_path))
    assert '<header><img src="/images/logo.jpg"></header>' in out


def test_the_top_picture_loads_first_and_the_rest_lazily(tmp_path):
    for name in ("top-ai.jpg", "later-ai.jpg"):
        picture(tmp_path / "images" / name)
    out = pictures.improve(page('<img src="/images/top-ai.jpg" alt=""><p>Story</p><img src="/images/later-ai.jpg" alt="">'),
                           pictures.Site(tmp_path))
    top, later = tags(out)
    assert 'fetchpriority="high"' in top and "loading=" not in top  # never lazy-load the main picture
    assert 'loading="lazy"' in later and "fetchpriority" not in later


def test_a_picture_below_the_first_screen_of_text_is_lazy(tmp_path):
    picture(tmp_path / "images" / "scene-ai.jpg")
    story = "<p>" + "Malron writes on. " * 60 + "</p>"
    out = pictures.improve(page(story + '<img src="/images/scene-ai.jpg" alt="">'), pictures.Site(tmp_path))
    assert 'loading="lazy"' in tags(out)[0] and "fetchpriority" not in tags(out)[0]


def test_small_pictures_before_the_main_one_are_left_to_load(tmp_path):
    picture(tmp_path / "images" / "thumbs" / "face.webp", (200, 200), "WEBP")
    picture(tmp_path / "images" / "top-ai.jpg")
    out = pictures.improve(page('<img src="/images/thumbs/face.webp" alt=""><img src="/images/top-ai.jpg" alt="">'),
                           pictures.Site(tmp_path))
    face, top = tags(out)
    assert "loading=" not in face and "fetchpriority" not in face
    assert 'fetchpriority="high"' in top


def test_what_a_template_set_is_kept(tmp_path):
    picture(tmp_path / "images" / "cards" / "one.webp", (640, 360), "WEBP")
    picture(tmp_path / "images" / "cards" / "two.webp", (640, 360), "WEBP")
    picture(tmp_path / "images" / "map-teaser.jpg", (960, 720))
    html = ('<img src="/images/cards/one.webp" loading="eager" fetchpriority="high" alt="">'
            '<img src="/images/cards/two.webp" loading="lazy" alt="">'
            '<img src="/images/map-teaser.jpg" width="960" height="720" loading="lazy" alt="">')
    one, two, teaser = tags(pictures.improve(page(html), pictures.Site(tmp_path)))
    assert one.count("fetchpriority") == 1 and two.count("loading") == 1
    assert "srcset" not in teaser and teaser.count("width=") == 1  # sized on purpose: its lines blur when shrunk


def test_big_pictures_offer_smaller_webp_copies(tmp_path):
    picture(tmp_path / "images" / "argynvost-ai.jpg", (1100, 614))
    site = pictures.Site(tmp_path)
    tag = tags(pictures.improve(page('<img src="/images/argynvost-ai.jpg" alt="">'), site))[0]
    srcset = re.search(r'srcset="([^"]+)"', tag).group(1)
    assert srcset == "/images/sized/images-argynvost-ai-800.webp 800w, /images/sized/images-argynvost-ai-1100.webp 1100w"
    assert 'src="/images/argynvost-ai.jpg"' in tag and 'sizes="' in tag  # the original stays for previews
    with Image.open(tmp_path / "images" / "sized" / "images-argynvost-ai-800.webp") as small:
        assert small.size == (800, 447)


def test_webp_slides_offer_smaller_copies_and_keep_their_own_file(tmp_path):
    picture(tmp_path / "slides" / "s1" / "01.webp", (1600, 894), "WEBP")
    tag = tags(pictures.improve(page('<img src="/slides/s1/01.webp" alt="">'), pictures.Site(tmp_path)))[0]
    assert ("/images/sized/slides-s1-01-800.webp 800w, /images/sized/slides-s1-01-1200.webp 1200w, "
            "/slides/s1/01.webp 1600w") in tag


def test_small_pictures_and_thumbnails_get_no_copies(tmp_path):
    picture(tmp_path / "images" / "olfin-ai-portrait.jpg", (720, 1080))
    picture(tmp_path / "images" / "thumbs" / "big.webp", (1200, 600), "WEBP")
    html = '<img src="/images/olfin-ai-portrait.jpg" alt=""><img src="/images/thumbs/big.webp" alt="">'
    assert "srcset" not in pictures.improve(page(html), pictures.Site(tmp_path))


def test_a_base_path_and_outside_pictures(tmp_path):
    picture(tmp_path / "images" / "a-ai.jpg", (1000, 500))
    html = '<img src="/blog/images/a-ai.jpg" alt=""><img src="https://example.com/x.jpg" alt="">'
    ours, theirs = tags(pictures.improve(page(html), pictures.Site(tmp_path, "/blog/")))
    assert 'width="1000"' in ours and "/blog/images/sized/images-a-ai-800.webp 800w" in ours
    assert theirs == '<img src="https://example.com/x.jpg" alt="">'


def test_the_first_slide_of_the_top_deck_is_never_lazy():
    deck = article.Deck("", "main", ["slides/a/01.webp", "slides/a/02.webp"])
    first, second = re.findall(r"<img\b[^>]*>", article.add_decks("<h2>Story</h2>", [deck]))
    assert 'fetchpriority="high"' in first and "loading" not in first
    assert 'loading="lazy"' in second and 'fetchpriority="low"' in second
    later = re.findall(r"<img\b[^>]*>", article.add_decks("<p>x</p>", [deck], at="end"))[0]
    assert 'loading="lazy"' in later and "fetchpriority" not in later


def test_the_real_blog(real_build):
    """Every picture in a session log or wiki article keeps its place, and its top picture loads first."""
    out = real_build.out
    beacon = (out / "posts" / "the-beacon-of-argynvostholt" / "index.html").read_text(encoding="utf-8")
    first = tags(beacon)[0]
    assert "/slides/" in first and 'fetchpriority="high"' in first and "loading" not in first
    hero = tags((out / "wiki" / "argynvost" / "index.html").read_text(encoding="utf-8"))[0]
    assert 'fetchpriority="high"' in hero and 'width="1100"' in hero and "images-argynvost-ai-800.webp" in hero
    for path in list((out / "posts").glob("*/index.html")) + list((out / "wiki").glob("*/index.html")):
        for tag in tags(path.read_text(encoding="utf-8")):
            assert "width=" in tag or "srcset=" in tag, (path, tag)
        for copy in re.findall(r'(?:src|srcset)="([^"]+)"', path.read_text(encoding="utf-8")):
            for part in copy.split(","):
                rel = part.split()[0].lstrip("/")
                if rel.startswith("images/sized/"):
                    assert (out / rel).is_file(), rel

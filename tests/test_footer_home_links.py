"""Every page links back to dicelore.quest and to Tablebard (Chris, 2026-12-09).

Google's URL Inspection showed the blog's home page with "Referring page: None detected": nothing
linked to the blog, and the blog linked to nothing on its own domain. The dicelore.quest hub links
here; this footer line links back, on every page, with descriptive words.
"""


def footer(html: str) -> str:
    return html[html.index('<footer class="site-footer">'):html.index("</footer>")]


def test_every_page_footer_links_dicelore_and_tablebard(real_build):
    # Every page with the site's footer (forwarding pages for old addresses have none).
    pages = [p for p in real_build.out.rglob("index.html")
             if '<footer class="site-footer">' in p.read_text(encoding="utf-8")]
    assert len(pages) > 300
    for page in pages:
        foot = footer(page.read_text(encoding="utf-8"))
        assert '<a href="https://dicelore.quest/">dicelore.quest</a>' in foot, page
        assert '<a href="https://tablebard.com/">Tablebard</a>' in foot, page

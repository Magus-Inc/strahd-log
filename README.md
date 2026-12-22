# Strahd Log

A static site for our Curse of Strahd adventure log, moved off Obsidian Portal
(<https://curseofstrahdowlbear.obsidianportal.com/adventure-log>). Posts are Markdown files; a small
Python build turns them into plain HTML in `public/`, published by GitHub Pages at
<https://owlbear.dicelore.quest/>.

## Layout

| Path | What it is |
| --- | --- |
| `content/posts/YYYY-MM-DD-<slug>.md` | One post each: YAML front matter, then the Markdown body |
| `build.py` | Builds `public/`: home page, `/posts/<slug>/`, `/tags/`, `/feed.xml` (Atom) |
| `templates/` | Jinja2 page templates |
| `static/` | `style.css` and the favicon, copied into `public/` as is |
| `tools/import_op.py` | One-off importer from an Obsidian Portal export (Textile) |
| `tests/` | pytest tests; they build their own fixtures |
| `.github/workflows/pages.yml` | Builds and publishes the site to GitHub Pages on every push to `main`, with a preview of each open pull request |
| `static/slides/<post file name>/` | A session's slide deck: `01.webp`, `02.webp`, ... (1600 px wide) and optionally a `.pdf`; shown as a swipeable strip after At a Glance |
| `static/CNAME` | The site's own address, `owlbear.dicelore.quest` |
| `public/` | Build output (not in git) |

## Recipes

Needs Python 3.13 (`py -3.13` on Windows) and [just](https://github.com/casey/just). Recipes work in
PowerShell and sh.

```
just setup                      # create .venv and install requirements-dev.txt
just test                       # run the tests
just build                      # build the site into public/
just serve                      # build, then serve at http://localhost:8000 (just serve 9000 for another port)
just site-diff                  # compare the built site with main, page by page (--fail-on-change)
just import <export-folder>     # re-import an Obsidian Portal export into content/posts/
```

`requirements.txt` holds only what the site build needs (what the publish workflow installs);
`requirements-dev.txt` adds the importer and test packages.

## Adding a post

1. Create `content/posts/YYYY-MM-DD-<slug>.md`, for example
   `content/posts/2026-09-15-into-the-amber-temple.md`:

   ```markdown
   ---
   title: 'Into the Amber Temple'
   date: '2026-09-15T21:00:00-05:00'
   tagline: Cold, dark and whispering
   tags: [Amber Temple, Vasilka]
   slug: into-the-amber-temple
   ---

   ## At a Glance:

   * **The climb:** ...
   ```

   `title` and `date` are required. `date` is ISO 8601 with the Central-time offset (`-05:00` in
   summer, `-06:00` in winter); posts sort by it. `slug` defaults to the file name without the date;
   it sets the page address `/posts/<slug>/`. `tagline` and `tags` are optional. Quote titles that
   contain a colon.
2. Run `just serve` and check the post at <http://localhost:8000/>.
3. Commit the file and open a pull request (see `CONTRIBUTING.md`). GitHub runs the tests and a
   build on every pull request; GitHub Pages publishes the site when it is merged to `main`.

## Wiki and search

`content/wiki/<slug>.md` holds one page per character, person, place, item or faction. Front
matter: `title`, `type` (`character`, `npc`, `creature`, `place`, `item`, `faction`, `deity`,
`other`), optional `aliases`, `summary`, `player`, `source`. The build
(`wiki.py`):

- links the first mention of each page's title or alias in every post and wiki page,
- lists on every wiki page the sessions that mention it ("Appears in"),
- writes `/wiki/`, one page per entry, and `/search/` with a prebuilt `search-index.json`. Search
  runs in the browser with a few lines of the site's own JavaScript; no outside scripts.

Pages come from two places, and the tools keep them apart:

- **Written by us** (`source: Written on Obsidian Portal`, or anything you add by hand). Never
  rewritten by the tools except to re-import from Obsidian Portal.
- **Compiled from the adventure log.** `just wiki-from-log` reads entity lists in
  `data/log-extract/*.json` (name, type, aliases, summary, facts, each fact citing the post it came
  from) and adds a "From the adventure log" section below any hand-written text, or creates a
  draft page. Re-running replaces only that section, and regenerates the compiled draft pages
  (`source: Compiled from the adventure log`) from scratch. Reviewed fixes (two spellings of one
  person, a wrong fact, an alias that mislinks, a wrong type) go in
  `data/log-extract/corrections.yaml`, so they survive the extraction being redone. Today the lists were made by having Claude read
  the posts; the same step can later run on session transcripts and open a pull request for review.

```
just import-wiki <export.json>  # Obsidian Portal character and wiki pages (see tools/import_op_wiki.py)
just wiki-from-log              # merge data/log-extract/*.json into content/wiki/
```

## The map

`/map/` shows our own map of Barovia, drawn by `barovia_map.py` in the style of a hand-coloured
regional map: parchment, green conifer woods, snow-capped mountains, blue lakes and rivers, tan
roads and mist at the edges. It is generated from a fixed seed, so every build draws the same map;
the geography follows the table map, and nothing is traced from a published map. The base image,
`/map/barovia.svg`, is clean: places and the trail are an overlay, so the background can be
swapped later without touching anything else.

- The roads in `barovia_map.ROADS` (and dotted `TRACKS`) are also a graph. Each leg of the party's
  trail follows the roads between two places by the shortest route, drawn as a thin red
  breadcrumb line; repeat trips sit side by side, so a well-worn road shows several lines.
- Each session gets a small numbered marker where it ended; hover for its date and title, tap to
  read it. Markers for sessions that ended in the same place fan out around it.
- `data/map.yaml` places wiki pages on the map (each on a road vertex) and says which rooms and
  buildings are `within` which place. `data/trail.yaml` lists where the party actually went each
  session; mentions are not visits.
- Where places, roads, crossroads, lakes, rivers, forests and mountains sit follows the official
  map's layout, simplified and redrawn. `data/travel-times.yaml` holds the hours on foot it marks
  on each leg of road; the map prints them beside the roads as labels only. A test checks every
  printed number against the table.
- On `/map/` a toggle shows or hides the trail, a slider steps through it session by session, and
  buttons zoom and pan. Each post shows "Where we were"; each place's wiki page shows where it is.

The footer carries the disclaimer the Wizards of the Coast Fan Content Policy asks for, and the
site's license line.

## License

See `LICENSE`. The code is all rights reserved (Christopher O'Toole); the posts, wiki, map data and
AI art are CC BY-NC 4.0; drawings and photos by the players and the DM stay their artists' own.

## Design

`static/style.css` is a dark editorial theme with one blood-red accent: a serif for display, the
system sans for reading, an 18px body on a 68-character measure, colours that meet WCAG AA. No web
fonts, frameworks or scripts from other sites; a few lines of the site's own JavaScript drive the map,
search, the wiki filter and the table of contents highlight. Small libraries may be copied into
`static/vendor/` under the rules in `AGENTS.md` (listed in `data/vendor.yaml`). `article.py` adds the reading aids:
reading time, heading ids and a table of contents, the "At a Glance" callout, card teasers and
the cast list.

## Importing from Obsidian Portal

`just import ../strahd-blog-export` reads `posts/<slug>.textile` (with `title:`/`date:`/`tagline:`/
`tags:` header lines), `posts/<slug>.html` and `manifest.csv`, and writes one Markdown file per post.
Textile becomes HTML with the `textile` package, then Markdown with `markdownify`. Obsidian Portal
wiki links (`[[Page]]`, `[[Page | Text]]`, `[[:character | Text]]`) become normal links to the wiki
page, using the href from the rendered post HTML when present; `[[File:...]]` assets become images.
Re-running overwrites the imported files with identical output, so do not hand-edit an imported post
and then re-import.

## Hosting: GitHub Pages at owlbear.dicelore.quest

`.github/workflows/pages.yml` builds and publishes the site on every push to `main`. It asks GitHub
Pages for the site's address and path, so the same workflow works on the default address
(<https://magus-inc.github.io/strahd-log/>, where links need the `/strahd-log/` prefix) and on the
custom domain (<https://owlbear.dicelore.quest/>, at `/`). The build takes those as `URL` and
`BASE_PATH` (or `--base-path`); `just serve` uses `/`.

Setting up the custom domain:

1. At Porkbun, `dicelore.quest` > DNS: a `CNAME` record, host `owlbear`, answer `magus-inc.github.io`.
2. On GitHub, Magus-Inc/strahd-log > Settings > Pages > Custom domain: `owlbear.dicelore.quest`, then
   tick "Enforce HTTPS" once the certificate is issued. (Do this after the DNS record exists, or the
   default address starts forwarding to a name that does not resolve yet.)

`static/CNAME` records the domain in the published files too. Pages needs the repository to be
public and Settings > Pages > Source set to "GitHub Actions".

### Pull request previews

Every open pull request from a branch of this repository is built into `/pr-preview/pr-N/` (for
example <https://owlbear.dicelore.quest/pr-preview/pr-62/>) and published along with `main`, and
the pull request gets one comment with the link, updated on each push. When the pull request closes,
the next publish leaves it out, so the preview goes away. Pull requests from forks get no preview,
since their code would run with the repository's token.

`tools/pr_previews.py` does the work. Previews carry a red "Preview of pull request #N" banner and a
`noindex` tag, `robots.txt` blocks `/pr-preview/`, and they are built without `GOATCOUNTER` or
`GOOGLE_ANALYTICS`, so search engines and page-view counts skip them. A pull request starts the Checks
workflow, which starts `pages.yml` (`workflow_run`), always the copy on `main`; changes to the workflow
itself only take effect once merged. (GitHub blocks `pull_request_target`, which this used before, in
public repositories since 2026-12-02.)

## Page views

[GoatCounter](https://www.goatcounter.com) counts visits per page: free for a site like this, no
cookies and nothing stored in the visitor's browser. The publish workflow
sets `GOATCOUNTER: owlbear`, which adds a few lines of our own script to every page that report the
page's path, title and referring site to <https://owlbear.goatcounter.com>. Local builds, `just
serve` and pull-request checks leave `GOATCOUNTER` unset, so they never count. To use a different
GoatCounter site, change that line; to stop counting, delete it.

Session posts also report whether they were read, as GoatCounter events (they show on the dashboard
next to the page views):

- `/read/posts/<post>/started`: the post was open, with the tab in front, for 30 seconds.
- `/read/posts/<post>/halfway`: the reader scrolled past the middle of the post.
- `/read/posts/<post>/finished`: the reader reached the end after spending at least half the post's
  "min read" time on it, so a quick scroll to the bottom doesn't count.

Each is sent at most once per visit. Compare `finished` with the post's views to see how many visitors
read it all.

### Google Analytics

Google Analytics 4 runs beside GoatCounter (Chris, 2026-11-04). The publish workflow sets
`GOOGLE_ANALYTICS: G-7CE3V3QTJ8`, which loads Google's own tag (`googletagmanager.com/gtag/js`) on
every page; unlike GoatCounter it sets Google's `_ga` cookies. Every count still goes to GoatCounter
too. The read events above also go to Google as `read_started`, `read_halfway` and `read_finished`,
and picture and deck votes as a `vote` event (its `vote_choice` is the page path and choice). Local
builds, previews and site diffs leave `GOOGLE_ANALYTICS` unset; to stop sending to Google, delete
that line.

## Search engines

The build writes `sitemap.xml` (the home page, every post, the wiki and its pages, the map and tags
pages) and a `robots.txt` that points to it; the publish workflow adds the `/pr-preview/` block and
keeps the `Sitemap:` line. Posts carry schema.org `BlogPosting` data and the home page `WebSite`
data, so Google can show them as articles. Google Search Console verifies the domain with a DNS TXT
record at Porkbun, so the site needs no verification file.

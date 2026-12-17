// The site's own script, shared by every page (fix 6 of the Modern Web Guidance audit, 2026-12-16).
// The build renders this template once into /site.js; base.html loads it with defer, so the browser
// caches it once instead of reading the same code inside every page, and it runs after the page is
// parsed. Page-only scripts stay in their own templates. Without it, every link still works.

// Search from any page (Chris, 2026-11-04: "so many extra clicks and page loads"). The magnifier in the
// header (and Search in the menu) opens this panel over the page: the keyboard comes up at once and
// results show as you type, without loading the search page. The index is fetched only the first time
// the panel opens. The last search is remembered for this tab, so Back from a result and one tap
// brings it back. "/" opens it from the keyboard. Without the script the links go to the search page.
{% include "_search_match.js" %}
{% include "_search_results.js" %}
(function () {
  var base = {{ base | tojson }};
  var box = document.querySelector("dialog.search-panel");
  if (!box || !box.showModal) return;
  var input = box.querySelector("input"), list = box.querySelector("ol"), status = box.querySelector("[role=status]");
  var EMPTY = status.textContent, KEY = "search:q";
  var entries = null, loading = null, failed = false, pressed = false;
  function load() {
    if (!loading) {
      loading = fetch(base + "search-index.json").then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(function (data) { entries = data; failed = false; });
      loading.catch(function () {
        loading = null;  // the next keystroke tries again
        failed = true;
        status.innerHTML = 'Search could not load. Try the <a href="' + base + 'search/">search page</a>.';
      });
    }
    return loading;
  }
  function run() {
    var q = input.value.trim();
    try { sessionStorage.setItem(KEY, input.value); } catch (e) {}
    if (!q) { list.innerHTML = ""; status.textContent = EMPTY; return; }
    if (!entries) {
      if (!failed) status.textContent = "Loading search…";
      load().then(run, function () {});
      return;
    }
    SearchResults.show(SearchMatch.search(entries, q), list, status, base);
  }
  function open() {
    var page = document.getElementById("q");  // already on the search page: use its own box
    if (page) { page.focus(); page.select(); return; }
    var menu = document.getElementById("site-menu");  // the phone menu, if open
    if (menu && menu.hidePopover && menu.matches(":popover-open")) menu.hidePopover();
    if (!box.open) {
      var saved = "";
      try { saved = sessionStorage.getItem(KEY) || ""; } catch (e) {}
      if (saved && !input.value) input.value = saved;
      box.showModal();
      document.documentElement.classList.add("search-open");
    }
    input.focus();  // in the same tap, so phones bring up the keyboard
    input.select();
    run();
  }
  document.querySelectorAll("[data-search-open]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;  // a new tab still gets the search page
      e.preventDefault(); open();
    });
    a.addEventListener("pointerdown", function () {  // a head start on the index
      if (!document.getElementById("q")) load();  // the search page has its own copy
    }, { once: true });
  });
  input.addEventListener("input", run);
  input.addEventListener("keydown", function (e) {  // one Esc closes and keeps the words (a search box would clear them first)
    if (e.key === "Escape") { e.preventDefault(); box.close(); }
  });
  box.querySelector("form").addEventListener("submit", function (e) { e.preventDefault(); input.blur(); });  // Enter or Search hides the keyboard
  box.querySelector(".search-panel-close").addEventListener("click", function () { box.close(); });
  // A tap outside the panel closes it; a drag that starts inside (selecting words) and ends outside does not.
  box.addEventListener("pointerdown", function (e) { pressed = e.target === box && outside(e); });
  box.addEventListener("click", function (e) { if (pressed && e.target === box && outside(e)) box.close(); pressed = false; });
  function outside(e) {
    var r = box.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  }
  box.addEventListener("close", function () { document.documentElement.classList.remove("search-open"); });
  document.addEventListener("keydown", function (e) {
    var t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
    if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey && !e.altKey && !document.querySelector("dialog[open]")) {
      e.preventDefault(); open();
    }
  });
})();

// Section links (Chris, 2026-11-04): tapping the link icon by a heading jumps there as usual and
// also copies the section's address, so it can be pasted into Discord. No script, no copy: the
// address bar still shows it.
document.querySelectorAll("a.heading-link").forEach(function (a) {
  a.addEventListener("click", function () {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(a.href).then(function () {
      a.setAttribute("data-copied", "");
      setTimeout(function () { a.removeAttribute("data-copied"); }, 1800);
    }, function () {});
  });
});

// The phone menu is a popover (base.html). If the window widens past the phone layout while it is
// open (a tablet turned sideways), close it: the wide layout shows the links in the header bar.
(function () {
  var menu = document.getElementById("site-menu"), wide = window.matchMedia && matchMedia("(min-width: 720px)");
  if (!menu || !menu.hidePopover || !wide || !wide.addEventListener) return;
  wide.addEventListener("change", function (e) {
    if (e.matches && menu.matches(":popover-open")) menu.hidePopover();
  });
})();

// Votes: slide decks and pairs of AI pictures. Each vote is a GoatCounter event (no cookies, no login),
// counted under /vote/<page>/<choice> on the dashboard. The browser remembers its own vote so the
// buttons stay thanked on a return visit.
document.querySelectorAll(".vote-group").forEach(function (group, n) {
  var status = group.querySelector(".vote-status"), buttons = group.querySelectorAll("[data-vote]");
  var path = location.pathname, base = "{{ base }}";
  if (path.indexOf(base) === 0) path = "/" + path.slice(base.length);
  var key = "vote:" + path + n;
  function thank(label) {
    status.textContent = "Thanks! Your vote for " + label + " is in.";
    status.hidden = false;
    buttons.forEach(function (b) { b.disabled = true; if (b.dataset.label === label) b.setAttribute("aria-pressed", "true"); });
  }
  var saved = null;
  try { saved = localStorage.getItem(key); } catch (e) {}
  if (saved) thank(saved);
  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
{% if counter %}
      new Image().src = "https://{{ counter }}.goatcounter.com/count?e=true&p=" +
        encodeURIComponent("/vote" + path + b.dataset.vote) + "&t=" + encodeURIComponent("Vote: " + b.dataset.label) +
        "&rnd=" + Math.random().toString(36).slice(2);
{% endif %}
{% if ga %}
      if (window.gtag) gtag("event", "vote", {vote_choice: path + b.dataset.vote});
{% endif %}
      try { localStorage.setItem(key, b.dataset.label); } catch (e) {}
      thank(b.dataset.label);
    });
  });
});

// Tap a picture to see it full size (Chris, 2026-11-02). Slide decks have their own full screen,
// and map sprites and list thumbnails are not pictures to study, so they are left alone. A post's
// AI picture links to its wiki page: the viewer keeps that link. Without the script, links still work.
// In the viewer the picture fills the screen; scroll, pinch or tap to zoom in further, drag to look
// around, and tap outside the picture, the X or Esc to close.
(function () {
  var ZOOMABLE = ".prose img, .infobox img, .wiki-hero img, .image-grid img";
  var MAX_ZOOM = 6, TAP_ZOOM = 2.5;
  var box = document.querySelector("dialog.zoom");
  if (!box || !box.showModal) return;
  var big = document.createElement("img"), note = box.querySelector("p"), hint = box.querySelector(".zoom-hint");
  box.insertBefore(big, note);
  var s = 1, tx = 0, ty = 0, pointers = {}, pinch = null, moved = false;
  function draw() {
    big.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + s + ")";
    big.style.cursor = s > 1 ? "grab" : "zoom-in";
  }
  function fit() {  // as big as the screen allows, even past the file's own size
    var w = big.naturalWidth, h = big.naturalHeight;
    if (!w || !h) return;
    var k = Math.min(window.innerWidth * 0.96 / w, window.innerHeight * 0.96 / h);
    big.style.width = Math.round(w * k) + "px"; big.style.height = Math.round(h * k) + "px";
  }
  function zoomTo(next, cx, cy) {  // keep the point under the cursor or fingers still
    next = Math.max(1, Math.min(MAX_ZOOM, next));
    var r = big.getBoundingClientRect(), left = r.left - tx, top = r.top - ty;
    var lx = (cx - left - tx) / s, ly = (cy - top - ty) / s;
    s = next; tx = cx - left - lx * s; ty = cy - top - ly * s;
    if (s === 1) { tx = 0; ty = 0; }
    draw();
  }
  function open(img) {
    s = 1; tx = 0; ty = 0; draw();
    big.style.width = big.style.height = "";
    big.onload = fit;
    big.src = img.src; big.alt = img.alt;  // the original, not the smaller srcset copy the page shows
    note.textContent = img.alt || "";
    var link = img.closest("a.ai-picture");
    if (link) {
      var a = document.createElement("a");
      a.href = link.href; a.textContent = "See " + (link.title || "this picture in the wiki");  // title: "<name> in the wiki"
      if (note.textContent) note.appendChild(document.createTextNode(" · "));
      note.appendChild(a);
    }
    note.hidden = !note.textContent;
    box.showModal();
    if (big.complete) fit();
    var full = img.dataset.full;  // a bigger copy, fetched only now that someone wants a closer look
    if (full) {
      var hi = new Image();
      hi.onload = function () { if (box.open && big.alt === img.alt) big.src = full; };
      hi.src = full;
    }
  }
  document.querySelectorAll(ZOOMABLE).forEach(function (img) {
    if (img.closest(".deck, .map, .pic-thumb")) return;
    img.setAttribute("data-zoomable", "");
    var link = img.closest("a");
    (link || img).addEventListener("click", function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;  // new-tab clicks still follow the link
      e.preventDefault(); open(img);
    });
  });
  box.addEventListener("wheel", function (e) {
    e.preventDefault();
    zoomTo(s * Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.002)), e.clientX, e.clientY);
  }, { passive: false });
  big.addEventListener("pointerdown", function (e) {
    pointers[e.pointerId] = { x: e.clientX, y: e.clientY }; moved = false;
    big.setPointerCapture(e.pointerId);
    var ids = Object.keys(pointers);
    if (ids.length === 2) {
      var p = pointers[ids[0]], q = pointers[ids[1]];
      pinch = { d: Math.hypot(p.x - q.x, p.y - q.y), s: s };
    }
    e.preventDefault();
  });
  big.addEventListener("pointermove", function (e) {
    var last = pointers[e.pointerId];
    if (!last) return;
    var dx = e.clientX - last.x, dy = e.clientY - last.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
    pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
    var ids = Object.keys(pointers);
    if (ids.length === 2 && pinch) {
      var p = pointers[ids[0]], q = pointers[ids[1]];
      zoomTo(pinch.s * Math.hypot(p.x - q.x, p.y - q.y) / pinch.d, (p.x + q.x) / 2, (p.y + q.y) / 2);
    } else if (ids.length === 1 && s > 1) {
      tx += dx; ty += dy; draw();
    }
  });
  function lift(e) {
    delete pointers[e.pointerId];
    if (Object.keys(pointers).length < 2) pinch = null;
  }
  big.addEventListener("pointerup", lift);
  big.addEventListener("pointercancel", lift);
  big.addEventListener("click", function (e) {  // a tap zooms in where you tapped, a second tap back out
    e.stopPropagation();
    if (moved) return;
    zoomTo(s > 1 ? 1 : TAP_ZOOM, e.clientX, e.clientY);
    if (hint) hint.hidden = true;
  });
  box.addEventListener("click", function (e) { if (e.target.tagName !== "A") box.close(); });
  window.addEventListener("resize", function () { if (box.open) { s = 1; tx = ty = 0; draw(); fit(); } });
})();

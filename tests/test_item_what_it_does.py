"""The last magic items get a "What it does" section (Chris, 2026-11-02).

The table's own rules come first. Rules that come only from a book sit under an italic line that says
they may differ at our table, so a reader never takes them for the DM's ruling.
"""
from pathlib import Path

import pytest
import yaml

WIKI = Path(__file__).resolve().parent.parent / "content" / "wiki"
CAVEAT = "may differ at our table"

# page: (bullets above the caveat, words the table's own rules must keep, words the book's rules must
# keep, hidden sources the section came from)
WIKIDOT = "https://dnd5e.wikidot.com/"
ITEMS = {
    "cloak-of-elvenkind": (0, (), ("attunement", "hood up", "advantage on Dexterity (Stealth)", "have disadvantage"),
                           (WIKIDOT + "wondrous-items:cloak-of-elvenkind",)),
    "hat-of-disguise": (0, (), ("attunement", "cast *disguise self*, as often as you like", "up to 1 hour"),
                        (WIKIDOT + "wondrous-items:hat-of-disguise",)),
    "amulet-of-proof-against-detection-and-location": (
        0, (), ("attunement", "can't target you", "scrying"),
        (WIKIDOT + "wondrous-items:amulet-of-proof-against-detection-and-location",)),
    "moontouched-rapier": (2, ("+1 to attack and damage rolls", "glows faintly"),
                           ("bright light for 15 feet and dim light for 15 feet more",),
                           ("notes-c2lopb", WIKIDOT + "wondrous-items:moon-touched-sword")),
    "chest-of-holding": (3, ("solving its puzzle", "500 pounds", "can't force in", "large enough to hold Argynvost's skull"),
                         ("64 cubic feet", "10 minutes", "within 10 feet to a random place on the Astral Plane"),
                         ("notes-f9x2i1", "transcript-529b59", "transcript-0go74y")),
    "gray-stones": (2, ("Crush it as an action", "Each stone works once", "must have seen it before"),
                    ("1,000 feet", "within 30 feet", "10 minutes", "lead"), ("notes-g74ycc", "transcript-529b59")),
    "wondrous-flint-and-steel": (2, ("no smoke",), ("bright light for 10 feet", "within 30 feet", "command word"),
                                 ("notes-qzj476",)),
    "spirit-mirror": (1, ("hand mirror", "ethereal realm"), ("out to 60 feet", "Once a day"),
                      ("notes-sh6fu8",)),
    "gleaming-half-plate": (0, (), ("15 plus your Dexterity modifier, up to +2", "isn't settled"), (WIKIDOT + "armor",)),
    "silver-thorn-collars": (3, ("drives thorns into the wearer's neck for 31 piercing damage, no matter what",
                                 "The one trying must also make a Dexterity save or take 31", "thieves' tools"),
                             (), ("transcript-rcznh0",)),
    "potion-of-fire-breath": (1, ("drinking a potion is a bonus action",),
                              ("within 30 feet", "DC 13 Dexterity", "4d6", "three breaths or 1 hour"),
                              ("transcript-tegn0i", WIKIDOT + "wondrous-items:potion-of-fire-breath")),
    "silvered-1-shortsword": (2, ("+1 to attack and damage rolls", "is silvered"), (), ("notes-rzo4u0",)),
    "izek-s-arm": (2, ("hurls a flame", "volley of fire", "isn't settled"), (), ("notes-7xthjf",)),
    "telescope": (1, ("around corners",), (), ("notes-a6x5dv",)),
}


def _page(slug: str) -> tuple[dict, str]:
    _, front, body = (WIKI / f"{slug}.md").read_text(encoding="utf-8").split("---\n", 2)
    assert body.count("## What it does") == 1, slug
    # above the marker, where the wiki tools never overwrite it
    rules = body.split("<!-- from-the-log -->", 1)[0].split("## What it does", 1)[1]
    return yaml.safe_load(front), rules


@pytest.mark.parametrize("slug", ITEMS)
def test_item_says_what_it_does(slug):
    bullets, table, book, _ = ITEMS[slug]
    _, rules = _page(slug)
    ours, caveat, theirs = rules.partition(CAVEAT)
    assert bool(caveat) == bool(book), f"{slug}: book rules, and only those, need the caveat line"
    for word in table:
        assert word in ours, f"{slug}: {word!r} is the table's rule, so it goes above the caveat"
    for word in book:
        assert word in theirs, f"{slug}: {word!r} is a book rule, so it goes below the caveat"
    # a rule added above the caveat claims to be the table's own: give it a source, then count it here
    assert ours.count("\n* ") == bullets, f"{slug}: bullets above the caveat"


@pytest.mark.parametrize("slug", ITEMS)
def test_item_rules_have_a_hidden_source(slug):
    meta, _ = _page(slug)
    assert set(ITEMS[slug][3]) <= set(meta.get("sources") or []), slug


def test_half_plate_does_not_guess_its_magic():
    _, rules = _page("gleaming-half-plate")
    assert "we don't know that this is the same" in rules


def test_no_page_calls_the_collars_lethal():
    """The DM read 31 piercing damage (3/10/2026); "kills the wearer" was the table's guess."""
    page = (WIKI / "silver-thorn-collars.md").read_text(encoding="utf-8")
    assert "lethal" not in page and "would kill the wearer" not in page

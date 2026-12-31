"""How many times the same content is on the maps, whatever its files are called, and how sure that is.

The table `copies` says which files are the same. This counts them, and tells apart what was compared by content, what goes by name, size and date, and what
is only likely. A file without a copy is surely alone when no other file has its size, or when all of that size were compared. Otherwise it may have a copy that nobody has found.
"""
from collections import Counter

from .facets.rules import Facet
from .read import to_settle

TIMES = "times"
COMPARED, NAMED, LIKELY = "Compared by content", "By name, size and date", "Likely, by name and size"
ALONE, OPEN, LEFT = "Surely no other", "Not compared yet", "Left uncompared"
EMPTY, UNKNOWN, LINKS = "Empty files", "Size not known", "Links"
SAYS = {
    COMPARED: "What is in these files was compared: all of it up to 192 KB, and the start, middle and end of larger ones.",
    NAMED: "Not all of these were opened. They have the same name, size and date, or the same place in a numbered row of files, which is nearly always the same content.",
    LIKELY: "A copy lies on a phone or in a cloud drive, where it can't be opened to compare, so only the name and the exact size speak for it.",
    ALONE: "No other file has this size, or all files of this size were compared and differ.",
    OPEN: "Another file of the same kind has exactly this size, under another name or date. Opening one file or more would settle it. Most such pairs differ, but some of these may have a copy.",
    LEFT: "Another file has exactly this size, but it is of another kind, or both are generally downloadable, or one is and is small, or one of the two can't be read, as on a phone, in a cloud drive or in a closed folder. So organize-me doesn't compare them. Hardly any of them has a copy.",
    EMPTY: "There is nothing in these files, so they are not counted as copies of each other.",
    UNKNOWN: "The list gives no size for these, as for Google Docs, which exist only in Google Drive. So their copies can't be counted.",
    LINKS: "These only point to other files.",
}
STEPS = (10, 20, 50, 100)


def times(n):
    """'Once', '2 times', and from ten on a range."""
    if n < STEPS[0]:
        return "Once" if n == 1 else "%d times" % n
    low = max(s for s in STEPS if s <= n)
    return "%d times or more" % low if low == STEPS[-1] else "%d to %d times" % (low, STEPS[STEPS.index(low) + 1] - 1)


def apply(labelled, db, likely=(), shut=(), drives=()):
    """Adds the facet, in place. `likely` holds the numbers of files that are copies by name and size alone, `shut` those of folders that stay closed, and `drives` those of cloud drives and phones. Two names of one file on one disk count once."""
    count, unsure, named = Counter(), set(), set()
    at = {id: i for i, id in enumerate(labelled.ids)}
    for i, s in enumerate(labelled.sets):
        if s:
            count[s] += not labelled.second[i]
            if labelled.ids[i] in likely:
                unsure.add(s)
    if not any(n > 1 for n in count.values()):
        return
    values, same = [None] * len(labelled), []

    def size_done():
        """All files of one size: is each of them surely alone?"""
        contents = {content for _, content, _ in same}
        unread = contents - {content for _, content, read in same if read}
        for i, content, _ in same:
            if count.get(content, 1) < 2:
                values[i] = (1, ALONE if len(contents) == 1 or not unread else OPEN if labelled.ids[i] in settle else LEFT)

    settle = to_settle(db, shut, drives)
    size = None
    for r in db.execute("SELECT f.id, f.size, f.kind, c.evidence, r.hash "
                        "FROM files f LEFT JOIN copies c ON c.file_id = f.id LEFT JOIN reads r ON r.file_id = f.id "
                        "WHERE f.sidecar = 0 ORDER BY f.size"):
        i = at[r["id"]]
        if not r["size"] or r["kind"] in ("link", "special"):
            values[i] = (0, LINKS if r["kind"] in ("link", "special") else UNKNOWN if r["size"] is None else EMPTY)
            continue
        if r["size"] != size:
            size_done()
            size, same = r["size"], []
        s = labelled.sets[i]
        same.append((i, s or -1 - i, r["hash"] is not None))
        if s and r["evidence"] not in ("parts", "whole"):
            named.add(s)
    size_done()
    facet, column = Facet(TIMES, "Number of copies", "How many times is the same content here, whatever the files are called?"), labelled.blank()
    for i, s in enumerate(labelled.sets):
        if s and count[s] > 1:
            values[i] = (count[s], LIKELY if s in unsure else NAMED if s in named else COMPARED)
    # The page colors the numbers in the order in which they are given here.
    for n in sorted({v[0] for v in values if v and v[0]}):
        facet.code((times(n),))
    for i, v in enumerate(values):
        if v:
            column[i] = facet.code((times(v[0]), v[1]) if v[0] else (v[1],))
    labelled.facets.insert(next(n for n, f in enumerate(labelled.facets) if f.id == "whose"), facet)
    labelled.codes[TIMES] = column

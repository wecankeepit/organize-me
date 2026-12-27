"""Find a tree that someone poured into one folder: the same files under new numbers. No file is opened.

One equal size proves little. The same row of sizes in the same order does: five or more files, nearly all of
different sizes, that follow each other in a numbered folder and in another folder too.
"""
import re

SMALL = 4096        # smaller files share their sizes too often
FEWEST = 20         # files in a numbered folder before it is worth a look
RUN = 5             # files in a row that settle it
STEP = 4            # a row may skip this many places, for files that were added or left out
COMMON = 30         # a size held by more files than this starts no row
NUMBER = re.compile(r"(\d+)")


def natural(name):
    """a2 before a10, as people and most programs count."""
    return [(0, int(part), "") if part.isdigit() and part.isascii() else (1, 0, part) for part in NUMBER.split(name.lower()) if part]


def _folders(db):
    """(folder's number, its files), leaving out what never takes part."""
    here, files = None, []
    for row in db.execute("SELECT dir_id, id, name, ext, size FROM files WHERE sidecar = 0 AND size >= %d "
                          "AND kind NOT IN ('link', 'special') ORDER BY dir_id" % SMALL):
        if row["dir_id"] != here:
            if files:
                yield here, files
            here, files = row["dir_id"], []
        files.append((row["name"], row["id"], (row["size"], row["ext"])))
    if files:
        yield here, files


def _numbered(files):
    return len(files) >= FEWEST and sum(bool(re.search(r"\d", name)) for name, _, _ in files) >= 0.8 * len(files)


def _rows(pairs):
    """Rows of steps through pairs of places (in the numbered folder, in the other folder), longest first."""
    length, before = {}, {}
    steps = sorted(((a, b) for a in range(1, STEP + 1) for b in range(1, STEP + 1)), key=sum)
    for i, p in sorted(pairs):
        best = max(((length.get((i - a, p - b), 0), -a - b, (i - a, p - b)) for a, b in steps))
        length[(i, p)] = best[0] + 1
        before[(i, p)] = best[2] if best[0] else None
    used_i, used_p = set(), set()
    for end in sorted(length, key=lambda pair: -length[pair]):
        if length[end] < RUN:
            break
        row = []
        while end and end[0] not in used_i and end[1] not in used_p:
            row.append(end)
            end = before[end]
        if len(row) >= RUN:
            used_i.update(i for i, _ in row)
            used_p.update(p for _, p in row)
            yield row[::-1]


def find(job):
    """Pairs of file numbers that are the same file, found by order."""
    db = job.db
    shared = {tuple(r) for r in db.execute("SELECT size, ext FROM files WHERE sidecar = 0 AND size >= %d "
                                           "GROUP BY size, ext HAVING COUNT(*) > 1" % SMALL)}
    wanted = {}  # numbered folder -> its files in order, with None for a file that has its size and ending to itself
    for folder, files in _folders(db):
        job.check()
        if _numbered(files) and sum(key in shared for _, _, key in files) >= RUN:
            wanted[folder] = [(i, key) if key in shared else None for _, i, key in sorted(files, key=lambda f: natural(f[0]))]
    keys = {f[1] for files in wanted.values() for f in files if f}
    del shared
    places = {}  # size and ending -> where files like that are
    few = set()  # folders too small to make a sure row of their own
    at = [{}, {}]  # for each way to sort names: (folder, place) -> (file, size and ending)
    for folder, files in _folders(db):
        job.check()
        if not any(key in keys for _, _, key in files):
            continue
        if len(files) < 2 * RUN:
            few.add(folder)
        for way, order in enumerate((natural, str.lower)):
            for place, (_, i, key) in enumerate(sorted(files, key=lambda f: order(f[0]))):
                if key in keys:
                    at[way][(folder, place)] = (i, key)
                    places.setdefault(key, ([], []))[way].append((folder, place))
    parent = dict(db.execute("SELECT id, parent_id FROM dirs").fetchall()) if wanted else {}
    found = set()
    for folder, files in wanted.items():
        job.check()
        best = {}
        for way in (0, 1):
            pairs = {}
            for i, file in enumerate(files):
                spots = places[file[1]][way] if file else ()
                if len(spots) <= COMMON:
                    for other, place in spots:
                        if other != folder:
                            pairs.setdefault(other, []).append((i, place))
            for other, some in pairs.items():
                placed = {}
                for row in _rows(some) if len(some) >= RUN else ():
                    kinds = {files[i][1] for i, _ in row}
                    if len(kinds) < max(RUN - 1, 0.6 * len(row)):
                        continue
                    placed.update((i, at[way][(other, p)][0]) for i, p in row)
                    for (i, p), (j, q) in zip(row, row[1:]):  # common sizes inside a row belong to it
                        for step in range(1, j - i) if j - i == q - p else ():
                            inside = at[way].get((other, p + step))
                            if inside and files[i + step] and inside[1] == files[i + step][1]:
                                placed[i + step] = inside[0]
                if len(placed) > len(best.get(other, ())):
                    best[other] = placed
        sources = [set() for _ in files]  # the folders each file was found in
        for other, placed in best.items():
            for i, same in placed.items():
                sources[i].add(other)
                found.add((files[i][0], same))
        if sum(map(bool, sources)) >= 0.7 * len(files):
            found.update(_between(files, sources, places, at, parent, few))
    return found


def _between(files, sources, places, at, parent, few):
    """Folders with only a few files make no row of their own. Take them when they sit beside the rows around them."""
    count, before, after = len(files), [None] * len(files), [None] * len(files)
    last = None
    for i in range(count):
        last = sources[i] or last
        before[i] = last
    last = None
    for i in reversed(range(count)):
        last = sources[i] or last
        after[i] = last
    for i, file_key in enumerate(files):
        if not file_key:
            continue
        file, key = file_key
        spots = places[key][0]
        if sources[i] or key[0] < 4 * SMALL or len(spots) > COMMON:
            continue
        near = set()
        for other in (before[i] or set()) | (after[i] or set()):
            near |= {other, parent.get(other), ("in", other), ("in", parent.get(other))}
        near -= {None, ("in", None)}
        for other, place in spots:
            if other in few and (other in near or ("in", parent.get(other)) in near):
                yield file, at[0][(other, place)][0]

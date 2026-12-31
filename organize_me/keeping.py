"""The map of originals, backup and curated selection.

Everyone gets it, whatever they have so far. Each file that isn't generally downloadable has an original and should have a copy in another place, so that a fire or a theft leaves one of them.
A second drive in the same place is only half of that. A few files that a lot of work or praise stands behind have one more copy in a curated selection. Copies that exist are told apart from copies that are only suggested. Nothing here copies anything: it reads the labels, and the page draws them.
"""
from array import array

from . import chosen as choosing, cloud, disks, offline
from .facets.rules import Facet
from .versions import Folders, _drive

ORIGINALS, BACKUP, CURATED = SECTIONS = "Originals", "Backup", "Curated selection"
THERE, LIKELY, PLANNED, IN_CASE = range(4)     # in case: a copy that is missing only if the person says that a drive is not where it was said to be
ALONE, NEAR, AWAY_LIKELY, AWAY = range(4)       # how safe an original is: no copy on another drive, one in the same place, one in another place by name and size, one there for sure
HERE, ELSEWHERE = "here", "elsewhere"
SECOND, OFFLINE, WAITING, ADDED, BY_CLAUDE = "Another place", "Another place, not in a cloud", "Not there yet", "Added by you", "Picked by Claude"
THEIRS = 2


class Places(Folders):
    """Folders with the drive that each lies on, and the folder around it in which the person set things apart."""

    def __init__(self, labelled, clouds, computers, on):
        super().__init__(labelled, clouds, computers)
        where = labelled.facet("where")
        self.drive, self.picked = [""] * len(where.names), array("I", bytes(4 * len(where.names)))
        self.where = where
        for v in range(1, len(where.names)):
            up, name = where.parents[v], where.names[v]
            if not up:
                self.drive[v] = clouds.get(name) or cloud.service(self.path[v]) or on[name]
            else:
                self.drive[v] = self.drive[up] if self.drive[up] in self.clouds else cloud.service(self.path[v]) or self.drive[up]
                # A name such as "Portfolio" speaks for the folder and two levels below it, not for raw photos, a trash or a library in there.
                if self.picked[up] and (self.picked[up] == up or self.picked[up] == where.parents[up]) and not choosing.NOT_CHOSEN.search(name):
                    self.picked[v] = self.picked[up]
            if not self.picked[v] and not self.backup[v] and (choosing.APART.match(name) or up and self.drive[v] in self.clouds and choosing.PUBLIC.search(name)):
                self.picked[v] = v


def drives_of(labelled, clouds, computers, known):
    """({folder: name of its drive}, pairs that may be one disk). `known` has what the disk of each folder says of itself."""
    where, roots = labelled.facet("where"), {}
    for v in range(1, len(where.names)):
        name = where.names[v]
        if not where.parents[v] and name not in clouds:
            address = labelled.addresses.get(name, name).replace("\\", "/")
            if not cloud.service(address):
                computer = computers.get(name, "This computer")
                roots[name] = (computer, _drive(address, computer))
    return disks.group(roots, known)


class _Tree:
    """The sections with their drives and folders, as one tree of values."""

    def __init__(self, places):
        self.facet, self.places, self.made, self.known = Facet("spot", "Copy", ""), places, {}, {}
        where = places.where
        roots = [v for v in range(1, len(where.names)) if not where.parents[v]]
        self.alone = {v for v in roots if sum(places.drive[r] == places.drive[v] for r in roots) == 1}

    def child(self, node, name):
        key = node, name
        if key not in self.made:
            self.made[key] = self.facet.code((*self.facet.path(node), name)) if node else self.facet.code((name,))
        return self.made[key]

    def folder(self, node, v):
        """The folder of today under a node. A drive with one listed folder needs no box for that folder."""
        if not v or v in self.alone:
            return node
        key = node, v
        if key not in self.known:
            self.known[key] = self.child(self.folder(node, self.places.where.parents[v]), self.places.where.names[v])
        return self.known[key]


def _contents(labelled):
    """Each content once: the rows of all its copies, without what is generally downloadable. Second names of one file on one disk are no copies."""
    of_set = {}
    for i, s in enumerate(labelled.sets):
        if labelled.second[i]:
            continue
        if s:
            of_set.setdefault(s, []).append(i)
        elif labelled.whose[i] != THEIRS:
            yield [i]
    yield from (rows for rows in of_set.values() if any(labelled.whose[i] != THEIRS for i in rows))


def _rooms(on, drives, clouds):
    """{drive: its volumes with known room}. `clouds` is {folder: cloud drive}. A drive here is a disk that breaks as a whole, so it can have several volumes, each with free space of its own."""
    out = {}
    for one in drives:
        name = next((on.get(r) or clouds[r] for r in one["roots"] if r in on or r in clouds), None)
        if name and "free" in one:
            out.setdefault(name, []).append(one)
    return out


def _left(rooms):
    """{drive: (free bytes, size of a block)} of its volume with the most room."""
    return {d: max((r["free"], r["block"]) for r in some) for d, some in rooms.items()}


def _targets(everywhere, missing, listed, left, clouds, phones=(), apart=lambda a, b: True, second=SECOND):
    """
    Where the missing copies of each drive would go: the disk in another place that already holds most backups, else a cloud drive that has the room, or holds as much already when its room is not known, else `second`, a place that isn't there yet. Never a phone. `apart` tells whether two drives are in different places.
    A disk whose free space is known has to have enough of it: `left` has {drive: (free bytes, size of a block)}, and what is planned here is taken off. `missing` has the sizes of the files, `everywhere` the drives, best first. Returns ({drive: target}, drives that were too full).
    """
    target, full = {}, []
    for d in sorted(everywhere, key=lambda d: -sum(missing.get(d, ()))):
        sizes = missing.get(d, ())
        for o in everywhere:
            if o == d or o in phones or not apart(d, o) or o in clouds and o not in left and sum(sizes) > listed[o]:
                continue
            if o in left:
                free, block = left[o]
                need = sum(-(-int(s) // block) * block for s in sizes)
                if need > free:
                    full.append(o)
                    continue
                left[o] = free - need, block
            target[d] = o
            break
        else:
            target[d] = second
    return target, sorted({o for o in full if second in target.values()})


def apply(labelled, clouds, computers, known, likely=(), picks=None, drives=(), homes=None, phones=()):
    """
    Lays out the three sections in `labelled.keeping`. `clouds` and `computers` are as in versions.apply, `known` has what each folder's disk says of itself, `likely` the
    numbers of files that were found to be copies by name and size alone, and `picks` the files that the person put into the selection or took out: {file number: "in" or "out"}. `drives` is what space.drives says of the room on them, and `homes` what the person said of where
    each folder's drive is: {folder: "here" or "elsewhere"}. Without that, all drives are taken to be in one place, and each cloud in another. `phones` has the names of phones:
    they hold originals and copies, but nothing is suggested to go there. No cloud is suggested for what offline.py keeps from it.
    """
    on, unsure = drives_of(labelled, clouds, computers, known)
    places = Places(labelled, clouds, computers, on)
    where, tree = labelled.codes["where"], _Tree(places)
    sections = [tree.child(0, name) for name in SECTIONS]
    drive = lambda i: places.drive[where[i]]  # noqa: E731
    at = {name: ELSEWHERE for root, name in on.items() if (homes or {}).get(root) == ELSEWHERE}
    place = lambda d: ("cloud", d) if d in places.clouds else at.get(d, HERE)  # noqa: E731
    files, spots, states, safe = array("I"), array("I"), array("B"), array("B")

    def put(i, node, state, sure=0):
        files.append(i)
        spots.append(node)
        states.append(state)
        safe.append(sure)

    def under(node, i):
        return tree.folder(node, where[i])

    # What goes into the selection: the answers first, then what has enough signs. A copy that lies apart already, as in a folder "Portfolio", is part of it only then.
    contents = []
    for rows in _contents(labelled):
        first = min(rows, key=lambda i: (labelled.whose[i] == THEIRS, places.backup[where[i]], drive(i) in places.clouds, bool(places.picked[where[i]]), labelled.rank[i], i))
        contents.append((first, rows))
    said, by_id = {}, {labelled.ids[i]: first for first, rows in contents for i in rows}
    for id, answer in (picks or {}).items():
        first = by_id.get(id)
        if first is not None and (first not in said or answer[1] == "person"):
            said[first] = answer
    ranked = choosing.rank(labelled, places, contents)
    whys = {i: choosing.words(clues) for _, i, _, clues in ranked}
    whys.update((i, why) for i, (_, who, why) in said.items() if who == "claude" and why)
    group = {i: ADDED if who == "person" else BY_CLAUDE for i, (answer, who, _) in said.items() if answer == "in"}
    group.update(choosing.suggest([r for r in ranked if r[1] not in said], len(contents), len(group), lambda i: where[i]))

    found, copies, held, curated, spare, in_case = [], {}, {}, {}, 0, set()
    for first, rows in contents:
        rest = [i for i in rows if i != first]
        chosen = next((i for i in sorted(rest, key=lambda i: labelled.rank[i]) if places.picked[where[i]]), None) if first in group else None
        others = {}
        for i in rest:
            if i == chosen:
                continue
            if drive(i) == drive(first) or drive(i) in others:
                spare += 1
            else:
                others[drive(i)] = i
        second = [i for i in (*others.values(), chosen) if i is not None and drive(i) != drive(first)]
        away = [i for i in second if place(drive(i)) != place(drive(first))]
        sure = (AWAY_LIKELY if all(labelled.ids[i] in likely for i in away) else AWAY) if away else NEAR if second else ALONE
        if sure >= AWAY_LIKELY and not any(drive(i) in places.clouds for i in (first, *away)):
            in_case.add(first)
        found.append((first, others, chosen, sure))
        held[drive(first)] = held.get(drive(first), 0) + 1
        for d in others:
            copies[d] = copies.get(d, 0) + 1
        if chosen is not None:
            curated[drive(chosen)] = curated.get(drive(chosen), 0) + 1
    state_of = lambda i: LIKELY if labelled.ids[i] in likely else THERE  # noqa: E731
    everywhere = sorted({*held, *copies, *curated}, key=lambda d: (d in places.clouds, -copies.get(d, 0), -held.get(d, 0), d))
    private = offline.held(labelled) or bytes(len(labelled))
    missing, closed, room = {}, {}, {}
    for first, _, _, sure in found:
        if sure < AWAY_LIKELY:
            (closed if private[first] else missing).setdefault(drive(first), array("d")).append(labelled.size[first])
    for i, size in enumerate(labelled.size):
        room[drive(i)] = room.get(drive(i), 0) + size
    rooms = _rooms(on, drives, clouds)
    left = _left(rooms)
    # What no cloud may get has fewer places to go, so it comes first.
    without, tight = _targets(everywhere, closed, room, left, places.clouds, phones, lambda a, b: b not in places.clouds and place(a) != place(b), OFFLINE)
    target, full = _targets(everywhere, missing, room, left, places.clouds, phones, lambda a, b: place(a) != place(b))
    full = sorted({*tight, *full})
    to_go = lambda i: (without if private[i] else target)[drive(i)]  # noqa: E731
    comes_from = {}
    for first, _, _, sure in found:
        if sure < AWAY_LIKELY or first in in_case:
            comes_from.setdefault(to_go(first), set()).add(drive(first))
    for first, others, _, sure in found:
        put(first, under(tree.child(sections[0], drive(first)), first), THERE, sure)
        for d, i in others.items():
            put(i, under(tree.child(sections[1], d), i), state_of(i))
        if sure < AWAY_LIKELY or first in in_case:
            to = to_go(first)
            node = tree.child(sections[1], to)
            if to not in (SECOND, OFFLINE):
                node = tree.child(node, WAITING)
            put(first, under(tree.child(node, "From %s" % drive(first)) if len(comes_from[to]) > 1 else node, first), PLANNED if sure < AWAY_LIKELY else IN_CASE)

    # The selection lies on one of the drives: where there is one already, else in the cloud, where it is at hand everywhere, else beside most of the originals.
    home = max(curated, key=curated.get) if curated else next((d for d in sorted(held) + sorted(copies) if d in places.clouds), max((d for d in held if d not in phones), key=held.get, default=SECOND))
    at_home = tree.child(sections[2], home)
    added = tree.child(at_home, ADDED)
    # Nor does the selection bring such a file into a cloud: it then lies beside the originals.
    at_disk = at_home if home not in places.clouds else tree.child(sections[2], max((d for d in held if d not in phones and d not in places.clouds), key=held.get, default=OFFLINE))
    added_disk = tree.child(at_disk, ADDED)
    for first, _, chosen, _ in found:
        if chosen is not None:
            put(chosen, tree.folder(tree.child(sections[2], drive(chosen)), where[chosen]), state_of(chosen))
            if first in whys:
                whys[chosen] = whys[first]
        elif first in group:
            put(first, tree.child(at_disk if private[first] else at_home, group[first]), PLANNED)
    labelled.keeping = {"files": files, "spots": spots, "states": states, "safe": safe, "names": tree.facet.names, "parents": tree.facet.parents,
                        "sections": sections, "added": added, "addedDisk": added_disk, "home": home, "drives": sorted(held.keys() | copies.keys() | curated.keys()), "clouds": sorted(places.clouds), "there": bytearray(places.drive[v] in places.clouds for v in where), "on": on, "homes": at, "second": SECOND, "offline": OFFLINE, "target": target, "without": without, "waiting": WAITING,
                        "spare": spare, "full": full, "rooms": [{"name": d, **{k: sum(r[k] for r in some) for k in ("total", "free")}, "block": max(some, key=lambda r: r["free"])["block"], "day": min(r.get("day", "") for r in some), "cloud": any(r.get("cloud") for r in some)} for d, some in rooms.items()], "unsure": [list(p) for p in unsure], "picks": [[i, a[0]] for i, a in said.items() if a[1] == "person"],
                        "whys": whys, "ranked": [(points, i, group) for points, i, _, _ in ranked]}
    return labelled

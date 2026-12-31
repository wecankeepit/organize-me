"""Which file to read next, and what a reading says about the files nobody read. Nothing here opens a file.

The files are put in an order where likely relatives stand together: by folder, then by the pattern of the name, then by
date. One group holds them all at first. A few of its files are read. Where the readings agree, the group shares what they
say. Where they differ, the group is split at the next natural line, and each part goes on alone. The next reading always
goes where it is expected to put the most files right for its cost. A heap where even neighbors differ shares nothing: its
files are read one by one, or left as not known. A group whose files can't be made out is left alone after a few tries. docs/understanding.md explains the reasons.
"""
import heapq
import random
import re
from bisect import bisect_right, insort
from collections import Counter

DIGITS = re.compile(r"\d+")
SURE = 0.6          # a shared answer needs this much of the vote; less stays "not known"
CLOSED = 4          # so many files that couldn't be made out, and hardly one that could, are enough to leave a group alone
AGREE = {"person": 3, "event": 3}       # readings that must say the same before others are told; 2 for the other facts
BRANCHES = 3        # so many branches of a folder must say the same before it holds for branches that nobody read
LARGE = 100         # a branch with more files than this needs a reading of its own
NAMED = re.compile(r"[^\W\d_]{2,}|\d+")
WORD = re.compile(r"[^\W\d_]{3,}")
COMMON = frozenset("the and for with from your our not new old copy final draft fwd about this that are was una por para les des und der die das".split())
THEME = 10          # a word in the names of so many files of a folder, and of at least 3 in 100, may stand for a subject of its own
DIFFERS = 0.1       # how often such files turn out to belong to something else than their folder; a guess, for choosing what to read
DAYS = 1.5          # an event is shared with files made within so many days of one that was read, or within its readings' usual distance from each other
APART = 60          # but never further than this from both sides
MANY = 12           # more folders than this are first grouped by the pattern of their names


def shape(name):
    """IMG_2041.JPG and IMG_2042.JPG are both img_#.jpg."""
    return DIGITS.sub("#", name.lower())


def order(path, modified):
    """The sort key that puts likely relatives side by side: files of a folder first, then its folders."""
    *folders, name = path.split("/")
    return tuple((1, shape(f), f) for f in folders) + ((0, shape(name), modified or 0, name),)


def wrong_share(read, other):
    """The share of a group that its common answer probably gets wrong, after `read` readings of which `other` differ."""
    return (other + 0.66) / (read + 1)


class Pile:
    """A run of files that only dates divide. Do neighbors in it agree more often than not? If not, dates mean nothing here."""

    def __init__(self, top):
        self.top = top         # the group that holds the whole run
        self.places, self.said, self.pairs, self.same = [], {}, Counter(), Counter()

    def add(self, place, fields):
        at = bisect_right(self.places, place)
        before = self.places[at - 1] if at else None
        after = self.places[at] if at < len(self.places) else None
        insort(self.places, place)
        self.said[place] = fields
        for one, two, step in ((before, after, -1), (before, place, 1), (place, after, 1)):
            if one is None or two is None:
                continue
            one, two = self.said[one], self.said[two]
            for f in set(one) | set(two):
                if f in one and f in two and (one[f] is not None or two[f] is not None):
                    self.pairs[f] += step
                    self.same[f] += step * (one.get(f) == two.get(f))

    def loose(self, field):
        return self.pairs[field] >= 3 and self.same[field] < self.pairs[field] * SURE

    def heap(self):
        """Neighbors differ in something, so that files here have to be read one by one."""
        return any(self.loose(f) for f in self.pairs)


def folder_sizes(files):
    """How many files lie in each folder and below it."""
    own, all = Counter(f[0].rpartition("/")[0] for f in files), Counter()
    for folder, count in own.items():
        while folder:
            all[folder] += count
            folder = folder.rpartition("/")[0]
    return all


class Evidence:
    """
    What readings said, folder by folder, to tell how far an answer reaches. The files that could be read are seldom a fair sample: an
    atlas whose layers bear its name says nothing about the pictures beside it. So a fact reaches a file only from its own surroundings:
    from files of the same folder, from most branches of a folder above it, or from a folder on its path that bears the name.
    A large branch that nobody has read from is told nothing by what lies around it.
    """

    def __init__(self, sizes=None):
        self.sizes = sizes or {}         # folder -> files in and below it
        self.said = {}          # folder -> {field: {value: Counter(branch)}}

    def add(self, path, fields):
        *folders, _ = path.split("/")
        for deep in range(len(folders), -1, -1):
            here = self.said.setdefault("/".join(folders[:deep]), {})
            branch = folders[deep] if deep < len(folders) else ""        # "" are the folder's own files
            for f, v in fields.items():
                here.setdefault(f, {}).setdefault(v, Counter())[branch] += 1

    def reaches(self, folder, field, value, odd=0):
        """Whether an unread file of this folder may be told this. So many `odd` readings are forgiven, if three or more agree."""
        folders, need = folder.split("/") if folder else [], AGREE.get(field, 2)
        name = NAMED.findall(value.lower())
        for deep in range(len(folders), -1, -1):
            here = "/".join(folders[:deep])
            votes = self.said.get(here, {}).get(field)
            said = votes and votes.get(value)
            if not said:
                if not votes and self.sizes.get(here, 0) > LARGE:
                    return False
                continue
            count, all = sum(said.values()), sum(sum(v.values()) for v in votes.values())
            all -= min(odd, all - count) if count >= 3 else 0
            if deep == len(folders) and said[""] >= need:
                return True
            if count >= need and len(said) >= BRANCHES and count >= 0.8 * all:
                return True
            if deep and name and count >= need and count >= SURE * all and set(name) <= set(NAMED.findall(folders[deep - 1].lower())):
                return True
        return False


class Themes:
    """
    Words in the names of files, folder by folder. Mail about one small undertaking often lies in the folder of a larger one, and then only the names
    show it. So a file whose name holds a word that marks a part of its folder is told what holds for the folder only after a
    file with that word was read and said the same.
    """

    def __init__(self, given):
        self.given, self.members = given, {}
        for n, f in enumerate(given):
            self.members.setdefault(f[0].rpartition("/")[0], []).append(n)
        self.lost = Counter()        # (folder, word) -> files that could not be made out
        self.wide = {}
        self.words, self.found = {}, {}      # folder -> {word: files}; (folder) -> {word: [what readings with it said]}

    @staticmethod
    def of(path):
        return set(WORD.findall(path.rpartition("/")[2].rpartition(".")[0].lower())) - COMMON

    def in_folder(self, folder):
        if folder not in self.words:
            counts, all = Counter(), self.members.get(folder, ())
            for n in all:
                counts.update(self.of(self.given[n][0]))
            self.wide[folder] = {w for w, c in counts.items() if c > 0.4 * len(all)}         # these say nothing about a part
            self.words[folder] = {w: c for w, c in counts.items() if max(THEME, 0.03 * len(all)) <= c <= 0.4 * len(all)}
        return self.words[folder]

    def add(self, item, fields):
        path = self.given[item][0]
        for w in self.of(path):
            if fields is None:
                self.lost[path.rpartition("/")[0], w] += 1
                continue
            self.found.setdefault(path.rpartition("/")[0], {}).setdefault(w, []).append(fields)

    def says(self, item, field, value):
        """What a file may be told in place of `value`: the same, another value that its words stand for, or None."""
        path = self.given[item][0]
        folder = path.rpartition("/")[0]
        found = self.found.get(folder)
        if not found:
            return value
        other, marks = Counter(), self.in_folder(folder)
        doubt = False
        for w in self.of(path) - self.wide[folder]:
            said = [f[field] for f in found.get(w, ()) if field in f]
            if value in said:
                doubt = doubt or len(said) >= 3 and said.count(value) < SURE * len(said)
            elif len(said) >= 2:
                doubt = True
                best, count = Counter(said).most_common(1)[0]
                if best is not None and count >= AGREE.get(field, 2) and count >= 0.8 * len(said):
                    other[best] = max(other[best], count)
            elif w in marks:
                doubt = True
        return value if not doubt else other.most_common(1)[0][0] if len(other) == 1 else None

    def unread(self, asked):
        """[(files, one of them)] for the words that nobody has read about, in folders where something was read. The largest first."""
        out = []
        for folder, found in self.found.items():
            marks = {w: c for w, c in self.in_folder(folder).items() if w not in found and self.lost[folder, w] < CLOSED}
            if not marks or not any(v is not None for said in found.values() for f in said for k, v in f.items() if k != "home"):
                continue
            free = [(self.of(self.given[n][0]) & marks.keys(), n) for n in self.members[folder] if n not in asked]
            while marks:
                word = max(marks, key=lambda w: (marks[w], w))
                with_it = [(len(ws & marks.keys()), -n, ws) for ws, n in free if word in ws]
                if with_it:
                    _, n, ws = max(with_it, key=lambda x: x[:2])        # the file that stands for the most such words at once
                    out.append((marks[word], -n))
                    for w in ws:
                        marks.pop(w, None)
                marks.pop(word, None)
        return sorted(out, key=lambda x: (-x[0], x[1]))


class Group:
    __slots__ = ("start", "end", "above", "readings", "tries", "waiting", "weight", "parts", "stamp", "pile", "closed")

    def __init__(self, start, end, above, weight, pile=None):
        self.start, self.end, self.above, self.weight = start, end, above, weight
        self.readings, self.tries, self.waiting, self.parts, self.stamp, self.pile, self.closed = [], 0, 0, None, 0, pile, False


class Understanding:
    """
    `files` holds (path, modified, weight, cost) for each item; copies must already count as one. `next` names the
    items to read, `tell` takes what a reading said, and `answer` gives what is known about any item.
    """

    def __init__(self, files, seed=1):
        self.given = files
        self.keys = [order(f[0], f[1]) for f in files]
        self.at = sorted(range(len(files)), key=self.keys.__getitem__)      # place in the order -> item
        self.place = [0] * len(files)
        for place, item in enumerate(self.at):
            self.place[item] = place
        self.sums = [0.0]
        for item in self.at:
            self.sums.append(self.sums[-1] + files[item][2])
        self.random = random.Random(seed)
        self.told, self.failed, self.asked = {}, set(), set()
        self.times = {}        # event -> when the files that told it were made, in order
        self.evidence, self.reach, self.odds = Evidence(folder_sizes(files)), {}, {}
        self.themes, self.reached = Themes(files), False
        self.queue, self.count = [], 0
        self.top = Group(0, len(files), None, self.sums[-1])
        self._queue(self.top)

    # -- choosing
    def _gain(self, g):
        """Files expected to be put right by one more reading here, for each unit of cost."""
        left = g.end - g.start - g.tries - g.waiting
        if left <= 0 or g.closed:
            return 0
        read, other = len(g.readings) + g.waiting, self._other(g)
        works = (len(g.readings) + 1) / (g.tries + 1)      # files that can't be made out teach nothing
        cost = self.given[self.at[(g.start + g.end) // 2]][3]
        if g.pile and g.pile.heap():
            return g.weight / (g.end - g.start) * works * wrong_share(0, 0) / cost
        return g.weight * works * (wrong_share(read, other) - wrong_share(read + 1, other)) / cost

    def _other(self, g):
        """How many readings differ from the most common one, in the field where they differ most."""
        return max((sum(votes.values()) - max(votes.values()) for votes in self._votes(g).values()), default=0)

    def _votes(self, g):
        votes = {}
        for item in g.readings:
            for f, v in self.told[item].items():       # a field that a reading doesn't have at all is no vote; None is one
                votes.setdefault(f, Counter())[v] += 1
        return votes

    def _queue(self, g):
        self.count += 1
        g.stamp = self.count
        gain = self._gain(g)
        if gain > 0:
            heapq.heappush(self.queue, (-gain, g.stamp, g))

    def next(self, most, least_gain=0.0):
        """Up to `most` items to read now, the most useful first. Stops where a reading is worth less than `least_gain`, and then `reached` is true."""
        chosen = []
        for count, item in self.themes.unread(self.asked)[:-(-most // 4)]:       # a quarter of the places at most go to parts of folders that their names set apart
            if count * DIFFERS >= max(least_gain, DIFFERS):
                self.reserve([item])
                chosen.append(item)
        while len(chosen) < most and self.queue:
            gain, stamp, g = heapq.heappop(self.queue)
            if stamp != g.stamp or g.parts:
                continue
            if -gain < least_gain:
                heapq.heappush(self.queue, (gain, stamp, g))
                break
            item = self._pick(g)
            if item is None:           # all of it was asked for in other ways, and the count of those that wait had missed some
                g.waiting = g.end - g.start - g.tries
                continue
            self.asked.add(item)
            g.waiting += 1
            chosen.append(item)
            self._queue(g)
        self.reached = len(chosen) < most
        return chosen

    def _pick(self, g):
        for _ in range(20):
            item = self.at[self.random.randrange(g.start, g.end)]
            if item not in self.asked:
                return item
        free = [i for i in self.at[g.start:g.end] if i not in self.asked]
        return self.random.choice(free) if free else None

    def reserve(self, items):
        """These are being read already: don't choose them, and count on their answers."""
        for item in items:
            if item not in self.asked:
                self.asked.add(item)
                g = self._group(item)
                g.waiting += 1
                self._queue(g)

    # -- learning
    def tell(self, item, fields):
        """What a reading said: {"person": "Maya", "event": None}. None in place of it all: nothing could be made out.
        A field with None was looked for and not found. A field that is left out was not looked for."""
        new = item not in self.asked
        self.asked.add(item)
        self.odds.clear()
        if fields is None:
            self.failed.add(item)
            self.themes.add(item, None)
        else:
            self.told[item] = fields
            self.evidence.add(self.given[item][0], fields)
            self.themes.add(item, fields)
            if fields.get("event") and self.given[item][1] is not None:
                insort(self.times.setdefault(fields["event"], []), self.given[item][1])
            self.reach.clear()
        g = self._group(item)
        g.waiting -= not new
        g.tries += 1
        if fields is not None:
            g.readings.append(item)
            if g.pile:
                before = g.pile.heap()
                g.pile.add(self.place[item], fields)
                if g.pile.heap() != before:         # that changes what a reading is worth in every part of the pile, and not only here
                    for part in self.leaves(g.pile.top):
                        self._queue(part)
        self._settle(g)

    def _settle(self, g):
        # One reading that differs may be a mistake. Two that differ are a sign that this is more than one group.
        failed = g.tries - len(g.readings)
        lost = failed >= CLOSED and failed >= 0.8 * g.tries
        if g.end - g.start > 1 and (self._other(g) >= 2 or lost and not self._by_date(g)):
            self._split(g)
        elif lost:
            g.closed = True
        else:
            self._queue(g)

    def _group(self, item):
        g, place = self.top, self.place[item]
        while g.parts:
            g = g.parts[bisect_right([p.start for p in g.parts], place) - 1]
        return g

    def _split(self, g):
        lines, by_date = self._lines(g)
        pile = g.pile
        if by_date and not pile:
            pile = Pile(g)
            for item in g.readings:
                pile.add(self.place[item], self.told[item])
        lines = [g.start, *lines, g.end]
        g.parts = [Group(a, b, g, self.sums[b] - self.sums[a], pile) for a, b in zip(lines, lines[1:])]
        starts = [p.start for p in g.parts]
        for item in g.readings:
            part = g.parts[bisect_right(starts, self.place[item]) - 1]
            part.readings.append(item)
        for part in g.parts:
            inside = self.at[part.start:part.end]
            part.tries = len(part.readings) + sum(i in self.failed for i in inside)
            part.waiting = sum(i in self.asked for i in inside) - part.tries
        for part in g.parts:
            self._settle(part)

    def _by_date(self, g):
        """Whether only dates could divide this group: one folder and one name pattern."""
        first, last = self.keys[self.at[g.start]], self.keys[self.at[g.end - 1]]
        return len(first) == len(last) and first[:-1] == last[:-1] and first[-1][1] == last[-1][1]

    def _lines(self, g):
        """Where the next natural lines run, and whether they are dates: folders, then name patterns, then the widest gap in time."""
        first, last = self.keys[self.at[g.start]], self.keys[self.at[g.end - 1]]
        deep = 0
        while deep < len(first) and deep < len(last) and first[deep] == last[deep]:
            deep += 1
        keys = [self.keys[self.at[i]][deep] for i in range(g.start, g.end)]
        by_shape = [g.start + i for i in range(1, len(keys)) if keys[i][:2] != keys[i - 1][:2]]
        by_name = [g.start + i for i in range(1, len(keys)) if keys[i][0] != keys[i - 1][0] or (keys[i][0] and keys[i] != keys[i - 1])]
        if by_name and (len(by_name) < MANY or not by_shape):
            return by_name, False
        if by_shape:
            return by_shape, False
        dates = [k[2] for k in keys]
        edge = max(1, len(dates) // 10)
        widest = max(range(edge, len(dates) - edge + 1), key=lambda i: (dates[i] - dates[i - 1], -abs(i - len(dates) / 2)))
        return [g.start + widest], True

    # -- telling
    def answer(self, item):
        """{field: (value, how sure from 0 to 1, "read" or "shared")}. A field nobody can tell is left out."""
        if item in self.told:
            return {f: (v, 1.0, "read") for f, v in self.told[item].items() if v is not None}
        found, g = {}, self._group(item)
        if id(g) not in self.odds:         # the same for the whole group
            self.odds[id(g)] = self._odds(g)
        for f, value, share in self.odds[id(g)]:
            if self._reaches(item, f, value):
                value = value if f == "home" else self.themes.says(item, f, value)
                if value is not None and (f != "event" or self._in_time(item, value)):
                    found[f] = (value, share, "shared")
        return found

    def _in_time(self, item, event):
        """An album holds more than one event, and what sets them apart is the day."""
        made, times = self.given[item][1], self.times.get(event)
        if made is None or not times:
            return False
        at, day = bisect_right(times, made), 86400
        if 0 < at < len(times) and times[at] - times[at - 1] <= APART * day:
            return True
        gaps = sorted(b - a for a, b in zip(times, times[1:]))
        near = max(DAYS * day, min(2 * gaps[len(gaps) // 2], APART * day / 2) if gaps else 0)
        return any(abs(made - t) <= near for t in times[max(0, at - 1):at + 1])

    def _odds(self, g):
        """[(field, value, how sure)] for what the readings of a group, and of the larger ones around it, agree on."""
        line = []
        while g:
            line.append(g)
            g = g.above
        odds = {}
        for g in reversed(line):       # what the larger group says counts as one reading in the smaller one
            if g.readings:
                for f, seen in self._votes(g).items():
                    read, before = sum(seen.values()), odds.get(f)
                    odds[f] = {v: (seen[v] + (before or {}).get(v, 0)) / (read + (1 if before else 0.5)) for v in set(seen) | set(before or {})}
        found, pile = [], line[0].pile
        for f, share in odds.items():
            value = max(share, key=lambda v: (share[v], str(v)))
            if value is not None and not (pile and pile.loose(f)) and share[value] >= SURE:
                found.append((f, value, share[value]))
        return found

    def _reaches(self, item, field, value):
        key = (self.given[item][0].rpartition("/")[0], field, value)
        if key not in self.reach:
            self.reach[key] = self.evidence.reaches(*key)
        return self.reach[key]

    def leaves(self, top=None):
        """The groups that were not split, all of them or those in `top`."""
        todo = [top or self.top]
        while todo:
            g = todo.pop()
            if g.parts:
                todo += g.parts
            else:
                yield g

    def still_to_read(self, worth):
        """About how many readings stand before the gate `worth`, if every group goes on as it has so far."""
        total = 0
        for g in self.leaves():
            left = g.end - g.start - g.tries - g.waiting
            if left <= 0 or g.closed:
                continue
            if worth <= 0:
                total += left
                continue
            weight, cost = g.weight / (g.end - g.start), self.given[self.at[(g.start + g.end) // 2]][3]
            works = (len(g.readings) + 1) / (g.tries + 1)
            if g.pile and g.pile.heap():
                total += left if weight * works * wrong_share(0, 0) / cost >= worth else 0
                continue
            read, other, more = len(g.readings) + g.waiting, self._other(g), 0
            while more < left and g.weight * works * (wrong_share(read + more, other) - wrong_share(read + more + 1, other)) / cost >= worth:
                more += 1
            total += more
        return total + (sum(count * DIFFERS >= worth for count, _ in self.themes.unread(self.asked)) if worth > 0 else 0)

    def expected_wrong(self):
        """The share of all files, by weight, whose common answer is probably wrong or missing. For the curve that says when to stop."""
        total = 0.0
        for g in self.leaves():
            left = 1 - len(g.readings) / max(1, g.end - g.start)
            heap = g.pile and g.pile.heap()
            total += g.weight * left * (wrong_share(0, 0) if heap else min(1, wrong_share(len(g.readings), self._other(g))))
        return total / (self.top.weight or 1)


class Within:
    """
    An Understanding whose next readings all come from some of its files, those of one folder. What is told goes to both, so nothing is lost for the rest.
    The choice looks at these files alone: that files around them agree is no reason to leave them unread.
    """

    def __init__(self, whole, members):
        self.whole, self._members = whole, sorted(members)
        self._at = {n: k for k, n in enumerate(self._members)}
        self._part = Understanding([whole.given[n] for n in self._members])
        for k, n in enumerate(self._members):
            if n in whole.told or n in whole.failed:
                self._part.tell(k, whole.told.get(n))
            elif n in whole.asked:
                self._part.reserve([k])

    def __getattr__(self, name):
        return getattr(self.whole, name)

    def next(self, most, least_gain=0.0):
        return [self._members[k] for k in self._part.next(most, least_gain)]

    @property
    def reached(self):
        return self._part.reached

    def reserve(self, items):
        self.whole.reserve(items)
        self._part.reserve([self._at[n] for n in items if n in self._at])

    def tell(self, item, fields):
        self.whole.tell(item, fields)
        if item in self._at:
            self._part.tell(self._at[item], fields)

    def still_to_read(self, worth):
        return self._part.still_to_read(worth)

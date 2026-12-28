"""How few files need reading? Tried on the invented files, whose true answers are known.

    python3 examples/invented/try_reading.py

The reader here is pretend: it looks up the true answer in files.tsv, can't make out a quarter of the pictures and films
and a tenth of the rest, and gets 3 facts in 100 wrong. So this measures the choice of files and the sharing of answers.
It does not measure how well a model reads.
"""
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent)]

import make  # noqa: E402
from organize_me import inventory, sorter, work  # noqa: E402
from organize_me.understand import Understanding  # noqa: E402

FIELDS = ("home", "person", "place", "event", "project")
OPEN = ("photo", "video", "audio")      # bundles whose files are items of their own


def items():
    """(items to understand, their true answers): copies once, one item for a bundle, without what is surely available elsewhere."""
    truth = {}
    for row in make.rows():
        about = dict(part.split("=", 1) for part in row["about"].split("; ") if part)
        truth[row["path"]] = dict({f: about.get(f) for f in FIELDS}, person=about.get("people"), home="elsewhere" if row["truth"] == "theirs" else "here")
    with tempfile.TemporaryDirectory() as folder:
        make.make_inventory(folder)
        with work.Job(folder, "sort", say=lambda *_: None) as job:
            job.db.execute("DELETE FROM sorted")
            sorter.sort_files(job)
        db = inventory.connect(folder)
        found, seen = [], set()
        for r in db.execute("SELECT * FROM inventory WHERE sidecar = 0 AND secret IS NULL ORDER BY id"):
            if r["answer"] == "theirs" and r["confidence"] >= 0.85:
                continue
            one = ("copy", r["copy_group"]) if r["copy_group"] else ("bundle", r["bundle_id"]) if r["bundle_id"] and r["bundle_kind"] not in OPEN else None
            if one and one in seen:
                continue
            seen.add(one)
            found.append((r["path"], r["modified"], 1.0, 1.0, r["kind"]))
        db.close()
    return found, [truth[f[0]] for f in found]


def muddled(files, share, seed=3):
    """The same files after a careless life: this share of them lies in one folder, under names and dates that say nothing."""
    pick = random.Random(seed)
    return [("recovered/file%05d.%s" % (pick.randrange(10 ** 5), f[0].rpartition(".")[2]), 1.3e9, *f[2:]) if pick.random() < share else f for f in files]


def messy(seed=5):
    """
    Folders as people really leave them: (files, true answers, whether anything can be read in them). A garden atlas whose layers say its name,
    with pictures of nothing in particular beside it and unrelated lessons from later years. One pottery under two names. Mail from many people in
    one folder. A heap of pictures saved from the web. An old desktop with a bit of everything.
    """
    pick, files, truth, readable = random.Random(seed), [], [], []

    def add(count, path, kind, can_read, year, tells):
        for n in range(count):
            files.append((path(n), 86400 * (365 * (year - 1970) + pick.randrange(300)), 1.0, 1.0, kind))
            truth.append(dict({f: None for f in FIELDS}, home="here", **(tells(n) if callable(tells) else tells)))
            readable.append(pick.random() < can_read)

    people = ["Agnes", "Tobias", "Wren", "Hugo", "Ines", "Marek", "Odile", "Pavel", "Rosa", "Sven", "Tove", "Ulla", "Vito", "Yara", "Zeno"]
    add(300, lambda n: "Work/2006/Garden atlas/Plates/plate%03d.pdf" % n, "document", 0.9, 2006, {"project": "Garden atlas"})
    add(3000, lambda n: "Work/2006/Garden atlas/Layers/%d/layer%04d.data" % (n // 500, n), "other", 0.5, 2006, {"project": "Garden atlas"})
    add(2500, lambda n: "Work/2006/textures/%s/leaf%04d.jpg" % (pick.choice(("a", "b", "misc", "new")), n), "photo", 0.03, 2006, {})
    add(2500, lambda n: "Work/lessons 2017/%s/%04d.jpg" % (pick.choice(("slides", "handouts", "drafts")), n), "photo", 0.03, 2017, {"project": "Drawing lessons"})
    add(900, lambda n: "Harrow Clay/%d/order %d.doc" % (2010 + n % 5, n), "document", 0.9, 2012, {"project": "Harrow Clay"})
    add(600, lambda n: "HC/kiln %d/%d.doc" % (n % 7, n), "document", 0.9, 2013, {"project": "Harrow Clay"})
    add(400, lambda n: "Harrow Clay/private/%s/%d.doc" % (pick.choice(("house", "tax", "school")), n), "document", 0.9, 2012, {})
    add(180, lambda n: "Mail/old/letter%03d.eml" % n, "email", 1, 2009,
        lambda n: {"person": pick.choice(people[:1] * 5 + people), "event": pick.choice([None] * 12 + ["Trip to Skye", "Wedding of Ines"])})
    # Mail of a society, and in the same folder that about one survey of its own, which only the subjects tell.
    said = ("minutes", "budget", "meeting", "spring", "question", "plan", "list", "thanks", "date", "hall")
    add(850, lambda n: "Mail/Orchard society/%s %s %d.eml" % (pick.choice(said), pick.choice(said), n), "email", 1, 2010, {"project": "Orchard society"})
    add(55, lambda n: "Mail/Orchard society/%s Pond survey %d.eml" % (pick.choice(said), n), "email", 1, 2010, {"project": "Pond survey"})
    add(8000, lambda n: "Pictures saved/%05d.jpg" % (n * 7), "photo", 0.01, 2011, {})
    for f in range(40):
        project = pick.choice([None, None, "Garden", "Novel", "Quilts", "Choir"])
        add(pick.randrange(3, 40), lambda n: "Desktop old/%s/%s %d.doc" % ("new folder %d" % f if f % 2 else "%s stuff %d" % (project or "odd", f), pick.choice(("a", "note", "x")), n),
            "document", 0.9, 2005 + f % 12, lambda n: {"project": project if pick.random() < 0.85 else None, "person": pick.choice([None, None, pick.choice(people)])})
    return files, truth, readable


def shared(files, truth, readable, count, seed=1, batch=20):
    """(files read, shared facts right, shared facts wrong) after up to `count` tries, by the files that nobody read."""
    u, read, done = Understanding([f[:4] for f in files], seed), Reader(files, truth, seed), 0
    while done < count:
        chosen = u.next(min(batch, count - done), 1.0)
        if not chosen:
            break
        for i in chosen:
            u.tell(i, read(i) if readable[i] else None)
        done += len(chosen)
    right = wrong = 0
    for i, true in enumerate(truth):
        if i not in u.told:
            for f, v in u.answer(i).items():
                if f != "home":
                    right += v[0] == true[f]
                    wrong += v[0] != true[f]
    return len(u.told), right, wrong


class Reader:
    def __init__(self, files, truth, seed=7):
        self.files, self.truth, self.random = files, truth, random.Random(seed)
        self.known = {f: sorted({t[f] for t in truth if t[f]}) or [None] for f in FIELDS}
        self.kept = {}

    def __call__(self, i):
        if i not in self.kept:
            fails = 0.25 if self.files[i][4] in ("photo", "video") else 0.1
            self.kept[i] = None if self.random.random() < fails else {
                f: self.random.choice(self.known[f]) if self.random.random() < 0.03 else v for f, v in self.truth[i].items()}
        return self.kept[i]


def score(truth, answers):
    """(facts right, facts wrong), both as a share of the facts that are there to know. 'It lives here' is left out: it is nearly always so."""
    there = right = wrong = 0
    for true, said in zip(truth, answers):
        for f in FIELDS[1:]:
            there += true[f] is not None
            if said.get(f) is not None:
                right += said[f] == true[f]
                wrong += said[f] != true[f]
    return right / there, wrong / there


def planned(files, truth, steps, batch=20, seed=1):
    u, read, out, done = Understanding([f[:4] for f in files], seed), Reader(files, truth), [], 0
    for step in steps:
        while done < step:
            chosen = u.next(min(batch, step - done))
            if not chosen:
                break
            for i in chosen:
                u.tell(i, read(i))
            done += len(chosen)
        out.append(score(truth, [{f: v[0] for f, v in u.answer(i).items()} for i in range(len(files))]))
    return out


def at_random(files, truth, steps, seed=1):
    """Read files in any order and share nothing."""
    read, line = Reader(files, truth), list(range(len(files)))
    random.Random(seed).shuffle(line)
    return [score(truth, [(read(i) or {}) if i in chosen else {} for i in range(len(files))]) for chosen in (set(line[:s]) for s in steps)]


def by_folder(files, truth, steps, seed=1):
    """Read one file of each folder, the largest folders first, and believe it for the whole folder."""
    read, folders = Reader(files, truth), defaultdict(list)
    for i, f in enumerate(files):
        folders[f[0].rpartition("/")[0]].append(i)
    line, out, pick = sorted(folders.values(), key=len, reverse=True), [], random.Random(seed)
    first = [pick.choice(members) for members in line]
    for step in steps:
        said = [{} for _ in files]
        for members, i in list(zip(line, first))[:step]:
            for m in members:
                said[m] = read(i) or {}
        out.append(score(truth, said))
    return out


def main():
    neat, truth = items()
    steps, runs = [50, 100, 200, 400, 800, len(neat)], 5
    for title, files in (("As invented", neat), ("With a third of them thrown into one folder without their names and dates", muddled(neat, 1 / 3))):
        print("%s: %d items to understand. Facts right / wrong, average of %d runs." % (title, len(files), runs))
        print("%-34s" % "files read" + "".join("%13d" % s for s in steps))
        for name, way in (("any order, nothing shared", at_random), ("one per folder, believed for all", by_folder), ("chosen and shared as planned", planned)):
            tries = [way(files, truth, steps, seed=s) for s in range(runs)]
            print("%-34s" % name + "".join("%7.0f%% /%3.0f%%" % tuple(100 * sum(t[k][n] for t in tries) / runs for n in (0, 1)) for k in range(len(steps))))
        print()
    files, truth, readable = messy()
    there = sum(t[f] is not None for t in truth for f in FIELDS[1:])
    print("Messy folders: %d files with %d facts to know. What files that nobody read are told, average of %d runs." % (len(files), there, runs))
    for count in (50, 100, 300, 1000):
        read, right, wrong = (sum(x) / runs for x in zip(*(shared(files, truth, readable, count, s) for s in range(runs))))
        print("%5d tries, %4d read: %5d facts right, %5d wrong" % (count, read, right, wrong))


if __name__ == "__main__":
    main()

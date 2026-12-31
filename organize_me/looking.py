"""The pass that looks at pictures: a sample of each group, made small, many on a sheet. It works like the reading in reader.py, beside it.

Pictures say little in words, so they get a line of their own: which to look at next is chosen among pictures only, and what is seen in
some is shared with pictures around them by the same rules. Facts that were read, such as a camera's date, are kept.
"""
import json
import time

from . import pictures
from .contents import hide
from .questions import divided
from .read import need_drive
from .reader import A_DATE, OWN, SHARED
from .scan import disk_path
from .understand import Understanding, Within

WAITING = "SELECT file_id, sheet, place FROM seen WHERE facts IS NULL AND failed IS NULL ORDER BY sheet, place"


class Looking:
    def __init__(self, reading):
        self.reading, self.job, self.db = reading, reading.job, reading.db
        self.folder = self.job.work / pictures.FOLDER
        self.items = [p[0] for p in reading.pictures]
        self.theirs = {p[0] for p in reading.pictures if p[1]}
        self.number = {id: n for n, id in enumerate(self.items)}
        self.understanding = Understanding([p[2] for p in reading.pictures])
        self.facts = {}
        for r in self.db.execute("SELECT file_id, facts, failed FROM seen WHERE facts IS NOT NULL OR failed IS NOT NULL ORDER BY at").fetchall():
            self._take(r["file_id"], json.loads(r["facts"]) if r["facts"] else None)
        if reading.inside is not None:
            self.understanding = Within(self.understanding, [n for id, n in self.number.items() if id in reading.inside])

    def _take(self, file_id, facts):
        if facts is not None and facts.get("unreadable"):
            facts = None
        if facts:
            facts = self.facts[file_id] = self.reading.one_name(facts)
            for f in SHARED[1:]:
                if facts.get(f):
                    self.reading.names[f][facts[f]] += 1
        if file_id in self.number:
            self.understanding.tell(self.number[file_id], facts and {f: facts.get(f) for f in SHARED})

    def prepare(self, count, worth, check=0):
        """
        Put up to `count` pictures on sheets and return (sheets, items for the packet). It stops at the gate, like `next`. Sheets that
        nobody answered are made anew, with other pictures if those are more useful by now. `check` more are drawn at random, to see whether
        what was shared with them is right.
        """
        pictures.clear(self.job.work)
        self.db.execute("DELETE FROM seen WHERE facts IS NULL AND failed IS NULL")
        self.folder.mkdir(exist_ok=True)
        self.job.uses_drive = True
        sheets, items, cells, each = [], [], [], pictures.ACROSS * pictures.DOWN

        def finish():
            path = self.folder / ("sheet-%d.png" % (len(sheets) + 1))
            path.write_bytes(pictures.sheet([c[1] for c in cells]))
            sheets.append(path)
            for place, (file_id, _) in enumerate(cells, 1):
                self.db.execute("INSERT OR REPLACE INTO seen (file_id, sheet, place, at) VALUES (?, ?, ?, ?)", (file_id, len(sheets), place, time.time()))
                items.append(self._item(file_id, len(sheets), place))
            self.db.commit()
            del cells[:]

        tried, drawn = 0, [self.number[i] for i in self.reading.draw(check, "pictures", self.number if self.reading.inside is None else self.number.keys() & self.reading.inside)] if check else []
        self.understanding.reserve(drawn)
        self.reached = False
        count += len(drawn)
        while len(items) + len(cells) < count and tried < 20 * count:
            chosen = drawn or self.understanding.next(min(each, count - len(items) - len(cells)), worth)
            drawn, self.reached = [], not drawn and self.understanding.reached
            if not chosen:
                break
            for n in sorted(chosen, key=lambda n: self.items[n]):
                tried += 1
                self.job.check("Making picture %d of %d small" % (len(items) + len(cells) + 1, count))
                try:
                    cells.append((self.items[n], self._small(self.items[n])))
                except (OSError, ValueError) as error:
                    self.db.execute("INSERT OR REPLACE INTO seen (file_id, failed, at) VALUES (?, ?, ?)", (self.items[n], getattr(error, "strerror", None) or str(error), time.time()))
                    self.understanding.tell(n, None)
                if len(cells) == each:
                    finish()
        if cells:
            finish()
        self.db.commit()
        return sheets, items

    def retry(self):
        """Try again what could not be shown, after an update or with another program for pictures. Returns how many."""
        count = self.db.execute("DELETE FROM seen WHERE failed IS NOT NULL").rowcount
        self.db.commit()
        return count

    def _small(self, file_id):
        row = self.job.db.execute("SELECT f.name, f.raw_name, f.size, f.ext, d.path, d.raw_path, d.root_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = ?", (file_id,)).fetchone()
        root = self.job.db.execute("SELECT * FROM roots WHERE id = ?", (row["root_id"],)).fetchone()
        try:
            return pictures.small(disk_path(root["path"], row["path"], row["raw_path"], row["name"], row["raw_name"]), row["size"], row["ext"], self.folder)
        except (OSError, ValueError):
            need_drive(self.job.db, root)       # a drive that was unplugged is not a picture that can't be shown
            raise

    def _item(self, file_id, sheet, place):
        r = self.job.db.execute("SELECT path, modified, root_id FROM inventory WHERE id = ?", (file_id,)).fetchone()
        o = self.db.execute("SELECT marks FROM opened WHERE file_id = ?", (file_id,)).fetchone()
        item = {"id": file_id, "sheet": sheet, "number": place, "path": hide(r["path"]), "marks": json.loads(o["marks"] or "{}") if o else None}
        item["changed"] = str(self.reading.clock_of(r["root_id"]).day(r["modified"]) or "")
        return {k: v for k, v in item.items() if v}

    def learn(self, lines, looker):
        """Take in the answers, one JSON line each. What was not answered can be chosen again. Returns (saved, problems)."""
        waiting = {r["file_id"] for r in self.db.execute(WAITING)}
        saved, problems = 0, []
        for number, line in enumerate(lines, 1):
            line = line.strip().rstrip(",")
            if not line or line.startswith("```"):
                continue
            try:
                said = json.loads(line)
                file_id = said.pop("id")
                if file_id not in waiting:
                    raise ValueError("picture %s is not waiting to be looked at" % file_id)
                if said.get("unreadable"):
                    facts = {"unreadable": True}
                else:
                    facts = self.reading.texts(said, SHARED + OWN)
                    if facts.get("home") not in (None, "here", "elsewhere"):
                        raise ValueError("home must be here or elsewhere")
                    if not A_DATE.fullmatch(facts.get("date", "2000")):
                        del facts["date"]
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                problems.append("Line %d: %s" % (number, error))
                continue
            waiting.discard(file_id)
            self.reading.compare_with_shared(file_id, facts)
            self.reading.batch["seen %d" % file_id] = None
            self.db.execute("UPDATE seen SET facts = ?, reader = ?, at = ? WHERE file_id = ?", (json.dumps(facts, ensure_ascii=False), looker, time.time(), file_id))
            self._take(file_id, facts)
            saved += 1
        self.db.execute("DELETE FROM seen WHERE facts IS NULL AND failed IS NULL")
        self.reading.keep_batch("pictures")
        self.db.commit()
        pictures.clear(self.job.work)
        return saved, problems

    def homes(self, most=8):
        """
        Lines on the folders where the most pictures were seen, since the sorter may be wrong about one. A folder that it has already divided is not
        one question: what holds for most of it would sweep the rest along, so there only the files that differ are told.
        """
        folders = {}
        for file_id, facts in self.facts.items():
            r = self.job.db.execute("SELECT f.dir_id, i.folder, i.answer FROM inventory i JOIN files f ON f.id = i.id WHERE i.id = ?", (file_id,)).fetchone()
            if r and facts.get("home"):
                folders.setdefault((r["dir_id"], r["folder"]), []).append((facts["home"] == "here", r["answer"], file_id))
        lines = []
        for (dir_id, folder), seen in folders.items():
            own = sum(s[0] for s in seen)
            differ = [s[2] for s in seen if s[1] == ("theirs" if s[0] else "mine")]
            if len(seen) < 3:
                continue
            said = "  %s: %d seen and clear, %d from elsewhere, %d the person's own." % (folder or "the top folder", len(seen), len(seen) - own, own)
            parts = dict(self.job.db.execute("SELECT s.answer, COUNT(*) FROM sorted s JOIN files f ON f.id = s.file_id WHERE f.dir_id = ? GROUP BY 1", (dir_id,)))
            if own and own < len(seen) or divided(parts):
                said += " It is mixed, so no single answer fits it. The sorter has %s." % ", ".join("%s %s" % (format(n, ","), a) for a, n in sorted(parts.items()))
                if differ:
                    said += " %d seen differ from it: files %s." % (len(differ), ", ".join(map(str, sorted(differ)[:12])))
            lines.append((-len(differ), -len(seen), said))
        return [said for *_, said in sorted(lines)[:most]]

    def known(self):
        """{file: facts as in `known`} for the pictures: seen in it, or shared by pictures around it."""
        if not self.facts:
            return {}
        types = self.reading.types_among(self.understanding, ["photo"] * len(self.items), {self.number[i]: f["type"] for i, f in self.facts.items() if f.get("type") and i in self.number})
        found = {}
        for n, file_id in enumerate(self.items):
            if file_id in self.facts:
                facts = {f: [v, 1.0, "seen"] for f, v in self.facts[file_id].items()}
            else:
                facts = {f: list(v) for f, v in self.understanding.answer(n).items() if f == "project" or f != "home" and file_id not in self.theirs}
                if n in types:
                    facts["type"] = [*types[n], "shared"]
            if facts:
                found[file_id] = facts
        return found

    def gate(self, worth):
        seen, failed = self.db.execute("SELECT COUNT(facts), COUNT(failed) FROM seen").fetchone()
        n = lambda x: format(x, ",")  # noqa: E731
        return ("Gate 7, would looking at one more picture put at least %g pictures right? %s of %s pictures were looked at, %s could not be shown. About %s more to look at if groups go on agreeing." % (
            worth, n(seen), n(len(self.items)), n(failed), n(self.understanding.still_to_read(worth))))

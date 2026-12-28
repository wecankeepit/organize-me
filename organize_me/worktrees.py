"""The working copies that Claude Code makes of a project, so that several sessions can change it side by side.

They lie in PROJECT/.claude/worktrees/NAME, or in .claude-worktrees/PROJECT/NAME. Most of their files are the same as in the project, so
nothing is lost without them. Work that was never brought back to the project exists only there, so each file is held against the project's own by its
place, size and date, and whatever differs stays unsure. Names, sizes and dates only: no file is opened.
"""
from collections import Counter

RULE = "working copy"
CHECKOUT = 600          # seconds after its start in which git writes the files; later dates are changes
SAME_DAY = 2            # seconds by which drives round a date


def _norm(path):
    return path.lower()


class Copies:
    def __init__(self, db):
        self.db = db
        self.inside = {}        # folder number -> (copy, the way from the copy's top)
        self.folders = {}       # project -> {way from its top: folder number}
        self.found = []         # one dict for each copy

    def add(self, d):
        """Call for each folder, the outer ones first. True for the top of a working copy."""
        around = self.inside.get(d["parent_id"])
        parts = d["path"].split("/")
        above = [p.lower() for p in parts[:-1]]
        old = above[-2:-1] == [".claude-worktrees"]
        if not (above[-2:] == [".claude", "worktrees"] or old):
            if around:
                self.inside[d["id"]] = (around[0], around[1] + "/" + d["name"] if around[1] else d["name"])
            return False
        copy = {"path": d["path"], "same": 0, "changed": 0, "other": 0, "alone": 0, "project": self._older(d, parts) if old else (d["root_id"], "/".join(parts[:-3])), "made": None}
        row = self.db.execute("SELECT f.modified FROM files f WHERE f.dir_id = ? AND f.name = '.git'", (d["id"],)).fetchone()
        copy["made"] = row[0] if row else None
        self.found.append(copy)
        self.inside[d["id"]] = (copy, "")
        return True

    def _older(self, d, parts):
        """The project of a copy that lies beside others in one folder: git notes the copy's name inside the project. None when that isn't in the list, or not clear."""
        names = [(r["root_id"], r["path"][:-len("/.git/worktrees/" + parts[-1])]) for r in self.db.execute(
            "SELECT root_id, path FROM dirs WHERE name = ? AND path LIKE '%/.git/worktrees/' || name", (d["name"],))]
        names += [(r[0], "") for r in self.db.execute("SELECT root_id FROM dirs WHERE path = '.git/worktrees/' || ?", (d["name"],))]
        wanted = [n for n in names if n[1].rpartition("/")[2].lower() == parts[-2].lower()]
        return wanted[0] if len(wanted) == 1 else None

    def _project(self, project):
        if project not in self.folders:
            root, path = project
            before = path + "/" if path else ""
            self.folders[project] = {_norm(r["path"][len(before):]): r["id"] for r in self.db.execute(
                "SELECT id, path FROM dirs WHERE root_id = ? AND (path = ? OR substr(path, 1, ?) = ?)", (root, path, len(before), before)) if r["path"] != path}
            own = self.db.execute("SELECT id FROM dirs WHERE root_id = ? AND path = ?", project).fetchone()
            if own:
                self.folders[project][""] = own[0]
        return self.folders[project]

    def compare(self, d, files):
        """{file number: (answer, confidence, rule, text)} for the files that lie directly in this folder of a copy."""
        copy, way = self.inside[d["id"]]
        name = "a project that is not in this list"
        there = {}
        if copy["project"]:
            name = copy["project"][1].rpartition("/")[2] or "the project"
            twin = self._project(copy["project"]).get(_norm(way))
            if twin is not None:
                there = {_norm(r["name"]): r for r in self.db.execute("SELECT name, size, modified FROM files WHERE dir_id = ?", (twin,))}
        out = {}
        for f in files:
            own = there.get(_norm(f["name"]))
            if way == "" and f["name"] == ".git":
                out[f["id"]] = ("theirs", 0.95, RULE, "Git's note of where the project is.")
                continue
            if own is None:
                kind, text = "alone", "In a working copy that Claude Code made. The file is not in %s, so it may be work that exists only here." % name
            elif own["size"] != f["size"] or f["size"] is None:
                kind, text = "other", "In a working copy that Claude Code made. The file in %s has another size: one of the two was changed." % name
            elif self._later(copy, f, own):
                kind, text = "changed", "In a working copy that Claude Code made. It was changed after the copy was made, so it may differ from the file in %s." % name
            else:
                copy["same"] += 1
                out[f["id"]] = ("theirs", 0.9, RULE, "In a working copy that Claude Code made. The same file, by name and size, is in %s." % name)
                continue
            copy[kind] += 1
            out[f["id"]] = ("unsure", 0.5, RULE, text)
        return out

    @staticmethod
    def _later(copy, f, own):
        """A copied file gets the date of the copying, so only a date after that tells of a change."""
        if f["modified"] is None or own["modified"] is not None and abs(f["modified"] - own["modified"]) <= SAME_DAY:
            return False
        return copy["made"] is None or f["modified"] > copy["made"] + CHECKOUT

    def summary(self):
        """What to say after sorting: how many copies there are, and which hold files that differ."""
        if not self.found:
            return []
        same = sum(c["same"] for c in self.found)
        differ = Counter({c["path"]: c["changed"] + c["other"] + c["alone"] for c in self.found})
        lines = ["Claude Code made %d working copies of projects here. %s files in them are the same as in the project, and %s differ and stay unsure." % (
            len(self.found), format(same, ","), format(sum(differ.values()), ","))]
        by_path = {c["path"]: c for c in self.found}
        for path, count in differ.most_common(10):
            if count:
                c = by_path[path]
                lines.append("  %s: %s not in the project, %s of another size, %s changed later" % (path, format(c["alone"], ","), format(c["other"], ","), format(c["changed"], ",")))
        return lines

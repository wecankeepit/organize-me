"""How well did a reader do on the files of contents.py?

    python3 examples/invented/score_reading.py /tmp/nell/truth.jsonl WORK                    # after `learn` and `share`
    python3 examples/invented/score_reading.py /tmp/nell/truth.jsonl WORK answers.jsonl      # one reader's lines, before `learn`

A fact counts as right when the true name is among the reader's words, and a date when the year, and as far as given the
month and day fit. "Extra" is a fact where the answer sheet has none; it need not be wrong.
"""
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from organize_me import inventory  # noqa: E402

SAME = {"library": ("library", "biblioteca", "birchwater"), "wedding": ("wedding", "nell and ivo", "nell & ivo"), "garden": ("garden", "horta"), "agnes": ("agnes", "mom"), "lisbon": ("lisbon", "lisboa")}


def fits(field, true, said):
    if field == "date":
        return bool(said) and true.startswith(said)
    if field == "home":
        return said == true
    word = re.findall(r"\w+", true.lower())[-1]
    return any(w in said.lower() for w in SAME.get(word, (word,)))


def score(truth, answers):
    """field -> Counter of right, wrong, missing, extra. `answers` maps a path to {field: value}."""
    out = defaultdict(Counter)
    for path, said in answers.items():
        for field in ("home", "person", "place", "project", "date"):
            true = truth[path].get("made" if field == "date" else field)
            given = said.get(field)
            if field == "project" and not given:
                given = said.get("event")       # a wedding may be called either
            if not true:
                out[field]["extra" if given else "rightly none"] += 1
            else:
                out[field]["missing" if not given else "right" if fits(field, true, given) else "wrong"] += 1
    return out


def main(truth_file, work, answers=None):
    truth = {t["path"]: t for t in map(json.loads, Path(truth_file).read_text("utf-8").splitlines())}
    db = inventory.connect(work)
    path_of = {r["id"]: r["path"] for r in db.execute("SELECT id, path FROM inventory")}
    if answers:
        said = {path_of[a["id"]]: a for a in map(json.loads, filter(str.strip, Path(answers).read_text("utf-8").splitlines()))}
        parts = {"read": said}
    else:
        known = sqlite3.connect(str(Path(work) / "files.readings.sqlite"))
        parts = {"read": {}, "shared": {}}
        read = {r[0] for r in known.execute("SELECT file_id FROM readings")}
        for i, path in path_of.items():
            row = known.execute("SELECT facts FROM known WHERE file_id = ?", (i,)).fetchone()
            parts["read" if i in read else "shared"][path] = {f: v[0] for f, v in json.loads(row[0]).items()} if row else {}
    for part, said in parts.items():
        print("%s: %d files" % (part, len(said)))
        for field, c in score(truth, said).items():
            if part == "read" or field != "date":
                print("  %-8s" % field + "  ".join("%s %d" % (k, c[k]) for k in ("right", "wrong", "missing", "extra", "rightly none") if c[k]))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])

"""organize-me: list files once, tell yours from ones you could get again, and never change any of them.

  python3 -m organize_me run FOLDER     list, sort and compare a folder; the same command goes on after a stop
  python3 -m organize_me status         how far it is
  python3 -m organize_me stop           stop the running job; nothing is lost
  python3 -m organize_me questions      what the rules could not sort, for Claude
  python3 -m organize_me answer FILE    save Claude's or the person's answers, one JSON line each, and sort again
  python3 -m organize_me survey         what the files are about, for Claude to propose facets from
  python3 -m organize_me check          how well Claude's facets fit
  python3 -m organize_me maps           the page with the maps
  python3 -m organize_me scan | sort | look | copies     one step alone

Everything is kept in the work folder: ./private, or the one named with --work.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import inventory, mapping, questions, read, scan, sorter, work


def parser():
    p = argparse.ArgumentParser(prog="organize_me", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["run", "scan", "sort", "look", "copies", "status", "stop", "questions", "answer", "survey", "check", "maps"])
    p.add_argument("what", nargs="*", help="the folder for run and scan, the file for answer (- reads from the input)")
    p.add_argument("--work", default="private", help="where the inventory and all working files are kept")
    p.add_argument("--label", help="a short name for the folder")
    p.add_argument("--me", action="append", help="your name on GitHub or another code site, so your projects count as yours")
    p.add_argument("--pause", help="hours without touching the drive, such as 02:30-06:00 (the default), or none; remembered")
    p.add_argument("--timezone", help="for the pause, such as Europe/Lisbon; needed when the computer's clock is set to another zone; remembered")
    p.add_argument("--max-gb", type=float, help="the most the work folder may hold, 5 at first; remembered")
    p.add_argument("--minutes", type=float, help="stop by itself after this long")
    p.add_argument("--retry", action="store_true", help="try folders again that could not be read")
    p.add_argument("--work-inside", action="store_true", help="allow a work folder inside the scanned folder; it is left out of the list")
    p.add_argument("--by", choices=["claude", "person"], default="claude", help="who gave the answers")
    p.add_argument("--limit", type=int, default=40, help="how many questions to show")
    p.add_argument("--facets", help="the facets file for check and maps, if it is not facets.json in the work folder")
    p.add_argument("--title", help="a title for the maps")
    p.add_argument("--note", default="", help="a line under the maps' title")
    return p


def status(where):
    db = inventory.connect(where)
    now = work.read_json(Path(where) / "running.json")
    state = now.get("state", "stopped")
    if state in ("running", "paused") and time.time() - now.get("beat", 0) > work.STALE:
        state = "stopped without a word"
    print("Job: %s, %s. %s" % (now.get("doing", "none"), state, now.get("progress", "")))
    for r in db.execute("SELECT * FROM roots"):
        states = dict(db.execute("SELECT state, COUNT(*) FROM dirs WHERE root_id = ? GROUP BY state", (r["id"],)).fetchall())
        files, size = db.execute("SELECT COUNT(*), COALESCE(SUM(f.size), 0) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ?", (r["id"],)).fetchone()
        print("%s (%s): %s. %s files, %.1f GB. Folders: %s" % (
            r["label"], r["path"], "listed" if r["finished"] else "not finished", format(files, ","), size / 1e9,
            ", ".join("%s %s" % (format(n, ","), s) for s, n in sorted(states.items()))))
        for d in db.execute("SELECT path, state, why FROM dirs WHERE root_id = ? AND state IN ('failed', 'skipped') LIMIT 10", (r["id"],)):
            print("  %s: %s (%s)" % (d["state"], d["path"], d["why"]))
    for answer, count, size in db.execute("SELECT s.answer, COUNT(*), COALESCE(SUM(f.size), 0) FROM sorted s JOIN files f ON f.id = s.file_id GROUP BY 1"):
        print("%s: %s files, %.1f GB" % (answer, format(count, ","), size / 1e9))
    print("Files with copies: %s" % format(db.execute("SELECT COUNT(*) FROM copies").fetchone()[0], ","))
    print("Work folder: %.2f GB of %s GB" % (work.folder_size(where) / 1e9, _setting(db, "max_gb")))
    db.close()


def _setting(db, key):
    row = db.execute("SELECT value FROM meta WHERE key = ?", ("setting." + key,)).fetchone()
    return row[0] if row else work.DEFAULTS[key]


def say(text):
    print(text, flush=True)


def use_utf8():
    """Windows gives a program that writes to a file or to Claude an old alphabet, which stops at a name such as 'Žofia'."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None):
    use_utf8()
    a = parser().parse_args(argv)
    try:
        if a.do == "stop":
            work.request_stop(a.work)
            say("Asked it to stop. It saves first, which can take a minute on a slow drive.")
            return 0
        if a.do == "status":
            status(a.work)
            return 0
        if a.do in ("survey", "check", "maps"):
            return mapping.run(a.do, a.work, a.facets, a.title, a.note)
        if a.do == "questions":
            db = inventory.connect(a.work)
            print(json.dumps(questions.questions(db, a.limit), ensure_ascii=False, indent=1))
            db.close()
            return 0
        lines = None
        if a.do == "answer":
            if len(a.what) != 1:
                raise work.Refused("Name one file of answers, or - to read them from the input.")
            lines = sys.stdin.readlines() if a.what[0] == "-" else open(a.what[0], encoding="utf-8").readlines()
        if a.do in ("run", "scan") and not (Path(a.work) / inventory.FILE_NAME).exists():
            for folder in a.what:
                scan.check_place(a.work, os.path.expanduser(folder), a.work_inside)
        with work.Job(a.work, a.do, seconds=a.minutes and a.minutes * 60, say=say,
                      pause=a.pause, timezone=a.timezone, max_gb=a.max_gb) as job:
            if a.do in ("run", "scan"):
                for folder in a.what:
                    scan.add_root(job.db, a.work, folder, a.label, a.work_inside)
                roots = job.db.execute("SELECT * FROM roots").fetchall()
                if not roots:
                    raise work.Refused("Name the folder to list.")
                for root in roots:
                    scan.scan(job, root, a.retry)
            if a.do == "answer":
                say("Saved answers for %d folders." % questions.add_answers(job.db, lines, a.by))
            if a.do in ("run", "sort", "answer"):
                sorter.sort_files(job, a.me)
            if a.do in ("run", "look"):
                read.look(job)
            if a.do == "run":
                sorter.sort_files(job)
            if a.do in ("run", "copies"):
                read.find_copies(job)
            if a.do == "run":
                sorter.sort_files(job)
        return 0
    except work.Stopped as stop:
        say("%s Everything so far is saved. Run the same command to go on." % stop)
        return 3
    except (work.Refused, FileNotFoundError, ValueError) as problem:
        print(problem, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

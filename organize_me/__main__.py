"""organize-me: list files once, tell yours from ones you could get again, and never change any of them.

  python3 -m organize_me run FOLDER     list, sort and compare a folder; the same command goes on after a stop
  python3 -m organize_me refresh FOLDER compare one listed folder with the disk: drops what is gone, adds what is new, keeps what is known of the rest
  python3 -m organize_me status         how far it is
  python3 -m organize_me covered        which folders are covered and which aren't yet; name PLACES to note them for later, or with --state out or done
  python3 -m organize_me stop           stop the running job; nothing is lost
  python3 -m organize_me questions      what the rules could not sort, for Claude
  python3 -m organize_me answer FILE    save Claude's or the person's answers, one JSON line each, and sort again
  python3 -m organize_me marks [FILE]   take in what the person marked in the maps page, and sort again; without FILE, the newest one among the downloads
  python3 -m organize_me copies --every     compare more files, so that the map of the number of copies misses fewer; --estimate first says what it takes
  python3 -m organize_me speed          how fast each drive is; times a few tiny reads where the computer doesn't say. speed FOLDER --is ssd (or disk) takes the person's word
  python3 -m organize_me known get      download the public list of published files once, about 1 GB
  python3 -m organize_me known          look up a few files of each set-aside group in it, on this computer; stops at the gate
  python3 -m organize_me survey         what the files are about, for Claude to propose facets from
  python3 -m organize_me check          how well Claude's facets fit
  python3 -m organize_me selection [FILE]   the files with most signs of work or praise, for Claude to judge; with FILE, take in the answers
  python3 -m organize_me for-cloud [ANSWERS]     look over the names of the folders that would get a copy in a cloud, and take in what was doubtful
  python3 -m organize_me for-cloud --kind work --cloud no     the person's answer for one kind of doubtful things
  python3 -m organize_me allow FOLDER --cloud yes      the person said that a copy of this folder may go to a cloud, or "no" for one that must not
  python3 -m organize_me place DRIVE elsewhere   the person said that this drive is in another place than the others, or "here" again
  python3 -m organize_me plan "Google Drive" "2 TB" "310 GB"   the person said how much room their cloud drive has, and how much of it is in use in all
  python3 -m organize_me maps           the page with the maps
  python3 -m organize_me pack           put this computer's list into one file, to take to another computer
  python3 -m organize_me join FILE      take in the list of another computer, for one map of both; again for a newer one; or a folder of such lists
  python3 -m organize_me cloud FILES    take in the list of a Google Drive, from saved answers of Claude's connector; docs/steps.md
  python3 -m organize_me phone [NAME]   list the phones on the cable: names, folders, sizes and dates only; nothing on them is opened, copied or changed
  python3 -m organize_me gates          how many files stand at each gate, and what the next pass would take
  python3 -m organize_me next           open the files most worth reading, and write to-read.txt for a reader; stops at the gate
  python3 -m organize_me next --inside FOLDER       the same for one folder and those in it; also with gates, pictures and describe
  python3 -m organize_me learn FILE     take in the reader's answers, one JSON line each
  python3 -m organize_me correct FILE   change facts of files that were read or seen; {"id": 12, "forget": true} drops an answer
  python3 -m organize_me undo           take back the last batch of answers or corrections
  python3 -m organize_me compare        lay files side by side that alone don't tell what they belong to, and write to-compare.txt
  python3 -m organize_me compare FILE   take in the answers, one JSON line each
  python3 -m organize_me pictures       make small versions of the pictures most worth looking at, many on a sheet, and write to-see.txt
  python3 -m organize_me pictures FILE  take in what was seen, one JSON line each
  python3 -m organize_me taken          read from the start of each photo when it was taken, for maps and names; no model. --count N opens at most N now
  python3 -m organize_me alike          open files that no group speaks for, and let those that were read judge them by their words; no model
  python3 -m organize_me allow FOLDER --who nobody     keep the contents of a folder closed, or for a model on this computer only
  python3 -m organize_me same FILE      names that mean one person or thing, one JSON line each; without FILE, the names so far
  python3 -m organize_me read-here --model NAME     let a small model on this computer read, with Ollama
  python3 -m organize_me describe       a title and a description for every file you keep: what stands where, and which step is next; docs/describing.md
  python3 -m organize_me describe FILE  take in what a small model or Claude wrote for it
  python3 -m organize_me share          pass on what was read to the files like it
  python3 -m organize_me scan | sort | look | copies     one step alone

Everything is kept in the work folder: ./private, or the one named with --work.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from . import choose, chosen, closed, cloud, covered, describe, inventory, known, listed, mapping, marks, media, offline, others, phones, pictures, power, questions, read, reader, refresh, scan, several, sorter, taken, work


def parser():
    p = argparse.ArgumentParser(prog="organize_me", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["run", "refresh", "scan", "sort", "look", "copies", "status", "covered", "stop", "questions", "answer", "marks", "known", "pack", "join", "cloud", "phone", "survey", "check", "selection", "for-cloud", "place", "plan", "maps",
                                  "allow", "gates", "next", "learn", "compare", "pictures", "alike", "same", "read-here", "share", "correct", "undo", "describe", "taken", "speed"])
    p.add_argument("what", nargs="*", help="the folder for run and scan, the file for answer (- reads from the input)")
    p.add_argument("--linked", metavar="FOLDER", help="for run: the folders that the person named in this folder with \"Choose folders\"; no others")
    p.add_argument("--work", default="private", help="where the inventory and all working files are kept")
    p.add_argument("--label", help="a short name for the folder")
    p.add_argument("--computer", help="a name for this computer, such as \"Windows PC\", for maps of several")
    p.add_argument("--cloud-names", action="store_const", const="yes", help="also list folders that are only in the cloud: their names are fetched, their contents never; remembered")
    p.add_argument("--me", action="append", help="your name on GitHub or another code site, so your projects count as yours")
    p.add_argument("--pause", help="hours without touching the drive, such as 02:30-06:00 (the default), or none; remembered")
    p.add_argument("--timezone", help="for the pause and for the day of each file, such as Europe/Lisbon; needed when the computer's clock is set to another zone; remembered")
    p.add_argument("--max-gb", type=float, help="the most the work folder may hold, 5 at first; remembered")
    p.add_argument("--names-only", action="store_true", help="for run: list and sort by names, folders, sizes and dates, and open no file; a later run goes on from there")
    p.add_argument("--every", action="store_true", help="for copies: miss none of the person's files that are the same under another name, also small ones, with another ending, or on another computer whose list is here; opens more files")
    p.add_argument("--estimate", action="store_true", help="for copies --every: only say how many files that would open, and how long it may take")
    p.add_argument("--closed-as", metavar="WORK", help="for run and scan: also keep closed what is closed in the list of this older work folder; those beside the new one are looked at anyway")
    p.add_argument("--minutes", type=float, help="stop by itself after this long")
    p.add_argument("--flat", action="store_true", help="for refresh: compare only what lies directly in the folder; folders in it that are listed already are not opened")
    p.add_argument("--retry", action="store_true", help="try folders again that could not be read; with next and pictures: files that could not be made out")
    p.add_argument("--work-inside", action="store_true", help="allow a work folder inside the scanned folder; it is left out of the list")
    p.add_argument("--part", action="store_true", help="for cloud: use the pages that are there, although more would follow")
    p.add_argument("--state", choices=["later", "out", "done"], default="later", help="for covered: these places are still to come, stay out, or come off the list")
    p.add_argument("--by", choices=["claude", "person"], default="claude", help="who gave the answers")
    p.add_argument("--limit", type=int, default=40, help="how many questions to show")
    p.add_argument("--records", action="store_true", help="for allow: also records about patients, pupils, clients and employees, which otherwise stay closed. Only when the person said so")
    p.add_argument("--kind", help="for for-cloud: the kind of doubtful folders that the person gave an answer for, with --cloud yes or no")
    p.add_argument("--cloud", choices=["yes", "no"], help="for allow: whether the map may suggest a cloud for copies of this folder, as the person said. It changes nothing about who may read")
    p.add_argument("--who", choices=["computer", "claude", "nobody"], help="for allow and next: who may read the contents")
    p.add_argument("--count", type=int, help="the most files to read: 25 at first, and 300 for known")
    p.add_argument("--mb", type=float, default=500, help="for known: the most megabytes to read")
    p.add_argument("--check", type=int, default=0, help="with next and pictures: so many files more, drawn at random, to see whether what was shared with them is right")
    p.add_argument("--worth", type=float, help="the gate: how many files one more reading must be expected to put right, %g at first, and %g with --inside; 0 reads heaps one by one" % (reader.WORTH, reader.WORTH_INSIDE))
    p.add_argument("--inside", metavar="FOLDER", help="for gates, next, pictures and describe: only the files of this listed folder and those in it")
    p.add_argument("--pack", type=int, metavar="N", help="for describe: write the first page of so many files to to-describe.jsonl, for a small model on one of your computers")
    p.add_argument("--trial", type=int, metavar="N", help="for describe: the same with files that Claude has read, to compare a small model with it; 0 deletes their pages")
    p.add_argument("--claude", type=int, metavar="N", help="for describe: hand so many files without a title to Claude, in to-read.txt; those that a small model was unsure of come first")
    p.add_argument("--again", nargs="?", const="", metavar="FILE", help="for describe: judge the pages that code has kept by the rules of today, without opening any file; FILE is an older files.readings.sqlite whose pages are used too")
    p.add_argument("--refused", nargs="?", const=True, metavar="FOLDER", help="for describe: Claude's safety filter refused the packet in to-read.txt. Its files in FOLDER are left to code, or all of them")
    p.add_argument("--dates", action="store_true", help="for describe: read the creation date again of files whose date an older version hid by mistake; opens only these files")
    p.add_argument("--series-names", choices=("yes", "no"), help="for describe: whether photos and numbered files get a title from their place in a series; remembered")
    p.add_argument("--series", type=int, metavar="N", help="for describe: show 4 pictures of each of so many photo series, in to-see.txt")
    p.add_argument("--model", help="for read-here: the model's name in Ollama; for learn: who read")
    p.add_argument("--facets", help="the facets file for check and maps, if it is not facets.json in the work folder")
    p.add_argument("--after", type=int, default=0, metavar="N", help="for selection: go on after the first N files")
    p.add_argument("--is", dest="is_", choices=sorted(media.ANSWERS), help="for speed: what the person says the drive under this folder is, an SSD or a spinning disk")
    p.add_argument("--title", help="a title for the maps")
    p.add_argument("--note", default="", help="a line under the maps' title")
    p.add_argument("--invented", action="store_true", help="for maps of examples: say on top of the page that everything in it is invented")
    return p


def status(where):
    db = inventory.connect(where)
    now = work.read_json(Path(where) / "running.json")
    state = now.get("state", "stopped")
    if state in ("running", "paused") and time.time() - now.get("beat", 0) > work.STALE:
        state = "stopped without a word"
    print("Job: %s, %s. %s" % (now.get("doing", "none"), state, now.get("progress", "")))
    away = {r[0] for r in db.execute("SELECT root_id FROM joined")} if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'joined'").fetchone() else ()
    for r in db.execute("SELECT * FROM roots"):
        states = dict(db.execute("SELECT state, COUNT(*) FROM dirs WHERE root_id = ? GROUP BY state", (r["id"],)).fetchall())
        files, size = db.execute("SELECT COUNT(*), COALESCE(SUM(f.size), 0) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ?", (r["id"],)).fetchone()
        print("%s (%s): %s. %s files, %.1f GB. Folders: %s" % (
            r["label"], r["path"], ("listed on that computer" if r["id"] in away else "listed") if r["finished"] else "not finished", format(files, ","), size / 1e9,
            ", ".join("%s %s" % (format(n, ","), s) for s, n in sorted(states.items()))))
        for state, why, count in db.execute("SELECT state, why, COUNT(*) FROM dirs WHERE root_id = ? AND state IN ('failed', 'skipped') GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 10", (r["id"],)).fetchall():
            some = [d[0] for d in db.execute("SELECT path FROM dirs WHERE root_id = ? AND state = ? AND why IS ? ORDER BY depth, id LIMIT 4", (r["id"], state, why))]
            print("  %s, %s: %s%s" % (state, why, ", ".join(some[:3]), " and %s more" % format(count - 3, ",") if count > 3 else ""))
    for answer, count, size in db.execute("SELECT s.answer, COUNT(*), COALESCE(SUM(f.size), 0) FROM sorted s JOIN files f ON f.id = s.file_id GROUP BY 1"):
        print("%s: %s files, %.1f GB" % (answer, format(count, ","), size / 1e9))
    print("Files with copies: %s" % format(db.execute("SELECT COUNT(*) FROM copies").fetchone()[0], ","))
    print("Work folder: %.2f GB of %s GB" % (work.folder_size(where) / 1e9, _setting(db, "max_gb")))
    db.close()


def describing(a, now):
    """`describe` with its steps. Each is a gate of its own, and without a step it only counts."""
    pass_, where = describe.Describing(now), Path(a.work)
    if a.what:
        if len(a.what) != 1:
            raise work.Refused("Name one file of answers.")
        lines = [line for line in Path(a.what[0]).read_text("utf-8").splitlines() if line.strip()]
        head = json.loads(lines[0]) if lines else {}
        if "answer" in head and ("folder" in head or "id" in head):
            waiting = pass_.queue() + [r[0] for r in now.db.execute(reader.WAITING)]
            place = {}
            for id, (root, folder, name) in now.places(dict.fromkeys(waiting)).items():
                place.setdefault((root, folder), []).append((id, name))
            held, single, problems = now.others.learn(lines, place)
            (where / others.LIST).write_text("These have been looked over.\n", "utf-8")
            pass_.settle()
            say("\n".join(["Took in what %d folders are." % (len(lines) - len(problems))] + problems + others.ask(held, single)))
        elif "series" in head:
            saved, problems = pass_.learn_series(lines, a.model or "claude")
            say("\n".join(["Took in what %d series show." % saved] + problems))
        elif "trial" not in head:
            raise work.Refused("That file holds no answers for describe. Answers to to-read.txt go to `learn`.")
        elif head["trial"]:
            say("\n".join(pass_.compare(lines[1:])))
            return
        else:
            say("\n".join(pass_.learn(lines[1:], head["model"])))
    elif a.trial is not None:
        if not a.trial:
            say("The pages of %d files are deleted." % pass_.end_trial())
            return
        pass_.prepare_trial(a.trial)
        _pack(pass_, where / "to-describe.trial.jsonl", 0, a.trial)
        return
    elif a.pack:
        _pack(pass_, where / "to-describe.jsonl", a.pack)
        return
    elif a.claude:
        ids, unseen = pass_.hand_over(a.claude)
        if unseen:
            _wait(where, unseen)
            return
        (where / "to-read.txt").write_text(now.packet(ids) if ids else "Nothing is left to read.\n", "utf-8")
        say("%d files to read are in %s. Their answers go to `learn`." % (len(ids), where / "to-read.txt"))
        return
    elif a.series:
        sheets, items = pass_.show_series(a.series)
        (where / "to-see.txt").write_text(describe.series_packet([s.resolve() for s in sheets], items) if items else "Nothing is left to look at.\n", "utf-8")
        say("%d series on %d sheets are in %s. The answers go to `describe`." % (len(items), len(sheets), where / "to-see.txt"))
        return
    elif a.count:
        say("Code opened %d files." % pass_.open(a.count))
    elif a.again is not None:
        if a.again and not Path(a.again).is_file():
            raise work.Refused("There is no file at %s." % a.again)
        say("Judged the kept pages again. %d of them came from the older file." % pass_.judge_again(a.again))
        if pass_.restored:
            say("Put back what an older version had hidden by mistake, in %d kept entries." % pass_.restored)
        lost = len(now.without_date())
        if lost:
            say("%d files lost the date written inside them, because an older version hid it by mistake. Name a copy of files.readings.sqlite from before that after `--again`, or use `describe --dates`, which opens only these files." % lost)
        if pass_.cleaned:
            say("Took numbers or codes that could open an account or a call out of %d kept entries. That includes details of files inside zips, which are no longer kept. `share` and `maps` renew what was made from them." % pass_.cleaned)
    elif a.refused:
        ids = _in_packet(where / "to-read.txt")
        waiting = {r[0] for r in now.db.execute(reader.WAITING)}
        ids = [i for i in ids if i in waiting]
        if not ids:
            raise work.Refused("to-read.txt holds no packet that waits for answers.")
        folder = None if a.refused is True else a.refused.strip("/")
        places = now.places(ids)
        if folder is not None and not any(f == folder or f.startswith(folder + "/") for _, f, _ in places.values()):
            raise work.Refused("No file of the packet lies in %s. Its folders: %s" % (folder, ", ".join(sorted({f or "the top folder" for _, f, _ in places.values()}))))
        left = now.others.refused(ids, folder, places)
        (where / "to-read.txt").write_text("This packet was refused and is not sent again.\n", "utf-8")
        pass_.settle()
        say("%d files of that packet are left to code. The other %d wait for another packet." % (left, len(ids) - left))
    elif a.dates:
        say("Read the date inside %d files again." % pass_.dates_again())
    elif a.series_names is None:
        say("\n".join(pass_.plan()))
        return
    now.share()
    say("\n".join(pass_.plan()))


def _reply(text):
    """The answers in a file: the lines themselves, or what `claude -p --output-format json` wrote around them, whose tokens are then told."""
    try:
        whole = json.loads(text)
        said = whole["result"]
        failed = whole.get("is_error")
        if whole.get("stop_reason") == "refusal" or failed and re.search(r"(?i)usage polic|refus|safety|safeguard", str(said)):
            raise work.Refused("Claude's safety filter refused this packet. Don't send it again and don't reword it. `describe --refused FOLDER` leaves the files of the folder that is probably the reason to code, "
                               "for example one with notes on computer viruses or fireworks. `describe --refused` alone does so for the whole packet.")
    except (ValueError, KeyError, TypeError, AttributeError):
        return text
    if failed or not isinstance(said, str):
        raise work.Refused("Claude did not answer: %s" % str(said)[:200])
    used, count = whole.get("usage") or {}, max(1, sum(line.lstrip().startswith("{") for line in said.splitlines()))
    new, old, out = (used.get("input_tokens", 0) + used.get("cache_creation_input_tokens", 0), used.get("cache_read_input_tokens", 0), used.get("output_tokens", 0))
    say("%s tokens read, %s from the cache and %s written, for %d answers: %d new and written ones for each." % (format(new, ","), format(old, ","), format(out, ","), count, (new + out) / count))
    return said


def _pack(pass_, path, count, trial=0):
    lines, files = pass_.pack(count, trial)
    path.write_text("\n".join(lines) + "\n", "utf-8")
    say("%d files, %.1f MB, are in %s. Take it and organize_me/small.py to the computer with the model." % (files, path.stat().st_size / 1e6, path))


def _wait(where, unseen):
    """Nothing goes to Claude from a folder whose name nobody has looked at."""
    (where / "to-read.txt").write_text("Nothing to read yet: look over the folders in %s first.\n" % others.LIST, "utf-8")
    say("No file is given to Claude yet. %d folders are listed in %s: look over their names first, as it says there. The answers go to `describe`. Then ask for the packet again." % (unseen, where / others.LIST))


def _in_packet(path):
    """The numbers of the files in a packet."""
    lines = path.read_text("utf-8").partition("Items:\n")[2].splitlines() if path.exists() else ()
    return [json.loads(line)["id"] for line in lines if line.startswith("{")]


def reading(a):
    """The commands that read contents."""
    lines, all, a.count = None, a.count, (0 if a.do == "describe" else 25) if a.count is None else a.count
    if a.do in ("learn", "correct") or a.do in ("same", "compare", "pictures") and a.what:
        if len(a.what) != 1:
            raise work.Refused("Name one file of answers, or - to read them from the input.")
        lines = _reply(sys.stdin.read() if a.what[0] == "-" else Path(a.what[0]).read_text("utf-8")).split("\n")
    if a.inside is not None and (a.do not in ("gates", "next", "pictures", "describe") or a.what):
        raise work.Refused("--inside goes with gates, next, pictures and describe, and not with answers.")
    a.worth = a.worth if a.worth is not None else reader.WORTH if a.inside is None else reader.WORTH_INSIDE
    if a.do == "read-here" and not a.model:
        raise work.Refused("Name the model with --model.")
    with work.Job(a.work, a.do, seconds=a.minutes and a.minutes * 60, say=say, pause=a.pause, timezone=a.timezone, max_gb=a.max_gb, series_names=a.series_names) as job:
        if a.do == "allow":
            if len(a.what) != 1 or not a.who:
                raise work.Refused('Name one folder, or "" for everything, and --who.')
            reader.allow(job, a.what[0], a.who, a.records)
            say("Saved: %s may be read by %s." % (a.what[0] or "everything", a.who))
            if a.who != "nobody" and not a.records:
                say("Records about patients, pupils, clients and employees stay closed there all the same, unless --records is added.")
            return 0
        now = reader.Reading(job, "computer" if a.do == "describe" and not a.claude and not a.series or a.do in ("read-here", "learn", "compare", "same", "share", "correct", "undo", "taken") or a.do == "pictures" and lines is not None else a.who or "claude", a.inside)
        try:
            if a.do == "gates":
                say("\n".join(now.gates(a.worth) if a.inside is None else now.gates_inside(a.worth)))
                return 0
            if a.do == "taken":
                if a.retry:
                    job.db.execute("DELETE FROM taken WHERE failed IS NOT NULL")
                mine = [id for n, id in enumerate(now.items) if n not in now.theirs]
                say("%d photos were opened." % taken.read(job, mine, all))
                say("\n".join(taken.state(job.db) + ["  %s photos are still to be looked into." % format(len(taken.waiting(job.db, mine)), ",")]))
                if not describe.used(now.db):
                    return 0
            if a.do == "describe":
                describing(a, now)
                return 0
            if a.do == "compare" and lines is None:
                puzzles = now.puzzles(a.count)
                path = Path(a.work) / "to-compare.txt"
                path.write_text(now.side_by_side(puzzles) if puzzles else "Nothing is left to compare.\n", "utf-8")
                say("%d puzzles are in %s" % (len(puzzles), path))
                return 0
            if a.do == "compare":
                saved, problems = now.solve(lines, a.model or "claude")
                say("\n".join(["Took in %d answers." % saved] + problems))
                now.close()
                now = reader.Reading(job, "computer")      # every reading again, now with what the puzzles added
            if a.do == "pictures":
                looking, path = now.looking(), Path(a.work) / "to-see.txt"
                if a.retry and lines is None:
                    say("%d pictures that could not be shown will be tried again." % looking.retry())
                    looking = now.looking()
                if lines is None:
                    sheets, items = looking.prepare(a.count, a.worth, a.check)
                    path.write_text(pictures.packet([s.resolve() for s in sheets], items, now.known_names()) if items else "Nothing is left to look at.\n", "utf-8")
                    say("%d pictures on %d sheets are in %s" % (len(items), len(sheets), path))
                    if looking.reached:
                        say(("The gate is reached until these are answered. Ask again after `pictures FILE`: what they say can open it. For now one more" if items else "The gate is reached: one more") + " would probably put fewer than %g pictures right." % a.worth)
                    return 0
                saved, problems = looking.learn(lines, a.model or "claude")
                path.write_text("These have been looked at. Use `pictures` for more.\n", "utf-8")
                say("\n".join(["Took in %d pictures." % saved] + problems))
                for line in looking.homes():
                    say(line)
            if a.do == "alike":
                opened, settled = now.judge(a.count)
                say("%d files opened, %d of them settled by likeness or by code. The others wait for a reader: use next." % (opened, settled))
            if a.do == "same":
                if lines is None:
                    say(json.dumps({f: dict(n.most_common()) for f, n in now.names.items()}, ensure_ascii=False, indent=1))
                    return 0
                now.merge(lines)
                now.close()
                now = reader.Reading(job, "computer")      # every reading again, now under one name
            if a.do in ("correct", "undo"):
                if a.do == "correct":
                    say("Corrected %d answers." % now.correct(lines))
                else:
                    last = now.undo()
                    say("Took back the last batch: `%s`, %d answers." % last if last else "There is no batch left to take back.")
                now.close()
                now = reader.Reading(job, "computer")
            if a.do == "next":
                if a.retry:
                    say("%d files that could not be made out before will be tried again." % now.retry())
                    now.close()
                    now = reader.Reading(job, a.who or "claude", a.inside)
                ids = now.next(a.count, a.worth, a.check)
                path = Path(a.work) / "to-read.txt"
                unseen = 0
                if now.who == "claude":
                    ids, unseen = now.look_over(ids, len(ids))
                if unseen:
                    _wait(Path(a.work), unseen)
                    return 0
                path.write_text(now.packet(ids) if ids else "Nothing is left to read.\n", "utf-8")
                say("%d files to read are in %s" % (len(ids), path))
                if now.reached:
                    say(("The gate is reached until these are answered. Ask again after `learn`: what they say can open it. For now one more" if ids else "The gate is reached: one more") + " would probably put fewer than %g files right." % a.worth)
            elif a.do == "learn":
                saved, problems = now.learn(lines, a.model or "claude")
                (Path(a.work) / "to-read.txt").write_text("These have been read. Use `next` for more.\n", "utf-8")
                say("\n".join(["Took in %d readings." % saved] + problems))
            elif a.do == "read-here":
                done, seconds, into, out = reader.read_here(now, a.count, a.model, worth=a.worth)
                say("%d files read here in %.0f seconds, %d tokens in and %d out." % (done, seconds, into, out))
            if a.do != "next":
                before = now.db.execute("SELECT COUNT(*) FROM known").fetchone()[0]
                after = now.share()
                say("Something is known about %s items (before: %s)." % (format(after, ","), format(before, ",")))
                for line in now.changes:
                    say("  " + line)
                if now.changes:
                    say("  If that is wrong, use `undo`, or join two words for one thing with `same`.")
            say(now.state())
        finally:
            now.close()
    return 0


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


def _phones(job, names, computer, say):
    """Takes in each phone that is ready, or those named. Says what to do about the others. Returns how many were taken in."""
    found, missing = phones.find(job.work)
    try:
        wanted = [p for p in found if not names or any(n.casefold() in p.name.casefold() for n in names)]
        ready = [p for p in wanted if not p.do]
        if computer and len(ready) > 1:
            raise work.Refused("--computer renames one phone at a time. Name the phone: %s." % ", ".join(p.name for p in ready))
        for p in wanted:
            if p.do:
                say("%s is on the cable and can't be listed yet. %s Then give the command again." % (p.name, p.do))
        for p in ready:
            name, files = phones.take(job, p, computer)
            say("Took in %s: %s files, by names, folders, sizes and dates. Nothing on it was opened, copied or changed. It can be unplugged." % (name, format(files, ",")))
        if not wanted:
            say("No %s is on the cable. Use a cable that carries data, plug the phone in and unlock it." % (" or ".join(names) or "phone"))
            for why in missing:
                say(why)
        return len(ready)
    finally:
        phones.close(found)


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
        if a.do == "covered" and not a.what:
            db = inventory.connect(a.work)
            say(covered.text(covered.coverage(db)))
            db.close()
            return 0
        if a.do == "selection" and a.what:
            db = inventory.connect(a.work, write=True)
            try:
                say("Took in %d answers. Make the maps again." % chosen.take(db, sys.stdin.readlines() if a.what[0] == "-" else open(a.what[0], encoding="utf-8").readlines()))
            finally:
                db.close()
            return 0
        if a.kind and (a.do != "for-cloud" or not a.cloud):
            raise work.Refused("--kind goes with for-cloud and --cloud yes or no.")
        if a.cloud and not a.kind:
            if a.do != "allow" or a.who or a.records or len(a.what) != 1:
                raise work.Refused("--cloud goes with allow and one folder, and without --who.")
            db = inventory.connect(a.work, write=True)
            try:
                say("Noted as %s for a cloud: %s. Make the maps again." % (a.cloud, ", ".join(offline.say(db, a.what[0], a.cloud))))
            finally:
                db.close()
            return 0
        if a.do == "place":
            if len(a.what) != 2:
                raise work.Refused("Name one drive as the maps do, and then here or elsewhere.")
            db = inventory.connect(a.work, write=True)
            try:
                say("Noted as %s: %s. Make the maps again." % (a.what[1], ", ".join(marks.home(db, *a.what))))
            finally:
                db.close()
            return 0
        if a.do == "plan":
            if len(a.what) not in (2, 3):
                raise work.Refused('Name one cloud drive as the maps do, then the size of its plan, and then how much of it is in use in all, such as "2 TB" "310 GB".')
            db = inventory.connect(a.work, write=True)
            try:
                size, used = power.plan(db, *a.what)
                say("Noted: %s has room for %s, %s. Make the maps again." % (a.what[0], power.room(size), "of which %s in use" % power.room(used) if used is not None else "and how much of it is in use is not known"))
            finally:
                db.close()
            return 0
        if a.do in ("survey", "check", "selection", "for-cloud", "maps"):
            if a.timezone is not None:
                work.zone(a.timezone)
                db = inventory.connect(a.work, write=True)
                work.settings(db, timezone=a.timezone)
                db.close()
            return mapping.run(a.do, a.work, a.facets, a.title, a.note, a.invented, a.after, None if a.do != "for-cloud" or not a.what or a.kind else sys.stdin.read().splitlines() if a.what[0] == "-" else Path(a.what[0]).read_text("utf-8").splitlines(), (a.kind, a.cloud, a.what) if a.kind else None)
        if a.do == "questions":
            db = inventory.connect(a.work)
            print(json.dumps(questions.questions(db, a.limit), ensure_ascii=False, indent=1))
            db.close()
            return 0
        if a.do in ("allow", "gates", "next", "learn", "compare", "pictures", "alike", "same", "read-here", "share", "correct", "undo", "describe", "taken"):
            return reading(a)
        lines = None
        if a.do == "answer":
            if len(a.what) != 1:
                raise work.Refused("Name one file of answers, or - to read them from the input.")
            lines = sys.stdin.readlines() if a.what[0] == "-" else open(a.what[0], encoding="utf-8").readlines()
        if a.do == "known" and a.what and (a.what[0] != "get" or len(a.what) > 2):
            raise work.Refused("Use `known get` to download the list, and `known` to look files up in it.")
        if a.do == "marks" and len(a.what) > 1:
            raise work.Refused("Name one file of marks, or - to read them from the input.")
        if a.do in ("run", "scan") and not (Path(a.work) / inventory.FILE_NAME).exists():
            for folder in a.what:
                scan.check_place(a.work, os.path.expanduser(folder), a.work_inside)
        with work.Job(a.work, a.do, seconds=a.minutes and a.minutes * 60, say=say,
                      pause=a.pause, timezone=a.timezone, max_gb=a.max_gb, cloud_names=a.cloud_names) as job:
            if a.do in ("run", "scan"):
                if a.linked:
                    folders, left = choose.linked(a.linked)
                    for folder, why in left:
                        say("Left out: %s. %s." % (folder, why))
                    wanted = [d for d in choose.wishes(a.linked) if not job.db.execute("SELECT 1 FROM joined j JOIN roots r ON r.id = j.root_id WHERE r.label = ?", (d,)).fetchone()]
                    for drive in wanted:        # so that it stands under "Not covered yet" until its list is here
                        covered.say(job.db, [drive], drive)
                        say("The person also wants %s on the maps, and its list is not here yet. docs/steps.md says how to get it." % drive)
                    a.what, a.work_inside = a.what + folders, True      # the work folder is left out of the list
                if a.what:
                    closed.carry(job, a.closed_as)
                for folder in a.what:
                    there = scan.add_root(job.db, a.work, folder, a.label, a.work_inside, a.computer)
                    if scan.way_down(there["path"], os.path.expanduser(folder)):
                        say("%s is already covered by %s." % (folder, there["path"]))
                roots = scan.own_roots(job.db)
                if not roots:
                    raise work.Refused("Name the folder to list.")
                if listed.apart(job.db):
                    say("The plain list of this computer now leaves these folders out, so that no file counts twice.")
                away = scan.unplugged(job.db)       # the other folders don't wait for a drive that isn't there
                for root in roots:
                    if root["id"] not in away:
                        scan.scan(job, root, a.retry)
                    elif not root["finished"]:
                        job.missed.add(root["id"])
            if a.do == "refresh":
                if len(a.what) != 1:
                    raise work.Refused("Name the one folder to list again.")
                scan.scan(job, refresh.begin(job, a.what[0], a.flat))
            if a.do == "covered":
                covered.say(job.db, a.what, a.computer, a.state)
                say(covered.text(covered.coverage(job.db)))
            if a.do == "speed":
                if bool(a.what) != bool(a.is_) or len(a.what) > 1:
                    raise work.Refused("Name one listed folder together with --is ssd or --is disk, or neither.")
                if a.what:
                    media.tell(job.db, a.what[0], a.is_)
                else:
                    media.settle(job)
                say("\n".join(media.state(job.db)))
            if a.do == "pack":
                path = several.pack(job)
                say("The list is in %s, %.1f MB. It holds the names of all listed files, so take it only where those may be." % (path, path.stat().st_size / 1e6))
            if a.do == "join":
                if not a.what or a.computer and len(a.what) > 1:
                    raise work.Refused("Name the file that `pack` made on the other computer. --computer renames one at a time.")
                paths = [p for w in a.what for p in (Path(w).is_dir() and not (Path(w) / inventory.FILE_NAME).exists() and listed.lists_in(w) or [w])]
                if a.computer and len(paths) > 1:
                    raise work.Refused("--computer renames one list at a time, and there are %d in that folder." % len(paths))
                for path in paths:
                    name, count = several.join(job, path, a.computer)
                    say("Joined %s: %s files." % (name, format(count, ",")) if count is not None else "Passed over %s: a newer list of %s is here already." % (path, name))
            if a.do == "cloud":
                count, token, name, instead = cloud.take(job, a.what, a.computer, a.part)
                if token:
                    say("%s files of %s so far. There is more. Ask the connector for the same list again with this pageToken, then run `cloud` on that answer:\n%s%s" % (
                        format(count, ","), name, token, "\nOr add this to the first query, without a pageToken. It overlaps a little, which does no harm:\n%s" % instead if instead else ""))
                    return 0
                say("Took in %s: %s files, by names, sizes and dates only.%s" % (name, format(count, ","), " This is a part of it." if a.part else ""))
            if a.do == "phone" and not _phones(job, a.what, a.computer, say):
                return 1
            if a.do == "answer":
                say("Saved answers for %d folders." % questions.add_answers(job.db, lines, a.by))
            if a.do == "known":
                if a.what:
                    known.get(job, *a.what[1:])
                else:
                    known.check(job, 300 if a.count is None else a.count, a.mb)
            if a.do == "marks":
                path = a.what[0] if a.what else marks.find(job.db)
                saved, back = marks.save(job.db, sys.stdin.read() if path == "-" else Path(path).read_text("utf-8"))
                say("Took in %d marks from %s%s." % (saved, "the input" if path == "-" else path, ", and took back %d" % back if back else ""))
            if a.do in ("run", "refresh", "sort", "answer", "marks", "join", "cloud", "phone"):
                sorter.sort_files(job, a.me)
            if a.do in ("run", "refresh", "look") and not a.names_only:
                read.look(job)
            if a.do in ("run", "refresh"):
                sorter.sort_files(job)
            if a.do in ("run", "refresh", "copies", "join", "cloud", "phone"):
                read.find_copies(job, a.names_only, a.do == "copies" and (a.every or a.estimate), a.do == "copies" and a.estimate)
            if a.do in ("run", "refresh", "join", "cloud", "phone") or a.do == "copies" and a.every and not a.estimate:
                sorter.sort_files(job)
            if job.missed:
                raise work.Stopped("Everything else is done, but this is not reachable: %s. Connect the drive." % ", ".join(r["path"] for r in scan.own_roots(job.db) if r["id"] in job.missed))
        return 0
    except work.Stopped as stop:
        say("%s Everything so far is saved. Run the same command to go on." % stop)
        return 3
    except (work.Refused, FileNotFoundError, ValueError) as problem:
        print(problem, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

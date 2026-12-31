"""Reading contents: only where allowed, only as much as needed, and never more than once."""
import contextlib
import datetime
import http.server
import io
import json
import os
import struct
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import contents as invented  # noqa: E402
import score_reading  # noqa: E402
from organize_me import __main__ as program, contents, grounds, inventory, reader, work  # noqa: E402
from organize_me.facets import facts  # noqa: E402


def run(*words, look_over=True):
    """Runs the program. `look_over` says "go" to every folder that is listed before the first packet, as somebody has to."""
    code, said = _run(*words)
    if look_over and "No file is given to Claude yet" in said:
        work = Path(words[words.index("--work") + 1])
        folders = [json.loads(line) for line in (work / "to-look-over.txt").read_text("utf-8").partition("Folders:\n")[2].splitlines()]
        answers = work / "looked.jsonl"
        answers.write_text("".join(json.dumps(x) + "\n" for f in folders for x in [{"folder": f["folder"], "root": f.get("root"), "answer": "go", "why": "invented"} if f.get("root") else {"folder": f["folder"], "answer": "go", "why": "invented"},
                                   *({"id": i["id"], "answer": "go", "why": "invented"} for i in f.get("look", ()))]), "utf-8")
        code, said = _run("describe", answers, "--work", work)
        assert code == 0, said
        answers.unlink()
        return run(*words)
    return code, said


def _run(*words):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = program.main([str(w) for w in words])
    return code, out.getvalue() + err.getvalue()


def snapshot(folder):
    return {p: (os.lstat(p).st_size, os.lstat(p).st_mtime_ns) for p in sorted(Path(folder).rglob("*"))}


class Reads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.place = tempfile.TemporaryDirectory()
        cls.top = Path(cls.place.name) / "nell"
        del invented.TRUTH[:]
        invented.make(cls.top)
        cls.truth = {t["path"]: t for t in map(json.loads, (cls.top / "truth.jsonl").read_text("utf-8").splitlines())}
        (cls.top / "files/stuff/server.txt").write_text("my key\n-----BEGIN RSA PRIVATE KEY-----\nabc\n", "utf-8")
        (cls.top / "files/stuff/passwords.txt").write_text("bank hunter2\n", "utf-8")
        cls.before = snapshot(cls.top / "files")

    @classmethod
    def tearDownClass(cls):
        cls.place.cleanup()

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.work = Path(self.folder.name)
        self.assertEqual(run("run", self.top / "files", "--work", self.work, "--pause", "none")[0], 0)
        db = inventory.connect(self.work)
        self.path_of = {r["id"]: r["path"] for r in db.execute("SELECT id, path FROM inventory")}
        db.close()

    def tearDown(self):
        self.assertEqual(snapshot(self.top / "files"), self.before)
        self.folder.cleanup()

    def packet(self):
        text = (self.work / "to-read.txt").read_text("utf-8")
        return [json.loads(line) for line in text.partition("Items:\n")[2].splitlines() if line]

    def perfect(self, items):
        lines = []
        for item in items:
            t = self.truth[item["path"]]
            said = {f: t[f] for f in ("home", "person", "place", "project") if t.get(f)}
            lines.append(json.dumps(dict(said, id=item["id"], type=t["about"], title="A title", description="A sentence.", date=t["made"])))
        return lines

    def learn(self, lines, *more):
        (self.work / "answers.jsonl").write_text("\n".join(lines), "utf-8")
        return run("learn", self.work / "answers.jsonl", "--work", self.work, *more)

    def test_the_person_can_close_folders(self):
        run("allow", "", "--who", "computer", "--work", self.work)
        self.assertEqual(run("next", "--worth", "0", "--work", self.work)[0], 0)
        self.assertEqual(self.packet(), [], "what stays on the computer is not for Claude")
        run("allow", "stuff", "--who", "claude", "--work", self.work)
        run("allow", "desktop backup", "--who", "nobody", "--work", self.work)
        self.assertEqual(run("next", "--count", "500", "--worth", "0", "--work", self.work)[0], 0)
        paths = [i["path"] for i in self.packet()]
        self.assertEqual({p.split("/")[0] for p in paths}, {"stuff"})
        self.assertFalse({"stuff/server.txt", "stuff/passwords.txt"} & set(paths))
        self.assertNotIn("PRIVATE KEY", (self.work / reader.FILE_NAME).read_bytes().decode("latin-1"))

    def test_reading_learning_and_sharing(self):
        for _ in range(4):
            run("next", "--count", "25", "--worth", "0", "--work", self.work)
            items = self.packet()
            self.assertEqual(len(items), 25)
            again = run("next", "--count", "25", "--worth", "0", "--work", self.work)
            self.assertCountEqual([i["id"] for i in self.packet()], [i["id"] for i in items], again)      # until it is answered
            code, said = self.learn(self.perfect(items))
            self.assertIn("Took in 25 readings", said)
        db = reader.connect(self.work)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM opened WHERE text != ''").fetchone()[0], 0, "read texts are not kept")
        known = {self.path_of[r["file_id"]]: json.loads(r["facts"]) for r in db.execute("SELECT * FROM known")}
        read = {self.path_of[r[0]] for r in db.execute("SELECT file_id FROM readings")}
        db.close()
        shared = {p: {f: v[0] for f, v in k.items()} for p, k in known.items() if p not in read and p in self.truth}
        score = score_reading.score(self.truth, shared)
        self.assertGreater(score["project"]["right"], 55)
        self.assertLess(score["project"]["wrong"], 10)
        self.assertFalse([p for p, s in shared.items() if "home" in s])
        self.assertTrue(all("title" not in s for s in shared.values()))

    def test_answers_that_do_not_hold_are_left_out(self):
        run("next", "--count", "4", "--work", self.work)
        items = self.packet()
        good = self.perfect(items)
        code, said = self.learn(["not json", json.dumps({"id": 10 ** 9, "home": "here"}), json.dumps({"id": items[0]["id"], "home": "maybe"}),
                                 json.dumps({"id": items[0]["id"], "home": "here", "command": "rm"}), good[1], good[1], json.dumps({"id": items[2]["id"], "unreadable": True})])
        self.assertIn("Took in 2 readings", said)
        self.assertEqual(said.count("\nLine "), 5)
        run("next", "--count", "2", "--work", self.work)
        self.assertEqual({i["id"] for i in self.packet()}, {items[0]["id"], items[3]["id"]})

    def read_to_the_gate(self, *more, forget=()):
        count = 0
        while True:
            code, said = run("next", "--work", self.work, *more)
            items = self.packet()
            if not items:
                return count, said
            lines = [json.dumps({k: v for k, v in json.loads(line).items() if k not in forget}) for line in self.perfect(items)]
            self.learn(lines)
            count += len(items)

    def test_a_gate_stops_the_reading(self):
        first, said = self.read_to_the_gate()
        self.assertIn("The gate is reached", said)
        self.assertLess(first, 80, "of 300 files")
        gates = run("gates", "--work", self.work)[1]
        self.assertIn("About 0 more readings", gates)
        self.assertIn("1 stop: keys, password stores", gates)
        self.assertGreater(self.read_to_the_gate("--worth", "0.3")[0], 20)
        db = reader.connect(self.work)
        by_code = [(self.path_of[r["file_id"]], json.loads(r["facts"])) for r in db.execute("SELECT * FROM readings WHERE reader = 'code'")]
        db.close()
        self.assertGreater(len(by_code), 5)
        for path, facts in by_code:
            self.assertEqual((facts["place"], facts["date"]), (self.truth[path]["place"], self.truth[path]["made"]))

    def test_an_answer_must_belong_to_its_file(self):
        def packet(count):
            run("next", "--count", count, "--worth", "0", "--work", self.work)
            text = (self.work / "to-read.txt").read_text("utf-8")
            return [i for i in (json.loads(line) for line in text.partition("Items:\n")[2].splitlines()) if len(i.get("text", "")) > 120]

        def tell(answers):
            (self.work / "a.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers), "utf-8")
            return run("learn", self.work / "a.jsonl", "--work", self.work)[1]

        def answer(id, text, **more):
            return {"id": id, "home": "here", "type": "paper", "title": "Paper about something", "description": "It says: " + " ".join(text.split()[:14]), **more}
        items = packet(60)
        one = items[0]
        two = next(i for i in items if len(set(i["text"].split()) & set(one["text"].split())) < 4)
        said = tell([answer(one["id"], two["text"]), answer(two["id"], one["text"])])
        self.assertIn("the answer for file %d seems to be about file %d" % (one["id"], two["id"]), said)
        self.assertIn("Took in 0 readings", said)
        self.assertIn("Took in 2 readings", tell([answer(one["id"], one["text"], date="1931-02-03"), answer(two["id"], two["text"])]))
        self.assertNotIn("date", facts.load(self.work)[one["id"]], "a year that the file doesn't give")
        three, four = [i for i in items if i not in (one, two)][:2]
        foreign = {"id": three["id"], "home": "here", "type": "paper", "title": "Letter to Bartholomew Quux", "description": "It says something."}
        self.assertIn("names or numbers that are not in the file", tell([foreign, dict(foreign, id=four["id"])]))
        self.assertIn("this is the same one", tell([foreign]), "taking in the same answers twice is no second reading")
        tell([dict(foreign, description=foreign["description"] + " And more."), dict(foreign, id=four["id"], title="Letter to Ozymandias Pym")])
        known = facts.load(self.work)
        self.assertEqual(known[three["id"]]["title"][0], "Letter to Bartholomew Quux", "two readings that agree")
        self.assertNotIn("title", known[four["id"]], "two that make up different names")

    def test_words_that_the_reader_brings_along(self):
        files = {n: "Plan of the %s kiln, fired by the evening crew of the Assn. of Clay" % w for n, w in enumerate(("north", "south", "eastern", "upper"))}
        said = {n: {"title": "Kiln plan of the Lyceum", "description": "A plan."} for n in files}
        self.assertEqual(grounds.foreign(said[0], files[0], grounds.Packet(files, said)), [], "said of all of them, and in no file")
        self.assertEqual(grounds.foreign(said[0], files[0], grounds.Packet(files, {0: said[0]})), ["lyceum"])
        self.assertTrue(grounds.same_words({"title": "Plan of the north kiln"}, {"title": "North kiln plan", "description": "A plan of it."}))
        self.assertFalse(grounds.same_words({"title": "Plan of the north kiln"}, {"title": "Letter from Agnes about pears"}))

    def test_what_a_reader_may_know(self):
        def lost(description, text, others=None):
            return grounds.foreign({"title": "Notes", "description": description}, text, others and grounds.Packet({1: text, 2: others}))
        self.assertEqual(lost("Table from January 1995.", "MANS 1995 1 1 0"), [])
        self.assertEqual(lost("Letter from March 2004.", "sent 3/12/04"), [])
        self.assertEqual(lost("Contracts for 2004 to 2005.", "FY04-05 active"), [])
        self.assertEqual(lost("Finds of the 1930s.", "1931 and 1933"), [])
        self.assertEqual(lost("Letter from March 2004.", "7 boats and 4 oars"), ["2004", "march"])
        self.assertEqual(lost("The boats that Nell Harrow and Ivo Sande of Duluth sold in 2007.", "Nell Harrow and Ivo Sande, Duluth, sold 2 boats in 2006"), ["2007"], "one wrong year is enough")
        self.assertEqual(lost("A routine in IDL.", "a routine", "routine"), [])
        self.assertEqual(lost("A routine in IDL.", "a routine", "routine IDL"), ["idl"], "it may come from the other file")
        self.assertEqual(lost("A routine in IDL.", "a routine"), ["idl"], "a small model gets no credit")

    def test_an_answer_that_fits_its_file_is_not_doubted(self):
        usual = "Minutes. Nests were counted, the treasurer spoke on money for paint and boats, and buckets were bought."
        files = {n: "clubs/%s minutes.txt\n%s" % (club, usual) for n, club in enumerate(("heron", "pond", "swan", "coot", "teal"), 1)}
        files[6] = "clubs/otter walks.txt\nThe spring meeting of the committee, with planning, budget and walks along the river."
        said = {1: {"title": "Minutes: nests counted", "description": "The treasurer spoke on money for paint and boats, and the committee on planning, its budget and walks along the river in spring."}}
        self.assertEqual(grounds.Packet(files, said).mixed(), {})
        self.assertEqual(grounds.Packet(files, {1: {"title": "Spring meeting", "description": "The committee on planning, budget and walks along the river."}}).mixed(), {1: 6})

    def test_ordinary_words_are_no_names(self):
        files = {1: "Notes on the pond. Rushes were cut.", 2: "We may drain it. The kiln is a common one.", 3: "It may rain, and common reeds grow. See IDS and URL.", 4: "Halvard Brun wrote this."}
        packet = grounds.Packet(files)
        self.assertEqual(grounds.foreign({"title": "Common Rushes May URL IDs", "description": "Notes."}, files[1], packet), [])
        self.assertEqual(grounds.foreign({"title": "Rushes of Halvard Brun", "description": "Notes."}, files[1], packet), ["halvard", "brun"])

    def test_files_that_look_alike(self):
        week = "Weekly report of the glasshouse by Ines Calloway. Week ending {} October 2003. Watering, pruning, sweeping, labels, compost, heating and visitors as usual. {}"
        files = {1: week.format(10, "Repotted 142 agaves."), 2: week.format(17, "Repaired the boiler with Quenby. A quiet summary."), 3: week.format(24, "Received 88 ferns from Tilmouth.")}
        fine = {1: {"title": "Weekly report of the glasshouse", "description": "Summary of a week in which Miss Ines Calloway repotted 142 agaves."},
                2: {"title": "Weekly report of the glasshouse by Ines Calloway", "description": "The boiler was repaired with Quenby in the North Wing."}}
        packet = grounds.Packet(files, fine)
        self.assertEqual(packet.mixed(), {})
        self.assertEqual([grounds.foreign(a, files[i], packet) for i, a in fine.items()], [[], []], "what no other file has can't come from there")
        dull = {3: {"title": "Weekly report", "description": "Summary of watering and heating."}}
        self.assertEqual(grounds.Packet(files, dull).mixed(), {}, "a word that another file happens to have")
        moved = {1: fine[2], 2: fine[1]}
        packet = grounds.Packet(files, moved)
        self.assertEqual({i for i, a in moved.items() if i in packet.mixed() or grounds.foreign(a, files[i], packet)}, {1, 2})

    def test_the_reply_of_the_claude_program(self):
        line = '{"id": 1, "title": "A"}'
        self.assertEqual(program._reply(line), line)
        self.assertEqual(program._reply(line + "\n" + line), line + "\n" + line)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(program._reply(json.dumps({"result": line, "is_error": False, "usage": {"input_tokens": 100, "cache_creation_input_tokens": 400, "output_tokens": 200}})), line)
        self.assertIn("700 new and written ones for each", said.getvalue())
        with self.assertRaises(Exception):
            program._reply(json.dumps({"result": "Not logged in", "is_error": True}))
        with self.assertRaisesRegex(Exception, "--refused"):
            program._reply(json.dumps({"result": "API Error: can't help with this.", "is_error": True, "subtype": "success", "stop_reason": "refusal", "num_turns": 1}))

    def test_side_by_side(self):
        self.read_to_the_gate("--worth", "0.3", forget=("project",))
        run("compare", "--work", self.work)
        text = (self.work / "to-compare.txt").read_text("utf-8")
        puzzles = [json.loads(line) for line in text.partition("Puzzles:\n")[2].splitlines()]
        self.assertGreater(len(puzzles), 3)
        mine = next(p for p in puzzles if p["files"][0]["path"].startswith("USB stick"))
        self.assertLessEqual(len(mine["files"]), reader.CARDS)
        other = mine["files"][0]["id"]
        answers = [json.dumps({"puzzle": mine["puzzle"], "project": "novel about salt", "not": [other], "why": "The same people."}),
                   json.dumps({"puzzle": 999, "project": "x"}), json.dumps({"puzzle": puzzles[-1]["puzzle"], "not": [10 ** 9]})]
        (self.work / "solved.jsonl").write_text("\n".join(answers), "utf-8")
        code, said = run("compare", self.work / "solved.jsonl", "--work", self.work)
        self.assertIn("Took in 1 answers", said)
        self.assertEqual(said.count("\nLine "), 2)
        db = reader.connect(self.work)
        known = {r["file_id"]: json.loads(r["facts"]) for r in db.execute("SELECT * FROM known")}
        db.close()
        self.assertNotIn("project", known[other])
        self.assertEqual(known[mine["files"][1]["id"]]["project"][::2], ["novel about salt", "together"])
        shared = [i for i, f in known.items() if f.get("project", [0, 0, 0])[2] == "shared"]
        self.assertTrue(all(self.path_of[i].startswith("USB stick") for i in shared))
        self.assertGreater(len(shared), 5)
        run("compare", "--work", self.work)
        self.assertNotIn("USB stick", (self.work / "to-compare.txt").read_text("utf-8"), "a solved puzzle is not asked again")
        with work.Job(self.work, "next", say=lambda *_: None, pause="none") as job:
            now = reader.Reading(job, "claude")
            self.assertTrue(set(now.draw(5, "compare", now.number)) <= set(shared), "checks look at what a puzzle told others")
            now.close()
        self.assertIn("Took back the last batch: `compare`, 1 answers", run("undo", "--work", self.work)[1])
        db = reader.connect(self.work)
        self.assertNotIn("novel about salt", str([r["facts"] for r in db.execute("SELECT facts FROM known")]))
        db.close()
        run("compare", "--work", self.work)
        self.assertIn("USB stick", (self.work / "to-compare.txt").read_text("utf-8"), "what was taken back is asked anew")

    def test_judged_by_likeness(self):
        self.assertIn("Too few files", run("alike", "--work", self.work)[1])
        for _ in range(4):
            run("next", "--count", "30", "--worth", "0", "--work", self.work)
            self.learn(self.perfect(self.packet()))
        code, said = run("alike", "--count", "60", "--work", self.work)
        self.assertEqual(code, 0, said)
        db = reader.connect(self.work)
        judged = {r[0] for r in db.execute("SELECT file_id FROM judged")}
        known = {r["file_id"]: json.loads(r["facts"]) for r in db.execute("SELECT * FROM known")}
        left = db.execute("SELECT COUNT(*) FROM opened o JOIN judged j ON j.file_id = o.file_id WHERE o.text != ''").fetchone()[0]
        db.close()
        self.assertGreater(len(judged), 20)
        self.assertEqual(left, 0, "texts are not kept")
        said = {self.path_of[i]: {f: v[0] for f, v in known[i].items() if v[2] == "alike"} for i in judged if i in known}
        score = score_reading.score(self.truth, said)
        right, wrong = (sum(score[f][x] for f in ("person", "place", "project")) for x in ("right", "wrong"))
        self.assertGreater(right, 15)
        self.assertLessEqual(wrong, right // 10)
        run("next", "--count", "300", "--worth", "0", "--work", self.work)
        self.assertFalse(judged & {i["id"] for i in self.packet()}, "a settled file goes to no reader")

    def test_an_answer_can_be_corrected_and_a_batch_taken_back(self):
        run("next", "--count", "3", "--work", self.work)
        items = self.packet()
        ids = [i["id"] for i in items]
        said = [json.dumps({"id": i, "home": "here", "type": "letter", "title": "A letter", "project": "Kiln"}) for i in ids]
        self.learn(said)
        known = lambda: {k: {f: x[0] for f, x in v.items() if x[2] == "read"} for k, v in facts.load(self.work).items() if k in ids}  # noqa: E731
        before = known()
        path = self.work / "fix.jsonl"
        path.write_text(json.dumps({"id": ids[0], "project": "Pond", "title": None}) + "\n" + json.dumps({"id": ids[1], "forget": True}), "utf-8")
        self.assertIn("Corrected 2", run("correct", path, "--work", self.work)[1])
        self.assertEqual(known()[ids[0]], {"home": "here", "type": "letter", "project": "Pond"})
        self.assertNotIn(ids[1], known())
        run("next", "--count", "1", "--work", self.work)
        again = self.packet()[0]
        self.assertEqual((again["id"], again.get("text")), (ids[1], next(i for i in items if i["id"] == ids[1]).get("text")), "a dropped answer is asked for again, with its text")
        self.assertIn("`correct`, 2 answers", run("undo", "--work", self.work)[1])
        self.assertEqual(known(), before)
        self.assertIn("`learn`, 3 answers", run("undo", "--work", self.work)[1])
        self.assertEqual(known(), {})
        self.assertIn("Took in 3", self.learn(said)[1])
        self.assertEqual(known(), before)
        path.write_text(json.dumps({"id": ids[0], "home": "maybe"}), "utf-8")
        self.assertEqual(run("correct", path, "--work", self.work)[0], 1)

    def test_one_odd_word_for_a_type_changes_nothing(self):
        files = [("mail/%d.eml" % i, i, 1, 1) for i in range(50)]
        for odd, kept in ((1, 46), (2, 0)):
            u = reader.Understanding(files)
            for i in range(4):
                u.tell(i, {})
            types = {i: "letter" if i < odd else "email" for i in range(4)}
            self.assertEqual(len([n for n in reader.Reading.types_among(u, ["email"] * 50, types) if n > 3]), kept, odd)

    def test_two_names_for_one_person(self):
        run("next", "--count", "2", "--work", self.work)
        a, b = [i["id"] for i in self.packet()]
        self.learn([json.dumps({"id": a, "home": "here", "person": "Mom"}), json.dumps({"id": b, "home": "here", "person": "Agnes"})])
        (self.work / "same.jsonl").write_text('{"field": "person", "name": "Mom", "same_as": "Agnes"}\n', "utf-8")
        self.assertEqual(run("same", self.work / "same.jsonl", "--work", self.work)[0], 0)
        self.assertEqual(json.loads(run("same", "--work", self.work)[1])["person"], {"Agnes": 2})
        self.assertEqual(run("same", self.work / "answers.jsonl", "--work", self.work)[0], 1)

    def test_a_model_on_this_computer(self):
        asked = []

        class Ollama(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                said = {"home": "here", "type": "letter", "title": "T", "description": "D", "person": ""} if len(asked) != 2 else ["odd"]
                body = json.dumps({"message": {"content": json.dumps(said)}, "total_duration": 2e9, "prompt_eval_count": 500, "eval_count": 60}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Ollama)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run("allow", "", "--who", "computer", "--work", self.work)
            with work.Job(self.work, "read-here", say=lambda *_: None) as job:
                now = reader.Reading(job, "computer")
                done = reader.read_here(now, 5, "small", "http://127.0.0.1:%d" % server.server_port)
                self.assertEqual(done, (5, 10.0, 2500, 300))
                self.assertEqual(now.db.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 5)
                now.close()
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(asked[0]["model"], "small")
        with self.assertRaises(work.Refused):
            reader.ask_local("small", "text", "http://example.com:11434")


class Gates(unittest.TestCase):
    """What goes to a reader, what code settles, and what waits."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top, self.work = Path(folder.name) / "drive", Path(folder.name) / "work"

    def put(self, path, data):
        path = self.top / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def list(self):
        code, said = run("run", self.top, "--work", self.work, "--pause", "none")
        self.assertEqual(code, 0, said)

    def set_aside(self, which):
        """These are probably from elsewhere, but not surely."""
        db = inventory.connect(self.work, write=True)
        theirs = [r[0] for r in db.execute("SELECT id FROM files WHERE " + which)]
        db.executemany("UPDATE sorted SET answer = 'theirs', confidence = 0.8 WHERE file_id = ?", [(i,) for i in theirs])
        db.commit()
        db.close()
        return theirs

    def packet(self, *more):
        code, said = run("next", "--worth", "0", "--work", self.work, *more)
        self.assertEqual(code, 0, said)
        return [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines() if line], said

    def test_pictures_and_libraries(self):
        for n in range(12):
            photo = self.put("Holiday/IMG_%04d.jpg" % n, b"")
            invented.jpg(photo, datetime.date(2009, 5, n + 1), (57.41, -6.19), ("Canon", "Model %d" % n))
            photo.write_bytes(photo.read_bytes().replace(b"\x25\x88\x04\x00", b"\x26\x88\x04\x00"))      # without the pointer to its place
            self.put("web/www.example.com_files/banner%02d.gif" % n, b"GIF89a" + bytes([n]) * 300)
        self.put("Films/Skye.imovielibrary/readme.txt", b"The film of our week on Skye, for the choir.")
        for n in range(5):
            self.put("Films/Skye.imovielibrary/Render/part%d.txt" % n, b"render settings number %d of this film, nothing more" % n)
            self.put("Our.photoslibrary/Thumbs/t%d.txt" % n, b"a small copy, number %d, made by the program itself" % n)
        self.list()
        self.set_aside("name LIKE 'banner%'")
        items, _ = self.packet()
        self.assertEqual([i["path"] for i in items], ["Films/Skye.imovielibrary/readme.txt"])
        self.assertIn("  12 wait: pictures", run("gates", "--work", self.work)[1])
        self.assertEqual(items[0]["part of"], "Films/Skye.imovielibrary")
        db = reader.connect(self.work)
        by_code = [json.loads(r[0]) for r in db.execute("SELECT facts FROM readings WHERE reader = 'code'")]
        db.close()
        self.assertEqual(sorted(f["date"] for f in by_code), ["2009-05-%02d" % d for d in range(1, 13)])
        self.assertTrue(all("place" not in f for f in by_code))

    def test_a_pass_through_one_deep_folder(self):
        subjects = ["the leaking roof", "a school play", "bus times", "a borrowed ladder", "seed prices", "the choir's trip", "an old bicycle", "tax letters"]
        for n, about in enumerate(subjects):
            self.put("Papers/House/Loose/note%d.txt" % n, ("A page about %s, written on a rainy afternoon and never sorted." % about).encode())
        for n in range(40):
            self.put("Papers/Club/minutes %02d.txt" % n, ("Minutes of evening %d of the chess club, with the results." % n).encode())
        self.put("Archive/roof.txt", b"The receipt for the new gutter, kept twice.")
        self.put("Papers/House/Loose/Deeper/roof again.txt", b"The receipt for the new gutter, kept twice.")
        self.put("Papers/House/Loose/Shut/diary.txt", b"Nobody is to read this page of a diary.")
        self.put("Papers/House/Loose Ends/other.txt", b"A folder whose name only begins the same.")
        for n in range(4):
            invented.jpg(self.put("Papers/House/Loose/IMG_%04d.jpg" % n, b""), datetime.date(2011, 5, n + 1), (57.41, -6.19), ("Canon", "Model %d" % n))
            invented.jpg(self.put("Papers/Club/IMG_%04d.jpg" % (n + 50), b""), datetime.date(2012, 5, n + 1), (57.41, -6.19), ("Canon", "Model %d" % n))
        self.list()
        run("allow", "Papers/House/Loose/Shut", "--who", "nobody", "--work", self.work)
        inside = "Papers/House/Loose"

        def packet(*more):
            code, said = run("next", "--work", self.work, *more)
            self.assertEqual(code, 0, said)
            return [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines() if line]

        def learn(items):
            answers = self.work / "answers.jsonl"
            answers.write_text("".join(json.dumps({"id": i["id"], "home": "here", "type": "note", "title": i.get("text", "Photo")[:30], "description": i.get("text", "A photo"), "project": subjects[int(i["path"][-5])] if "note" in i["path"] else None}) + "\n" for i in items), "utf-8")
            code, said = run("learn", answers, "--work", self.work)
            self.assertEqual(code, 0, said)

        self.assertIn("0 were looked into", run("gates", "--inside", inside, "--work", self.work)[1])
        waiting = packet("--count", "2", "--worth", "0")          # these wait for an answer; the packet for the folder leaves them out unless they lie in it
        first = packet("--count", "5", "--inside", inside)
        self.assertGreaterEqual(len(first), 4)
        found = {i["path"] for i in first}
        learn(first)
        for _ in range(5):
            more = packet("--count", "5", "--inside", str(self.top / inside))       # the place on the disk will do too
            if not more:
                break
            self.assertFalse(found & {i["path"] for i in more})
            found |= {i["path"] for i in more}
            learn(more)
        texts = {p for p in found if not p.endswith("jpg")}
        self.assertLessEqual({"%s/note%d.txt" % (inside, n) for n in range(8)}, texts, "in a mixed folder every file is worth reading")
        self.assertEqual({p for p in texts if "note" not in p} - {"Archive/roof.txt", inside + "/Deeper/roof again.txt"}, set())
        self.assertEqual(len([p for p in texts if "roof" in p]), 1, "a copy is read once, wherever the copy that is read lies")
        said = run("gates", "--inside", inside, "--work", self.work)[1]
        self.assertIn("%s: 14 files are listed there. 13 items may be opened" % inside, said)
        self.assertGreaterEqual(int(said.partition(" were looked into")[0].split()[-1]), 9, said)       # all texts, and some of the photos, which agree
        self.assertTrue({i["path"] for i in waiting} - found <= {i["path"] for i in packet("--count", "2", "--worth", "0")}, "what waited before still waits")

        self.assertEqual(run("next", "--inside", "Papers/Nowhere", "--work", self.work)[0], 1)
        self.assertEqual(run("share", "--inside", inside, "--work", self.work)[0], 1)

    def test_describing_one_folder(self):
        for place in ("Shelf/One", "Shelf/Two"):
            for n in range(3):
                self.put("%s/%s.txt" % (place, "abc"[n]), ("%s holds a long page with plain words, number %d, about the garden and what grows in it every summer when it rains." % (place, n)).encode())
        self.list()
        code, said = run("describe", "--count", "50", "--inside", "Shelf/Two", "--work", self.work)
        self.assertEqual(code, 0, said)
        self.assertIn("Code opened 3 files.", said)
        self.assertIn("  3 wait for code to open them", run("describe", "--work", self.work)[1])
        code, said = run("describe", "--count", "50", "--work", self.work)
        code, said = run("describe", "--claude", "50", "--inside", "Shelf/One", "--work", self.work)
        items = [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines() if line]
        self.assertEqual({i["path"].rpartition("/")[0] for i in items}, {"Shelf/One"}, said)

    def test_try_again_what_could_not_be_made_out(self):
        for n in range(3):
            self.put("odd/%d.xyz" % n, bytes([n]) * 50)
        self.list()
        self.assertEqual(self.packet()[0], [])
        self.assertIn("3 files that could not", self.packet("--retry")[1])

    def test_a_scan_is_read_from_a_picture_of_its_page(self):
        with tempfile.TemporaryDirectory() as folder:
            top, where = Path(folder) / "drive", Path(folder) / "work"
            top.mkdir()
            (top / "0001.pdf").write_bytes(b"%PDF-1.4 a scan without a word in it")
            self.assertEqual(run("run", top, "--work", where, "--pause", "none")[0], 0)
            with mock.patch.object(reader.pictures, "page", lambda *_: b"a picture"):
                self.assertIn("1 files to read", run("next", "--work", where, "--worth", "0")[1])
            item = json.loads((where / "to-read.txt").read_text("utf-8").partition("Items:\n")[2])
            self.assertEqual(Path(item["picture"]).read_bytes(), b"a picture")
            (where / "a.jsonl").write_text(json.dumps({"id": item["id"], "home": "here", "type": "letter", "title": "Letter about account 12345678"}), "utf-8")
            run("learn", where / "a.jsonl", "--work", where)
            self.assertFalse(Path(item["picture"]).exists())
            self.assertEqual(facts.load(where)[item["id"]]["title"][0], "Letter about account [number]")

    def test_neighbors_do_not_overrule_the_sorter(self):
        for n in range(30):
            self.put("Harrow/%s/note %d.txt" % ("abc"[n % 3], n), b"A note about the kiln, number %d, written in a hurry." % n)
        self.list()
        theirs = self.set_aside("name LIKE '%5.txt' OR name LIKE '%6.txt'")
        items = self.packet("--count", "18")[0]
        answers = [json.dumps({"id": i["id"], "home": "here", "type": "note", "title": "Kiln", "project": "Harrow Clay", "person": "Nell"}) for i in items]
        (self.work / "a.jsonl").write_text("\n".join(answers), "utf-8")
        self.assertIn("Took in 18", run("learn", self.work / "a.jsonl", "--work", self.work)[1])
        db = reader.connect(self.work)
        known = {r["file_id"]: json.loads(r["facts"]) for r in db.execute("SELECT * FROM known")}
        db.close()
        unread = set(known) - {i["id"] for i in items}
        self.assertTrue(unread & set(theirs))
        for i in unread:
            self.assertEqual(set(known[i]), {"project", "type"} if i in theirs else {"project", "type", "person"})


class Contents(unittest.TestCase):
    def look(self, name, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_bytes(data)
            return contents.look_inside(path, len(data), name.rpartition(".")[2])

    def test_numbers_that_open_accounts_are_hidden(self):
        _, text = self.look("a.txt", b"Card 4111 1111 1111 1111, pin: 9921, 123-45-6789, on 2014-03-12, EUR 1204.50, password is hunter2")
        self.assertEqual(text, "Card [number], pin: [hidden] [number], on 2014-03-12, EUR 1204.50, password is [hidden]")

        for said in ("Account Number: 12345678", "acct # 4432-119", "Konto-Nr. 4711 0815", "IBAN DE89 3704 0044 0532 0130 00", "Passport No. X1234567", "CPF 123.456.789-09", "Account ending in 4431", "Account No.\n7788123"):
            self.assertRegex(contents.hide(said), r"^[^\d]*\[number\]$")
        for said in ("my account in 2004-2006", "Policy 2004", "card 12/03/2004", "Account 1,204.50 due", "Member since 1998", "Invoice 2014-007 to Hotel", "the card 1200 people saw", "at 14:30 on 12 March 2004"):
            self.assertEqual(contents.hide(said), said)

    def test_a_number_before_a_remark_is_no_code(self):
        for said in ("STEP = 2500 # threads", "width: 4400 #", "loom(3100) #", "    7200, # seconds", "warp 1200 # and weft"):
            self.assertEqual(contents.hide(said), said)
        for said in ("then 48213#", "enter 4711 #", "Phone: 555-0142, 48213 #", "4711#"):
            self.assertIn("[hidden]", contents.hide(said))

    def test_codes_for_calls_and_doors_are_hidden(self):
        for said in ("Dial-in 555-0142, access code 482913#", "Access Code: 4829 131", "your PIN is 0417", "PIN 1984", "Conference ID: 482 913 77", "Meetme#: 4829131", "Meet-me line 482913", "Meeting number (access code): 2553 118 4402", "Passcode: bluebird7",
                     "The access code for the call will be 48213.", "Call us and enter 48213#", "Dial 555-0142, code 48213", "48213 is the access code", "(48213, your PIN)", "Host code:\n99120", "Zugangscode 4471",
                     "code d'acc\u00e8s : 4471", "door code 2004", "Security code: AB12-99", "https://meet.google.com/abc-defg-hij", "Leader PIN: 4471; participant PIN: 9921", "Access codes are 4471 and 5582"):
            hidden = contents.hide(said)
            self.assertIn("[hidden]", hidden)
            self.assertNotRegex(hidden.replace("555-0142", ""), r"\d|abc-|bluebird")
            self.assertEqual(contents.hide(hidden), hidden)
        for said in ("zip code 55802", "Area code 218", "The building code of 1995 changed", "Meeting No. 12 of 2004", "Meeting in 2004 with 30 people", "Teleconference on 14 May 2009 at 10:00, product code list 3",
                     "The security of 1200 homes", "Access 2003 database", "HTTP code 404", "Docket entry # 368", "the call is at 10:30 on 12 March 2004", "pine 1200"):
            self.assertEqual(contents.hide(said), said)

    def test_garbled_text_is_mended_or_kept_from_the_reader(self):
        said = "Dear Agnes, the kiln was fired twice in March and the cups cracked. "
        self.assertEqual(self.look("a.txt", ("\ufeff" + (said * 4).encode().decode("utf-16-le")).encode("utf-8"))[1], (said * 4).strip())
        self.assertEqual(contents.mended("Agn\u00c3\u00a8s"), "Agn\u00e8s")
        with self.assertRaisesRegex(ValueError, "garbled"):
            self.look("a.txt", "\ufeff".encode("utf-16-le") + bytes((i * i * 31 + i // 7) % 251 for i in range(3000)))
        for real in ("\u8fd9\u662f\u4e00\u5c01\u5173\u4e8e\u82b1\u56ed\u7684\u4fe1\u3002" * 9, "\u3053\u308c\u306f\u5ead\u306e\u624b\u7d19\u30ab\u30bf\u30ab\u30ca garden" * 5,
                     "\u042d\u0442\u043e \u043f\u0438\u0441\u044c\u043c\u043e \u043e \u0441\u0430\u0434\u0435 " * 9, said * 3):
            self.assertEqual((contents.mended(real), contents.garbled(real, True)), (real, False))
        self.assertTrue(contents.garbled("".join(chr(ord(c) - 29) if c.isalpha() else c for c in said.lower()) * 3, True))

    def test_a_file_that_holds_files_is_one_file(self):
        names = ["kiln/photo%d.jpg" % i for i in range(100)] + ["zz last.txt"]
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            for n in names:
                z.writestr(n, "x")
        marks, text = self.look("a.zip", data.getvalue())
        self.assertEqual(marks, {"holds": 101, "endings": "jpg 100, txt 1"})
        self.assertLess(len(text.splitlines()), 41)
        self.assertIn("photo9", text)
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("docProps/core.xml", "<dc:title>Kiln diary</dc:title><dc:creator>Nell Harrow</dc:creator>")
            z.writestr("word/document.xml", "<w:p>The kiln is mended.</w:p>")
        opened, first = [], zipfile.ZipFile.open
        with mock.patch.object(zipfile.ZipFile, "open", lambda z, name, *a, **k: opened.append(name) or first(z, name, *a, **k)):
            for name in ("a.zip", "a", "a.jar", "a.ZIP"):
                self.assertEqual(self.look(name, data.getvalue()), ({"holds": 2, "endings": "xml 2"}, "docProps/core.xml\nword/document.xml"), name)
            self.assertEqual(opened, [], "no file inside a zip is opened")
            self.assertEqual(self.look("a.docx", data.getvalue())[0]["title"], "Kiln diary", "a document is no such zip")
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as t:
            for n in names:
                t.addfile(tarfile.TarInfo(n))
        self.assertEqual(self.look("a.tgz", data.getvalue())[0]["holds"], 101)
        self.assertEqual(self.look("a.gz", b"\x1f\x8b broken"), ({}, ""))

    def test_a_mail_archive_says_whose_it_is(self):
        letters = "".join("From nell@harrowclay.example\nFrom: Nell <nell@harrowclay.example>\nTo: hugo@horta.example\nDate: Tue, 4 Mar %d 10:00:00 +0000\nSubject: Re: plot %d\n\nMy text\n\n" % (2004 + i // 40, i) for i in range(200))
        marks, text = self.look("a.mbox", letters.encode())
        self.assertEqual(marks["mail from"], "2004 to 2008")
        self.assertIn("nell@harrowclay.example", marks["most common addresses"])
        self.assertIn("plot 13\n", text)
        self.assertNotIn("My text", text)
        # The same as Outlook keeps it: a header, and blocks in letters of two bytes behind a fixed table.
        back = bytes(contents._OUTLOOK.index(b) for b in range(256))
        head = bytearray(b"!BDN" + bytes(560))
        head[10], head[513] = 23, 1
        kept = bytes(head) + (letters * 30).encode("utf-16-le").translate(back)
        marks, again = self.look("a.pst", kept)
        self.assertEqual((marks["program"], marks["mail from"]), ("Outlook", "2004 to 2008"))
        self.assertIn("plot ", again)
        head[513] = 2
        self.assertEqual(self.look("a.pst", bytes(head) + b"x" * 999), ({"program": "Outlook", "locked": "yes"}, ""))

    def test_older_and_odd_files(self):
        rtf = rb"{\rtf1{\fonttbl{\f0 Times New Roman;}}{\*\generator Word 9;}Dear Agn\'e8s,\par the lake \u8211 -froze.{\b  Early!}}"
        self.assertEqual(self.look("a.rtf", rtf)[1], "Dear Agn\u00e8s,\nthe lake \u2013froze. Early!")
        self.assertIn("The lake froze early this year", self.look("a.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600) + b"The lake froze early this year, and the skates turned up." + bytes(200))[1])
        self.assertEqual(self.look("a.txt", "Žofia".encode("utf-16"))[1], "Žofia")
        self.assertEqual(self.look("a.bin", b"\x00\x01\x02")[1], "")
        for bad in (b"PK\x03\x04 broken", b"%PDF-1.4 nothing", b"\xff\xd8\xffExif\0\0II*\0\xff\xff\xff\xff"):
            with contextlib.suppress(ValueError):
                self.assertEqual(self.look("a.docx", bad)[1], "")

    def test_a_pdf_font_with_its_own_codes(self):
        table = b"1 begincodespacerange <0000> <FFFF> endcodespacerange 1 beginbfchar <0001> <0054> endbfchar 1 beginbfrange <0002> <001B> <0061> endbfrange 1 beginbfchar <0020> <0020> endbfchar"
        said = "The hose is mended and the plot is free".lower()
        codes = b"".join(b"%04X" % (0x20 if c == " " else ord(c) - 95) for c in said)
        page = b"BT /F1 12 Tf ET BT 10 10 Td <" + codes + b"> Tj ET"
        parts = [b"<</Type/Pages/Kids[2 0 R]>>", b"<</Type/Page/Parent 1 0 R/Contents 3 0 R/Resources<</Font<</F1 4 0 R>>>>>>", b"<</Length %d>>stream\n" % len(page) + page + b"\nendstream",
                 b"<</Type/Font/ToUnicode 5 0 R>>", b"<</Length %d>>stream\n" % len(table) + table + b"\nendstream"]
        data = b"%PDF-1.4\n" + b"".join(b"%d 0 obj\n" % n + p + b"\nendobj\n" for n, p in enumerate(parts, 1))
        self.assertEqual(self.look("a.pdf", data)[1], said)

    def pdf(self, page):
        parts = [b"<</Type/Pages/Kids[2 0 R]>>", b"<</Type/Page/Parent 1 0 R/Contents 3 0 R/Resources<</Font<</F1 4 0 R>>>>>>",
                 b"<</Length %d>>stream\n" % len(page) + page + b"\nendstream", b"<</Type/Font/BaseFont/Helvetica>>"]
        return b"%PDF-1.4\n" + b"".join(b"%d 0 obj\n" % n + p + b"\nendobj\n" for n, p in enumerate(parts, 1))

    def test_a_pdf_that_places_every_letter_or_word_by_itself(self):
        x, letters = 60.0, []
        for c in "mend the hose before the plot dries out":
            letters += [b"BT /F1 10 Tf %.2f 700 Td (%s) Tj ET" % (x, c.encode())] if c != " " else []
            x += contents._wide(c) * 10
        self.assertEqual(self.look("a.pdf", self.pdf(b"\n".join(letters)))[1], "mend the hose before the plot dries out")
        words = b"BT /F1 10 Tf 1 0 0 1 60 700 Tm (Dear) Tj 1 0 0 1 86 700 Tm (Agnes) Tj 1 0 0 1 60 680 Tm [(The la) 20 (ke) -400 (froze)] TJ ET"
        self.assertEqual(self.look("a.pdf", self.pdf(words))[1], "Dear Agnes\nThe lake froze")

    def test_a_pdf_that_runs_in_a_circle_ends(self):
        self.assertEqual(self.look("a.pdf", self.pdf(b"").replace(b"/Contents 3 0 R", b"/Kids[1 0 R 2 0 R]"))[1], "")

    def test_an_old_presentation_tells_its_slides(self):
        def atom(kind, data):
            return b"\x00\x00" + kind + b"\x0f" + len(data).to_bytes(4, "little") + data
        file = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600) + b"<?xpacket begin rdf:RDF of a picture that nobody needs here at all ?>"
                + atom(b"\xa0", "Plans for the kiln".encode("utf-16-le")) + atom(b"\xa8", b"Two shelves\rOne new door"))
        self.assertEqual(self.look("a.ppt", file)[1], "Plans for the kiln\nTwo shelves\nOne new door")

    def test_a_maker_is_named_once(self):
        with tempfile.TemporaryDirectory() as folder:
            for camera, said in ((("Canon", "Canon EOS 5D"), "Canon EOS 5D"), (("NIKON CORPORATION", "NIKON D70"), "NIKON D70"), (("Apple", "iPhone 5"), "Apple iPhone 5")):
                path = Path(folder) / "a.jpg"
                invented.jpg(path, datetime.date(2009, 5, 2), (57.41, -6.19), camera)
                self.assertEqual(contents.look_inside(path, path.stat().st_size, "jpg")[0]["camera"], said)

    def compound(self, files):
        """An Office file before 2007, as small as it gets: a table, a listing, and each file inside in sectors of its own."""
        table, listing, body, at = [0xFFFFFFFD, 0xFFFFFFFE], b"", b"", 2
        for name, data in {"Root Entry": b"", **files}.items():
            count = -(-len(data) // 512)
            entry = name.encode("utf-16-le").ljust(64, b"\0") + struct.pack("<HBB", len(name) * 2 + 2, 2 if data else 5, 1) + bytes(48)
            listing += entry + struct.pack("<III", at if data else 0xFFFFFFFE, len(data), 0)
            table += [at + k + 1 for k in range(count - 1)] + [0xFFFFFFFE] * bool(count)
            body, at = body + data.ljust(count * 512, b"\0"), at + count
        head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(16) + struct.pack("<HHHHH", 62, 3, 0xFFFE, 9, 6) + bytes(10) + struct.pack("<III", 1, 1, 0)
        head += struct.pack("<IIIII", 0, 0xFFFFFFFE, 0, 0xFFFFFFFE, 0) + struct.pack("<109I", 0, *[0xFFFFFFFF] * 108)
        return head + struct.pack("<128I", *table, *[0xFFFFFFFF] * (128 - len(table))) + listing.ljust(512, b"\0") + body

    def test_an_office_file_is_read_like_the_small_disk_it_is(self):
        text = "The kiln was fired twice in March,\rand the cups cracked."
        document = (b"\xec\xa5" + bytes(22) + struct.pack("<II", 600, 600 + 2 * len(text))).ljust(600, b"\0") + text.encode("utf-16-le")
        title = b"Kiln notes\0"
        about = bytes(28) + contents.older.SUMMARY + struct.pack("<I", 48) + struct.pack("<IIIIII", 100, 1, 2, 16, 30, len(title)) + title
        marks, said = self.look("a.doc", self.compound({"Pictures": b"This is a comment that lies in a picture and says nothing." * 30, "\x05SummaryInformation": about, "WordDocument": document}))
        self.assertEqual((marks, said), ({"title": "Kiln notes"}, text.replace("\r", "\n")))

    def test_a_word_document_in_pieces_of_two_kinds(self):
        wide, narrow = "The kiln \u2013 ", "was fired twice in March."
        document = bytearray(1200)
        document[:4], document[10:12] = b"\xec\xa5\xc1\x00", b"\x00\x02"
        struct.pack_into("<II", document, 24, 600, 1200)
        struct.pack_into("<I", document, 0x4C, len(wide + narrow))
        document[700:700 + 2 * len(wide)] = wide.encode("utf-16-le")
        document[900:900 + len(narrow)] = narrow.encode()
        places = struct.pack("<III", 0, len(wide), len(wide + narrow) + 9) + struct.pack("<HIH", 0, 700, 0) + struct.pack("<HIH", 0, 900 * 2 | 0x40000000, 0)
        listing = b"\x01\x02\0ab" + b"\x02" + struct.pack("<I", len(places)) + places
        struct.pack_into("<II", document, 0x1A2, 40, len(listing))
        self.assertEqual(self.look("a.doc", self.compound({"WordDocument": bytes(document), "1Table": bytes(40) + listing}))[1], wide + narrow)

    def test_the_cells_of_an_old_sheet(self):
        record = lambda kind, data: struct.pack("<HH", kind, len(data)) + data  # noqa: E731
        name = struct.pack("<IHBB", 0, 0, 6, 0) + b"Glazes"
        texts = struct.pack("<II", 3, 3) + b"\x04\0\0Blue" + b"\x05\0\x08\x01\0Ce" + b"lad"        # the last is cut by the end of the record
        book = record(0x85, name) + record(0xFC, texts[:-3]) + record(0x3C, b"\0lad" + bytes(4) + b"\x02\0\x01" + "\u017do".encode("utf-16-le"))
        self.assertEqual(self.look("a.xls", self.compound({"Workbook": book})), ({"sheets": "Glazes"}, "Blue\nCelad\n\u017do"))

    def test_what_stands_inside_the_tags(self):
        self.assertEqual(self.look("a.xml", b'<?xml version="1.0"?><kiln xmlns="http://x.example/a"><firing name="Second &amp; last" cone="6"/><n><![CDATA[Cups > plates]]></n></kiln>')[1],
                         "Cups > plates\nSecond & last")

    def test_a_picture_that_keeps_its_details_at_the_end(self):
        far = 300 * 1024
        data = b"II*\0" + struct.pack("<I", far) + bytes(far - 8) + struct.pack("<HHHII", 1, 0x0110, 2, 9, far + 18) + bytes(4) + b"Kilnscan\0"
        self.assertEqual(self.look("a.tif", data), ({"camera": "Kilnscan"}, ""))
        self.assertEqual(self.look("a.tif", data[:5000]), ({}, ""))

    def test_what_cannot_be_read_is_said_plainly(self):
        with self.assertRaisesRegex(ValueError, "older Visio"):
            self.look("a.vsd", self.compound({"VisioDocument": b"Kiln and shelf and some more words that are packed" * 90}))
        noise = bytes((i * i * 31 + i // 7) % 251 for i in range(3000))
        self.assertEqual(self.look("noname", b"\xff\xfb\x90\x64" + noise), ({}, ""))
        tag = b"TIT2" + (31).to_bytes(4, "big") + b"\0\0" + b"\0" + b"\x81\x8d\xa4\xb1\xac" * 6
        self.assertEqual(self.look("a.mp3", b"ID3\x03\0\0\0\0\x01\0" + b"TPE1\0\0\0\x05\0\0\0Nell" + tag + bytes(200))[0], {"author": "Nell"})
        resx = b"<?xml version='1.0'?><root><!-- how to use this --><xsd:schema id='root'><xsd:element name='metadata schema'/></xsd:schema><resheader name='reader'><value>System.Resources</value></resheader>"
        resx += b"<data name='Title'><value>Kiln timer</value></data><data name='Icon'><value>" + b"QUJD" * 90 + b"</value></data></root>"
        self.assertIn("Kiln timer", self.look("a.resx", resx)[1])
        for word in ("schema", "System", "QUJD", "how to use"):
            self.assertNotIn(word, self.look("a.resx", resx)[1])

    def test_wordperfect(self):
        five = (b"\xffWPC" + struct.pack("<I", 100) + b"\x01\x0a\0\0\0\0").ljust(100, b"\0")
        five += b"Dear Agnes,\nthe \xc3\x0c\xc3kiln\xc4\x0c\xc4 is mended\rand dry.\xd1\x01\x0a\0printer\x01\x01\xd1\nLove, Nell"
        six = (b"\xffWPC" + struct.pack("<I", 100) + b"\x01\x0a\x02\0\0\0").ljust(100, b"\0")
        six += b"Dear\x80Agnes,\xccthe\x80\xf2\x0c\xf2kiln\x80is\x80mended\xcfand\x80dry.\xd4\x1a\x0e\0printer\x0e\0\xd4\xccLove,\x80Nell"
        for data in (five, six):
            self.assertEqual(self.look("a.wpd", data)[1], "Dear Agnes,\nthe kiln is mended and dry.\nLove, Nell")

    def zipped(self, name, files):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            for n, inside in files.items():
                z.writestr(n, inside)
        return self.look(name, data.getvalue())[1]

    def test_pages_and_visio(self):
        self.assertEqual(self.zipped("a.pages", {"index.xml": "<sl:document><sf:style>Helvetica</sf:style><sf:p>The kiln is mended.</sf:p></sl:document>"}), "The kiln is mended.")
        self.assertEqual(self.zipped("a.vsdx", {"visio/pages/page1.xml": "<Shape><Cell V='1'/><Text><cp IX='0'/>Clay store</Text></Shape><Shape><Text>Kiln &amp; shelf</Text></Shape>"}), "Clay store\nKiln & shelf")
        start = b"\x08\x01The kiln is mended. "
        packed = bytes([len(start) + 19, (len(start) - 1) << 2]) + start + bytes([18 << 2 | 2, 20, 0])         # the last three bytes say: the same 19 letters again
        said = self.zipped("a.pages", {"Index/Document.iwa": b"\0" + len(packed).to_bytes(3, "little") + packed, "preview.jpg": b"x"})
        self.assertEqual(said, "The kiln is mended. The kiln is mended.")

    def test_a_pdf_that_names_its_letters_or_lies_on_its_side(self):
        said = "mend the hose before the plot dries out"
        for turn, step in (("1 0 0 1", (1, 0)), ("0 1 -1 0", (0, 1)), ("-1 0 0 -1", (-1, 0)), ("0 -1 1 0", (0, -1))):
            x, page = 0.0, []
            for c in said:
                page += [b"BT /F1 10 Tf %s %.2f %.2f Tm (%s) Tj ET" % (turn.encode(), 400 + x * step[0], 400 + x * step[1], c.encode())] if c != " " else []
                x += contents._wide(c) * 10
            self.assertEqual(self.look("a.pdf", self.pdf(b"\n".join(page)))[1], said)
        names = sorted(set(said))
        font = b"/Encoding<</Type/Encoding/Differences[1 " + b"".join(b"/" + (b"space" if c == " " else c.encode()) for c in names) + b"]>>"
        page = b"BT /F1 10 Tf 10 10 Td <" + b"".join(b"%02X" % (names.index(c) + 1) for c in said) + b"> Tj ET"
        self.assertEqual(self.look("a.pdf", self.pdf(page).replace(b"/BaseFont/Helvetica", b"/BaseFont/Helvetica" + font))[1], said)

    def test_plain_text_under_an_unknown_ending(self):
        self.assertIn("plot, sales", self.look("a.pro", b"pro kiln\n  ; monthly temperatures\n  plot, sales\nend\n")[1])
        self.assertEqual(self.look("a.pro", bytes(range(256)))[1], "")

    def test_a_large_file_is_read_only_in_part(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.txt"
            path.write_bytes(b"word " * 2_000_000)
            with contents.Limited(path, 10_000_000) as file:
                with self.assertRaises(ValueError):
                    file.read()
            self.assertEqual(len(contents.look_inside(path, 10_000_000, "txt")[1]), contents.TEXT)


if __name__ == "__main__":
    unittest.main()

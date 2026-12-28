"""Records about patients and other people stay closed until the person decides. All names are invented."""
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from organize_me import inventory, records  # noqa: E402
from organize_me.facets import facts  # noqa: E402
from test_reader import run  # noqa: E402


class Signs(unittest.TestCase):
    def test_what_looks_like_a_record(self):
        for kind, some in {
            records.HEALTH: ["Marlow, Piet 1234567 CT chest\n8 mm nodule, again in 6 months", "PATIENT NAME: Osk Hale\nEXAM: CT head", "MRN: [number]", "54 yo F s/p fall. MR knee shows a tear", "Findings: a small effusion.\nImpression: Effusion.",
                             "Name,MRN,DOB\nHale,123,1/2/60", "Unit # 123-45-67 Lind, Teodora. CXR: clear", "PatientName=LIND^TEODORA", "78M with chest pain, CTA chest negative", "HPI: here for a cough. PMH: asthma.",
                             "I saw your patient Piet Marlow, born on 3 May 1950, whose chest x-ray is normal.", "Patientenname: Lind\nBefund: o.B."],
            records.SCHOOL: ["Student name: Ada Lind\nGrade: B\nAbsences: 3"], records.CLIENT: ["Client: Bram Oster\nSession notes, intake on Monday"], records.WORK: ["Employee name: Osk Hale\nSalary: 20,000", "Employee name\tSalary\nOsk Hale\t20\nAda Lind\t30\nPiet Marlow\t20"],
            None: ["We saw patient fishermen at dawn", "The findings of the survey: more rain", "Piet Marlow, 54, won the race", "Letter to the client about the kiln", "Patient name: ________\nDate of birth: ________",
                   "History: founded in 1820\nTechnique: oil on canvas", "Lindqvist, Anna 1234567 ordered tiles", "The student name badges are ready", "Invoice 2011/7\nClient ID: 4417\nBenefits included, amount due 40",
                   "Dear Osk Hale,\nCandidate name: Osk Hale\nWe are pleased to offer you a place. Salary: 20,000", "Admission ticket\nCandidate name: Ada Lind\nDate of birth: 1 May 1960",
                   "Employee name\tHourly rate\tHours\n\t0\t0", "import loom\ndef test():\n    patient_id = 7\n    assert patient_name == 'x'\n    return mrn"]}.items():
            for text in some:
                self.assertEqual(records.tells("a.txt", {}, text), kind, text)
        self.assertEqual(records.tells("patient list 2004.xls", {}, "x"), records.HEALTH)


class Steps(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.top, self.work = Path(place.name) / "desk", Path(place.name) / "work"
        for n in range(12):
            self.write("job/notes/%c%d.txt" % (97 + n, n), "Quillmark, Osk 12345%02d CT chest\nThere is a nodule of %d mm, seen before. Look at it again after the winter has passed." % (n, n))
            self.write("letters/%c%d.txt" % (97 + n, n), "Dear Ada, the pear tree has %d pears this year, and the children picked most of them on Sunday." % n + " It rained." * n)
        for n in range(6):
            self.write("clinic/case %c/%c.txt" % (97 + n, 97 + n), "Patient name: Tavrel Lind\nExam: MR knee, number %d of this week, which shows an old tear and nothing new." % n)
        self.write("job/notes/zz.txt", "Brostow has the same thing as before, and he comes back next week to talk about it with us.")
        self.write("papers/mine.txt", "Patient name: Nell Hendrova\nDate of birth: 1 May 1960\nThe blood pressure is fine and the knee is better.")
        self.go("run", self.top, "--pause", "none", "--timezone", "UTC")

    def write(self, name, text):
        path = self.top / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")

    def go(self, *args):
        code, out = run(*args, "--work", self.work)
        self.assertEqual(code, 0, out)
        return out

    def ids(self):
        with closing(inventory.connect(self.work)) as db:
            return {r["path"]: r["id"] for r in db.execute("SELECT id, path FROM inventory")}

    def nowhere(self, *names):
        for path in self.work.rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                for name in names:
                    self.assertNotIn(name.encode(), data, path)

    def test_nothing_of_them_is_kept_until_the_person_says_so(self):
        said = self.go("describe", "--count", "100")
        self.assertIn("look like records about patients", said)
        self.assertIn('"job/notes". Many were found there', said)
        self.assertIn('"clinic". Many were found there', said)
        self.assertIn('1 in "papers"', said)
        self.go("describe", "--claude", "100")
        self.go("sort")
        self.go("maps")
        self.nowhere("Quillmark", "Tavrel", "Hendrova", "Brostow")
        self.assertIn("pear tree", (self.work / "to-read.txt").read_text("utf-8"))
        ids, known = self.ids(), facts.load(self.work)
        self.assertEqual({f: v[0] for f, v in known[ids["papers/mine.txt"]].items()}, {"type": "health record"})
        self.assertNotIn("look like records", self.go("describe", "--count", "100"), "told once")

        self.go("allow", "papers", "--who", "claude")
        self.go("describe", "--count", "100")
        self.nowhere("Hendrova")
        self.go("allow", "papers", "--who", "claude", "--records")
        self.go("allow", "clinic", "--who", "computer", "--records")
        self.go("describe", "--count", "100")
        self.go("describe", "--claude", "100")
        packet = (self.work / "to-read.txt").read_text("utf-8")
        self.assertIn("Hendrova", packet)
        self.assertNotIn("Tavrel", packet, "for this computer alone")
        self.nowhere("Quillmark", "Brostow")

    def test_every_way_to_read(self):
        self.go("next", "30", "--worth", "0")
        self.nowhere("Quillmark", "Tavrel", "Hendrova")

    def test_what_was_kept_before_is_looked_through(self):
        self.go("describe", "--count", "100")
        ids = self.ids()
        one, two = ids["letters/a0.txt"], ids["letters/b1.txt"]
        with closing(sqlite3.connect(self.work / "files.readings.sqlite")) as db:
            db.execute("UPDATE outlines SET text = 'MRN: 1234567 Quillmark' WHERE file_id = ?", (one,))
            db.execute("INSERT INTO readings (file_id, facts, reader, at) VALUES (?, ?, 'claude', 0)", (two, json.dumps({"home": "here", "type": "radiology report", "title": "CT of Osk Quillmark"})))
            db.execute("PRAGMA user_version = 0")
            db.commit()
        self.go("describe", "--claude", "100")
        self.nowhere("Quillmark")

    def test_facts_from_before_give_way_to_the_record(self):
        """A file that has facts from its neighbors, and is found to be a record while the same run goes on."""
        self.go("describe", "--count", "100")
        ids = self.ids()
        late = ids["letters/l11.txt"]
        with closing(sqlite3.connect(self.work / "files.readings.sqlite")) as db:
            db.execute("DELETE FROM outlines WHERE file_id = ?", (late,))
            db.executemany("INSERT OR REPLACE INTO readings (file_id, facts, reader, at) VALUES (?, ?, 'claude', 0)",
                           [(ids["letters/%c%d.txt" % (97 + n, n)], json.dumps({"home": "here", "type": "letter", "title": "Letter %d" % n, "person": "Ada", "project": "Pear tree"})) for n in range(9)])
            db.commit()
        self.go("share")
        self.assertIn("project", facts.load(self.work)[late])
        self.write("letters/l11.txt", "MRN: 1234567 Quillmark. " + "x" * ((self.top / "letters/l11.txt").stat().st_size - 24))
        self.assertIn("look like records", self.go("describe", "--count", "100"))
        self.assertEqual({f: v[0] for f, v in facts.load(self.work)[late].items()}, {"type": "health record"})
        self.go("maps")
        self.nowhere("1234567")

    def test_what_version_1_closed_wrongly_is_judged_again(self):
        self.go("describe", "--count", "100")
        ids = self.ids()
        with closing(sqlite3.connect(self.work / inventory.FILE_NAME)) as db:
            db.execute("UPDATE files SET secret = 'client record' WHERE id = ?", (ids["letters/a0.txt"],))
            db.commit()
        with closing(sqlite3.connect(self.work / "files.readings.sqlite")) as db:
            db.execute("DELETE FROM outlines WHERE file_id = ?", (ids["letters/a0.txt"],))
            db.execute("PRAGMA user_version = 1")
            db.commit()
        self.go("describe", "--count", "100")
        known = facts.load(self.work)
        self.assertNotIn("record", str(known.get(ids["letters/a0.txt"])))
        self.assertEqual(known[ids["papers/mine.txt"]]["type"][0], "health record")

    def test_what_only_the_reader_sees(self):
        self.go("describe", "--count", "100")
        self.go("describe", "--claude", "100")
        i = self.ids()["letters/c2.txt"]
        (self.top.parent / "said.jsonl").write_text(json.dumps({"id": i, "home": "here", "type": "medical record", "title": "Medical record", "description": "The pear tree of Ada."}) + "\n", "utf-8")
        self.assertIn("look like records about patients", self.go("learn", self.top.parent / "said.jsonl"))
        self.assertEqual(set(facts.load(self.work)[i]), {"type"})


if __name__ == "__main__":
    unittest.main()

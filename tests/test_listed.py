"""Plain lists, and how they get on the maps."""
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tidy  # noqa: E402,F401
from test_aside import quietly  # noqa: E402
from organize_me import drives, inventory, listed, scan  # noqa: E402
from organize_me.work import Refused  # noqa: E402

HEAD = {"format": "organize-me list", "version": 1, "id": "abc", "computer": "Ada's laptop", "system": "linux", "made": 1700000000, "jumps": [[0, 3600]]}


def lines(*middle, head=HEAD, files=None):
    count = sum("file" in m for m in middle) if files is None else files
    return [json.dumps(x) + "\n" for x in (head, *middle, {"end": True, "files": count})]


TOP = [{"source": 1, "path": "/", "name": "Disk", "kind": "drive", "disk": "disk-1", "room": {"pool": "1", "fs": "ext4", "total": 10 ** 9, "free": 10 ** 8, "block": 4096}},
       {"dir": 1, "in": 0, "name": "", "source": 1}]


def packed(folder, content, name="list-of-Ada.zip"):
    path = Path(folder) / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("files.jsonl", "".join(content))
    return path


class PlainList(unittest.TestCase):
    def setUp(self):
        self.at = Path(tempfile.mkdtemp())

    def built(self, content):
        listed.build(self.at / "built", content)
        db = inventory.connect(self.at / "built")
        self.addCleanup(db.close)
        return db

    def test_names_mean_what_they_mean_in_a_scan(self):
        db = self.built(lines(*TOP, {"dir": 2, "in": 1, "name": ".ssh", "source": 1}, {"file": "id_rsa", "in": 2, "size": 5}, {"dir": 3, "in": 1, "name": "Trip.photoslibrary", "source": 1},
                              {"dir": 4, "in": 3, "name": "originals", "source": 1}, {"file": "a.heic", "in": 4, "size": 5000, "modified": 1.6e9, "cloud": 1},
                              {"file": "notes.kdbx", "in": 1, "size": 7}, {"dir": 5, "in": 1, "name": "nas", "source": 1, "state": "skipped", "why": "other drive"},
                              {"dir": 6, "in": 1, "name": "shut", "source": 1}, {"failed": 6, "why": "permission denied"}))
        rows = {r["path"]: r for r in db.execute("SELECT * FROM inventory")}
        self.assertEqual(rows[".ssh/id_rsa"]["secret"], "key")
        self.assertEqual(rows["notes.kdbx"]["secret"], "password store")
        self.assertEqual((rows["Trip.photoslibrary/originals/a.heic"]["bundle"], rows["Trip.photoslibrary/originals/a.heic"]["bundle_kind"]), ("Trip.photoslibrary", "photo"))
        self.assertEqual({r["name"]: (r["state"], r["why"]) for r in db.execute("SELECT * FROM dirs WHERE state != 'done'")}, {"nas": ("skipped", drives.OTHER), "shut": ("failed", "permission denied")})
        room = db.execute("SELECT * FROM room").fetchone()
        self.assertEqual((room["listed"], room["taken"], room["pool"]), (12, 8 * 4096, "disk-1, 1"))        # two files and six folders; the one in the cloud takes nothing
        self.assertEqual(json.loads(db.execute("SELECT jumps FROM clocks").fetchone()[0]), [[0, 3600]])

    def test_a_list_that_is_not_whole_or_not_ours_is_refused(self):
        file = {"file": "a.txt", "in": 1}
        for bad in (lines(*TOP, file)[:-1], lines(*TOP, file, files=2), ["{}\n"], [], lines(head=dict(HEAD, version=9)), lines(*TOP, {"file": "a", "in": 77}), lines(*TOP, {"file": 5, "in": 1}),
                    ["not json\n"], ["[]\n"], lines(*TOP, {"what": 1})):
            with self.assertRaises(Refused):
                listed.build(self.at / "bad", bad)

    def test_a_name_cannot_lead_out_of_its_folder(self):
        db = self.built(lines(*TOP, {"dir": 2, "in": 1, "name": "../../etc", "source": 1}, {"file": "a/b", "in": 2}))
        self.assertEqual([r[0] for r in db.execute("SELECT path FROM inventory")], [".._.._etc/a_b"])

    def join(self, *args):
        code, said = quietly("join", *args, "--work", self.at / "work")
        self.assertEqual(code, 0, said)
        return said

    def rows(self):
        db = inventory.connect(self.at / "work")
        try:
            return sorted((r["computer"], r["path"], r["cloud"]) for r in db.execute("SELECT * FROM inventory"))
        finally:
            db.close()

    def test_a_newer_list_takes_the_place_of_the_older_and_an_older_changes_nothing(self):
        old, new = packed(self.at, lines(*TOP, {"file": "a.txt", "in": 1, "size": 1})), packed(self.at, lines(*TOP, {"file": "b.txt", "in": 1, "size": 1}, head=dict(HEAD, made=1700009999)), "list-of-B.zip")
        self.assertIn("Joined Ada's laptop: 1 files", self.join(old))
        self.assertEqual(self.rows(), [("Ada's laptop", "a.txt", 2)])       # never opened here
        self.join(new)
        self.assertEqual(self.rows(), [("Ada's laptop", "b.txt", 2)])
        self.assertIn("a newer list", self.join(self.at))                   # the whole folder, both lists
        self.assertEqual(self.rows(), [("Ada's laptop", "b.txt", 2)])

    def test_google_drive_is_noted_once(self):
        path = packed(self.at, lines(*TOP, {"file": "a.txt", "in": 1}, head=dict(HEAD, also=["Google Drive", "Another"])))
        self.assertIn("also wants Google Drive", self.join(path))
        self.assertNotIn("also wants", self.join(path))
        said = quietly("covered", "--work", self.at / "work")[1]
        self.assertIn("Not covered yet: Google Drive", said)
        self.assertNotIn("Another", said)

    def test_a_linked_folder_of_this_computer_counts_once(self):
        home, top = self.at / "home", self.at / "disk"
        for name in ("Pictures/a.jpg", "Letters/b.txt"):
            (top / name).parent.mkdir(parents=True)
            (top / name).write_text(name)
        (home / listed.FOLDER).mkdir(parents=True)
        (home / listed.FOLDER / listed.THIS).write_text(json.dumps({"id": "abc", "computer": "Ada's laptop"}))
        source = dict(TOP[0], path=str(top))
        content = lines(source, TOP[1], {"dir": 2, "in": 1, "name": "Pictures", "source": 1}, {"file": "a.jpg", "in": 2, "size": 14}, {"dir": 3, "in": 1, "name": "Letters", "source": 1}, {"file": "b.txt", "in": 3, "size": 13})
        list_ = packed(self.at, content)
        want = [("Ada's laptop", "Letters/b.txt", 2), ("Ada's laptop", "a.jpg", 0)]
        with mock.patch.object(listed.Path, "home", lambda: home):
            for first in ("list", "folder"):
                with self.subTest(first=first):
                    shutil.rmtree(self.at / "work", ignore_errors=True)
                    if first == "list":
                        self.join(list_)
                    quietly("run", top / "Pictures", "--work", self.at / "work", "--names-only", "--pause", "none", *([] if first == "list" else ["--computer", "Ada's laptop"]))
                    if first == "folder":
                        self.join(list_)
                    self.assertEqual(self.rows(), want)
                    db = inventory.connect(self.at / "work")
                    self.assertEqual(db.execute("SELECT why FROM dirs WHERE name = 'Pictures' AND parent_id IS NOT NULL").fetchone()[0], drives.OWN)
                    self.assertEqual(db.execute("SELECT m.listed FROM room m JOIN joined j ON j.root_id = m.root_id").fetchone()[0], 13)
                    db.close()


if __name__ == "__main__":
    unittest.main()

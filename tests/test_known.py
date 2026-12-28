"""The public list of published files: its format, the download, the gates, and what a match may and may not change."""
import base64
import hashlib
import json
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import Facets, computers, labels, marks, quietly  # noqa: E402
from organize_me import inventory, known  # noqa: E402

# Made with DCSO's own library from the SHA-1 fingerprints of "one", "two" and "three".
REFERENCE = "AQAAAAAAAAAEAAAAAAAAAC1DHOviNho/DgAAAAAAAABMAAAAAAAAAAMAAAAAAAAAoqiAqoiiiooqCAAAAAAAAA=="
sha1 = lambda text: hashlib.sha1(text.encode()).hexdigest().upper()  # noqa: E731


class TheList(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)

    def test_it_reads_the_format_of_the_public_list(self):
        (self.home / "a").write_bytes(base64.b64decode(REFERENCE))
        found = known.Published(self.home / "a")
        self.assertEqual([sha1(x) in found for x in ("one", "two", "three", "four", "five")], [True] * 3 + [False] * 2)
        found.close()
        known.write_list(self.home / "b", [sha1(str(n)) for n in range(500)])
        found = known.Published(self.home / "b")
        self.assertTrue(all(sha1(str(n)) in found for n in range(500)))
        self.assertLess(sum(sha1(str(n)) in found for n in range(500, 5500)), 10)
        found.close()

    def test_a_damaged_list_is_refused(self):
        whole = base64.b64decode(REFERENCE)
        for bad in (b"", whole[:60], b"<html>" * 30, whole[:48] + b"\xff" * 16):       # the last one says yes to everything
            (self.home / "a").write_bytes(bad)
            with self.assertRaises(ValueError):
                known.Published(self.home / "a")

    def test_a_broken_download_goes_on_where_it_stopped(self):
        known.write_list(self.home / "list", [sha1(str(n)) for n in range(2000)])
        data, asked = (self.home / "list").read_bytes(), []

        class Server(BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(dict(self.headers))
                start = int(self.headers["Range"][6:-1]) if self.headers.get("If-Range") == '"v1"' else 0
                self.send_response(206 if start else 200)
                self.send_header("ETag", '"v1"')
                self.send_header("Content-Length", str(len(data) - start))
                self.end_headers()
                self.wfile.write(data[start:] if start else data[:1500])

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        (self.home / "drive").mkdir()
        (self.home / "drive" / "a.txt").write_text("a")
        get = ("known", "get", "http://127.0.0.1:%d/list" % server.server_port, "--work", self.home / "work")
        quietly("run", self.home / "drive", "--work", self.home / "work", "--pause", "none")
        self.assertEqual(quietly(*get, "--max-gb", "0.000001")[0], 1)
        code, out = quietly(*get, "--max-gb", "5")
        self.assertEqual(code, 1, out)
        self.assertFalse((self.home / "work" / known.FILE_NAME).exists())
        self.assertIn("not here yet", quietly("known", "--work", self.home / "work")[1])
        code, out = quietly(*get)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.home / "work" / known.FILE_NAME).read_bytes(), data)
        self.assertEqual(asked[-1]["Range"], "bytes=1500-")
        self.assertFalse(any("organize-me" != a["User-Agent"] for a in asked))


class Desks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        computers.make(cls.home / "desks")
        cls.published = cls.home / "desks-published.bloom"
        computers.make_list(cls.home / "desks", cls.published)
        cls.first = cls.home / "first"
        for command in (("run", *sorted((cls.home / "desks").iterdir()), "--pause", "none"), ("answer", cls.home / "desks-answers.jsonl"), ("known", "get", cls.published.as_uri())):
            code, out = quietly(*command, "--work", cls.first)
            assert code == 0, out
        cls.truth = computers.truth()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def setUp(self):
        self.work = self.home / "work"
        shutil.copytree(self.first, self.work)
        self.addCleanup(shutil.rmtree, self.work)

    def ask(self, sql, *values):
        db = inventory.connect(self.work)
        try:
            return [tuple(r) for r in db.execute(sql, values)]
        finally:
            db.close()

    def answers(self):
        return {(r, p): (a, rule) for r, p, a, rule in self.ask("SELECT root, path, answer, rule FROM inventory")}

    def test_a_few_readings_settle_whole_folders_and_change_nothing_personal(self):
        before = self.answers()
        code, out = quietly("known", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("The gate is reached", out)
        after = self.answers()
        read, = self.ask("SELECT COUNT(*), SUM(listed) FROM proofs")
        self.assertLess(read[0], 250)                                           # of 18,000 files
        disc = {k: v for k, v in after.items() if "/Old disc/" in k[1]}
        self.assertEqual({v[0] for k, v in before.items() if k in disc}, {"unsure"})
        self.assertEqual(({v[0] for v in disc.values()}, {v[1] for v in disc.values()}), ({"theirs"}, {"listed", "backed"}))
        changed = {k for k in after if after[k][0] != before[k][0]}
        self.assertEqual({self.truth[k] for k in changed}, {"theirs"})
        self.assertEqual({after[k][1] for k in after if k[1].endswith("Welcome/IMG_0001.JPG")} - {"listed", "listed copy"}, set())
        # Again: nothing more to read, and the same answers.
        self.assertIn("Read 0 files", quietly("known", "--work", self.work)[1])
        self.assertEqual(self.answers(), after)

    def test_a_look_inside_finds_photos_among_saved_pictures(self):
        quietly("known", "--work", self.work)
        signs = self.ask("SELECT i.path, p.sign FROM proofs p JOIN inventory i ON i.id = p.file_id WHERE i.path LIKE '%From the web%'")
        self.assertGreaterEqual(len(signs), 20)
        self.assertTrue(any(s == "camera" for _, s in signs))
        for path, sign in signs:
            self.assertEqual(sign == "camera", "for the wall" in path)
        found = labels.label_inventory(self.work, Facets({"facets": []}))
        self.assertIn("the details that a camera writes", found.aside.doubtful[0]["says"])
        judged = next(g for g in found.aside.groups if g["name"] == "Folders that Claude judged")
        self.assertGreater(judged["checked"][2], 0)

    def test_it_stops_at_the_count_and_goes_on_later(self):
        quietly("known", "--work", self.work, "--count", "5")
        self.assertEqual(self.ask("SELECT COUNT(*) FROM proofs"), [(5,)])
        quietly("known", "--work", self.work)
        some = self.ask("SELECT file_id, sha1 FROM proofs ORDER BY 1")
        shutil.rmtree(self.work)
        shutil.copytree(self.first, self.work)
        quietly("known", "--work", self.work)
        self.assertGreaterEqual(len(some), len(self.ask("SELECT file_id, sha1 FROM proofs")) - 5)

    def test_closed_folders_stay_closed(self):
        code, out = quietly("allow", "Users", "--who", "nobody", "--work", self.work)
        self.assertEqual(code, 0, out)
        quietly("known", "--work", self.work)
        self.assertEqual(self.ask("SELECT i.path FROM proofs p JOIN inventory i ON i.id = p.file_id WHERE i.path LIKE 'Users/%'"), [])

    def test_the_persons_word_stands_over_the_list(self):
        root, = self.ask("SELECT id FROM roots WHERE path LIKE '%OLD TOWER'")
        db = inventory.connect(self.work, write=True)
        marks.save(db, json.dumps({"format": marks.FORMAT, "inventory": marks.identity(db), "marks": [
            {"root": root[0], "folder": "Program Files/PhotoBench/Welcome", "rule": "system", "answer": "mine"},
            {"root": root[0], "folder": "Users/family/Old disc", "deep": True, "rule": "backed", "answer": "mine"}]}))
        db.commit()
        db.close()
        quietly("known", "--work", self.work)
        after = self.answers()
        self.assertEqual({v for k, v in after.items() if k[1].endswith("Welcome/IMG_0001.JPG")}, {("mine", "person")})       # its copies too
        self.assertEqual({v for k, v in after.items() if "/Old disc/" in k[1]}, {("mine", "person"), ("theirs", "listed")})


if __name__ == "__main__":
    unittest.main()

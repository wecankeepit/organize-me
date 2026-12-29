"""The scanner, the comparer and the sorter, on invented files. Every rule for slow drives has a test here."""
import contextlib
import csv
import io
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import make  # noqa: E402
from sparse import sparse  # noqa: E402
from organize_me import __main__ as program, inventory, read, scan, sorter, work  # noqa: E402

OPENED = []
WATCH = [None]


def _audit(event, args):
    if event == "open" and WATCH[0] and isinstance(args[0], (str, bytes)) and os.fsdecode(args[0]).startswith(WATCH[0]):
        OPENED.append((os.fsdecode(args[0]), args[1], args[2]))


sys.addaudithook(_audit)


@contextlib.contextmanager
def opened_in(folder):
    del OPENED[:]
    WATCH[0] = str(folder)
    try:
        yield OPENED
    finally:
        WATCH[0] = None


def quiet(*_):
    pass


def snapshot(folder):
    found = {}
    for path, dirs, names in os.walk(folder):
        for name in dirs + names + [""]:
            info = os.lstat(os.path.join(path, name))
            found[os.path.join(path, name)] = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_mode)
    return found


COLUMNS = "path, ext, kind, size, modified, secret, cloud, sidecar, bundle, bundle_kind"


def listed(where):
    db = inventory.connect(where)
    rows = sorted(tuple(r) for r in db.execute("SELECT %s FROM inventory" % COLUMNS))
    db.close()
    return rows


class Life(unittest.TestCase):
    """One invented drive, made once. No test may change it."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.drive = Path(cls.temp.name).resolve() / "OLD DRIVE"
        make.make_files(cls.drive)
        cls.before = snapshot(cls.drive)

    @classmethod
    def tearDownClass(cls):
        unchanged = snapshot(cls.drive) == cls.before
        cls.temp.cleanup()
        assert unchanged, "something in the scanned folder changed"

    def setUp(self):
        self.work_temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.work_temp.cleanup)
        self.work = Path(self.work_temp.name) / "work"

    def scan_all(self, where=None, drive=None, **options):
        with work.Job(where or self.work, "scan", say=quiet, pause="none", **options) as job:
            root = scan.add_root(job.db, job.work, str(drive or self.drive))
            scan.scan(job, root)

    def run_program(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = program.main(list(args) + ["--work", str(self.work)])
        return code, out.getvalue() + err.getvalue()


class ScanTest(Life):
    def test_same_as_the_invented_inventory_and_opens_nothing(self):
        with opened_in(self.drive) as opened:
            self.scan_all()
        self.assertEqual(opened, [])
        make.make_inventory(self.work.parent / "true")
        self.assertEqual(listed(self.work), listed(self.work.parent / "true"))

    def test_stops_anywhere_and_goes_on(self):
        """Stop hundreds of times, in the middle of folders too. Nothing is listed twice, lost or renumbered."""
        self.scan_all(self.work.parent / "whole")
        stats, ids, stops = {}, {}, 0

        class Entry:
            def __init__(self, entry):
                self.name, self.path, self._entry = entry.name, entry.path, entry

            def stat(self, follow_symlinks=True):
                if not self._entry.is_dir():
                    stats[self.path] = stats.get(self.path, 0) + 1
                    steps[0] += 1
                    if steps[0] == 23:
                        job.asked = True
                return self._entry.stat(follow_symlinks=follow_symlinks)

        while True:
            job = work.Job(self.work, "scan", say=quiet, pause="none")
            steps = [0]

            @contextlib.contextmanager
            def listing(path):
                with os.scandir(path) as found:
                    yield map(Entry, found)

            try:
                with job:
                    scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)), list_folder=listing)
                break
            except work.Stopped:
                stops += 1
            db = inventory.connect(self.work)
            now = {r["path"]: r["id"] for r in db.execute("SELECT path, id FROM inventory")}
            db.close()
            self.assertTrue(all(now.get(p) == i for p, i in ids.items()))
            ids = now
        self.assertGreater(stops, 100)
        self.assertEqual(listed(self.work), listed(self.work.parent / "whole"))
        self.assertEqual(set(stats.values()), {1}, "a file was asked about twice")

    @unittest.skipIf(os.name == "nt", "signals")
    def test_killed_and_interrupted(self):
        slow = ("import os, sys, time; sys.path.insert(0, %r); from organize_me import scan, __main__ as m; real = scan._add\n"
                "def add(*a):\n    time.sleep(.002)\n    return real(*a)\n"
                "scan._add = add; sys.exit(m.main(sys.argv[1:]))" % str(REPO))
        command = [sys.executable, "-c", slow, "scan", str(self.drive), "--work", str(self.work), "--pause", "none"]
        for kind, code in ((signal.SIGKILL, -9), (signal.SIGTERM, 3), (signal.SIGINT, 3)):
            running = subprocess.Popen(command, stdout=subprocess.DEVNULL)
            time.sleep(1.2)
            running.send_signal(kind)
            self.assertEqual(running.wait(20), code)
        running = subprocess.Popen(command, stdout=subprocess.DEVNULL)
        time.sleep(1)
        code, text = self.run_program("scan")  # only one at a time
        self.assertEqual(code, 1)
        self.assertIn("one job", text)
        self.assertEqual(self.run_program("stop")[0], 0)
        self.assertEqual(running.wait(20), 3)
        self.assertIn("not finished", self.run_program("status")[1])
        self.assertEqual(self.run_program("scan")[0], 0)  # and an old request to stop is over
        make.make_inventory(self.work.parent / "true")
        self.assertEqual(listed(self.work), listed(self.work.parent / "true"))

    def test_another_computer_is_working(self):
        self.work.mkdir()
        other = {"state": "running", "host": "elsewhere", "beat": time.time()}
        (self.work / "running.json").write_text(json.dumps(other))
        with self.assertRaises(work.Refused):
            self.scan_all()
        (self.work / "running.json").write_text(json.dumps(dict(other, beat=time.time() - 100)))
        self.scan_all()

    def test_refuses_to_write_in_the_scanned_folder(self):
        inside = self.drive / "Documents" / "organize"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = program.main(["scan", str(self.drive), "--work", str(inside)])
        made = inside.exists()
        shutil.rmtree(inside, ignore_errors=True)
        self.assertEqual(code, 1)
        self.assertFalse(made, "it made its work folder before refusing")

    @unittest.skipUnless(hasattr(signal, "SIGHUP"), "Windows has no such signal")
    def test_nohup_outlives_the_window(self):
        code = ("import os, signal, sys, tempfile; sys.path.insert(0, %r); from organize_me import work\n"
                "signal.signal(signal.SIGHUP, getattr(signal, sys.argv[1]))\n"
                "with work.Job(tempfile.mkdtemp(), 'scan', say=lambda *_: 0) as job:\n"
                "    os.kill(os.getpid(), signal.SIGHUP)\n"
                "    print(job.asked)" % str(REPO))
        for before, stops in (("SIG_IGN", "False"), ("SIG_DFL", "True")):
            done = subprocess.run([sys.executable, "-c", code, before], capture_output=True, text=True)
            self.assertEqual(done.stdout.strip(), stops, done.stderr)

    def test_names_print_where_the_alphabet_is_old(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "files").mkdir()
        (folder / "files" / "\u017dofia \u5199\u771f.qqq").write_text("invented")
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for args in (["run", str(folder / "files"), "--pause", "none"], ["questions"]):
            done = subprocess.run([sys.executable, "-m", "organize_me", *args, "--work", str(folder / "work")],
                                  cwd=REPO, env=env, capture_output=True)
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("\u017dofia \u5199\u771f", done.stdout.decode("utf-8"))

    def test_stops_when_time_or_space_is_up(self):
        with self.assertRaises(work.Stopped):
            self.scan_all(seconds=1e-9)
        with self.assertRaises(work.Stopped):
            self.scan_all(max_gb=0.00001)


class DriveTest(unittest.TestCase):
    """Small odd drives that a test may change."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.drive, self.work = self.base / "drive", self.base / "work"
        for name in ("a/one.txt", "a/two.txt", "b/three.txt", "four.txt"):
            (self.drive / name).parent.mkdir(parents=True, exist_ok=True)
            (self.drive / name).write_text(name)

    def job(self, **options):
        return work.Job(self.work, "scan", say=quiet, pause=options.pop("pause", "none"), **options)

    def test_unplugged(self):
        for leaves_empty_folder in (False, True):
            pulled = []

            def listing(path):
                if path.replace("\\\\?\\", "") != str(self.drive) and not pulled:
                    pulled.append(self.drive.rename(self.base / "gone"))
                    if leaves_empty_folder:
                        self.drive.mkdir()
                return os.scandir(path)

            with self.assertRaises(work.Stopped), self.job() as job:
                scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)), list_folder=listing)
            with self.assertRaises(work.Stopped), self.job() as job:  # still away
                scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)))
            if leaves_empty_folder:
                self.drive.rmdir()
            (self.base / "gone").rename(self.drive)
            with self.job() as job:
                scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)))
                self.assertEqual(job.db.execute("SELECT COUNT(*), SUM(d.state != 'done') FROM files f JOIN dirs d ON d.id = f.dir_id").fetchone()[:], (4, 0))
            shutil.rmtree(self.work)

    def test_unreadable_folder_is_told_and_tried_again(self):
        def listing(path):
            if path.endswith("a"):
                raise PermissionError(13, "Permission denied")
            return os.scandir(path)

        with self.job() as job:
            scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)), list_folder=listing)
            self.assertEqual(job.db.execute("SELECT path, why FROM dirs WHERE state = 'failed'").fetchall()[0][:], ("a", "Permission denied"))
            root = job.db.execute("SELECT * FROM roots").fetchone()
            scan.scan(job, root, retry=True)
            self.assertEqual(job.db.execute("SELECT COUNT(*) FROM files").fetchone()[0], 4)

    @unittest.skipIf(os.name == "nt", "links and odd names")
    def test_links_and_odd_names(self):
        (self.drive / "loop").symlink_to(self.drive)
        os.link(self.drive / "four.txt", self.drive / "b" / "again.txt")
        os.mkfifo(self.drive / "pipe")
        odd = sys.platform.startswith("linux")
        if odd:
            os.mkdir(os.fsencode(str(self.drive)) + b"/caf\xe9")
            Path(os.fsdecode(os.fsencode(str(self.drive)) + b"/caf\xe9/\xff.txt")).write_text("odd")
        with self.job() as job:
            scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)))
            rows = {r["path"]: r for r in job.db.execute("SELECT i.*, f.raw_name, d.raw_path FROM inventory i JOIN files f ON f.id = i.id JOIN dirs d ON d.id = i.dir_id")}
            self.assertEqual((rows["loop"]["kind"], rows["pipe"]["kind"]), ("link", "special"))
            self.assertEqual(rows["four.txt"]["hard_link"], rows["b/again.txt"]["hard_link"])
            self.assertEqual(len(rows), 8 if odd else 7)
            if odd:
                row = rows["caf\\xe9/\\xff.txt"]
                self.assertEqual(Path(scan.disk_path(str(self.drive), row["folder"], row["raw_path"], row["name"], row["raw_name"])).read_text(), "odd")
            read.find_copies(job)
            self.assertEqual(job.db.execute("SELECT COUNT(*) FROM copies WHERE evidence = 'whole'").fetchone()[0], 2)

    def test_work_folder_inside_is_left_out(self):
        inside = self.drive / "private"
        self.work = inside
        self.assertEqual(program.main(["scan", str(self.drive), "--work", str(inside)]), 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(program.main(["scan", str(self.drive), "--work", str(inside), "--work-inside", "--pause", "none"]), 0)
        self.assertFalse(any("private" in row[0] for row in listed(inside)))

    def test_quiet_hours(self):
        night = work.quiet_hours("02:30-06:00")
        late = work.quiet_hours("23:00-01:00")
        at = lambda h, m: datetime(2026, 1, 1, h, m)  # noqa: E731
        self.assertEqual([work.is_quiet(night, at(*t)) for t in ((2, 29), (2, 30), (5, 59), (6, 0))], [False, True, True, False])
        self.assertEqual([work.is_quiet(late, at(*t)) for t in ((22, 59), (23, 0), (0, 30), (1, 0))], [False, True, True, False])
        self.assertIsNone(work.quiet_hours("none"))
        with self.assertRaises(work.Refused):
            work.quiet_hours("at night")

        said, touched, times = [], [], [at(3, 0), at(3, 0), at(3, 0), at(6, 0)]

        def listing(path):
            touched.append(len(times))
            return os.scandir(path)

        with self.job(pause="02:30-06:00", clock=lambda: times.pop(0) if len(times) > 1 else times[0]) as job:
            job._say = said.append
            scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)), list_folder=listing)
        self.assertEqual(set(touched), {1}, "the drive was read during the quiet hours")
        self.assertTrue(any("goes on by itself at 06:00, in about 3 hours 0 minutes" in s for s in said), said)

        shutil.rmtree(self.work)
        with self.assertRaises(work.Stopped), self.job(pause="02:30-06:00", clock=lambda: at(3, 0), seconds=1.5) as job:
            scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)))
        with self.job(pause=None) as job:
            self.assertEqual(job.settings["pause"], "02:30-06:00")  # remembered


class CopiesAndSortTest(Life):
    def setUp(self):
        super().setUp()
        self.truth = {row["path"]: row for row in make.rows()}

    def test_copies(self):
        self.scan_all()
        with work.Job(self.work, "copies", say=quiet) as job, opened_in(self.drive) as opened:
            sorter.sort_files(job)
            self.assertEqual(opened, [], "sorting touched the drive")
            read.find_copies(job)
            first = list(opened)
            read.find_copies(job)
            self.assertEqual(opened, first, "a file was opened twice")
            rows = job.db.execute("SELECT * FROM inventory WHERE sidecar = 0 AND size > 0").fetchall()
        sizes = {}
        for r in rows:
            sizes.setdefault(r["size"], []).append(r)
        by_path = {str(self.drive / r["path"]): r for r in rows}
        for path, mode, flags in first:
            self.assertGreater(len(sizes[by_path[path]["size"]]), 1, "opened a file with a size of its own")
            self.assertIsNone(by_path[path]["secret"])
            self.assertFalse((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
        self.assertLess(len(first), 200)
        groups = {}
        for r in rows:
            if r["copy_group"]:
                groups.setdefault(r["copy_group"], set()).add(self.truth[r["path"]]["content"])
        self.assertTrue(all(len(g) == 1 for g in groups.values()), "two different files were called copies")
        contents = {}
        for r in rows:
            if r["size"] >= read.WORTH_OPENING and self.truth[r["path"]]["truth"] == "mine":
                contents.setdefault(self.truth[r["path"]]["content"], []).append(r["copy_group"])
        for found in contents.values():
            if len(found) > 1:
                self.assertEqual(len(set(found)), 1)
                self.assertIsNotNone(found[0])

    def test_closed_files_stay_closed(self):
        self.scan_all()
        with work.Job(self.work, "copies", say=quiet) as job:
            job.db.execute("UPDATE files SET cloud = 1")
            with opened_in(self.drive) as opened:
                sorter.sort_files(job)
                read.look(job)
                read.find_copies(job)
            self.assertEqual(opened, [])

    def test_sorter_is_right_when_it_is_sure(self):
        self.assertEqual(self.run_program("run", str(self.drive), "--pause", "none")[0], 0)
        db = inventory.connect(self.work)
        rows = db.execute("SELECT * FROM inventory").fetchall()
        wrong = [(r["path"], r["answer"], r["rule"], r["confidence"]) for r in rows
                 if r["answer"] != "unsure" and r["answer"] != self.truth[r["path"]]["truth"]]
        unsure = sum(r["answer"] == "unsure" for r in rows)
        self.assertEqual([w for w in wrong if w[3] >= 0.8], [])
        self.assertLess(len(wrong) / len(rows), 0.01, wrong)
        self.assertLess(unsure / len(rows), 0.05)
        self.assertTrue(all(r["reason"] for r in rows))
        db.close()

    def test_questions_and_answers(self):
        self.run_program("run", str(self.drive), "--pause", "none")
        asked = json.loads(self.run_program("questions")[1])
        stuff = [q for q in asked["questions"] if q["folder"].startswith("stuff")]
        self.assertTrue(stuff and stuff[0]["names"])
        self.assertFalse(any("passwords" in n or n == "id_rsa" for q in asked["questions"] for n in q["names"]))
        answers = self.work / "answers.jsonl"
        answers.write_text('{"folder": "stuff", "answer": "mine", "reason": "Old papers."}\n{"folder": "nowhere", "answer": "mine", "reason": "x"}\n')
        self.assertEqual(self.run_program("answer", str(answers))[0], 1)
        answers.write_text('{"folder": "stuff", "answer": "mine", "reason": "Old papers."}\n'
                           '{"folder": "stuff/recovered", "names": "*.chk", "answer": "theirs", "confidence": 0.9, "reason": "Fragments."}\n')
        self.assertEqual(self.run_program("answer", str(answers))[0], 0)
        answers.write_text('{"folder": "", "names": "FILE0003.CHK", "answer": "mine", "reason": "I know this one."}\n')
        self.assertEqual(self.run_program("answer", str(answers), "--by", "person")[0], 0)
        db = inventory.connect(self.work)
        found = {r["path"]: (r["answer"], r["rule"]) for r in db.execute("SELECT * FROM inventory WHERE path LIKE 'stuff/%' AND name NOT LIKE '.%'")}
        db.close()
        self.assertEqual(found["stuff/recovered/FILE0002.CHK"], ("theirs", "claude"))
        self.assertEqual(found["stuff/recovered/FILE0003.CHK"], ("mine", "person"))
        self.assertEqual({a for p, (a, _) in found.items() if "recovered" not in p}, {"mine"})


class CrowdedDriveTest(unittest.TestCase):
    """What crowded old drives hold, played with invented files."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.drive, self.work = Path(temp.name).resolve() / "drive", Path(temp.name).resolve() / "work"
        self.random = random.Random(7)

    def put(self, path, size, content, when=1.1e9):
        path = self.drive / path
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as out:
            sparse(out)
            out.write(content.encode()[:size])
            if size > len(content.encode()):
                out.seek(size - 1)      # not truncate, which writes every zero on Windows
                out.write(b"\0")
        os.utime(path, (when, when))

    def run_program(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = program.main(list(args) + ["--work", str(self.work)])
        return code, out.getvalue()

    def rows(self, query="SELECT * FROM inventory"):
        db = inventory.connect(self.work)
        rows = db.execute(query).fetchall()
        db.close()
        return rows

    def test_a_tree_poured_into_one_folder(self):
        for seed in range(6):
            with self.subTest(seed=seed):
                self.random = random.Random(seed)
                self.pour()

    def pour(self):
        """Folders of 1 to 60 files, sorted either way, poured into one folder or several, some files missing."""
        for number_first in (False, True):
            tree = []
            for n in range(40):
                for k in range(self.random.choice([1, 2, 3, 12, 25, 60])):
                    name = "%d %s.jpg" % (k, "ab"[k % 2]) if n % 2 else "IMG_%04d.jpg" % (k * 3 + n)
                    tree.append(("trips/%02d/%s" % (n, name), self.random.randint(20000, 3000000)))
                    self.put(*tree[-1], tree[-1][0])
                    if k % 7 == 3:
                        self.put("trips/%02d/%s.txt" % (n, name), self.random.randint(5000, 9000), "note" + name)
            natural = lambda t: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", t[0])]  # noqa: E731
            tree.sort(key=natural if number_first else None)
            true = {}
            for at, (path, size) in enumerate(tree):
                if at % 97 == 50:
                    continue
                new = "all/%06d.jpg" % at if number_first else "all/part%02d/%05d.jpg" % (at // 300, at)
                true[new] = path
                self.put(new, size, path, when=1.5e9)
            for n in range(300):  # another numbered folder that has nothing to do with it
                self.put("web/%05d.jpg" % n, self.random.choice([s for _, s in tree]) if n % 6 == 0 else self.random.randint(20000, 3000000), "web%d" % n)
            with opened_in(self.drive) as opened:
                self.assertEqual(self.run_program("run", str(self.drive), "--pause", "none")[0], 0)
            rows = {r["path"]: r for r in self.rows()}
            group = lambda p: rows[p]["copy_group"]  # noqa: E731
            right = [p for p, q in true.items() if group(p) is not None and group(p) == group(q)]
            self.assertGreater(len(right) / len(true), 0.98)
            by_order = [p for p in true if rows[p]["copy_evidence"] == "order"]
            self.assertGreater(len(by_order) / len(true), 0.9)
            members = {}
            for path, r in rows.items():
                if r["copy_group"]:
                    members.setdefault(r["copy_group"], set()).add(true.get(path, path))
            self.assertTrue(all(len(m) == 1 for m in members.values()), "different files were called copies")
            self.assertLess(sum("all" in o[0] for o in opened), len(true) * 0.2)
            camera = [p for p, q in true.items() if "IMG_" in q and group(p) is not None]
            self.assertEqual({rows[p]["answer"] for p in camera}, {"mine"})  # they take the answer of their originals
            shutil.rmtree(self.drive)
            shutil.rmtree(self.work)

    def test_answers_shrink_what_is_left_to_open(self):
        for n in range(60):
            for folder in "ab":
                self.put("%s/%s%d.zip" % (folder, folder, n if folder == "a" else 100 - n), 50000 + n, folder)
        with self.assertRaises(work.Stopped), work.Job(self.work, "run", say=quiet, pause="none") as job:
            scan.scan(job, scan.add_root(job.db, self.work, str(self.drive)))
            sorter.sort_files(job)
            real = read.pieces

            def ten(path, size):
                ten.count += 1
                job.asked = ten.count == 10
                return real(path, size)
            ten.count, read.pieces = 0, ten
            try:
                read.find_copies(job)
            finally:
                read.pieces = real
        waiting = "SELECT COUNT(*) FROM reads WHERE hash IS NULL AND failed IS NULL"
        self.assertEqual(self.rows(waiting)[0][0], 110)
        lines = self.work / "a.jsonl"
        lines.write_text('{"folder": "", "answer": "theirs", "reason": "Old downloads."}\n')
        self.assertEqual(self.run_program("answer", str(lines))[0], 0)
        with opened_in(self.drive) as opened:
            self.assertEqual(self.run_program("run")[0], 0)
        self.assertEqual(opened, [])
        self.assertEqual([self.rows(waiting)[0][0], self.rows("SELECT COUNT(*) FROM reads")[0][0]], [0, 10])

    def test_a_number_is_not_a_camera(self):
        names = ["123456.jpg", "12345.jpg", "000017.png", "100_1234.jpg", "P1010033.JPG", "IMG_0042.jpg", "20170525_120806.jpg", "987654 (1).jpg"]
        for n, name in enumerate(names):
            self.put("pictures/" + name, 400000 + n, name)
        self.put("DCIM/123456.jpg", 500000, "x")
        self.run_program("run", str(self.drive), "--pause", "none")
        found = {r["path"]: r["answer"] for r in self.rows()}
        self.assertEqual([found["pictures/" + n] for n in names], ["unsure"] * 3 + ["mine"] * 4 + ["unsure"])
        self.assertEqual(found["DCIM/123456.jpg"], "mine")

    def test_folders_side_by_side_are_one_question(self):
        size = 20000
        for folder in ["set/roll%02d" % n for n in range(30)] + ["set/roll07/more", "set/other"]:
            for n in range(5):
                size += 1
                self.put("%s/%d.png" % (folder, n), size, folder)
        self.put("set/letter to agnes.doc", 9000, "x")
        self.run_program("run", str(self.drive), "--pause", "none")
        asked = json.loads(self.run_program("questions")[1])["questions"]
        self.assertEqual([(q["folder"], q["files"], q.get("folders")) for q in asked], [("set/roll#", 155, 30), ("set/other", 5, None)])
        self.assertEqual((len(asked[0]["names"]), asked[0]["endings"]), (12, {"png": 155}))
        lines = self.work / "a.jsonl"
        lines.write_text('{"folder": "set/roll#", "answer": "theirs", "reason": "Saved from the web."}\n')
        self.assertEqual(self.run_program("answer", str(lines))[0], 0)
        found = {r["path"]: r["answer"] for r in self.rows()}
        self.assertEqual({a for p, a in found.items() if "/roll" in p}, {"theirs"})
        self.assertEqual({a for p, a in found.items() if "/other" in p}, {"unsure"})


class RulesTest(unittest.TestCase):
    def test_where_files_came_from(self):
        self.assertEqual(read.git_owner("git@github.com:nell/shop.git"), "github.com/nell/shop")
        self.assertEqual(read.git_owner("https://nell:secret@github.com/nell/shop.git"), "github.com/nell/shop")
        self.assertEqual(read.git_owner("ssh://git@example.org/a/b"), "example.org/a/b")
        with tempfile.TemporaryDirectory() as base:
            drive, where = Path(base) / "drive", Path(base) / "work"
            for project, address in (("mine", "git@github.com:nell/mine.git"), ("theirs", "https://github.com/someone/theirs"), ("alone", None)):
                (drive / project / ".git").mkdir(parents=True)
                (drive / project / "main.py").write_text("x")
                (drive / project / ".git" / "config").write_text("[core]\n" + ('[remote "origin"]\n\turl = %s\n' % address if address else ""))
            (drive / "Downloads").mkdir()
            for name, mark in (("a.pdf", b"kMDItemWhereFroms\0bplist00_\x10\x20https://shop.example.com/a.pdf_"), ("b.pdf", b"com.apple.quarantine\0"),
                               ("c.pdf", b"kMDItemWhereFroms\0bplist00_\x10\x20https://mail.example.com/x_")):
                (drive / "Downloads" / name).write_bytes(b"pdf")
                (drive / "Downloads" / ("._" + name)).write_bytes(b"\0\x05\x16\x07" + mark)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(program.main(["run", str(drive), "--work", str(where), "--pause", "none", "--me", "nell"]), 0)
            db = inventory.connect(where)
            found = {r["path"]: r for r in db.execute("SELECT * FROM inventory")}
            db.close()
            self.assertEqual({p: found[p + "/main.py"]["answer"] for p in ("mine", "theirs", "alone")}, {"mine": "mine", "theirs": "unsure", "alone": "mine"})
            self.assertIn("someone/theirs", found["theirs/main.py"]["reason"])
            self.assertEqual([found["Downloads/%s.pdf" % n]["answer"] for n in "abc"], ["theirs", "unsure", "mine"])
            self.assertIn("shop.example.com", found["Downloads/a.pdf"]["reason"])

    def test_cloud_marks(self):
        class Info:
            st_mode, st_flags = 0o100644, scan.DATALESS
        self.assertTrue(scan.cloud_only(Info()))
        Info.st_flags, Info.st_file_attributes = 0, 0x400000
        self.assertTrue(scan.cloud_only(Info()))


if __name__ == "__main__":
    unittest.main()

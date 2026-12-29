"""A cloud drive on the same maps as a computer, and which files are versions of one work. Everything is invented."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import Facets, labels, quietly  # noqa: E402
import cloud as example  # noqa: E402
from organize_me import cloud, inventory, read, scan, several, versions  # noqa: E402
from organize_me.maps import build  # noqa: E402


class Writer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        example.make(cls.home / "w")
        cls.pages = sorted((cls.home / "w" / "answers").iterdir())
        code, out = quietly("run", *sorted((cls.home / "w" / "laptop").iterdir()), cls.home / "w" / "OLD BACKUP", "--work", cls.home / "first", "--pause", "none", "--computer", "Ada's laptop")
        assert code == 0, out

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def setUp(self):
        self.work = self.home / "work"
        shutil.copytree(self.home / "first", self.work)
        self.addCleanup(shutil.rmtree, self.work)

    def ask(self, sql):
        db = inventory.connect(self.work)
        try:
            return [tuple(r) for r in db.execute(sql)]
        finally:
            db.close()

    def join(self):
        for page in self.pages:
            code, out = quietly("cloud", page, "--work", self.work)
            self.assertEqual(code, 0, out)
        return out

    def found(self, facets=None):
        found = labels.label_inventory(self.work, Facets(facets or {"facets": []}))
        name = lambda f, i: "/".join(found.facet(f).path(found.codes[f][i]))  # noqa: E731
        return found, [{"where": name("where", i), "name": found.names[i], **{f: name(f, i) for f in ("role", "work", "kept") if f in found.codes}} for i in range(len(found))]

    def test_pages_are_taken_in_one_by_one_and_joined_after_the_last(self):
        code, out = quietly("cloud", self.pages[0], "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("token-2", out)
        self.assertEqual(self.ask("SELECT COUNT(*) FROM joined"), [(0,)])
        self.assertIn("Took in Google Drive: 6 files", quietly("cloud", *self.pages[1:], "--work", self.work)[1])
        self.assertEqual(set(self.ask("SELECT path, cloud FROM inventory WHERE root = 'Google Drive'")),
                         {("My Drive/" + p if place == "drive" else "Shared with me/" + p, several.ELSEWHERE) for place, p, *_ in example.FILES if place in ("drive", "shared")})
        self.assertEqual(self.ask("SELECT rule, answer FROM inventory WHERE name = 'Choir programme.pdf'"), [("shared", "unsure")])
        self.assertNotIn("example.com", (self.work / inventory.FILE_NAME).read_bytes().decode("latin-1"), "nobody's address is kept")

    def test_an_empty_answer_ends_the_list_and_a_repeated_file_counts_once(self):
        for page in (self.pages[0], self.pages[0]):
            self.assertIn("token-2", quietly("cloud", page, "--work", self.work)[1])
        many = len({f["id"] for f in cloud.items(json.loads(self.pages[0].read_text("utf-8")))[0] if f["mimeType"] != cloud.FOLDER})
        code, out = quietly("cloud", "--part", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("Took in Google Drive: %d files" % many, out)

    def test_pieces_of_contents_and_other_peoples_names_are_not_kept(self):
        page = self.home / "snippets.json"
        page.write_text(json.dumps({"files": [{"id": "1", "title": "a.pdf", "mimeType": "application/pdf", "parentId": "0A", "contentSnippet": "Dear diary", "owner_name": "Bo Fell"}], "nextPageToken": "more"}))
        quietly("cloud", page, "--work", self.work)
        kept = b"".join(p.read_bytes() for p in self.work.iterdir() if p.is_file())
        self.assertIn(b"a.pdf", kept)
        self.assertNotIn(b"Dear diary", kept)
        self.assertNotIn(b"Bo Fell", kept)

    def test_copies_are_found_although_the_drive_has_the_day_of_the_upload(self):
        self.join()
        found = dict(self.ask("SELECT path, copy_evidence FROM inventory WHERE root = 'Google Drive' AND copy_group IS NOT NULL"))
        self.assertEqual(found, {"My Drive/Finished/Lantern Harbour.pdf": "likely", "My Drive/Finished/Tide Tables Talk.pptx": "name", "My Drive/Pictures/IMG_2201.jpg": "likely"})

    def test_name_and_size_say_too_little_when_more_than_one_file_fits(self):
        def row(number, root, modified, **more):
            return {"id": number, "root_id": root, "size": 30001, "name": "Letter.docx", "ext": "docx", "kind": "document", "modified": modified, "folder": "", **more}

        def likely(group, drives=(9,)):
            return read._likely(group, read._same_name(group), set(drives))

        here, drive = row(1, 1, 1_000_000), row(2, 9, 9_000_000)
        self.assertEqual(likely([here, drive]), {1, 2})
        self.assertEqual(likely([here, drive], ()), set(), "between two computers it is no evidence")
        self.assertEqual(likely([here, row(3, 1, 5_000_000), drive]), set(), "two different files here fit")
        self.assertEqual(likely([dict(here, kind="code", name="index.js", ext="js"), dict(drive, kind="code", name="index.js", ext="js")]), set())
        self.assertEqual(likely([dict(here, size=30208), dict(drive, size=30208)]), set(), "a size in whole blocks")

    def test_every_file_gets_its_true_role(self):
        self.join()
        true = example.truth()
        for f in self.found()[1]:
            place, path = next((p, (f["where"] + "/" + f["name"]).split(at, 1)[1]) for p, at in (("drive", "Google Drive/My Drive/"), ("shared", "Google Drive/Shared with me/"), ("backup", "OLD BACKUP/"), ("laptop", "Ada's laptop, ")) if at in f["where"] + "/")
            self.assertEqual(f["role"] or None, true[place, path], path)

    def test_a_copy_in_a_chosen_place_shows_although_copies_count_once(self):
        self.join()
        found, files = self.found()
        by_name = {}
        for i, f in enumerate(files):
            by_name.setdefault(f["name"], set()).add(f["kept"])
        self.assertEqual(by_name["Lantern Harbour.pdf"], {"Google Drive and Ada's laptop"})
        self.assertEqual(by_name["lantern harbour v1.docx"], {"Ada's laptop and backups"})
        self.assertEqual(by_name["Winter ferry.docx"], {"Backups only"})
        why = {f["name"]: found.why_texts[found.why[i]] for i, f in enumerate(files)}
        self.assertIn("It is the one version kept in Google Drive", why["Lantern Harbour.pdf"])
        page = build.build(found)
        for text in ("Finished and in progress", "Where copies are kept", 'id="why"'):
            self.assertIn(text, page)

    def test_a_subject_or_the_year_stands_between_the_roles_and_the_works(self):
        self.join()
        path = lambda facets: next(m for m in build.gallery(self.found(facets)[0]) if m["name"] == "Finished and in progress")["path"]  # noqa: E731
        self.assertEqual(path({"facets": []}), [("role", 1), ("when", 1), ("work", 1)])
        subject = {"facets": [{"id": "about", "name": "About", "asks": "What is it about?", "values": [{"name": n, "names": [n]} for n in ("lantern harbour v", "lantern harbour final", "lantern harbour[.]pdf", "glass", "tide")]}]}
        found, _ = self.found(subject)
        codes = [found.facet("about").names[found.codes["about"][i]] for i, c in enumerate(found.codes["work"]) if c]
        self.assertGreater(sum(map(bool, codes)), 0.6 * len(codes))
        self.assertEqual(path(subject), [("role", 1), ("about", 1), ("when", 1, build.MANY), ("work", 1)])
        project = {"facets": [*subject["facets"], {"id": "project", "name": "Project", "asks": "Which project?", "values": [{"name": n, "names": [n]} for n in ("harbour v", "harbour final", "glass", "tide talk", "harbour[.]pdf")]}]}
        self.assertEqual(sorted(path(project)[1:3]), sorted([("about", 1), ("project", 1, build.MANY)]), "a second subject divides what is still too large")
        self.assertIn('id="find-work"', build.build(found))

    def test_a_newer_list_takes_the_place_of_the_older(self):
        self.join()
        before = dict(self.ask("SELECT path, id FROM inventory WHERE root = 'Google Drive'"))
        pages = [{"files": [f for f in json.loads(p.read_text())["files"] if f["title"] != "Submissions"]} for p in self.pages]
        both = self.home / "newer.json"
        both.write_text(json.dumps([{"type": "text", "text": json.dumps(p)} for p in pages]))      # as some programs wrap an answer
        self.assertEqual(quietly("cloud", both, "--work", self.work)[0], 0)
        after = dict(self.ask("SELECT path, id FROM inventory WHERE root = 'Google Drive'"))
        self.assertEqual(set(before) - set(after), {"My Drive/Submissions.gsheet"})
        self.assertEqual({p: before[p] for p in after}, after)

    def test_the_list_of_a_drive_can_be_carried_to_another_computer(self):
        alone, other = self.home / "alone", self.home / "other"
        self.addCleanup(shutil.rmtree, alone)
        self.addCleanup(shutil.rmtree, other)
        self.assertEqual(quietly("cloud", *self.pages, "--work", alone)[0], 0)
        code, out = quietly("pack", "--work", alone)
        self.assertEqual(code, 0, out)
        packed = alone / "list-of-Google-Drive.zip"
        code, out = quietly("join", packed, "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("Joined Google Drive: 6 files", out)
        there = self.ask("SELECT path, copy_evidence FROM inventory WHERE root = 'Google Drive' ORDER BY path")
        self.assertIn(("My Drive/Finished/Lantern Harbour.pdf", "likely"), there)
        self.assertEqual(self.ask("SELECT source FROM joined")[0][0][:6], cloud.SOURCE)
        self.assertIn("as new", quietly("join", packed, "--work", self.work)[1])
        self.join()         # a newer list from the connector takes its place
        self.assertEqual(self.ask("SELECT path, copy_evidence FROM inventory WHERE root = 'Google Drive' ORDER BY path"), there)
        # and it goes along with the list of a computer that has it
        self.assertEqual(quietly("pack", "--work", self.work)[0], 0)
        code, out = quietly("join", self.work / "list-of-Ada-s-laptop.zip", "--work", other)
        self.assertEqual(code, 0, out)
        self.assertIn("Ada's laptop and Google Drive", out)
        self.assertEqual(self.ask("SELECT COUNT(*) FROM inventory")[0][0], 31)

    def test_two_drives_have_two_names(self):
        self.join()
        self.assertEqual(quietly("cloud", *self.pages, "--computer", "Choir drive", "--work", self.work)[0], 0)
        self.assertEqual({r[0] for r in self.ask("SELECT label FROM roots WHERE id IN (SELECT root_id FROM joined)")}, {"Google Drive", "Choir drive"})

    def test_what_is_no_list_changes_nothing(self):
        self.join()
        before = self.ask("SELECT * FROM inventory")
        for text in ('{"files": []}', '{"files": [{"id"', "{}"):
            bad = self.home / "bad.json"
            bad.write_text(text)
            self.assertEqual(quietly("cloud", bad, "--work", self.work)[0], 1, text)
        self.assertEqual(self.ask("SELECT * FROM inventory"), before)

    def test_refresh_leaves_the_list_of_a_drive_alone(self):
        self.join()
        before = self.ask("SELECT path, answer FROM inventory WHERE root = 'Google Drive' ORDER BY path")
        for name in ("/My Drive", "Google Drive: /", "Google Drive"):
            self.assertEqual(quietly("refresh", name, "--work", self.work)[0], 1, name)
        code, out = quietly("refresh", self.home / "w" / "laptop" / "Documents", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ask("SELECT path, answer FROM inventory WHERE root = 'Google Drive' ORDER BY path"), before)

    def test_nothing_of_the_drive_is_opened(self):
        self.join()
        opened, real = [], os.open
        with mock.patch.object(os, "open", lambda path, *rest, **more: opened.append(str(path)) or real(path, *rest, **more)):
            for command in (("run",), ("next", "--count", "5"), ("copies",)):
                code, out = quietly(*command, "--work", self.work)
                self.assertEqual(code, 0, out)
        self.assertEqual([p for p in opened if "My Drive" in p], [])

    def test_a_role_that_the_person_wrote_wins(self):
        self.join()
        _, files = self.found({"facets": [{"id": "role", "name": "Role", "values": [{"name": "Final version", "words": ["second edition"]}, {"name": "Never finished", "words": ["glass orchard"]}]}],
                               "maps": [{"name": "Mine", "path": ["role", "work", "kept"]}]})
        roles = {f["name"]: f["role"] for f in files}
        self.assertEqual((roles["Lantern Harbour second edition.docx"], roles["glass orchard draft 2.docx"], roles["lantern harbour v1.docx"]), ("Final version", "Never finished", "Working version"))


class Drives(unittest.TestCase):
    def test_the_folders_of_cloud_drives_are_known_by_their_address(self):
        for path, name in (("/Users/ada/Library/CloudStorage/GoogleDrive-ada@example.com/My Drive/Books", "Google Drive"), ("/Users/ada/My Drive (ada@example.com)/Books", "Google Drive"),
                           ("G:\\My Drive\\Books", "Google Drive"), ("G:\\Meine Ablage", "Google Drive"), ("C:\\Users\\ada\\OneDrive - Quill Press\\Documents", "OneDrive"), ("/home/ada/Dropbox", "Dropbox"),
                           ("/Users/ada/Library/Mobile Documents/com~apple~CloudDocs", "iCloud Drive"), ("/Volumes/OLD/Users/ada/My Drive", None), ("/Users/ada/Documents/Dropbox", None), ("C:\\Users\\ada\\Documents", None)):
            self.assertEqual(cloud.service(path), name, path)

    def test_on_windows_all_of_googles_own_drive_counts_as_only_in_the_cloud(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(os.path.realpath(home))
            for folder in ("G/My Drive/Books", "G/" + cloud.SHORTCUTS, "mirror/My Drive/" + cloud.SHORTCUTS):
                (home / folder).mkdir(parents=True)
            (home / "G/My Drive/Books/a.txt").write_text("a")
            self.assertTrue(cloud.hides_state(str(home / "G/My Drive/Books"), "nt"))
            self.assertFalse(cloud.hides_state(str(home / "mirror/My Drive"), "nt"))
            self.assertFalse(cloud.hides_state(str(home / "G/My Drive/Books"), "posix"))
            with mock.patch.object(cloud, "hides_state", lambda path: "G" in Path(path).parts):
                self.assertEqual(quietly("run", home / "G/My Drive", "--work", home / "work", "--pause", "none")[0], 0)
                db = inventory.connect(home / "work")
                self.assertEqual([tuple(r) for r in db.execute("SELECT path, cloud FROM inventory")], [("Books/a.txt", 1)])
                db.close()
                with self.assertRaises(ValueError):
                    read.check_file(str(home / "G/My Drive/Books/a.txt"), 1)

    def test_the_note_that_stands_for_a_google_doc_is_not_opened(self):
        with tempfile.TemporaryDirectory() as home:
            note = Path(home) / "Plans.gdoc"
            note.write_text("{}")
            with self.assertRaises(ValueError):
                read.check_file(str(note), 2)
            work = Path(home) / "work"
            for step in (("run", home, "--work-inside", "--pause", "none"), ("refresh", home)):
                code, out = quietly(*step, "--work", work)
                self.assertEqual(code, 0, out)
                db = inventory.connect(work)
                self.assertEqual([tuple(r) for r in db.execute("SELECT cloud FROM files WHERE name = 'Plans.gdoc'")], [(1,)], step[0])
                db.close()

    def test_odd_answers(self):
        folder = lambda id, up, **more: {"id": id, "title": id, "mimeType": cloud.FOLDER, "parentId": up, **more}  # noqa: E731
        file = lambda id, up, title="a/b.pdf", **more: {"id": id, "title": title, "mimeType": "application/pdf", "parentId": up, "fileSize": "9", **more}  # noqa: E731
        some = [folder("x", "y"), folder("y", "x"), file("1", "x"), file("2", "root"), file("3", "root"), file("4", None), file("5", "root", trashed=True), file("6", "z", sharedDriveId="0Adrive")]
        found, token = cloud.items({"result": {"files": some, "nextPageToken": ""}})
        self.assertEqual((len(found), token), (8, None))
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / inventory.FILE_NAME
            cloud.build(path, {f["id"]: cloud._facts(f) for f in found}, "Google Drive")
            db = inventory.connect(path)
            self.assertEqual({r[0] for r in db.execute("SELECT path FROM inventory")},
                             {"My Drive/a_b.pdf", "My Drive/a_b (1).pdf", "Shared with me/a_b.pdf", "Shared with me/y/x/a_b.pdf", "Shared drives/Shared drive rive/a_b.pdf"})
            db.close()


    def build(self, *files):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / inventory.FILE_NAME
            cloud.build(path, {f["id"]: cloud._facts(f) for f in files}, "Google Drive")
            db = inventory.connect(path)
            try:
                self.assertNotIn(b"example.com", path.read_bytes())
                return {r[0] for r in db.execute("SELECT path FROM inventory")}
            finally:
                db.close()

    def test_own_files_in_folders_of_others_are_not_called_shared(self):
        def at(id, up, owner, **more):
            return {"id": id, "title": id + ".pdf", "mimeType": "application/pdf", "parentId": up, "owner": owner, **more}

        self.assertEqual(self.build(at("a", "0Atop", "ada@example.com"), at("b", "unknown", "ada@example.com"), at("c", None, "ada@example.com"),
                                    *(at("n%d" % n, "unknown", "bo@example.com") for n in range(3)),
                                    dict(at("club", "far", "bo@example.com"), title="Club", mimeType=cloud.FOLDER), at("d", "club", "ada@example.com"), at("e", "club", "bo@example.com")),
                         {"My Drive/a.pdf", "Outside My Drive/b.pdf", "Outside My Drive/c.pdf", "Outside My Drive/Club/d.pdf", "Shared with me/Club/e.pdf",
                          "Shared with me/n0.pdf", "Shared with me/n1.pdf", "Shared with me/n2.pdf"})

    def test_a_title_without_an_ending_gets_the_one_that_fits(self):
        pdf, some = "application/pdf", []
        for title, kind, more in (("Tide tables", pdf, {}), ("Volume 3.99", pdf, {}), ("Map.PDF", pdf, {}), ("Notes", "text/plain", {}), ("setup.cfgx", "text/plain", {}),
                                  ("Harbour", "application/octet-stream", {"fileExtension": "jpg"}), ("Blob", "application/octet-stream", {})):
            some.append({"id": title, "title": title, "mimeType": kind, "parentId": "0Atop", **more})
        self.assertEqual(self.build(*some), {"My Drive/" + n for n in ("Tide tables.pdf", "Volume 3.99.pdf", "Map.PDF", "Notes.txt", "setup.cfgx", "Harbour.jpg", "Blob")})

    def test_the_next_page_can_be_asked_for_by_its_time(self):
        files = lambda *days: [{"modifiedTime": "2020-01-%02dT00:00:00.000Z" % d} for d in days]  # noqa: E731
        self.assertEqual(cloud._go_on(files(9, 5, 5, 2)), "modifiedTime <= '2020-01-02T00:00:00.000Z'")
        self.assertEqual(cloud._go_on(files(2, 5)), "modifiedTime >= '2020-01-05T00:00:00.000Z'")
        for none in (files(2, 9, 5), files(5, 5), [], [{}, {}]):
            self.assertIsNone(cloud._go_on(none))


class Names(unittest.TestCase):
    def test_what_a_name_says(self):
        for name, key, sign, number in (
                ("The Lantern Harbour.pdf", "lantern harbour", None, ()), ("Lantern Harbour final2.docx", "lantern harbour", "final", (2,)), ("LanternHarbour_v2.1.docx", "lantern harbour", "numbered", (2, 1)),
                ("lantern harbour 2016-03-02 draft.doc", "lantern harbour", "draft", ()), ("Copy of Lantern Harbour.docx", "lantern harbour", None, ()), ("Lantern Harbour (1).docx", "lantern harbour", None, ()),
                ("Lantern Harbour edited.docx", "lantern harbour", "draft", ()), ("budget 2019 final.xlsx", "budget 2019", "final", ()), ("Final exam botany.pdf", "final exam botany", None, ()),
                ("scan (2).pdf", "scan 2", None, ()), ("Quarter Final photos.pdf", "quarter final photos", None, ()), ("final.docx", "", "final", ())):
            found = versions.Name(name)
            self.assertEqual((" ".join(found.key), found.sign, found.number), (key, sign, number), name)

    def test_the_same_name_in_every_year_is_no_version(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            for n, path in enumerate(("2015/reading circle programme.docx", "2016/reading circle programme.docx", "Mill Lane/mill lane plan.docx", "other/mill lane plan.docx")):
                (home / "d" / path).parent.mkdir(parents=True, exist_ok=True)
                (home / "d" / path).write_text("x" * (n + 5))
            quietly("run", home / "d", "--work", home / "work", "--pause", "none")
            found = labels.label_inventory(home / "work", Facets({"facets": []}))
            self.assertEqual({found.names[i] for i, c in enumerate(found.codes["work"]) if c}, {"mill lane plan.docx"})
            self.assertNotIn("kept", found.codes, "with one place there is nothing to compare")

    def roles(self, files, answers=()):
        """{path: (role, work)} of invented files: (path, size, day), and the ones of a Google Drive as the connector gives them."""
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            for path, size, day in files:
                (home / "d" / path).parent.mkdir(parents=True, exist_ok=True)
                (home / "d" / path).write_bytes((path.encode() * size)[:size])
                os.utime(home / "d" / path, (example.moment(day).timestamp(),) * 2)
            self.assertEqual(quietly("run", home / "d", "--work", home / "work", "--pause", "none", "--names-only")[0], 0)
            if answers:
                (home / "page.json").write_text(json.dumps({"files": [{"id": title, "title": title, "mimeType": "application/vnd.google-apps.document", "parentId": "0Atop", "modifiedTime": day + "T12:00:00Z"} for title, day in answers]}))
                self.assertEqual(quietly("cloud", home / "page.json", "--work", home / "work")[0], 0)
            found = labels.label_inventory(home / "work", Facets({"facets": []}))
            name = lambda f, i: "/".join(found.facet(f).path(found.codes[f][i])) if f in found.codes else ""  # noqa: E731
            return {"/".join([*found.facet("where").path(found.codes["where"][i])[1:], found.names[i]]): (name("role", i), bool(name("work", i))) for i in range(len(found))}

    def named(self, files):
        """What the program found in invented files: (path, size, day)."""
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            for path, size, day in files:
                (home / "d" / path).parent.mkdir(parents=True, exist_ok=True)
                (home / "d" / path).write_bytes((path.encode() * size)[:size])
                os.utime(home / "d" / path, (example.moment(day).timestamp(),) * 2)
            self.assertEqual(quietly("run", home / "d", "--work", home / "work", "--pause", "none", "--names-only")[0], 0)
            return labels.label_inventory(home / "work", Facets({"facets": []}))

    def test_a_work_called_only_by_a_number_has_its_folders_name_too(self):
        found = self.named([(f"{folder}/1 {state}.docx", size, day) for folder, size in (("Heron Marsh", 9001), ("Tern Island", 9100)) for state, day in (("draft", "2020-01-01"), ("final", "2020-02-01"))]
                           + [("Reed Cutter/Reed Cutter draft.docx", 9300, "2020-01-01"), ("Reed Cutter/Reed Cutter final.docx", 9301, "2020-02-01")])
        self.assertEqual(sorted(found.facet("work").names[1:]), ["Heron Marsh, 1", "Reed Cutter", "Tern Island, 1"])
        for title, tells in (("1", False), ("2014-03-02", False), ("2 March 2014", False), ("Heron 2", True), ("Énergie", True)):
            self.assertEqual(versions._tells(title), tells, title)

    def test_the_reasons_of_a_pdf_and_a_later_version_agree(self):
        def why(*files):
            found = self.named(files)
            return {found.names[i]: found.why_texts[found.why[i]] for i in range(len(found))}
        both = why(("Heron Marsh draft 1.docx", 9001, "2020-01-01"), ("Heron Marsh.pdf", 9002, "2020-02-01"), ("Heron Marsh.docx", 9003, "2020-02-10"))
        self.assertIn("near the end of the work. Another version was saved a little later", both["Heron Marsh.pdf"])
        self.assertIn("a little after the PDF that counts as final", both["Heron Marsh.docx"])
        alone = why(("Heron Marsh draft 1.docx", 9001, "2020-01-01"), ("Heron Marsh.pdf", 9002, "2020-02-01"))
        self.assertEqual(alone["Heron Marsh.pdf"], "It is a PDF made when the work was done.")

    def test_what_a_program_writes_beside_an_open_file_has_no_role(self):
        found = self.roles([("Heron Marsh draft 1.docx", 9001, "2020-01-01"), ("Heron Marsh final.docx", 9002, "2020-02-01"), ("~$Heron Marsh final.docx", 162, "2020-02-09"), (".~lock.Heron Marsh final.docx", 163, "2020-02-09")])
        self.assertEqual(found, {"Heron Marsh draft 1.docx": (versions.WORKING, True), "Heron Marsh final.docx": (versions.FINAL, True),
                                 "~$Heron Marsh final.docx": ("", False), ".~lock.Heron Marsh final.docx": ("", False)})

    def test_files_of_one_name_and_size_have_one_role(self):
        found = self.roles([("Heron Marsh/drafts/Heron Marsh.doc", 30720, "2020-01-01"), ("Heron Marsh/final/Heron Marsh.doc", 30720, "2020-02-01"), ("Heron Marsh/drafts/Heron Marsh 2.doc", 20480, "2019-02-01"),
                            ("a/draft/list.txt", 90, "2020-01-01"), ("b/final/list.txt", 90, "2020-02-01")])
        self.assertEqual([found[p][0] for p in ("Heron Marsh/drafts/Heron Marsh.doc", "Heron Marsh/final/Heron Marsh.doc")], [versions.FINAL] * 2)
        self.assertEqual([found[p][0] for p in ("a/draft/list.txt", "b/final/list.txt")], [versions.WORKING, versions.FINAL], "small files of a general name can have one size by chance")

    def test_opened_files_that_differ_keep_their_own_roles(self):
        class Rows:
            names, size, sets, ids = ["Heron Marsh.doc"] * 3, [30720] * 3, [0, 0, 0], [7, 8, 9]
        self.assertEqual(versions._same(Rows, [0, 1, 2], {7: (b"a", 1), 8: (b"b", 1)}), {0: 0, 1: 1, 2: 2})
        self.assertEqual(set(versions._same(Rows, [0, 1, 2], {7: (b"a", 1), 8: (b"a", 1)}).values()), {0})
        self.assertEqual(len(set(versions._same(Rows, [0, 1, 2], {7: (b"a", 1), 8: (b"c", 0)}).values())), 1, "read in two ways, so nothing is known")

    def test_a_google_doc_named_like_a_word_file_makes_that_no_older_version(self):
        found = self.roles([("Heron Marsh.docx", 9001, "2020-01-01"), ("Tern Island v1.docx", 9002, "2020-01-01"), ("Tern Island v2.docx", 9003, "2020-02-01")],
                           [("Heron Marsh.docx", "2023-01-01"), ("Tern Island v2", "2023-01-01"), ("Reed Cutter draft", "2023-01-01")])
        self.assertEqual(found, {"Heron Marsh.docx": ("", True), "My Drive/Heron Marsh.docx.gdoc": ("", True), "Tern Island v1.docx": (versions.WORKING, True), "Tern Island v2.docx": (versions.LATEST, True),
                                 "My Drive/Tern Island v2.gdoc": ("", True), "My Drive/Reed Cutter draft.gdoc": (versions.WORKING, False)})

    def test_a_book_beside_its_own_drafts_is_not_somebody_elses(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            for path in ("Books/Lantern Harbour.pdf", "Books/Sailing Round Ireland.pdf", "work/lantern harbour draft.docx"):
                (home / "d" / path).parent.mkdir(parents=True, exist_ok=True)
                (home / "d" / path).write_text(path)
            quietly("run", home / "d", "--work", home / "work", "--pause", "none")
            db = inventory.connect(home / "work")
            self.assertEqual(dict(db.execute("SELECT name, answer FROM inventory WHERE ext = 'pdf'").fetchall()), {"Lantern Harbour.pdf": "mine", "Sailing Round Ireland.pdf": "theirs"})
            db.close()


if __name__ == "__main__":
    unittest.main()

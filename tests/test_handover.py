"""What the maps know for the description of a chosen map: what stays in one piece, what no list may name, and the day of each list. Everything is invented."""
import base64
import gzip
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import drives as example  # noqa: E402
from organize_me import closed, inventory, naming, speed  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from organize_me.maps import build  # noqa: E402


def blocks_of(page, id):
    return gzip.decompress(base64.b64decode(page.split('id="%s">' % id, 1)[1].split("</script>", 1)[0]))


class Handover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.work = Path(cls.home.name)
        example.build(cls.work)
        db = inventory.connect(cls.work, write=True)
        place = db.execute("SELECT id, dir_id FROM files WHERE name = 'bake sale poster final.pdf'").fetchone()
        db.execute("UPDATE files SET name = 'two\nlines.pdf', cloud = 1 WHERE id = ?", (place[0],))
        # Three saved emails: one like any other, one with a password in its name, and one in a mail program's own folder.
        some = db.execute("SELECT id FROM files WHERE ext NOT IN ('eml', '') AND secret IS NULL AND name NOT LIKE '%bake sale%' ORDER BY id LIMIT 3").fetchall()
        for (id,), name, why in zip((tuple(r) for r in some), ("Lunch on Friday.eml", "Your new password.eml", "Re Lunch.eml"), (None, naming.secret_file("Your new password.eml"), closed.MAIL)):
            db.execute("UPDATE files SET name = ?, ext = 'eml', kind = 'email', secret = ? WHERE id = ?", (name, why, id))
        db.commit()
        db.close()
        cls.labelled = labels.label_inventory(cls.work, Facets({"facets": []}))
        cls.page = build.build(cls.labelled)

    @classmethod
    def tearDownClass(cls):
        cls.home.cleanup()

    def test_software_projects_stay_in_one_piece(self):
        where = self.labelled.facet("where")
        found = ["/".join(where.path(v)) for v in self.labelled.pieces]
        self.assertTrue(any(p.endswith("harrowclay-site") for p in found), found)
        self.assertFalse([p for p in found if any(p.startswith(o + "/") for o in found)], "a project inside another one is part of it")

    def test_the_page_knows_what_no_list_may_name(self):
        care = blocks_of(self.page, "care")
        self.assertEqual(len(care), len(self.labelled))
        kinds = self.labelled.facet("kind")
        for i, secret in enumerate(self.labelled.secret):
            if kinds.path(self.labelled.codes["kind"][i])[0] != "Email":
                self.assertEqual(care[i] & 5, int(bool(secret)), self.labelled.names[i])
        self.assertIn(1, care)

    def test_only_emails_that_are_closed_for_more_than_being_mail_are_left_out(self):
        care = blocks_of(self.page, "care")
        found = [care[self.labelled.names.index(name)] & 5 for name in ("Lunch on Friday.eml", "Your new password.eml", "Re Lunch.eml")]
        self.assertEqual(found, [0, 5, 0])

    def test_names_with_a_line_break_are_kept_as_they_are(self):
        about = json.loads(self.page.split('id="about">', 1)[1].split("</script>", 1)[0])
        i = self.labelled.names.index("two lines.pdf")
        self.assertEqual(about["broken"], [[i, "two\nlines.pdf"]])
        self.assertEqual(blocks_of(self.page, "care")[i], 2)
        self.assertEqual(set(about["listed"]), {n for n, p in zip(self.labelled.facet("where").names[1:], self.labelled.facet("where").parents[1:]) if not p})

    def test_the_page_can_say_why_a_file_keeps_its_storage(self):
        page = (REPO / "organize_me" / "maps" / "page.js").read_text(encoding="utf-8")
        self.assertIn('const WAITS = "%s"' % speed.WAITS, page)
        for state in set(speed.FITS) - {speed.WAITS}:
            self.assertIn('"%s": [' % state, page)

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_finished_page_has_no_mistake_in_its_script(self):
        script = self.page.rsplit("<script>", 1)[1].split("</script>", 1)[0]
        at = self.work / "page.js"
        at.write_text(script, encoding="utf-8")
        done = subprocess.run(["node", "--check", str(at)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_pages_own_tests(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "handover.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()

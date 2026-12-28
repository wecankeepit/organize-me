"""Suggested names, and facts from contents in the labels."""
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
from organize_me import names  # noqa: E402
from organize_me.facets import facts, labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from organize_me.maps import build  # noqa: E402
from test_facets import row  # noqa: E402


def read(**given):
    return {f: [v, 1.0, "read"] for f, v in given.items()}


def labelled(rows, known, facets=(), told=()):
    rules = Facets({"facets": list(facets)})
    return facts.apply(labels.label(rows, rules, last_year=2026), known, rules, set(told))


INVOICE = read(type="invoice", title="Invoice 2014/007 to Hotel: Farol Azul", date="2014-03-12", project="Harrow Clay", home="here")


class Names(unittest.TestCase):
    def test_one_file_in_every_system(self):
        given = names.suggest(labelled([row(1, "scans", "scan0011.pdf")], {1: INVOICE}))
        self.assertEqual({s: n[0] for s, n in given.items()}, {
            "date": "2014-03-12 Invoice 2014-007 to Hotel, Farol Azul, Harrow Clay.pdf",
            "subject": "Harrow Clay, Invoice 2014-007 to Hotel, Farol Azul, 2014-03-12.pdf",
            "type": "Invoice 2014-03-12, Harrow Clay, 2014-007 to Hotel, Farol Azul.pdf",
            "short": "Invoice 2014-007 to Hotel, Farol Azul.pdf"})

    def test_photos_keep_their_numbers_and_gaps_stay_gaps(self):
        known = {1: {"event": ["Wren is born", 0.9, "shared"]}, 2: {"place": ["Skye", 0.9, "shared"]}}
        given = names.suggest(labelled([row(1, "c", "IMG_0031.JPG", ext="jpg", kind="photo"), row(2, "c", "IMG_0032.jpg"), row(3, "c", "IMG_0033.jpg"), row(4, "c", "Lake_house_plan(1).pdf")], known))
        self.assertEqual(given["date"], ["2015-07-04 Photo, Wren is born 0031.JPG", "2015-07-04 Photo, Skye 0032.jpg", None, "2015-07-04 Lake house plan.pdf"])

    def test_a_camera_photo_has_at_least_its_day(self):
        given = names.suggest(labelled([row(1, "c", "IMG_0031.JPG", ext="jpg", kind="photo")], {1: read(type="photo", title="Photo", date="2009-05-02", home="here")}))
        self.assertEqual((given["date"], given["type"]), (["2009-05-02 Photo 0031.JPG"], ["Photo 2009-05-02 0031.JPG"]))

    def test_a_scan_is_no_photo(self):
        given = names.suggest(labelled([row(1, "c", "scan0031.jpg", kind="photo")], {1: read(type="scan", title="Letter from Agnes", date="2006-03-12")}))
        self.assertEqual(given["type"], ["Scan 2006-03-12, Letter from Agnes.jpg"])

    def test_long_names_end_with_a_whole_word_and_say_nothing_twice(self):
        title = "Estimate for the repair of the slate roof and both chimneys of the house on Wren Street before the winter storms"
        given = names.suggest(labelled([row(1, "a", "x1.pdf")], {1: read(title=title, project="Lighthouse of the northern shore", date="2014-03-12")}))
        self.assertEqual(given["date"][0], "2014-03-12 %s.pdf" % title[:title.rindex(" storms")])
        self.assertRegex(given["subject"][0], r"^Lighthouse of the northern shore, Estimate .* (?:%s)\.pdf$" % "|".join(title.split()))
        given = names.suggest(labelled([row(1, "a", "x1.pdf")], {1: read(title="Estimate for the roof repair on Wren Street", project="Wren Street roof repairs")}))
        self.assertEqual(given["short"][0], "Estimate for the roof repair on Wren Street.pdf")
        self.assertNotIn("repairs", given["date"][0])

    def test_no_two_files_get_one_name_except_copies(self):
        rows = [row(i, "a", "x%d.txt" % i) for i in range(1, 6)] + [row(6, "b", "y.txt", copy_group=1), dict(row(7, "b", "z.txt"), copy_group=1)]
        given = names.suggest(labelled(rows, {i: read(title="Pickles", type="recipe") for i in range(1, 7)}))
        for system, all in given.items():
            self.assertEqual(len({n.casefold() for n in all}), 6, (system, all))
            self.assertEqual(all[5], all[6])

    def test_names_every_computer_can_hold(self):
        for title in ("CON", "a" * 400, 'What? "This" <is> a|b\\c', "...", "Žofia\u0301 \n letter"):
            name = names.suggest(labelled([row(1, "a", "x1.txt")], {1: read(title=title, person="Nell")}))["short"][0]
            self.assertLessEqual(len(name), names.LONGEST)
            self.assertNotRegex(name, r'[<>:"/\\|?*\n]|^con\.|[ .]\.txt$')
            self.assertTrue(name.endswith(".txt") and len(name) > 4, name)


class Facts(unittest.TestCase):
    def path(self, l, id, i=0):
        return "/".join(l.facet(id).path(l.codes[id][i]))

    def test_contents_beat_names_and_fill_gaps(self):
        facets = [{"id": "place", "name": "Place", "values": [{"name": "Scotland/Skye", "words": ["skye"]}, {"name": "Duluth", "words": ["duluth"]}]}]
        rows = [row(1, "duluth", "a.txt"), row(2, "duluth", "b.txt"), row(3, "x", "c.txt"), row(4, "x", "d.txt")]
        l = labelled(rows, {1: read(place="Isle of Skye", date="2009-08"), 2: {"place": ["Isle of Skye", 0.8, "shared"]}, 3: {"place": ["Porto", 0.8, "shared"]}}, facets)
        self.assertEqual([self.path(l, "place", i) for i in range(4)], ["Scotland/Skye", "Duluth", "Porto", ""])
        self.assertEqual(self.path(l, "when"), "2009/August")
        self.assertEqual(facts.date_text(l, 0), "2009-08")

    def test_elsewhere_by_content_unless_the_person_said_otherwise(self):
        l = labelled([row(1, "a", "x.pdf"), row(2, "a", "y.pdf"), row(3, "a", "z.pdf")], {1: read(home="elsewhere"), 2: read(home="elsewhere"), 3: {"home": ["here", 0.9, "shared"]}}, told=[2])
        self.assertEqual(list(l.whose), [2, 0, 0])

    def test_the_page_holds_names_and_facts(self):
        page = build.build(labelled([row(1, "scans", "scan0011.pdf")], {1: INVOICE}))
        self.assertIn('id="named"', page)
        self.assertIn('id="facts"', page)
        self.assertNotIn('id="facts"', build.build(labels.label([row(1, "a", "b.txt")], Facets({"facets": []}))))
        json.loads(page.partition('id="about">')[2].partition("</script>")[0])


if __name__ == "__main__":
    unittest.main()

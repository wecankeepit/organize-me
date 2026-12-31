"""Papers about identity, tax, bank and insurance: known by clear words only, and suggested for no cloud. Everything is invented."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import drives as example  # noqa: E402
from organize_me import inventory, keeping, offline, papers, power, reader  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402

YES = """passport.jpg|Passport_Ada_2019.pdf|My passport.jpg|AdaPassport.png|Reisepass Kopie.pdf|F\u00fchrerschein.jpg|Fu\u0308hrerschein 2.jpg|carte d\u2019identit\u00e9.jpg|Pasaporte Ana.pdf|DNI frente.pdf|driver's license.jpg|
birth certificate.pdf|1040 2002.pdf|1099-INT.pdf|Form W-2 2014.pdf|W-2 2014.pdf|tax return 2015.pdf|Steuererkl\u00e4rung 2018.pdf|steuer 2018.xlsx|Einkommensteuerbescheid.pdf|avis d'imp\u00f4t 2019.pdf|D\u00e9claration de revenus.pdf|
declaraci\u00f3n de la renta 2017.pdf|bank statement march.pdf|Kontoauszug 03.pdf|relev\u00e9 de compte.pdf|extrato banc\u00e1rio.pdf|estratto conto.pdf|insurance policy.pdf|Krankenversicherung.pdf|Police d'assurance.pdf|p\u00f3liza de seguro.pdf|
zorgverzekering.pdf|Versicherungsschein.pdf|US visa.pdf|id card front.jpg|my id copy.png|driver license.jpg|DriverLicense.png|Greencard.pdf|visa application.pdf|visa.jpg|Student visa Ada.png|I-94 Ada.pdf|Form I130.pdf|pay stub 2014-03.pdf|paystub.pdf|Gehaltsabrechnung 05.pdf|birth certificate translation.pdf|BirthCertificate.jpg|
credit report 2015.pdf|money.qdf|2015.tax2015|books.qbw|2019 taxes.xlsx|codice fiscale.jpg|\u62a4\u7167.jpg|\u30d1\u30b9\u30dd\u30fc\u30c8.jpg|\u043f\u0430\u0441\u043f\u043e\u0440\u0442.jpg""".replace("\n", "").split("|")
NO = """IMG_1040.jpg|DSC_1099.JPG|1040 Mill Lane, kitchen.pdf|Lisbon passport control.jpg|passport stamps.jpg|River bank at dusk.jpg|bank holiday.docx|Visa pour l'image.jpg|Visa logo.png|visa card icon.png|visa trip lake.jpg|How to get a visa.pdf|Why taxes rise - The Guardian.pdf|New York Times - taxes explained.pdf|tax return.html|green card game.jpg|finance lecture.docx|workshop.docx|Taxi in Lisbon.jpg|taxonomy of beetles.pdf|Steuerung.pdf|Steuerrad.jpg|
Driver License Agreement.txt|passport.js|Passport to Paris.mp4|quality assurance plan.docx|policy paper.docx|W2 schedule.xlsx|identity in the novel.docx|Seguro que si.docx|tax policy lecture.docx|piggy bank.png|statement of purpose.docx|
artist statement.docx|police report.docx|patent.docx|extracto de vainilla.docx|id.jpg|ideas.docx|passport.nef""".replace("\n", "").split("|")
DAY, DISK, CLOUD = 1430000000, example.SPARE, example.CLOUD


class Names(unittest.TestCase):
    def test_clear_signs_in_several_languages(self):
        self.assertEqual([n for n in YES if not papers.file(n)], [])

    def test_ordinary_files_are_not_caught(self):
        self.assertEqual([n for n in NO if papers.file(n)], [])

    def test_folders(self):
        yes = "Taxes|Tax|taxes 2019|2019 taxes|Bank|bank statements|Insurance|Versicherungen|Passports|Steuer 2019|Imp\u00f4ts|Kontoausz\u00fcge|Seguros|Banking papers|Finance|Financials|Immigration|Visa|My passport scans".split("|")
        no = "My Passport|WD My Passport backup|River Bank|Bank Holiday|Left bank|Taxidermy|Paris|Visa trip|id|IDs|Financial Times|Finance lectures|Passport control|Lisbon 2019|Food bank|Bank of photos".split("|")
        self.assertEqual([n for n in yes if not papers.folder(n)], [])
        self.assertEqual([n for n in no if papers.folder(n)], [], "one of them is what a make of drives calls itself")

    def test_a_finance_program_keeps_its_data_in_a_folder(self):
        self.assertEqual([papers.folder(n) for n in ("Quicken", "TurboTax 2014", "Home.quicken", "Finance", "id")], [2, 2, 2, 1, 0])
        self.assertEqual([papers.file(n, 2) for n in ("data", "x.dat")] + [papers.file("logo.nef", 1), papers.file("logo.png")], [True, True, False, False])

    def test_the_ending_of_a_copy_does_not_hide_a_paper(self):
        for n in ("tax return 2015.$$$", "passport.#$#", "passport scan.pdf.bak", "~$tax return.doc", "tax return.doc~", "home.qdf.bak", "1040 2014.pdf.old"):
            self.assertTrue(papers.file(n), n)
        self.assertEqual([n for n in ("kite.$$$", "passport.js.bak", "scan0001.tmp", "~~~") if papers.file(n)], [])
        self.assertTrue(papers.file("scan0001.tmp", 1))

    def test_what_the_person_is_asked_about(self):
        for kind, some in (("work", "CV Ada 2014.docx|MiraOakCV12.doc|CV2014.pdf|cv07.doc|CVMira.docx|CV Ada.rar|Application signed Kite Guild.pdf|letter of interest.doc|personal statement.docx|resume.pdf|Lebenslauf.doc|cover letter mill.doc"), ("contracts", "Mietvertrag.pdf|contract page 2.jpg|contract with the mill.doc"), ("money", "garden budget.xlsx|budget.$$$")):
            self.assertEqual({papers.asked(n) for n in some.split("|")}, {kind})
        self.assertEqual([n for n in "R\u00e9sum\u00e9 du livre.docx|license agreement.rtf|OpenCV2.pdf|HCV07.doc|resume.png|budget.jpg|web application.docx|points of interest.docx|contract bridge.docx|How to write a cover letter.docx".split("|") if papers.asked(n)], [])
        self.assertEqual([papers.asked(n, True) for n in ("Contracts", "Budget 2014", "Kites")], ["contracts", "money", ""])

    def test_what_a_reader_said(self):
        said = lambda type, title="": papers.told({"type": type, "title": title})  # noqa: E731
        self.assertEqual([said("bank statement"), said("identity card"), said("Steuerbescheid"), said("letter", "Letter about the car insurance claim")], [True] * 4)
        self.assertEqual([said("short story", "The Passport"), said("photo", "Passport on a table"), said("letter", "Letter about the lake"), said("")], [False, None, None, None])

    def test_a_first_page(self):
        self.assertTrue(papers.read("P<UTOMARLOW<<ADA<<<<<<<<<<<<<<<<<<<<<<<<<<<<<"))
        self.assertTrue(papers.read("Harbor Bank\nBank statement\nAccount [number]\n"))
        self.assertFalse(papers.read("How to renew it\nA friend lost a passport in Lisbon last year and wrote about the long way home."))


class Map(unittest.TestCase):
    FILES = ["Scans/passport Ada.jpg", "Scans/IMG_0001.jpg", "Taxes/2015/scan0042.pdf", "Taxes/2015/harbor.nef", "Trip/Lisbon passport control.jpg", "Trip/IMG_1040.jpg", "Album.photoslibrary/passport.jpg", "Album.photoslibrary/a.jpg",
             "Read/scan 7.pdf", "Read/The Passport.docx", "Read/page.pdf"]

    def test_no_cloud_until_the_person_says_so(self):
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        example.build(work, [(DISK, name, 70001 + n, DAY, "mine") for n, name in enumerate(self.FILES)])
        db = inventory.connect(work, write=True)
        self.addCleanup(db.close)
        db.execute("UPDATE dirs SET bundle_kind = 'photo library', bundle_id = id WHERE path = 'Album.photoslibrary'")
        db.commit()
        power.plan(db, CLOUD, "5 TB", "100 GB")
        id = lambda name: db.execute("SELECT id FROM files WHERE name = ?", (name,)).fetchone()[0]  # noqa: E731
        kept = reader.connect(work)
        kept.executemany("INSERT INTO known VALUES (?, ?)", [(id("scan 7.pdf"), json.dumps({"type": "insurance policy"})), (id("The Passport.docx"), json.dumps({"type": "short story", "title": "The Passport"}))])
        kept.execute("INSERT INTO opened VALUES (?, '{}', 'Bank statement\nAccount [number]', NULL)", (id("page.pdf"),))
        kept.commit()
        kept.close()

        def lay():
            found = labels.label_inventory(work, Facets({"facets": []}))
            k, where, out = found.keeping, found.facet("where"), {}
            path = lambda v: (path(k["parents"][v]) if k["parents"][v] else ()) + (k["names"][v],)  # noqa: E731
            for i, v, state in zip(k["files"], k["spots"], k["states"]):
                if state == keeping.PLANNED and path(v)[0] == keeping.BACKUP:
                    out["/".join((*where.path(found.codes["where"][i])[1:], found.names[i]))] = path(v)[1]
            self.secret = [found.names[i] for i, s in enumerate(found.secret) if s]
            return {n: out[n] for n in self.FILES}

        go = lay()
        self.assertEqual({n for n, d in go.items() if d == keeping.OFFLINE}, {"Scans/passport Ada.jpg", "Taxes/2015/scan0042.pdf", "Read/scan 7.pdf", "Read/page.pdf"})
        self.assertNotIn("passport Ada.jpg", self.secret, "Claude may still read it")
        offline.say(db, "Taxes", "yes")
        self.assertEqual(lay()["Taxes/2015/scan0042.pdf"], CLOUD)


if __name__ == "__main__":
    unittest.main()

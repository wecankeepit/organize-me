"""Five invented people who have little in common, to see whether the sorter and the maps suit each of them, and not only the life of make.py.

    python3 examples/invented/people.py student private/student            # or family, workshop, retired, society
    python3 -m organize_me maps --work private/student --title "Example: a student with one laptop" --invented

- student: one laptop, two years, courses, downloads and screenshots.
- family: the photos of two phones, a laptop and a disk with older copies.
- workshop: a joiner's office computer and network drive, by client and job.
- retired: a computer in Germany, with folders in German and a stick with copies.
- society: a local history society, whose top folders are in good order while four folders several levels down are not. `society FOLDER read` adds what a pass over contents would find.

The files are made for a moment in a temporary folder, with their full sizes but taking almost no space, and go through the real `run`, so the sorter judges them as it
would anybody's. truth() has the right answers, by path. The facets beside this file, in people/, are what Claude would write for each.
"""
import json
import os
import random
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE)]
import make as first  # noqa: E402
from organize_me import inventory  # noqa: E402
from organize_me.__main__ import main  # noqa: E402
from sparse import sparse  # noqa: E402

KB, MB = 1000, 1000000


class Life:
    """The files of one person: (drive, path, size, day in seconds, content, "mine" or "theirs")."""

    def __init__(self, seed):
        self.luck, self.files, self.there = random.Random(seed), [], {}

    def put(self, drive, path, low, high, day, truth="mine"):
        if (drive, path) in self.there:
            return
        size = int(low * (high / low) ** self.luck.random())
        row = drive, path, size, day.replace(tzinfo=timezone.utc).timestamp(), "%s/%s" % (drive, path), truth
        self.there[drive, path] = row
        self.files.append(row)

    def copy(self, drive, path, to, new):
        _, _, size, day, content, truth = self.there[drive, path]
        self.there[to, new] = row = to, new, size, day, content, truth
        self.files.append(row)

    def photos(self, drive, folder, name, count, first, days, low=2 * MB, high=5 * MB, truth="mine"):
        """`name` gives a file's name from its number and its moment."""
        at = first
        for n in range(count):
            at += timedelta(seconds=self.luck.randint(30, max(60, int(days * 172800 / count))))
            self.put(drive, "%s/%s" % (folder, name(n, at)), low, high, at, truth)


def day(year, month=1, date=1, hour=12):
    return datetime(year, month, date, hour)


def student():
    me, mac = Life(1), "Macintosh HD"
    put = lambda path, low, high, at, truth="mine": me.put(mac, path, low, high, at, truth)  # noqa: E731
    courses = (("Year 1/Biology 101", 2025, 9, 14), ("Year 1/Statistics 110", 2025, 9, 14), ("Year 1/Intro to Film", 2026, 1, 12), ("Year 1/Chemistry 120", 2026, 1, 13),
               ("Year 2/Genetics 210", 2026, 9, 13), ("Year 2/Data Lab 240", 2026, 9, 11), ("Year 2/Ethics 205", 2026, 9, 10))
    for folder, year, month, weeks in courses:
        at, course = day(year, month, 7), folder.split("/")[1]
        for w in range(1, weeks + 1):
            when = at + timedelta(days=7 * w)
            put("Documents/Uni/%s/Lectures/Lecture %02d.pdf" % (folder, w), 800 * KB, 9 * MB, when, "theirs")
            put("Documents/Uni/%s/Notes/week %d notes.docx" % (folder, w), 20 * KB, 300 * KB, when)
            if w % 3 == 0:
                put("Documents/Uni/%s/Problem sets/%s pset %d.pdf" % (folder, course.split()[0].lower(), w // 3), 100 * KB, 900 * KB, when + timedelta(days=4))
        put("Documents/Uni/%s/Syllabus.pdf" % folder, 90 * KB, 300 * KB, at, "theirs")
        for n, version in enumerate(("draft", "draft 2", "final", "FINAL submitted")):
            put("Documents/Uni/%s/Essay/%s essay %s.docx" % (folder, course.split()[0], version), 30 * KB, 200 * KB, at + timedelta(days=60 + 5 * n))
    for n in range(90):
        put("Desktop/Screenshot 2026-%02d-%02d at %d.%02d.%02d.png" % (1 + n % 12, 1 + n % 27, 9 + n % 12, n % 60, n * 7 % 60), 200 * KB, 3 * MB, day(2026, 1 + n % 12, 1 + n % 27))
    for n, name in enumerate(("smith_2019_gene_drives", "s41586-024-01234-5", "1-s2.0-S0092867425001234-main", "Campbell Biology ch 14", "intro_to_r", "ethics-of-ai-reader")):
        put("Downloads/%s.pdf" % name, 1 * MB, 12 * MB, day(2026, 2 + n, 3), "theirs")
        for m in range(1, 4):       # downloaded again before each exam
            me.copy(mac, "Downloads/%s.pdf" % name, mac, "Downloads/%s (%d).pdf" % (name, m))
    for name in ("Zoom.pkg", "RStudio-2025.09.dmg", "Spotify.dmg", "Anki-25.dmg"):
        put("Downloads/" + name, 60 * MB, 400 * MB, day(2025, 9, 2), "theirs")
    for n in range(60):
        put("Downloads/image%d.png" % n, 40 * KB, 900 * KB, day(2026, 1 + n % 12, 5), "theirs")
    me.photos(mac, "Pictures/Halls move in", lambda n, at: "IMG_%04d.HEIC" % (210 + n), 70, day(2025, 9, 1), 3, 1 * MB, 3 * MB)
    me.photos(mac, "Pictures/Climbing club", lambda n, at: "IMG_%04d.HEIC" % (900 + n), 130, day(2026, 3, 4), 60, 1 * MB, 3 * MB)
    me.photos(mac, "Pictures/Summer job at the lido", lambda n, at: "IMG_%04d.HEIC" % (2100 + n), 55, day(2026, 7, 2), 50, 1 * MB, 3 * MB)
    for n in range(14):
        put("Movies/short film/clip %02d.mov" % n, 80 * MB, 600 * MB, day(2026, 3, 20 + n % 8))
    for n in range(3):
        put("Movies/short film/The Last Bus cut %d.mp4" % (n + 1), 200 * MB, 500 * MB, day(2026, 4, 3 + 4 * n))
    put("Movies/short film/The Last Bus final.mp4", 300 * MB, 400 * MB, day(2026, 4, 18))
    for name in ("CV Sam", "CV Sam lido", "cover letter lido", "tenancy agreement", "student loan letter", "budget 2026"):
        put("Documents/Admin/%s.%s" % (name, "xlsx" if "budget" in name else "pdf" if "letter" in name and "cover" not in name or "agreement" in name else "docx"), 20 * KB, 900 * KB, day(2026, 4, 9))
    for n in range(12):
        put("Documents/Uni/Year 2/Data Lab 240/project/analysis_%02d.R" % n, 2 * KB, 30 * KB, day(2026, 10, 2 + n))
        put("Documents/Uni/Year 2/Data Lab 240/project/data/run%02d.csv" % n, 1 * MB, 60 * MB, day(2026, 10, 2 + n))
    return me


def family():
    us, laptop, disk = Life(2), "Family laptop", "Backup disk"
    trips = {(2019, 7): "Lake house", (2021, 8): "Grandparents", (2023, 7): "Camping by the sea", (2025, 4): "City trip"}
    for year in range(2017, 2027):
        for month in range(1, 13):
            first = day(year, month, 1)
            busy = 40 if (year, month) in trips else 9 + (year - 2017) // 2
            us.photos(laptop, "Pictures/Phone photos/Dana iPhone/%d/%02d" % (year, month), lambda n, at, y=year, m=month: "IMG_%04d.%s" % ((y - 2017) * 700 % 9000 + m * 55 + n, "MOV" if n % 9 == 8 else "HEIC" if y > 2018 else "JPG"), busy, first, 26, 1 * MB, 4 * MB)
            if year > 2018:
                us.photos(laptop, "Pictures/Phone photos/Marco Pixel/Camera", lambda n, at: at.strftime("PXL_%Y%m%d_%H%M%S") + "%03d.%s" % (n * 37 % 999, "mp4" if n % 8 == 7 else "jpg"), busy // 2, first, 26, 2 * MB, 6 * MB)
            if year > 2020:
                us.photos(laptop, "Pictures/Phone photos/Marco Pixel/WhatsApp Images", lambda n, at: at.strftime("IMG-%Y%m%d-WA") + "%04d.jpg" % n, 4, first, 26, 80 * KB, 400 * KB)
    for (year, month), name in trips.items():
        us.photos(laptop, "Pictures/Albums/%s %d" % (name, year), lambda n, at: "%s %02d.jpg" % (name, n + 1), 24, day(year, month, 6), 9, 2 * MB, 4 * MB)
    for child, start in (("Iris", 2021), ("Otis", 2023)):
        for year in range(start, 2027):
            for n, what in enumerate(("school report", "class photo", "reading log", "science fair poster")):
                us.put(laptop, "Documents/School/%s/%d %s.%s" % (child, year, what, "jpg" if "photo" in what else "pdf"), 100 * KB, 3 * MB, day(year, 6, 2 + n))
    papers = {"House": ("mortgage offer", "boiler service", "kitchen quote", "insurance policy", "roof repair invoice"), "Car": ("service record", "insurance", "purchase contract"),
              "Health": ("vaccination card Iris", "vaccination card Otis", "dentist letter"), "Taxes": tuple("tax return %d" % y for y in range(2017, 2026)), "Recipes": tuple("%s recipe" % x for x in ("lentil soup", "birthday cake", "flatbread", "plum jam"))}
    for folder, names in papers.items():
        for n, name in enumerate(names):
            us.put(laptop, "Documents/%s/%s.pdf" % (folder, name), 60 * KB, 2 * MB, day(2018 + n, 3, 9))
    for n in range(12):
        us.put(laptop, "Downloads/%s.pdf" % ("washing machine manual", "bike manual", "colouring page dinosaurs", "colouring page space", "party invitation template", "bus timetable")[n % 6].replace("page", "page %d" % n), 200 * KB, 4 * MB, day(2024, 1 + n, 3), "theirs")
    for artist, album in (("The Paper Boats", "Songs for the Car"), ("Lullaby Kitchen", "Night Night")):
        for n in range(1, 13):
            us.put(laptop, "Music/%s/%s/%02d Track.m4a" % (artist, album, n), 3 * MB, 9 * MB, day(2018, 2, 2), "theirs")
    for row in list(us.files):
        if row[1].startswith(("Pictures/Phone photos/Dana", "Documents")) and row[3] < day(2023).replace(tzinfo=timezone.utc).timestamp():
            us.copy(laptop, row[1], disk, "Laptop backup Dec 2022/" + row[1])
    return us


def workshop():
    us, office, store = Life(3), "Office PC", "Workshop drive"
    clients = ("Abbott", "Brook Primary School", "Carver and Lunn", "Doyle", "Eastgate Cafe", "Farah", "Green Lane Surgery", "Hollin House", "Ito", "Juniper Books")
    jobs = ("kitchen", "staircase", "shelving", "windows", "reception desk", "shop front")
    number = 1000
    for year in range(2021, 2027):
        for n in range(9):
            number += 1
            client, job, at = us.luck.choice(clients), us.luck.choice(jobs), day(year, 1 + n * 4 // 3, 4 + n)
            folder = "Jobs/%d/%d %s, %s" % (year, number, client, job)
            us.put(store, "%s/Quote %d.docx" % (folder, number), 30 * KB, 90 * KB, at)
            us.put(store, "%s/Quote %d signed.pdf" % (folder, number), 200 * KB, 900 * KB, at + timedelta(days=9))
            for rev in "ABC"[:1 + n % 3]:
                us.put(store, "%s/Drawings/%d-01 rev %s.dwg" % (folder, number, rev), 400 * KB, 6 * MB, at + timedelta(days=12 + ord(rev) - 65))
                us.put(store, "%s/Drawings/%d-01 rev %s.pdf" % (folder, number, rev), 200 * KB, 2 * MB, at + timedelta(days=12 + ord(rev) - 65))
            us.put(store, "%s/Cutting list %d.xlsx" % (folder, number), 15 * KB, 60 * KB, at + timedelta(days=20))
            us.photos(store, folder + "/Photos", lambda k, when: when.strftime("%Y%m%d_%H%M%S.jpg"), 6 + n, at + timedelta(days=25), 20, 2 * MB, 5 * MB)
            us.put(office, "Accounts/Invoices out/%d/INV-%d %s.pdf" % (year, number, client), 60 * KB, 200 * KB, at + timedelta(days=50))
        for month in range(1, 13):
            us.put(office, "Accounts/Bank statements/%d/%d-%02d statement.pdf" % (year, year, month), 80 * KB, 300 * KB, day(year, month, 28))
            for supplier in ("Northwood Timber", "Fixings Direct"):
                us.put(office, "Accounts/Invoices in/%d/%s %d-%02d.pdf" % (year, supplier, year, month), 60 * KB, 300 * KB, day(year, month, 20))
            us.put(office, "Staff/Timesheets/%d/%d-%02d timesheets.xlsx" % (year, year, month), 20 * KB, 80 * KB, day(year, month, 28))
        us.put(office, "Accounts/VAT and year end/%d accounts final.xlsx" % year, 90 * KB, 400 * KB, day(year, 12, 20))
    for name in ("table saw", "edge bander", "extractor", "spindle moulder"):
        us.put(office, "Machines/%s manual.pdf" % name, 2 * MB, 20 * MB, day(2021, 2, 2), "theirs")
        us.put(office, "Machines/%s service log.xlsx" % name, 15 * KB, 40 * KB, day(2026, 2, 2))
    for n in range(30):
        us.put(office, "Website/images/finished %02d.jpg" % n, 300 * KB, 2 * MB, day(2025, 5, 1 + n % 28))
    for name in ("price list 2024", "price list 2025", "price list 2026", "business cards", "van lettering", "risk assessment", "public liability insurance"):
        us.put(office, "Office/%s.pdf" % name, 80 * KB, 3 * MB, day(2024, 3, 3))
    for n in range(160):
        us.put(office, "CAD library/hinges/%s hinge %03d.dwg" % (us.luck.choice(("butt", "piano", "flush", "strap")), n), 40 * KB, 400 * KB, day(2020, 5, 5), "theirs")
    for name in ("cad-setup.exe", "accounts-installer.msi", "printer driver.exe"):
        us.put(office, "Downloads/" + name, 40 * MB, 900 * MB, day(2023, 4, 4), "theirs")
    return us


def retired():
    us, home, stick = Life(4), "Zuhause", "USB-Stick"
    for year, name in ((2004, "Ostsee"), (2006, "Schwarzwald"), (2009, "Goldene Hochzeit Eltern"), (2012, "Lissabon"), (2015, "Enkel Mila"), (2017, "Wandern Allg\u00e4u"), (2019, "Ruhestandsfeier"), (2022, "Garten"), (2024, "Donaukreuzfahrt")):
        us.photos(home, "Bilder/%s %d" % (name, year), lambda n, at: "DSC%05d.JPG" % (n * 3 + 100), 60, day(year, 6, 3), 12, 2 * MB, 6 * MB)
    us.photos(home, "Bilder/Eingescannte Dias", lambda n, at: "Dia %03d.tif" % (n + 1), 80, day(2018, 1, 9), 30, 15 * MB, 40 * MB)
    for year in range(2008, 2026):
        us.put(home, "Dokumente/Steuer/Steuererkl\u00e4rung %d.pdf" % year, 200 * KB, 2 * MB, day(year + 1, 5, 20))
        for what in ("Strom", "Heizung", "Krankenkasse"):
            us.put(home, "Dokumente/Rechnungen/%s %d.pdf" % (what, year), 60 * KB, 400 * KB, day(year, 11, 4))
        us.put(home, "Dokumente/Briefe/Weihnachtsbrief %d.doc" % year, 30 * KB, 90 * KB, day(year, 12, 10))
    for name in ("Testament Entwurf", "Testament endg\u00fcltig", "Patientenverf\u00fcgung", "Brief an die Hausverwaltung", "Rede Ruhestand", "Lebenslauf Opa Heinrich"):
        us.put(home, "Dokumente/Briefe/%s.doc" % name, 25 * KB, 80 * KB, day(2019, 3, 3))
    for n, name in enumerate(("Stammbaum Vogt", "Stammbaum Vogt 2", "Stammbaum Vogt fertig", "Kirchenbuch Abschrift", "Heinrichs Feldpost")):
        us.put(home, "Dokumente/Ahnenforschung/%s.doc" % name, 80 * KB, 4 * MB, day(2016 + n // 2, 2 + n, 7))
    us.photos(home, "Dokumente/Ahnenforschung/Urkunden", lambda n, at: "Scan_%04d.jpg" % (n + 1), 44, day(2017, 2, 2), 40, 1 * MB, 5 * MB)
    for name in ("Der Mond ist aufgegangen", "Ave verum", "Fr\u00fchlingslied", "Kein sch\u00f6ner Land", "Abendlied"):
        for part in ("Sopran", "Alt", "Tenor", "Bass"):
            us.put(home, "Chor/Noten/%s, %s.pdf" % (name, part), 80 * KB, 500 * KB, day(2014, 9, 1), "theirs")
    for n in range(10):
        us.put(home, "Chor/Aufnahmen/Probe %d.wav" % (n + 1), 60 * MB, 300 * MB, day(2014 + n, 10, 6))
        us.put(home, "Chor/Protokolle/Protokoll Vorstand %d.doc" % (2014 + n), 30 * KB, 60 * KB, day(2014 + n, 3, 12))
    for n in range(14):
        us.put(home, "Rezepte/%s.doc" % ("Pflaumenkuchen", "Rouladen", "Kartoffelsuppe", "Stollen", "Linseneintopf", "Quarkb\u00e4llchen", "Gr\u00fcnkohl", "Apfelstrudel", "Sauerbraten", "Maultaschen", "Zwiebelkuchen", "Lebkuchen", "Bienenstich", "Spargelsalat")[n], 20 * KB, 60 * KB, day(2010 + n, 8, 8))
    for name in ("Handbuch Drucker", "Bedienungsanleitung Kamera", "Bedienungsanleitung Rasenm\u00e4her"):
        us.put(home, "Downloads/%s.pdf" % name, 2 * MB, 9 * MB, day(2016, 4, 4), "theirs")
    for row in list(us.files):
        if row[1].startswith(("Bilder/Enkel", "Bilder/Goldene", "Dokumente/Ahnen")):
            us.copy(home, row[1], stick, "Sicherung/" + row[1])
    return us


def society():
    """Top folders that need no change, and trouble only several levels down."""
    me, pc = Life(5), "Society laptop"
    put = lambda path, low, high, at, truth="mine": me.put(pc, path, low, high, at, truth)  # noqa: E731
    for year in range(2015, 2027):
        for what in ("minutes spring", "minutes autumn", "annual report", "accounts"):
            put("Society/Committee/%d/%d %s.docx" % (year, year, what), 30 * KB, 300 * KB, day(year, 4 if "spring" in what else 10, 6))
        for n in range(1, 5):
            put("Society/Newsletter/Issues/%d/Newsletter %d-%d.pdf" % (year, year, n), 1 * MB, 6 * MB, day(year, 3 * n, 1))
        for event in ("Summer walk", "Open day"):
            me.photos(pc, "Photos/%d/%s" % (year, event), lambda n, at: at.strftime("P%m%d_%H%M%S.jpg"), 22, day(year, 6 if event == "Summer walk" else 9, 12, 10), 0.1, 2 * MB, 5 * MB)
        put("Home/Insurance/%d policy.pdf" % year, 90 * KB, 400 * KB, day(year, 1, 20))
        put("Home/Car/%d inspection.pdf" % year, 90 * KB, 400 * KB, day(year, 8, 2))
    # Five levels down, everything that anybody typed up lies in one folder.
    people = ("Ada Finch", "Bram Oakes", "Clara Whitlow", "Dev Harker", "Elsie Marlow", "Frank Tully", "Greta Lunn", "Hugh Pell")
    for n, name in enumerate(people):
        for m in range(1, 9):
            at = day(2018 + n // 2, 1 + m, 3 + n)
            for k, state in enumerate(("draft", "corrected draft", "final")):
                put("Society/Archive/Oral history/Interviews/Transcripts/%s tape %d %s.docx" % (name, m, state), 30 * KB, 200 * KB, at + timedelta(days=9 * k))
    # One folder for each sender, and one file in each.
    luck = random.Random(6)
    for n in range(46):
        name = "%s %s" % (luck.choice(("Alma", "Boris", "Cora", "Dora", "Emil", "Fay", "Gus", "Hetty")), luck.choice(("Abel", "Birch", "Cole", "Drew", "Eames", "Frost", "Gale", "Hurst"))) + " %02d" % n
        at = day(2016 + n % 10, 1 + n % 12, 9)
        put("Society/Newsletter/Submissions/By sender/%s/%s.docx" % (name, luck.choice(("Letter about the old bridge", "Recipe from my aunt", "The flood year", "A walk to the quarry", "School days"))), 20 * KB, 90 * KB, at)
    # Scanned in one week, under the names that the scanner gave. Only their contents tell what they are.
    for n in range(SCANS):
        put("Society/Archive/Papers/Scanned/To sort/scan%04d.pdf" % (n + 1), 300 * KB, 3 * MB, day(2023, 2, 6 + n % 5, 9) + timedelta(minutes=2 * n))
    for project in ABOUT[:3]:
        for n, what in enumerate(("panel text", "loans list", "opening speech", "floor plan")):
            put("Society/Exhibitions/%s/%s.docx" % (project, what), 40 * KB, 500 * KB, day(2024, 2 + n, 5))
            put("Society/Talks/%s/%s talk.pptx" % (project, ("short", "long", "school", "library")[n]), 2 * MB, 20 * MB, day(2025, 2 + n, 5))
    return me


SCANS = 180
ABOUT = ("Mill strike", "Canal", "Village school", "Railway halt")


def read_scans(work, share=0.4):
    """What a pass over the contents would have found in the scans: the pretend reader looked into some, and says nothing of the rest."""
    from organize_me import reader
    db = reader.connect(work)
    lists = inventory.connect(work)
    for n, (id, name) in enumerate(lists.execute("SELECT id, name FROM files WHERE name LIKE 'scan0%' ORDER BY name").fetchall()):
        read = n % 10 < 10 * share
        project = ABOUT[n // 9 % 4]
        facts = {"project": [project, 1.0, "read"] if read else [project, 0.8, "shared"]}
        if read:
            facts.update(title=["Letter about the " + project.lower(), 1.0, "read"], description=["A letter to the society about the %s." % project.lower(), 1.0, "read"], home=["here", 1.0, "read"])
        db.execute("INSERT OR REPLACE INTO known (file_id, facts) VALUES (?, ?)", (id, json.dumps(facts)))
    db.commit()
    db.close()
    lists.close()


PEOPLE = {"student": student, "family": family, "workshop": workshop, "retired": retired, "society": society}
# Each drive: its address, its computer, its size in GB, and what else is on it.
DRIVES = {"Macintosh HD": ("/Users/sam", "Sam's MacBook", 250, 96), "Family laptop": ("C:/Users/Dana", "Family laptop", 500, 170), "Backup disk": ("E:/", "Family laptop", 1000, 210),
          "Office PC": ("C:/Users/office", "Office PC", 500, 220), "Workshop drive": ("//workshop/shared", "Office PC", 2000, 340), "Zuhause": ("C:/Users/Renate", "Renates PC", 250, 90), "USB-Stick": ("F:/", "Renates PC", 64, 2),
          "Society laptop": ("C:/Users/Ruth", "Ruth's laptop", 500, 130)}


def make(person, folder):
    """The files themselves, a folder for each drive."""
    for drive, name, size, at, content, _ in PEOPLE[person]().files:
        path = Path(folder) / drive / name
        path.parent.mkdir(parents=True, exist_ok=True)
        mark = ("%s invented " % content).encode()
        with open(path, "wb") as f:
            sparse(f)
            f.write(mark[:size])
            if size > 2 * len(mark):
                f.seek(size - len(mark))
                f.write(mark)
            f.truncate(size)
        os.utime(path, (at, at))


def build(person, work, facets=True):
    """A work folder with the list of this person's files, as `run` leaves it, on drives of their own."""
    work = Path(work)
    if (work / inventory.FILE_NAME).exists():
        raise SystemExit("%s holds a list already, so nothing was written." % work)
    with tempfile.TemporaryDirectory() as files:
        make(person, files)
        drives = list(dict.fromkeys(row[0] for row in PEOPLE[person]().files))
        if main(["run", *(str(Path(files) / d) for d in drives), "--work", str(work), "--pause", "none"]):
            raise SystemExit("The list could not be made.")
    db = inventory.connect(work, write=True)
    for n, drive in enumerate(drives):
        address, computer, total, others = DRIVES[drive]
        root = next(r[0] for r in db.execute("SELECT id, path FROM roots") if Path(r[1]).name == drive)
        db.execute("UPDATE roots SET path = ?, label = ?, computer = ? WHERE id = ?", (address, drive, computer, root))
        first.room(db, root, "invented disk %d" % n, total * 10 ** 9, others * 10 ** 9, 4096)
    db.commit()
    db.close()
    if facets:
        shutil.copy(HERE / "people" / (person + ".json"), work / "facets.json")


def truth(person):
    return {(drive, path): answer for drive, path, _, _, _, answer in PEOPLE[person]().files}


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or sys.argv[1] not in PEOPLE or sys.argv[3:] not in ([], ["read"]):
        raise SystemExit(__doc__)
    build(sys.argv[1], sys.argv[2])
    if sys.argv[3:]:
        read_scans(sys.argv[2])
    print("Written to", sys.argv[2])

"""Invent the files of one person who does not exist, and write them to files.tsv.

    python3 examples/invented/invent.py

Nell Harrow is a potter and part-time school librarian. She lived in Duluth until 2013 and in Lisbon since. The files
sit on one old drive: backups inside backups, camera names, "final v2", and folders that say nothing.
Every name, place name on a file, artist and film here is made up. Running this again writes the same file.
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = random.Random(20201101)
KB, MB, GB = 1024, 1024 ** 2, 1024 ** 3
ROWS, BY_PATH = [], {}


def when(year, month=None, day=None):
    start = datetime(year, month or R.randint(1, 12), day or R.randint(1, 28))
    return start + timedelta(seconds=R.randint(8 * 3600, 22 * 3600))


def size(low, high):
    return int(low * (high / low) ** R.random())


def put(path, bytes_, date, truth="mine", content=None, **about):
    """truth is mine or theirs. Files with the same content text are copies of each other."""
    if path in BY_PATH:
        stem, dot, ext = path.rpartition(".")
        return put(stem + " copy" + dot + ext if dot else path + " copy", bytes_, date, truth, content, **about)
    row = dict(path=path, size=int(bytes_), modified=date.strftime("%Y-%m-%dT%H:%M:%S"), truth=truth,
               content=content or "f%05d" % len(ROWS),
               about="; ".join("%s=%s" % kv for kv in sorted(about.items()) if kv[1]))
    ROWS.append(row)
    BY_PATH[path] = row
    return row


def copy_of(path, new_path):
    old = BY_PATH[path]
    row = dict(old, path=new_path)
    if new_path not in BY_PATH:
        ROWS.append(row)
        BY_PATH[new_path] = row


def camera(folder, prefix, start, count, date, days, ext="JPG", low=2 * MB, high=6 * MB, movies=0.04, **about):
    number, clock = start, date
    for _ in range(count):
        number += R.choice([1, 1, 1, 2, 3])
        clock += timedelta(seconds=R.randint(20, max(60, int(days * 86400 * 1.6 / count))))
        if R.random() < movies:
            put("%s/%s%04d.%s" % (folder, "MVI_" if prefix == "IMG_" else prefix, number, R.choice(["MOV", "AVI"])),
                size(20 * MB, 600 * MB), clock, **about)
        else:
            put("%s/%s%04d.%s" % (folder, prefix, number, ext), size(low, high), clock, **about)
    return number


# ---------------------------------------------------------------- photos
PHOTOS = "Pictures"
camera(PHOTOS + "/2003", "DSCN", 100, 60, when(2003, 7, 3), 40, low=600 * KB, high=1.5 * MB, place="Duluth", event="Summer at the lake", people="Agnes")
camera(PHOTOS + "/2004-06 Nell and Ivo wedding", "DSCN", 900, 130, when(2004, 6, 12), 2, low=800 * KB, high=2 * MB, place="Duluth", event="Wedding", people="Nell, Ivo")
camera(PHOTOS + "/Honeymoon Skye", "DSCN", 1200, 95, when(2004, 6, 18), 10, low=800 * KB, high=2 * MB, place="Skye", event="Honeymoon", people="Nell, Ivo")
camera(PHOTOS + "/New Folder (2)", "IMG_", 14, 75, when(2006, 2, 4), 90, low=1 * MB, high=3 * MB, place="Duluth", people="Ivo")
camera(PHOTOS + "/Wren", "IMG_", 2210, 150, when(2009, 4, 9), 240, place="Duluth", event="Wren is born", people="Wren")
camera(PHOTOS + "/Wren/first birthday", "IMG_", 3900, 45, when(2010, 4, 9), 1, place="Duluth", event="Birthday", people="Wren")
camera(PHOTOS + "/tobias arrives!!", "IMG_", 5600, 80, when(2012, 1, 22), 30, place="Duluth", event="Tobias is born", people="Tobias")
camera(PHOTOS + "/Moving to Lisbon", "IMG_", 7002, 60, when(2013, 8, 1), 25, place="Lisbon", event="Move to Lisbon", people="Ivo, Wren, Tobias")
camera(PHOTOS + "/Oaxaca clay trip 2016", "DSC_", 310, 140, when(2016, 11, 3), 12, low=5 * MB, high=11 * MB, place="Oaxaca", project="Harrow Clay", event="Oaxaca clay trip")
camera(PHOTOS + "/Oaxaca clay trip 2016/raw", "DSC_", 310, 70, when(2016, 11, 3), 12, ext="NEF", low=24 * MB, high=29 * MB, movies=0, place="Oaxaca", project="Harrow Clay", event="Oaxaca clay trip")
camera(PHOTOS + "/Agnes 80th", "IMG_", 8800, 55, when(2018, 5, 19), 1, place="Duluth", event="Agnes turns 80", people="Agnes")
camera(PHOTOS + "/misc", "IMG_", 100, 110, when(2015, 1, 5), 900)
camera(PHOTOS + "/school play", "IMG_", 4410, 38, when(2019, 12, 13), 1, place="Lisbon", event="School play", people="Wren, Tobias")
for i in range(1, 64):
    put("Pictures/scans/scan%04d.jpg" % i, size(3 * MB, 9 * MB), when(2011, 3), people="Agnes", event="Old family photos", place="Duluth")
for i in range(1, 25):
    put("Pictures/scans/grandpa's slides/slide_%02d.tif" % i, size(28 * MB, 41 * MB), when(2011, 4), people="Walter, Agnes", event="Old family photos")
clock = when(2017, 3, 2)
for i in range(230):
    clock += timedelta(hours=R.randint(3, 150))
    stamp = clock.strftime("%Y%m%d_%H%M%S")
    if R.random() < .06:
        put("Phone backups/Nell phone 2020/DCIM/Camera/VID_%s.mp4" % stamp, size(8 * MB, 300 * MB), clock, place="Lisbon")
    else:
        put("Phone backups/Nell phone 2020/DCIM/Camera/IMG_%s.jpg" % stamp, size(2 * MB, 5 * MB), clock, place="Lisbon")
for i in range(70):
    d = when(R.choice([2017, 2018, 2019, 2020]))
    put("Phone backups/Nell phone 2020/WhatsApp/Media/WhatsApp Images/IMG-%s-WA%04d.jpg" % (d.strftime("%Y%m%d"), R.randint(0, 60)), size(60 * KB, 400 * KB), d)
for i in range(18):
    d = when(2019)
    put("Phone backups/Nell phone 2020/DCIM/Screenshots/Screenshot_%s.png" % d.strftime("%Y%m%d-%H%M%S"), size(200 * KB, 2 * MB), d)
for i, title in enumerate(["agnes tells the lake story", "Wren singing", "glaze idea", "New Recording 4", "New Recording 5", "interview with sra Pimentel"]):
    put("Phone backups/Nell phone 2020/Voice Recorder/%s.m4a" % title, size(1 * MB, 40 * MB), when(2018),
        people={0: "Agnes", 1: "Wren"}.get(i), project={2: "Harrow Clay", 5: "The Salt Ledger"}.get(i))
LIBRARY = "Old MacBook 2011/Users/nell/Pictures/iPhoto Library.photolibrary"
camera(LIBRARY + "/Masters/2012/07/04/20120704-101500", "IMG_", 6100, 70, when(2012, 7, 4), 5, place="Duluth", event="Summer at the lake", people="Wren, Tobias, Agnes")
for i in range(70):
    put(LIBRARY + "/Thumbnails/2012/07/04/thumb_%04d_1024.jpg" % i, size(60 * KB, 200 * KB), when(2012, 7, 6), "mine", place="Duluth")
for name in ["Library.apdb", "Faces.db", "ImageProxies.apdb"]:
    put(LIBRARY + "/Database/" + name, size(1 * MB, 30 * MB), when(2013, 7))

# ---------------------------------------------------------------- Harrow Clay, the pottery studio
CLAY = "Documents/Harrow Clay"
clay = dict(project="Harrow Clay", place="Lisbon")
for year in range(2014, 2021):
    for n in range(1, R.randint(9, 17)):
        put("%s/invoices/%d/HC-%d-%03d.pdf" % (CLAY, year, year, n), size(40 * KB, 180 * KB), when(year), job="Potter", topic="Money", **clay)
    put("%s/accounts/%d income and costs.xlsx" % (CLAY, year), size(30 * KB, 140 * KB), when(year, 12), job="Potter", topic="Money", **clay)
    put("%s/taxes/IRS and recibos %d.pdf" % (CLAY, year), size(200 * KB, 2 * MB), when(year + 1, 4), job="Potter", topic="Tax", **clay)
for name in ["celadon tests", "ash glaze v1", "ash glaze v2", "ash glaze FINAL", "ash glaze final v2", "tenmoku notes", "cone 6 vs cone 10", "glaze recipes master"]:
    put("%s/glazes/%s.%s" % (CLAY, name, R.choice(["docx", "xlsx", "txt"])), size(8 * KB, 90 * KB), when(R.randint(2014, 2019)), topic="Glazes", **clay)
for i in range(1, 48):
    put("%s/glazes/test tiles/tile %03d.jpg" % (CLAY, i), size(1 * MB, 4 * MB), when(R.choice([2015, 2017, 2018])), topic="Glazes", **clay)
for name in ["logo", "logo black", "logo_old", "price tag", "business card", "winter fair poster", "winter fair poster A3"]:
    put("%s/design/%s.%s" % (CLAY, name, R.choice(["ai", "psd", "svg"])), size(300 * KB, 60 * MB), when(R.randint(2014, 2018)), topic="Design", **clay)
for name in ["shelf bracket", "extruder die 3", "slab roller plan", "kiln stand"]:
    put("%s/workshop/%s.%s" % (CLAY, name, R.choice(["dxf", "skp", "stl"])), size(50 * KB, 8 * MB), when(2016), topic="Workshop", **clay)
put(CLAY + "/kiln/firing log.xlsx", 88 * KB, when(2020, 9), topic="Workshop", **clay)
put(CLAY + "/kiln/Kestrel K-70 manual.pdf", 6 * MB, when(2014, 3), "theirs", topic="Workshop", **clay)
put(CLAY + "/lease studio rua das olarias.pdf", 1.4 * MB, when(2014, 2), topic="Contracts", **clay)
for month in range(1, 13):
    put("%s/newsletter/2019-%02d newsletter.docx" % (CLAY, month), size(100 * KB, 3 * MB), when(2019, month), topic="Newsletter", **clay)

# ---------------------------------------------------------------- The Salt Ledger, a novel
NOVEL = "Documents/writing/salt ledger"
novel = dict(project="The Salt Ledger")
for i in range(1, 32):
    put("%s/chapters/ch%02d.docx" % (NOVEL, i), size(20 * KB, 90 * KB), when(R.randint(2008, 2015)), **novel)
for name in ["salt ledger draft 1", "salt ledger draft 2", "salt ledger draft 2 IVO COMMENTS", "salt ledger final", "salt ledger final v2", "salt ledger final v2 REALLY"]:
    put("%s/%s.doc" % (NOVEL, name), size(400 * KB, 2 * MB), when(R.randint(2010, 2016)), people="Ivo" if "IVO" in name else None, **novel)
for name in ["timeline", "characters", "harbour map", "salt tax notes", "agents to try"]:
    put("%s/research/%s.%s" % (NOVEL, name, R.choice(["txt", "docx", "xlsx"])), size(5 * KB, 60 * KB), when(2009), **novel)
for name in ["A history of the salt trade in small ports", "Tidal mills and their owners", "Ledgers and lies - bookkeeping before 1800"]:
    put("%s/research/pdfs/%s.pdf" % (NOVEL, name), size(1 * MB, 30 * MB), when(2009), "theirs", **novel)
for i in range(1, 9):
    put("Documents/writing/short stories/untitled%s.doc" % ("" if i == 1 else " %d" % i), size(20 * KB, 60 * KB), when(R.randint(2002, 2008)), topic="Short stories")

# ---------------------------------------------------------------- the library job
JOB = "Documents/School library"
job = dict(job="School librarian")
for year in range(2005, 2013):
    y = "%d-%02d" % (year, (year + 1) % 100)
    for name in ["reading list grade 3", "reading list grade 5", "book fair budget", "overdue letters", "summer reading"]:
        put("%s/%s/%s.%s" % (JOB, y, name, "xls" if "budget" in name else "doc"), size(25 * KB, 300 * KB), when(year, 9), place="Duluth", **job)
for year in range(2015, 2020):
    for name in ["lista de leituras 4 ano", "clube de leitura", "inventario", "semana do livro"]:
        put("Documents/Biblioteca/%d/%s.%s" % (year, name, "xlsx" if name == "inventario" else "docx"), size(25 * KB, 400 * KB), when(year, 10), place="Lisbon", **job)
    put("Documents/Biblioteca/%d/semana do livro.pptx" % year, size(2 * MB, 30 * MB), when(year, 4), place="Lisbon", event="Book week", **job)

# ---------------------------------------------------------------- family papers, home and school
HOME = "Documents/family"
for name, year, who, place, topic in [
        ("Nell resume 2005.doc", 2005, "Nell", "Duluth", "Work"), ("cv nell harrow 2013 EN.docx", 2013, "Nell", "Lisbon", "Work"),
        ("cv nell harrow 2013 PT.docx", 2013, "Nell", "Lisbon", "Work"), ("mortgage application.pdf", 2006, "Nell, Ivo", "Duluth", "House"),
        ("birth certificate wren.pdf", 2009, "Wren", "Duluth", "Papers"), ("birth certificate tobias.pdf", 2012, "Tobias", "Duluth", "Papers"),
        ("Agnes will and power of attorney.pdf", 2017, "Agnes", "Duluth", "Papers"), ("agnes medication list.docx", 2019, "Agnes", "Duluth", "Health"),
        ("Biscuit vet records.pdf", 2016, "Biscuit", "Lisbon", "Health"), ("residence permit scan.jpg", 2013, "Nell", "Lisbon", "Papers"),
        ("lease lisbon apartment.pdf", 2013, "Nell, Ivo", "Lisbon", "House"), ("family tree.xlsx", 2011, "Agnes, Walter", None, "Family history"),
        ("letter to agnes.doc", 2004, "Agnes", "Skye", "Letters"), ("wedding guest list.xls", 2004, "Nell, Ivo", "Duluth", "Letters"),
        ("wedding speech ivo.doc", 2004, "Ivo", "Duluth", "Letters"), ("passwords.xls", 2010, "Nell", None, "Papers")]:
    put("%s/%s" % (HOME, name), size(30 * KB, 3 * MB), when(year), people=who, place=place, topic=topic,
        event="Wedding" if "wedding" in name else None)
for year in range(2002, 2014):
    put("Documents/taxes/%d/1040 %d.pdf" % (year, year), size(200 * KB, 3 * MB), when(year + 1, 4), topic="Tax", place="Duluth")
    put("Documents/taxes/%d/w2 school %d.pdf" % (year, year), size(50 * KB, 400 * KB), when(year + 1, 2), topic="Tax", place="Duluth", **job)
    for month in R.sample(range(1, 13), 5):
        put("Documents/taxes/%d/receipts/scan%04d.pdf" % (year, R.randint(1, 900)), size(90 * KB, 900 * KB), when(year, month), topic="Tax", place="Duluth")
for month in range(1, 13):
    for year in (2010, 2011):
        put("Documents/bank/statement_%d-%02d.pdf" % (year, month), size(60 * KB, 200 * KB), when(year, month), topic="Money", place="Duluth")
for name in ["kitchen plan v1", "kitchen plan v2", "kitchen quotes", "kitchen plan FINAL"]:
    put("Documents/house/kitchen/%s.%s" % (name, R.choice(["skp", "pdf", "xlsx"])), size(60 * KB, 9 * MB), when(2017), project="Kitchen", place="Lisbon")
camera("Documents/house/kitchen/photos", "IMG_", 9300, 42, when(2017, 6, 1), 80, project="Kitchen", place="Lisbon")
for name in ["plot map", "seed swap list", "watering rota", "minutes march", "minutes june", "grant letter"]:
    put("Documents/community garden/%s.docx" % name, size(20 * KB, 200 * KB), when(2018), project="Community garden", place="Lisbon")
for who, first in (("Wren", 2015), ("Tobias", 2018)):
    for year in range(first, 2021):
        for name in ["volcano project", "book report", "maths worksheet done", "drawing", "boletim"]:
            put("Documents/kids/%s/%d/%s.%s" % (who.lower(), year, name, R.choice(["docx", "pdf", "jpg"])), size(40 * KB, 4 * MB), when(year), people=who, topic="School", place="Lisbon")
for name in ["agnes pierogi", "sourdough", "bacalhau like d. Rosa", "wren birthday cake", "pickles 2014"]:
    put("Documents/recipes/%s.txt" % name, size(1 * KB, 9 * KB), when(R.randint(2006, 2018)), topic="Recipes", people="Agnes" if "agnes" in name else None)

# ---------------------------------------------------------------- films and sound the family made
for name, year, event, who in [("wedding ceremony tape 1", 2004, "Wedding", "Nell, Ivo"), ("wedding ceremony tape 2", 2004, "Wedding", "Nell, Ivo"),
                               ("wren first steps", 2010, None, "Wren"), ("christmas 2010", 2010, "Christmas", "Wren, Agnes"),
                               ("tobias bike", 2017, None, "Tobias"), ("agnes 80th speeches", 2018, "Agnes turns 80", "Agnes")]:
    put("Video/family/%s.%s" % (name, "avi" if year < 2008 else "mov"), size(400 * MB, 6 * GB), when(year), event=event, people=who)
put("Video/family/Christmas edit.imovielibrary/CurrentVersion.imovielibrary", 4 * MB, when(2011, 1), event="Christmas")
for i in range(1, 7):
    put("Video/family/Christmas edit.imovielibrary/12-25-10/Original Media/clip %02d.mov" % i, size(100 * MB, 900 * MB), when(2010, 12, 25), event="Christmas")

# ---------------------------------------------------------------- things available elsewhere
theirs = dict(truth="theirs")
ARTISTS = [("The Paper Lanterns", "Low Tide Radio", 11, "mp3"), ("Marta Quill", "Nine Small Rooms", 9, "m4a"), ("Ostrich Parade", "Greatest Bits", 16, "mp3"),
           ("Sable & Finch", "Winter Almanac", 12, "mp3"), ("Tomas Ferro", "Fado para Ninguem", 10, "flac"), ("Various Artists", "Kitchen Dance 7", 18, "mp3")]
WORDS = "Harbor Glass Monday Lantern Copper Letters Slow River Orchard Window Paper Ghost Yellow Station Northern Sparrow Hollow Bright".split()
for artist, album, tracks, ext in ARTISTS:
    for n in range(1, tracks + 1):
        put("Music/iTunes/iTunes Media/Music/%s/%s/%02d %s %s.%s" % (artist, album, n, R.choice(WORDS), R.choice(WORDS), ext), size(3 * MB, 11 * MB) * (5 if ext == "flac" else 1), when(2008), topic="Music", **theirs)
put("Music/iTunes/iTunes Library.xml", 3 * MB, when(2013, 6), topic="Music")
for i, name in enumerate(["ivo piano practice", "ivo piano practice 2", "Song for Wren", "Song for Wren (mix 3)"]):
    put("Music/ivo recordings/%s.wav" % name, size(20 * MB, 90 * MB), when(2009), people="Ivo", topic="Music")
for name in ["The.Glass.Harbor.2009.1080p.BluRay.x264-NOPE.mkv", "Moth.Season.2014.720p.WEB-DL.mp4", "Cartographers.S01E01.HDTV.x264.avi",
             "Cartographers.S01E02.HDTV.x264.avi", "Cartographers.S01E03.HDTV.x264.avi", "A Goose Called Tuesday (2011).m4v"]:
    put("Video/Movies/" + name, size(700 * MB, 9 * GB), when(2015), topic="Films", **theirs)
for name in ["The Lighthouse Keeper's Arithmetic - P. Dunmore.epub", "Mud and Fire - a potter's handbook.epub", "Saramar - Contos.mobi", "Teach Yourself Portuguese.pdf"]:
    put("Books/" + name, size(400 * KB, 40 * MB), when(2014), topic="Books", **theirs)
for name, s in [("Firefly Browser Setup 3.6.exe", 8), ("printer_driver_mg5200_win.exe", 60), ("OpenLetters_3.3_Win_x86_install.exe", 150), ("vlx-2.0.8.dmg", 40),
                ("GlazeCalc-1.2.dmg", 22), ("ubuntoo-12.04-desktop-amd64.iso", 700), ("Skylark.dmg", 45), ("7zap920.msi", 1)]:
    put("Downloads/" + name, s * MB, when(R.randint(2010, 2014)), **theirs)
for name in ["1-s2.0-S0272884215001234-main.pdf", "nihms-482011.pdf", "ticket-confirmation-883121.pdf", "document.pdf", "document (1).pdf", "download.jpg", "images (3).jpg",
             "form_I-485_blank.pdf", "Pattern - child apron.pdf", "boarding pass LIS-DLH.pdf", "attachments.zip", "IMG_5521.JPG", "Untitled.png"]:
    mine = name in ("ticket-confirmation-883121.pdf", "boarding pass LIS-DLH.pdf", "attachments.zip", "IMG_5521.JPG", "document (1).pdf")
    put("Downloads/" + name, size(80 * KB, 5 * MB), when(R.randint(2012, 2019)), "mine" if mine else "theirs")

DELL = "Old Dell/C drive"
for i in range(170):
    put("%s/WINDOWS/%s/%s%02d.%s" % (DELL, R.choice(["system32", "system32/drivers", "inf", "Fonts"]), R.choice(["ms", "kb", "nt", "wn", "sy"]) + R.choice(["core", "disp", "net", "snd", "usr"]), i, R.choice(["dll", "sys", "inf", "ttf", "exe"])), size(4 * KB, 3 * MB), when(2004, 8), **theirs)
for app, n in [("OpenLetters 2", 60), ("PhotoStudio SE", 45), ("Common Files/Shared", 25)]:
    for i in range(n):
        put("%s/Program Files/%s/%s%02d.%s" % (DELL, app, R.choice(["res", "lib", "help", "tmpl"]), i, R.choice(["dll", "dat", "chm", "gif", "xml", "wav"])), size(2 * KB, 4 * MB), when(2004, 9), **theirs)
WINHOME = DELL + "/Documents and Settings/Nell"
for i in range(1, 15):
    put("%s/My Documents/Doc%d.doc" % (WINHOME, i), size(20 * KB, 60 * KB), when(R.randint(2002, 2006)))
for name, year in [("christmas letter 2002.doc", 2002), ("christmas letter 2003.doc", 2003), ("christmas letter 2005.doc", 2005), ("thesis chapter 3.doc", 2002), ("budget.xls", 2005)]:
    put("%s/My Documents/%s" % (WINHOME, name), size(25 * KB, 400 * KB), when(year), event="Christmas" if "christmas" in name else None, place="Duluth")
put(WINHOME + "/Local Settings/Application Data/Microsoft/Outlook/Outlook.pst", 640 * MB, when(2007, 1), topic="Mail")
for i in range(40):
    put("%s/Local Settings/Temporary Internet Files/Content.IE5/K%dQ/%s[1].%s" % (WINHOME, i % 4, R.choice(WORDS).lower() + str(i), R.choice(["gif", "js", "css", "htm"])), size(500, 60 * KB), when(2006), **theirs)

MAC = "Old MacBook 2011"
for app in ["Skylark", "GlazeCalc", "OpenLetters"]:
    for rel in ["Info.plist", "PkgInfo", "MacOS/" + app, "Resources/AppIcon.icns", "Resources/en.lproj/Main.nib", "Resources/pt.lproj/Main.nib", "Frameworks/Core.framework/Core", "_CodeSignature/CodeResources"]:
        put("%s/Applications/%s.app/Contents/%s" % (MAC, app, rel), size(300, 20 * MB), when(2012), **theirs)
MACHOME = MAC + "/Users/nell"
for i in range(45):
    put("%s/Library/Caches/com.example.skylark/fsCachedData/%08X" % (MACHOME, R.getrandbits(32)), size(1 * KB, 900 * KB), when(2013), **theirs)
for i in range(12):
    put("%s/Library/Mail/V2/POP-nell/INBOX.mbox/Messages/%d.emlx" % (MACHOME, 1000 + i), size(3 * KB, 900 * KB), when(2012), topic="Mail")
put(MACHOME + "/Library/Keychains/login.keychain", 240 * KB, when(2013), topic="Papers")
put(MACHOME + "/.ssh/id_rsa", 1675, when(2012))
put(MACHOME + "/Library/Application Support/Firefox/Profiles/x1.default/places.sqlite", 10 * MB, when(2013))
put(MACHOME + "/Library/Application Support/AddressBook/nell contacts.vcf", 220 * KB, when(2013), topic="Contacts")
SITE = MACHOME + "/Sites/harrowclay-site"
for name in ["index.html", "about.html", "shop.html", "style.css", "shop.js", "package.json", "README.md"]:
    put(SITE + "/" + name, size(1 * KB, 40 * KB), when(2013, 5), project="Harrow Clay", topic="Website")
PACKAGES = ["left-shelf", "tiny-router", "colorwheel", "mdast-ish", "async-kiln", "is-evenly"]
for package in PACKAGES:
    for rel in ["package.json", "README.md", "LICENSE", "index.js", "lib/main.js", "lib/util.js", "test/test.js"]:
        put("%s/node_modules/%s/%s" % (SITE, package, rel), size(300, 30 * KB), when(2013, 5), content="npm-%s-%s" % (package, rel), **theirs)
for name in ["config", "HEAD", "description", "objects/pack/pack-1.pack", "objects/pack/pack-1.idx"]:
    put(SITE + "/.git/" + name, size(100, 2 * MB), when(2013, 5), project="Harrow Clay", topic="Website")
for rel in ["README.md", "LICENSE", "setup.py", "glazelib/__init__.py", "glazelib/chem.py", "glazelib/data.json", "docs/index.md", "tests/test_chem.py"]:
    put("Downloads/glazelib-master/" + rel, size(300, 80 * KB), when(2015, 2), **theirs)
for i in range(9):
    put("fonts/%s.ttf" % ["Alder", "Alder Bold", "Quillmark", "Brine", "Brine Italic", "Tessera", "Moss Sans", "Moss Sans Bold", "Pilcrow"][i], size(30 * KB, 300 * KB), when(2014), **theirs)

# ---------------------------------------------------------------- folders that say nothing
for i in range(26):
    put("stuff/%s%s" % (R.choice(["a", "tmp", "x", "new", "asdf", "old", "misc"]), "%d.%s" % (i, R.choice(["doc", "pdf", "jpg", "txt", "zip"]))), size(10 * KB, 6 * MB), when(R.randint(2004, 2018)))
for i in range(12):
    put("stuff/recovered/FILE%04d.CHK" % i, size(32 * KB, 9 * MB), when(2008))
put("to sort/New Text Document.txt", 1200, when(2007))
put("to sort/New Text Document (2).txt", 0, when(2007))
put("to sort/nota para mi\u0301.txt", 900, when(2016), place="Oaxaca")
put("to sort/\u00e9t\u00e9 \u2013 no\u00ebl \U0001F384.jpg", 2 * MB, when(2014, 12, 26), event="Christmas")

# ---------------------------------------------------------------- backups inside backups
for start, target in [("Pictures/2004-06 Nell and Ivo wedding/", DELL + "/Documents and Settings/Nell/My Documents/My Pictures/wedding/"),
                      ("Pictures/Wren/", MACHOME + "/Pictures/from camera/"),
                      ("Documents/writing/salt ledger/", MACHOME + "/Documents/salt ledger/"),
                      ("Documents/writing/salt ledger/", "backup/backup of backup 2015/salt ledger/"),
                      ("Documents/family/", "backup/backup of backup 2015/family/"),
                      ("Documents/taxes/", "backup/taxes old/"),
                      ("Pictures/Oaxaca clay trip 2016/", "backup/LACIE/oaxaca/")]:
    for old in [p for p in list(BY_PATH) if p.startswith(start)]:
        copy_of(old, target + old[len(start):])
for i, old in enumerate([p for p in list(BY_PATH) if p.startswith("Pictures/Agnes 80th/")]):  # copies under new names
    copy_of(old, "to sort/for agnes slideshow/%03d.jpg" % i)
    BY_PATH.get("to sort/for agnes slideshow/%03d.jpg" % i, {})["modified"] = when(2018, 6).strftime("%Y-%m-%dT%H:%M:%S")

# What computers leave around, including the '._' files a Mac writes on exFAT
for folder in sorted({p.rpartition("/")[0] for p in BY_PATH}):
    if R.random() < .3:
        put(folder + "/.DS_Store", 6148 * R.choice([1, 1, 2]), when(2019), **theirs)
    if "Pictures" in folder and "Old" not in folder and R.random() < .3:
        put(folder + "/Thumbs.db", size(20 * KB, 500 * KB), when(2009), **theirs)
for path in [p for p in list(BY_PATH) if p.startswith(("Downloads/", "Documents/Harrow Clay/", "Pictures/Oaxaca"))]:
    folder, _, name = path.rpartition("/")
    if name != ".DS_Store" and R.random() < .8:
        put("%s/._%s" % (folder, name) if folder else "._" + name, 4096, datetime.strptime(BY_PATH[path]["modified"], "%Y-%m-%dT%H:%M:%S"), **theirs)

if __name__ == "__main__":
    ROWS.sort(key=lambda row: row["path"])
    with open(HERE / "files.tsv", "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, ["path", "size", "modified", "truth", "content", "about"], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(ROWS)
    print("%d files, %.0f GB if they were real" % (len(ROWS), sum(row["size"] for row in ROWS) / 1e9))

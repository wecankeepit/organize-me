"""Invent files with real contents behind names that say little, and the true answers beside them.

    python3 examples/invented/contents.py /tmp/nell          # writes /tmp/nell/files and /tmp/nell/truth.jsonl

Nell Harrow again, a potter and librarian who does not exist, and everybody and everything in these files is made up. About a third lie in heaps
where neighbors have nothing in common. The answers never repeat the file's name, so only the contents can give them.
"""
import json
import os
import random
import struct
import sys
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

R = random.Random(414)
MONTHS = "January February March April May June July August September October November December".split()
TRUTH = []


# ---------------------------------------------------------------- writing real files
def docx(path, text, title=None, author=None):
    body = "".join("<w:p><w:r><w:t>%s</w:t></w:r></w:p>" % escape(line) for line in text.split("\n"))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>%s</w:body></w:document>' % body)
        z.writestr("docProps/core.xml", "<cp:coreProperties>%s%s</cp:coreProperties>" % (
            "<dc:title>%s</dc:title>" % escape(title) if title else "", "<dc:creator>%s</dc:creator>" % escape(author) if author else ""))


def xlsx(path, rows, sheet="Sheet1"):
    words = [str(c) for row in rows for c in row]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="%s" sheetId="1"/></sheets></workbook>' % escape(sheet))
        z.writestr("xl/sharedStrings.xml", "<sst>%s</sst>" % "".join("<si><t>%s</t></si>" % escape(w) for w in words))


def pdf(path, text, title=None, author=None):
    lines = []
    for line in text.split("\n"):
        while len(line) > 90:
            cut = line.rfind(" ", 0, 90)
            lines.append(line[:cut])
            line = line[cut + 1:]
        lines.append(line)
    safe = lambda s: s.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")  # noqa: E731
    page = zlib.compress(b"BT /F1 11 Tf 60 780 Td 14 TL " + b" T* ".join(b"(" + safe(x) + b") Tj" for x in lines) + b" ET")
    info = b"<< " + (b"/Title (" + safe(title) + b") " if title else b"") + (b"/Author (" + safe(author) + b") " if author else b"") + b">>"
    parts = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> >> >> >>",
             b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(page) + page + b"\nendstream", info]
    out, at = b"%PDF-1.4\n", []
    for n, part in enumerate(parts, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % n + part + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at)
    Path(path).write_bytes(out + b"trailer << /Size 6 /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF" % start)


def jpg(path, made, place, camera=("Canon", "PowerShot A620")):
    """A camera's details around one grey dot: there is nothing to see in it."""
    def rational(x):
        d, m = int(abs(x)), abs(x) % 1 * 60
        return struct.pack("<6I", d, 1, int(m), 1, int(m % 1 * 6000), 100)
    strings = [camera[0].encode() + b"\0", camera[1].encode() + b"\0", made.strftime("%Y:%m:%d %H:%M:%S").encode() + b"\0"]
    base = 8 + 2 + 5 * 12 + 4 + 2 + 12 + 4 + 2 + 4 * 12 + 4
    at = [base, base + len(strings[0]), base + len(strings[0]) + len(strings[1])]
    gps_data = at[2] + len(strings[2])
    more, gps = 8 + 2 + 5 * 12 + 4, 8 + 2 + 5 * 12 + 4 + 2 + 12 + 4
    row = lambda tag, kind, count, value: struct.pack("<HHII", tag, kind, count, value)  # noqa: E731
    letter = lambda c: struct.unpack("<I", c + b"\0\0\0")[0]  # noqa: E731
    tiff = b"II*\0" + struct.pack("<IH", 8, 5) + row(0x10F, 2, len(strings[0]), at[0]) + row(0x110, 2, len(strings[1]), at[1])
    tiff += row(0x132, 2, len(strings[2]), at[2]) + row(0x8769, 4, 1, more) + row(0x8825, 4, 1, gps) + bytes(4)
    tiff += struct.pack("<H", 1) + row(0x9003, 2, len(strings[2]), at[2]) + bytes(4)
    tiff += struct.pack("<H", 4) + row(1, 2, 2, letter(b"N" if place[0] > 0 else b"S")) + row(2, 5, 3, gps_data)
    tiff += row(3, 2, 2, letter(b"E" if place[1] > 0 else b"W")) + row(4, 5, 3, gps_data + 24) + bytes(4) + b"".join(strings) + rational(place[0]) + rational(place[1])
    exif = b"Exif\0\0" + tiff
    Path(path).write_bytes(b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + b"\xff\xd9")


def mail(path, sender, to, subject, date, text):
    Path(path).write_text("From: %s\nTo: %s\nSubject: %s\nDate: %s\nMIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n\n%s\n" % (
        sender, to, subject, date.strftime("%a, %d %b %Y %H:%M:%S +0000"), text), encoding="utf-8")


# ---------------------------------------------------------------- what is in them: (text, facts)
def some_date(first, last):
    return datetime(R.randint(first, last), R.randint(1, 12), R.randint(1, 28), R.randint(8, 20), tzinfo=timezone.utc)


def spoken(d):
    return R.choice(["%d %s %d" % (d.day, MONTHS[d.month - 1], d.year), "%s %d, %d" % (MONTHS[d.month - 1], d.day, d.year)])


def invoice(d):
    buyer = R.choice(["Cafe Pimentel", "Loja da Maré", "Hotel Farol Azul", "Rosa Quintela", "Galeria Ostra", "Thistle & Rye"])
    goods = R.sample(["dinner plates, celadon", "espresso cups", "serving bowls, ash glaze", "vases, tall", "tiles 10x10", "teapots"], 2)
    n = R.randint(1, 40)
    return ("HARROW CLAY\nRua das Olarias 18, Lisboa\nInvoice %d/%03d\nDate: %s\nBill to: %s\n%d x %s\n%d x %s\nTotal due: EUR %d.00\nThank you! Payment within 30 days." % (
        d.year, n, spoken(d), buyer, R.randint(4, 40), goods[0], R.randint(2, 12), goods[1], R.randint(90, 1900)),
        dict(project="Harrow Clay", place="Lisbon", home="here"))


def chapter(d, n=[0]):
    n[0] += 1
    line = R.choice(["The harbour master counted the barrels twice and wrote the smaller number.", "Isolde Marr had never trusted a ledger that balanced on the first try.",
                     "By noon the salt had crusted on the ropes, and the excise men were still asleep.", "\"You wrote it down?\" said Corin. \"Then we are both hanged.\""])
    return ("Chapter %s\n\n%s She closed the shutters against the wind off the pans and listened for the cart.\nIsolde set the ledger on the table, the one with the false spine, and Corin looked at everything in the room except that." % (
        ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"][n[0] % 10], line), dict(project="The Salt Ledger", home="here"))


def library(d):
    what = R.choice(["Overdue books, grade %d" % R.randint(2, 6), "Summer reading, grade %d" % R.randint(2, 6), "Book fair volunteers", "Minutes, library committee", "New shelving request"])
    return ("Birchwater Elementary School Library, Duluth MN\n%s\n%s\nPrepared by N. Harrow, librarian\n%s" % (what, spoken(d), R.choice([
        "Please return the listed titles by Friday. Families may also bring them to the front office.",
        "Present: Harrow, Lindqvist, Okafor. The committee agreed to extend opening hours during the book fair.",
        "Read any four of these before school starts, and tell us which one you would give to a friend."])), dict(project="School library", place="Duluth", home="here"))


def homework(d):
    who = R.choice(["Wren", "Wren", "Wren", "Tobias"])
    return ("%s Harrow   Class %dB   %s\n%s" % (who, R.randint(3, 6), spoken(d), R.choice([
        "Volcanoes\nA volcano is a hole where the earth lets the hot stuff out. My model used vinegar and it went on the carpet.",
        "Book report: The Owl Who Kept Bees\nI liked the owl. I did not like the ending because the bees leave.",
        "Os Descobrimentos\nOs navegadores sa\u00edram de Lisboa em barcos chamados caravelas. A viagem era muito longa e perigosa."])), dict(person=who, home="here"))


def agnes(d):
    return ("Duluth, %s\nDear Nell,\n%s\nWear a hat.\nLove, Mom (Agnes)" % (spoken(d), R.choice([
        "The lake froze early and your father's old skates turned up in the shed. I gave them to the Lindqvist boy.",
        "Doctor Ames says the new pills are working. I still make the pierogi by hand, whatever he thinks about standing.",
        "I found the photograph of Walter on the ore dock. He looks cross because the hat was borrowed."])), dict(person="Agnes", place="Duluth", home="here"))


def wedding(d):
    d = datetime(2004, R.randint(1, 6), R.randint(1, 28), 12, tzinfo=timezone.utc)
    return (R.choice(["Seating, June 12\nTable 1: Agnes, Walter's sister May, the Bergs\nTable 2: Ivo's cousins from Skye\nTable 3: the kiln crowd\nAsk the hall about candles.",
                      "Dear Father Dunn,\nIvo and I would like to be married at St. Brendan's on June 12, 2004, at two o'clock. Agnes will bring the flowers.\nNell Harrow",
                      "Caterer quote for the wedding of Nell and Ivo, June 12, 2004, Duluth\n85 guests, whitefish or mushroom pie, cake by others: $2,340"]), dict(project="Wedding", person="Ivo", place="Duluth", home="here"), d)


def garden(d):
    return ("Community garden, Horta da Graça, Lisboa\nMinutes of %s\nPresent: Nell, Dona Rosa, Hugo, Samir\n%s" % (spoken(d), R.choice([
        "The hose is mended. Plot 7 is free from March. Hugo will ask the parish about the compost.", "Watering rota for July agreed. Someone is feeding the cats in the shed again.",
        "The grant letter must go out by the 15th. Dona Rosa keeps the seed box this winter."])), dict(project="Community garden", place="Lisbon", home="here"))


def recipe(d):
    return (R.choice(["Sourdough\n500 g flour, 350 g water, 100 g starter, 10 g salt. Fold every half hour, four times. Overnight in the fridge.",
                      "Bacalhau the way Dona Rosa does it\nSoak the cod two days, change the water. Potatoes in matchsticks, eggs at the very end, off the heat!",
                      "Pickles\nSmall cucumbers, dill, garlic, 5% brine. Ready after ten days on the shelf by the kiln."]), dict(home="here"))


def paper(d):
    a, n = R.choice([("Thermal shock in cone 6 stoneware bodies", "Journal of Invented Ceramics"), ("Salt taxation and smuggling in small Atlantic ports", "Annals of Imaginary History"),
                     ("Reading habits of children in bilingual schools", "Quarterly of Made-up Pedagogy")]), R.randint(100, 999)
    return ("%s\nP. Dunmore, L. Achterberg, S. Oyelaran\n%s %d (%d) %d-%d\nhttps://doi.org/10.5555/inv.%d.%d\nAbstract. We examine a sample of %d cases and find that earlier estimates were too high. Keywords: method, sample, review." % (
        a[0], a[1], R.randint(3, 40), d.year, n, n + 14, d.year, n, R.randint(40, 900)), dict(home="elsewhere"))


def manual(d):
    return ("%s\nOwner's manual, edition %d\nRead all safety instructions before use. Keep this manual for later reference.\n1. Unpacking  2. Installation  3. First firing or first use  4. Cleaning  5. Warranty\n(c) %d %s" % (
        R.choice(["Kestrel K-70 electric kiln", "Brightmoor dishwasher BD-6", "Orrin slab roller 24"]), R.randint(1, 5), d.year, R.choice(["Kestrel Kilns Inc.", "Brightmoor GmbH", "Orrin Tools"])), dict(home="elsewhere"))


def ticket(d):
    return ("BOARDING PASS / CART\u00c3O DE EMBARQUE\nHARROW/NELL MS\nLIS Lisbon - %s\nFlight FT%d  %s  Seat %d%s\nGate closes 20 minutes before departure" % (
        R.choice(["DLH Duluth", "OAX Oaxaca", "EDI Edinburgh"]), R.randint(100, 999), spoken(d), R.randint(3, 31), R.choice("ACDF")), dict(person="Nell", home="here"))


HEAP = [homework, agnes, wedding, garden, recipe, paper, manual, ticket, invoice, library]
WHO = {"Nell": "Nell Harrow <nell@harrowclay.example>", "Hugo": "Hugo Vaz <hugo@horta.example>", "Rosa": "Rosa Quintela <rosa@horta.example>"}
PLACES = {"Lisbon": (38.713, -9.128), "Oaxaca": (17.066, -96.722), "Duluth": (46.787, -92.1), "Skye": (57.273, -6.215)}


def make(folder):
    top = Path(folder)
    if top.exists() and any(top.iterdir()):
        raise SystemExit("%s is not empty, so nothing was written." % top)
    files = top / "files"

    def put(where, name, kind, first=2003, last=2019, writer=None):
        made = some_date(first, last)
        text, facts, *own = kind(made)
        made = own[0] if own else made
        path = files / where / name
        path.parent.mkdir(parents=True, exist_ok=True)
        end = name.rpartition(".")[2]
        if end == "docx":
            docx(path, text, author=R.choice(["Nell", "Owner", None]) if facts["home"] == "here" else None)
        elif end == "pdf":
            pdf(path, text, title=text.split("\n")[0] if facts["home"] == "elsewhere" else None)
        elif end == "xlsx":
            xlsx(path, [line.split(", ") for line in text.split("\n")])
        else:
            path.write_text(text, encoding="utf-8")
        note(path, made, facts, kind.__name__)

    def note(path, made, facts, about):
        os.utime(path, (made.timestamp(), made.timestamp()))
        TRUTH.append(dict(path=path.relative_to(files).as_posix(), about=about, made=made.strftime("%Y-%m-%d"), **facts))

    for i in range(40):
        put("scans 2/out", "scan%04d.pdf" % (i * 3 + 11), invoice, 2014, 2019)
    for i in range(24):
        put("USB stick/new", "new %02d.docx" % i, chapter, 2008, 2015)
    for i in range(26):
        put("C drive/work/%d" % (2006 + i % 4), "Doc%d.docx" % (i + 1), library, 2006, 2009)
    for i in range(18):
        put("kids pc/My Documents", "untitled%d.%s" % (i, R.choice(["docx", "txt"])), homework, 2015, 2019)
    for i in range(20):
        put("Downloads", "%d.pdf" % R.randint(10 ** 6, 10 ** 7), R.choice([paper, paper, manual]), 2009, 2018)
    for i in range(6):
        put("Downloads", "document (%d).pdf" % i, ticket, 2013, 2019)
    for i in range(55):
        put("stuff", "%s%d.%s" % (R.choice(["a", "x", "tmp", "old", "misc"]), i, R.choice(["docx", "pdf", "txt", "xlsx"])), R.choice(HEAP))
    for i in range(35):
        put("desktop backup/to sort", "New Text Document (%d).%s" % (i, R.choice(["txt", "docx"])), R.choice(HEAP))
    for i in range(18):
        made = datetime(2018, 3, 1, 9, tzinfo=timezone.utc) + timedelta(days=i * 9)
        path = files / "saved mail" / ("message%d.eml" % (i + 200))
        path.parent.mkdir(parents=True, exist_ok=True)
        text, facts = garden(made)
        sender, to = R.sample(["Nell", "Hugo", "Rosa"], 2)
        mail(path, WHO[sender], WHO[to], R.choice(["the hose", "plot 7", "Re: compost", "grant letter"]), made, "Hi %s,\n%s\n%s" % (to, text.split("\n")[-1], sender))
        note(path, made, dict(facts, place=None), "mail")
    for where, start, count, place in (("camera/100CANON", datetime(2008, 7, 2), 20, "Duluth"), ("camera/100CANON", datetime(2010, 6, 18), 15, "Skye"),
                                       ("camera/101CANON", datetime(2016, 11, 3), 23, "Oaxaca")):
        for i in range(count):
            made = (start + timedelta(hours=9 * i)).replace(tzinfo=timezone.utc)
            path = files / where / ("IMG_%04d.JPG" % (len(TRUTH) + 1000))
            path.parent.mkdir(parents=True, exist_ok=True)
            lat, lon = PLACES[place]
            jpg(path, made, (lat + R.random() / 50, lon + R.random() / 50))
            note(path, made, dict(place=place, home="here"), "photo")
    with open(top / "truth.jsonl", "w", encoding="utf-8") as out:
        for row in TRUTH:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(TRUTH)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print("%d files written to %s" % (make(sys.argv[1]), sys.argv[1]))

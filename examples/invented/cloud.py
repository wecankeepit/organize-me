"""An invented writer's laptop, backup drive and Google Drive, to try cloud drives and versions.

    python3 examples/invented/cloud.py /tmp/writer
    python3 -m organize_me run /tmp/writer/laptop/* "/tmp/writer/OLD BACKUP" --work private/writer --pause none --computer "Ada's laptop"
    python3 -m organize_me cloud /tmp/writer/answers/page-1.json --work private/writer        # says which page comes next
    python3 -m organize_me cloud /tmp/writer/answers/page-2.json --work private/writer
    python3 -m organize_me maps --work private/writer --title "Example: an invented writer's finished work and drafts" --invented

On the laptop is everything that went into her books and talks. In her Google Drive she keeps only what is finished, and a few Google Docs. The answers have the
form that Google documents for its connector (search_files). The true roles are in truth(), by place and path.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent.parent), str(Path(__file__).resolve().parent)]
from sparse import sparse  # noqa: E402

FINAL, LATEST, WORKING, BACKUP, ARCHIVE = "Final version", "Latest version", "Working version", "Only in a backup", "In an archive"
GOOGLE = "application/vnd.google-apps."
TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "jpg": "image/jpeg", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
         "gdoc": GOOGLE + "document", "gsheet": GOOGLE + "spreadsheet"}

# place, path, size, day, role. Files of one size and name are copies.
FILES = [
    ("laptop", "Documents/Books/Lantern Harbour/drafts/lantern harbour v1.docx", 81231, "2016-02-03", WORKING),
    ("laptop", "Documents/Books/Lantern Harbour/drafts/lantern harbour v2.docx", 94817, "2016-09-20", WORKING),
    ("laptop", "Documents/Books/Lantern Harbour/drafts/lantern harbour v3 comments.docx", 97903, "2017-01-11", WORKING),
    ("laptop", "Documents/Books/Lantern Harbour/Lantern Harbour final.docx", 99127, "2017-05-02", FINAL),
    ("laptop", "Documents/Books/Lantern Harbour/Lantern Harbour.pdf", 1204511, "2017-05-02", FINAL),
    ("laptop", "Documents/Books/Lantern Harbour/Lantern Harbour second edition.docx", 101377, "2021-03-09", None),
    ("laptop", "Documents/Books/Lantern Harbour/chapter 1.docx", 20111, "2016-01-05", None),
    ("laptop", "Documents/Books/Lantern Harbour/chapter 2.docx", 21333, "2016-01-19", None),
    ("laptop", "Documents/Books/Glass Orchard/glass orchard draft 1.docx", 50123, "2019-04-01", WORKING),
    ("laptop", "Documents/Books/Glass Orchard/glass orchard draft 2.docx", 63457, "2020-06-11", LATEST),
    ("laptop", "Documents/Talks/tide tables talk 2018-03-01 draft.pptx", 300121, "2018-03-01", WORKING),
    ("laptop", "Documents/Talks/tide tables talk 2018-03-09 draft.pptx", 310333, "2018-03-09", WORKING),
    ("laptop", "Documents/Talks/Tide Tables Talk.pptx", 322777, "2018-03-12", FINAL),
    ("laptop", "Documents/Papers/Invoice Quill Press 2018-01.pdf", 30011, "2018-01-31", None),
    ("laptop", "Documents/Papers/Invoice Quill Press 2018-02.pdf", 30219, "2018-02-28", None),
    ("laptop", "Documents/Papers/scan (1).pdf", 401113, "2018-05-01", None),
    ("laptop", "Documents/Papers/scan (2).pdf", 402227, "2018-05-01", None),
    ("laptop", "Documents/Archive/Tenants association/Letter to the council.docx", 18011, "2012-10-10", ARCHIVE),
    ("laptop", "Documents/cover letter.docx", 17977, "2015-01-10", None),
    ("laptop", "Pictures/2017 harbour/IMG_2201.jpg", 2400113, "2017-07-01", None),
    ("laptop", "Pictures/2017 harbour/IMG_2202.jpg", 2500457, "2017-07-01", None),
    ("backup", "Documents/Books/Lantern Harbour/drafts/lantern harbour v1.docx", 81231, "2016-02-03", WORKING),
    ("backup", "Documents/Books/Lantern Harbour/drafts/lantern harbour v2.docx", 94817, "2016-09-20", WORKING),
    ("backup", "Documents/Poems/Winter ferry.docx", 23457, "2009-12-01", BACKUP),
    ("backup", "Documents/Poems/Nine swans.docx", 24571, "2010-02-01", BACKUP),
    # In Google Drive the day is often the one of the upload.
    ("drive", "Finished/Lantern Harbour.pdf", 1204511, "2017-06-15", FINAL),
    ("drive", "Finished/Tide Tables Talk.pptx", 322777, "2018-03-12", FINAL),
    ("drive", "Pictures/IMG_2201.jpg", 2400113, "2020-01-01", None),
    ("drive", "Ideas for the next book.gdoc", None, "2022-02-02", None),
    ("drive", "Submissions.gsheet", None, "2021-02-02", None),
    ("shared", "Choir programme.pdf", 88123, "2019-12-01", None),
]
PLACES = {"laptop": "laptop", "backup": "OLD BACKUP"}


def truth():
    """{(place, path): role or None}. A finished file and its copies have one role."""
    return {(place, path): role for place, path, _, _, role in FILES}


def moment(day):
    return datetime.strptime(day, "%Y-%m-%d").replace(hour=12, tzinfo=timezone.utc)


def answers(per_page=5):
    """The pages that the connector would give. Folders come among the files, in no order."""
    folders, out = {"": "0Aroot"}, []

    def folder(path):
        if path not in folders:
            above, _, name = path.rpartition("/")
            up = folder(above)
            folders[path] = "folder%d" % len(folders)
            out.append({"id": folders[path], "title": name, "mimeType": GOOGLE + "folder", "parentId": up, "createdTime": "2017-06-01T08:00:00Z", "modifiedTime": "2017-06-01T08:00:00.000Z", "owner": "ada@example.com"})
        return folders[path]

    for number, (place, path, size, day, _) in enumerate(FILES):
        if place not in ("drive", "shared"):
            continue
        above, _, name = path.rpartition("/")
        stem, _, ext = name.rpartition(".")
        f = {"id": "file%d" % number, "title": stem if ext in ("gdoc", "gsheet") else name, "mimeType": TYPES[ext], "modifiedTime": moment(day).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "createdTime": "2017-06-15T08:00:00.000Z", "owner": "ada@example.com"}
        if size:
            f["fileSize"] = str(size)
        if place == "shared":
            f.update(parentId="elsewhere", owner="bo@example.com", sharedWithMeTime="2019-12-02T10:00:00Z")
        else:
            f["parentId"] = folder(above)
        out.append(f)
    out.reverse()
    pages = [out[i:i + per_page] for i in range(0, len(out), per_page)]
    return [{"files": page, **({"nextPageToken": "token-%d" % (n + 2)} if n + 1 < len(pages) else {})} for n, page in enumerate(pages)]


def make(folder):
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit("%s is not empty, so nothing was written." % folder)
    for place, path, size, day, _ in FILES:
        if place not in PLACES:
            continue
        to = folder / PLACES[place] / path
        to.parent.mkdir(parents=True, exist_ok=True)
        mark = ("%s %d invented " % (to.name, size)).encode()
        with open(to, "wb") as out:
            sparse(out)
            out.write(mark)
            out.seek(size - len(mark))
            out.write(mark)
        os.utime(to, (moment(day).timestamp(),) * 2)
    (folder / "answers").mkdir()
    for n, page in enumerate(answers(), 1):
        (folder / "answers" / ("page-%d.json" % n)).write_text(json.dumps(page, indent=1), "utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    make(sys.argv[1])
    print("Written: %s" % sys.argv[1])

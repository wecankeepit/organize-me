"""Files as they really lie about: titles left over from a template or an older document, letterheads, programs, settings, mail archives and Word's field codes.

Each entry of FILES says what a careful person would accept as its title:
  a text      a title that is right. None at all is accepted too, if the file then waits for a reader
  KEEP        the name of the file says it, so no other title may take its place
  READ        the name doesn't tell it: a reader has to
  NONE        a program's file. Any title is wrong
"""
from pathlib import Path

import contents

KEEP, READ, NONE = "keep", "read", "none"
LETTER = "\n%s\n\nDear Orla,\nthank you for the plums. The ladder is back in the shed and the gate is mended. We hope to come over again before the frost, and will bring the jars.\nYours, Tam"
HEAD = "Tarn Hill Beekeepers\n12 Mill Street, Fennick\nPhone (555) 010-0147\n"
LINK = 'HYPERLINK "http://hives.example.org/list" \\l "top" '
MAIL = "From: Tam Orrin <tam@hives.example.org>\nTo: Orla Finch <orla@example.net>\nSubject: %s\nDate: Tue, %d Mar %d 10:00:00 +0000\n\nThe smoker is in the red box and the veil is on the hook behind the door, where the coats are.\n\n"

FILES = [
    # what is stored as the title belongs to an older document or a template
    ("bees/Honey sale letter spring.docx", LETTER % "Spring sale of honey", "Christmas raffle rules", KEEP),
    ("bees/Swarm rota for volunteers.docx", "Rota for swarm calls\nMay: Tam. June: Orla. July: Bram and Orla together, because of the fair.", "Letter to the council", KEEP),
    ("bees/Hive inspection 2011.pdf", "Inspection of the hives in the lower field, with notes on each frame and on the state of the queen.", "Hive inspection 2009", KEEP),
    ("bees/Fair stall costs.pdf", "Table hire 40, jars 65, labels 12. The stall brought in more than last year, in spite of the rain.", "Microsoft Word - stall_v3_FINAL.doc", KEEP),
    ("bees/Minutes of the winter meeting.docx", HEAD + "Present: Tam, Orla, Bram.\nThe roof of the hut leaks and will be looked at.", "Tarn Hill Beekeepers", KEEP),
    ("bees/doc1.docx", LETTER % "About the ladder", "Christmas raffle rules", READ),
    ("bees/doc2.docx", "Rules for the honey show in Fennick\nEach jar has a plain lid. Entries close on Friday at noon, and no jar is opened before the judge has come.", "Rules for the honey show in Carrow", READ),
    ("bees/doc3.docx", "Report on the 2012 honey harvest\nIt was a wet year, and the lower field gave less than half of what we had hoped for in the spring.", "Report on the 2011 honey harvest", READ),
    ("bees/scan 14.pdf", "Fax\nTo: Orla\nFrom: Tam\nThe key is with Bram. Please feed the bees on Sunday and leave the lid open a little.", "Fax cover sheet", READ),
    ("bees/untitled.docx", "Plan for moving the hives to the heath\nWe start at dusk, when the bees are in. Tam drives, and Bram opens the gate.", "Plan for moving the hives to the heath", "Plan for moving the hives to the heath"),
    ("bees/doc4.pdf", "How to melt old wax\nBreak the comb into a pot with rain water and warm it slowly. Never leave it alone on the stove.", "How to melt old wax", "How to melt old wax"),
    ("bees/hives.docx", "Winter stores for the hives\nEach hive needs about forty pounds. Lift it from behind to judge the weight, and feed if it is light.", None, "Winter stores for the hives"),
    ("bees/text.pdf", "PowerPoint Presentation\nWax moths\nThey come in warm autumns, and the comb has to be kept cold and dry through the whole winter.", "PowerPoint Presentation", READ),
    # letterheads, addresses, dates and names at the top
    ("post/doc7.docx", HEAD + "To all members: the hut is closed until the roof is mended. The next meeting is at Orla's house, on the first Monday.", "Tarn Hill Beekeepers", READ),
    ("post/doc8.docx", "Orla Finch\nMrs Weir\nBiology\nBees tell each other by a dance where the clover is. This essay looks at how that was found out.", "Orla Finch", READ),
    ("post/doc9.docx", "Fennick, 12 March 2011\nDear neighbour, the bees will be moved on Saturday night. Keep your windows shut until ten, if you can.", "Fennick, 12 March 2011", READ),
    ("post/doc10.docx", "Department of Rural Affairs\nNotice about hive registration\nAll keepers have to register their hives by the end of June, whatever their number.", "Department of Rural Affairs", READ),
    ("post/doc11.docx", "Tam Orrin, Head Beekeeper, Tarn Hill\nI can come on Tuesday or Wednesday. Tell me which suits you, and whether the van is free on that day.", None, READ),
    ("post/doc12.docx", "[Click here and type your name]\n[Company name]\nType your text here. To use this template, select a line and start typing over it.", "Contemporary Letter", READ),
    # Word's field codes
    ("post/Links for new keepers.docx", LINK + "Where to buy a first hive\nPAGE \\* MERGEFORMAT 3\nTOC \\o \"1-3\" \\h \\z \\u\nThe shop in Fennick has veils and gloves, and lends a smoker.", None, KEEP),
    # programs, settings and tables
    ("site/style.css", "/* Main Navigation Styles */\n.menu li { float: left; margin: 0 4px; }\n.menu a:hover { color: #333; }", None, NONE),
    ("site/gallery.js", "// Simple Gallery Script Version Two\nfunction showNext(n) { return pics[n + 1]; }\nvar pics = [];", None, NONE),
    ("site/setup.ini", "[General Program Settings]\nDefault Printer Name=Office\nLastFolder=C:\\Work", None, NONE),
    ("site/log7.log", "Starting Backup Service Now\n10:22:01 copied 14 files\n10:22:09 done", None, NONE),
    ("site/layout.xml", "<?xml version=\"1.0\"?><layout><name>Default Window Layout</name><left>12</left></layout>", None, NONE),
    ("site/counts.csv", "Hive,Frames,Queen Seen\n1,9,yes\n2,8,no\n3,10,yes", None, NONE),
    ("site/tool.py", "\"\"\"Count The Hives In A List\"\"\"\nimport csv\nprint(len(list(csv.reader(open('counts.csv')))))", None, NONE),
    # mail
    ("mail/archive.mbox", "".join(MAIL % (s, d, y) for s, d, y in (("Lost glove", 3, 2004), ("Plum jam on Sunday", 9, 2006), ("Van for Tuesday", 14, 2009))), None, NONE),
    ("mail/Bee club mail 2004-2009.mbx", "".join(MAIL % (s, d, y) for s, d, y in (("Lost glove", 3, 2004), ("Van for Tuesday", 14, 2009))), None, KEEP),
    ("mail/m1.eml", MAIL % ("Repair of the hut roof", 8, 2008), None, "Email about Repair of the hut roof"),
    ("mail/m2.eml", MAIL % ("Re: ", 8, 2008), None, READ),
]


def make(folder):
    """Writes the files. Returns {path: what is right}."""
    for path, text, title, _ in FILES:
        path = Path(folder) / path
        path.parent.mkdir(parents=True, exist_ok=True)
        ext = path.suffix[1:]
        if ext in ("docx", "pdf"):
            getattr(contents, ext)(path, text.replace("\n\n", "\n"), title, "Tam Orrin")
        else:
            path.write_text(("From tam@hives.example.org Tue Mar 9 10:00:00 2004\n" if ext in ("mbox", "mbx") else "") + text, "utf-8")
    return {path: right for path, _, _, right in FILES}


def judge(right, title, waits):
    """Whether the outcome is one that a careful person accepts. `waits` says whether a reader still comes."""
    if right == KEEP:
        return title is None
    if right == READ:
        return title is None and waits
    if right == NONE:
        return title is None or title.startswith("Mail archive")
    return title == right or title is None and waits

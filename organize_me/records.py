"""Records about other people: patients above all, and pupils, clients and employees. They stay closed until the person decides.

A page that looks like one is not kept, not described and not handed to anybody. The file is marked in the list with a plain kind, such as "health record". Where many
lie in one folder the whole folder is closed, because the signs miss some. The person's own medical papers look the same, so only the person can
say which these are: `allow FOLDER --who claude --records` opens a folder. The signs are words, so this catches the usual forms and not every one.
"""
import json
import re
from collections import Counter

from .naming import KIND_OF

HEALTH, SCHOOL, CLIENT, WORK = KINDS = ("health record", "school record", "client record", "personnel record")
VERSION = 2             # raise this when the signs change, so that what is kept is looked through again
LISTED = "(%s)" % ", ".join("'%s'" % k for k in KINDS)

_BLANK = r"(?!\s*[:#]?\s*(?:_{3,}|\.{4,}))"          # an empty form is about nobody
_NO = r"(?:no\b\.?|numbers?|num\b|nr\b\.?|id\b|#)"
_find = lambda *patterns: [re.compile(p, re.I | re.M) for p in patterns]  # noqa: E731
# Words that stand beside the name or number of one patient.
_PATIENT = _find(
    r"\b(?:patient|pt)(?:'?s)?[ .]*(?:full |last |first |sur)?name\b" + _BLANK, r"\b(?:patient|pt)[ .]*" + _NO + r"\s*[:#=]?\s*(?=\S*[\d\[])", r"^\s*(?:patient|pt|name of patient)\s*[:=]" + _BLANK + r"\s*\S",
    r"\bmrn\b" + _BLANK, r"\bmedical rec(?:ord)?\.? ?" + _NO + _BLANK, r"\b(?:unit|accession|chart|hospital|nhs) ?" + _NO + r"\s*[:=]?\s*(?=\S*[\d\[])",
    r"\b(?:admitted|admission date|date of admission|discharge date|date of discharge|discharged)\s*[:=]\s*\S", r"\b(?:referring|ordering|attending|requesting) (?:physician|md|doctor|provider|dr)\b\s*[:=]" + _BLANK,
    r"\b(?:the )?patient is an? \d{1,3}\b", r"\b\d{1,3}[ -]?(?:year|yr|month|week|day)s?[ -]?old (?:\w+ ){0,2}(?:man|woman|male|female|boy|girl|patient|infant|gentleman|lady|m|f)\b",
    r"\b\d{1,3} ?y(?:\.|/)?o\b\.? ?(?:male|female|man|woman|m|f)?\b", r"\b\d{2,3} ?(?:year|yr|y)?[ -]?(?:M|F|male|female) (?:with|s/p|w/|p/w|h/o)(?=\W)",
    r"\bpatientenname\b", r"\bnombre del paciente\b", r"\bnom du patient\b", r"\bnome do paciente\b", r"\bpaziente\s*:")
_BORN = _find(r"\b(?:dob|d\.o\.b|date of birth|birth ?date|born on|geburtsdatum|fecha de nacimiento|date de naissance|data de nascimento)\b" + _BLANK)
# Parts of a report or a note about one patient.
_CLINIC = _find(
    r"^[\s*]*findings\s*:", r"^[\s*]*impressions?\s*:", r"\bclinical (?:history|indication|information|data)\s*:|\breason for (?:exam|study|visit)\s*:",
    r"\bchief complaint\b", r"\b(?:history of present illness|hpi)\b", r"\bpast (?:medical|surgical) history\b|\bpmhx?\b", r"\bassessment (?:and|&|/) ?plan\b", r"^[\s*]*(?:allergies|medications?|meds)\s*:",
    r"\b(?:pre|post)[- ]?operative diagnosis\b|^[\s*]*diagnos[ie]s\s*:", r"\bvital signs?\b|\bphysical exam(?:ination)?\b", r"\breview of systems\b|\b(?:social|family) history\s*:", r"\bs/p\b|\bw/u\b|\br/o\b", r"\bfollow[- ]?up (?:ct|mri|x-?ray|scan|imaging|visit)\b",
    r"\b(?:befund|beurteilung|anamnese|hallazgos|impresi\u00f3n|r\u00e9sultats|achados)\s*:")
_PART = _find(r"\b(?:indications?|history)\s*:", r"^[\s*]*(?:technique|comparison|exam(?:ination)?|procedure|study)\s*:")           # in such a report too, but also elsewhere
_SURE = re.compile(r"(?i)\bmrn\s*[:#=]?\s*(?=\S*[\d\[])|\bpatient ?(?:id|name)\s*[:=]" + _BLANK + r"\s*\S")
_SCAN = _find(r"\bcxr\b|\bkub\b", r"\b(?:ct|cta|mri?|mra|pet|cxr|kub|x-?rays?|xr|us|ultrasound|echo|mammogram|angiogram|radiographs?)\b(?: scan)?(?: of(?: the)?)?[ ,:-]{1,3}(?:(?:left|right|l|r|c|t)[ -])?(?:chest|head|brain|abd\w*|pelvi\w*|spine|neck|knee|hip|"
              r"shoulder|ankle|wrist|foot|hand|elbow|sinus\w*|orbits?|liver|kidneys?|renal|breast|heart|thorax|femur|tibia|a/p)\b|\b(?:chest|head|brain|abdom\w*|pelvi\w*|spine|neck|knee) (?:ct|mri?|x-?ray|radiograph|cta)\b")
# Beside such words, a line like "Marlow, Piet 1234567" or "Piet Marlow, 54" is about somebody.
_SOMEBODY = [re.compile(r"\b[A-Z][a-z]+(?:-[A-Z][a-z]+)?, ?[A-Z][a-z]*\b[^\n]{0,24}?(?:\d{5,}|\[number\]|\b\d{1,2}/\d{1,2}/\d{2,4}|\b\d{2} ?[MFyY]\b)"),
             re.compile(r"\b[A-Z][A-Z'-]+, ?[A-Z][A-Z'-]+\b[^\n]{0,24}?(?:\d{5,}|\[number\]|\b\d{1,2}/\d{1,2}/\d{2,4}|\b\d{2} ?[MFyY]\b)"),
             re.compile(r"^\W{0,3}(?:#\s*)?(?:\d{6,10}|\[number\])\b", re.M)]
_OTHERS = (
    (SCHOOL, _find(r"\b(?:student|pupil|child)(?:'?s)? (?:full |last |first )?name\b" + _BLANK, r"\b(?:student|pupil) ?" + _NO + _BLANK, r"^\s*(?:student|pupil)\s*:" + _BLANK + r"\s*\S"),
     _find(r"\bgpa\b|\bgrade point\b|\breport card\b|\btranscript\b", r"\b(?:absen(?:ces|t)|tardy|attendance)\b", r"\b(?:iep|individualized education)\b", r"\b(?:parent|guardian)\b", r"\b(?:final |letter )?grades?\s*[:,\t]", r"\bdisciplin\w+\b", r"\b(?:scores?|marks?)\s*[:,\t]")),
    (CLIENT, _find(r"\bclient(?:'?s)? (?:full |last |first )?name\b" + _BLANK, r"\bclient ?" + _NO + r"\s*[:#=]?\s*(?=\S*[\d\[])", r"^\s*client\s*:" + _BLANK + r"\s*\S"),
     _find(r"\b(?:session|progress|case) notes?\b", r"\bintake\b", r"\b(?:social|case) ?worker\b|\btherapist\b|\bcounsell?or\b|\bprobation\b", r"\bdiagnos[ie]s\b", r"\bcustody\b|\bimmigration\b|\barrest\w*\b", r"\bincome\b|\bbenefits\b", r"\bssn\b|\bsocial security\b")),
    (WORK, _find(r"\b(?:employee|applicant|candidate)(?:'?s)? (?:full |last |first )?name\b" + _BLANK, r"\bemployee ?" + _NO + r"\s*[:#=]?\s*(?=\S*[\d\[])"),
     _find(r"\b(?:salary|wage|pay rate|hourly rate)\b", r"\b(?:performance|annual) (?:review|evaluation|appraisal)\b", r"\bdisciplin\w+\b|\bterminat\w+\b", r"\bssn\b|\bsocial security\b", r"\bsick leave\b|\bdisabilit\w+\b")))
_LISTS = re.compile(r"(?i)(?<![a-z])(patients?|mrns?)(?![a-z]).{0,20}(?<![a-z])(list|log|names?|notes?|cases?|database|data|follow)|(?<![a-z])(list|log|names|notes) (of|on) patients(?![a-z])")
# What a reader may call one.
_CALLED = re.compile(r"(?i)\b(patient'?s?|(?:medical|health|clinical|hospital|psychiatric) (?:record|note|report|chart|history|case)s?|(?:radiology|pathology|imaging|x-?ray|ct|mri|ultrasound|autopsy|operative|surgical|consult\w*|discharge|admission|progress) (?:report|note|summary|record|dictation)s?)\b")


# Papers that a person has of their own: about money, a job or an exam. They name a client, an employee or a candidate too.
_OWN = re.compile(r"(?i)\b(?:invoice|receipt|amount (?:due|paid)|total (?:due|paid)|balance due|subtotal|payment (?:confirmation|received|method|date)|order (?:confirmation|number)|confirmation (?:number|of payment)|remittance|"
                  r"admission ticket|test cent(?:er|re)|exam(?:ination)? date|offer (?:letter|of employment)|(?:pleased|happy) to (?:offer|confirm)|(?:start|starting) date|payslip|pay ?stub|net pay|template)\b|^\s*dear\b", re.M)
_NAME = re.compile(r"\b[A-Z][a-z]+(?:-[A-Z][a-z]+)?,? [A-Z][a-z]+\b")
_PROGRAM = re.compile(r"(?m)^\s*(?:def |import |from \w+ import|#include|function\b|class \w+|public |private |var |let |const |return\b|SELECT\b)|[;{]\s*$|\bassert\w*\b|\bTraceback\b|\b(?:passed|failed|skipped)\b.{0,30}\b(?:passed|failed|skipped|tests?)\b|(?i:\btest (?:run|suite|session|log)\b)")


def _of_program(name, text):
    """Whether this is a program or the log of its tests, where "patient_id" is most often a word and nobody's number."""
    return KIND_OF.get(name.rpartition(".")[2].lower()) == "code" or len(_PROGRAM.findall(text)) > 2


def _count(patterns, text):
    return sum(bool(p.search(text)) for p in patterns)


def tells(name, marks, text):
    """What kind of record about a person a page looks like, or None. In doubt it is one: a paper closed by mistake can be opened, and a name that got out can't be taken back."""
    page = "\n".join([re.sub(r"[_-]+", " ", name.rpartition(".")[0]), *(v for v in marks.values() if isinstance(v, str)), text])
    page = re.sub(r"(?<=[A-Za-z])_(?=[A-Za-z])|(?<=[a-z])(?=[A-Z][a-z])", " ", page)            # patient_name, PatientName
    if _of_program(name, text) and not any(p.search(page) for p in _SOMEBODY) and not re.search(r"\b(?:19|20)\d\d-?\d\d-?\d\d\b.*" + _NAME.pattern + "|" + _NAME.pattern + r".*\b(?:19|20)\d\d-?\d\d-?\d\d\b", text):
        return None
    patient, born, clinic, part, scan = (_count(some, page) for some in (_PATIENT, _BORN, _CLINIC, _PART, _SCAN))
    if _SURE.search(page) or _LISTS.search(name.replace("_", " ")) or patient and patient + born + clinic + part + scan > 1 or born and clinic + scan or clinic > 1 or clinic and part \
            or scan and (clinic + part or any(p.search(page) for p in _SOMEBODY)):
        return HEALTH
    for kind, who, what in _OTHERS:
        beside = _count(what, page) + (born if kind != WORK or beside_employee(page) else 0)
        if beside >= (3 if kind != SCHOOL and _OWN.search(page) else 1) and _count(who, page) and not (kind == WORK and _only_heads(page)):
            return kind
    return None


def beside_employee(page):
    return bool(re.search(r"(?i)\bemployee", page))


def _only_heads(page):
    """Whether "employee name" is the head of a table with nobody in it."""
    head = re.search(r"(?i)\bemployee(?:'?s)? (?:full |last |first )?name\b[ :]*(?=[,;|\t\n]|$)", page)
    return bool(head) and len(_NAME.findall(page[head.end():])) < 3


def called(facts):
    """The same for what a reader said about a file, since it sees what the signs miss."""
    said = "%s. %s" % (facts.get("type", ""), facts.get("title", ""))
    return HEALTH if facts.get("home") != "elsewhere" and _CALLED.search(said) else None


def named(name):
    """Whether a file's or folder's name alone says that it holds such records about health."""
    name = re.sub(r"[_-]+", " ", name)
    return bool(_LISTS.search(name) or _CALLED.search(name))


class Watch:
    """What is found while files are opened: marks such files, and closes a folder where many lie. `readings` is the database with what was kept."""

    def __init__(self, job, readings):
        self.job, self.db, self.readings = job, job.db, readings
        self.opened = {(r["root_id"], r["folder"]) for r in readings.execute("SELECT * FROM trusted")}
        self.folders = {}             # folder -> its row
        self.found, self.closed, self.plain = Counter(), {}, None

    def _folder(self, id):
        if id not in self.folders:
            self.folders[id] = self.db.execute("SELECT id, parent_id, root_id, path FROM dirs WHERE id = ?", (id,)).fetchone()
        return self.folders[id]

    def trusted(self, folder):
        """Whether the person said that such records in this folder may be read."""
        d = self._folder(folder)
        while d:
            if (d["root_id"], d["path"]) in self.opened:
                return True
            d = self._folder(d["parent_id"]) if d["parent_id"] else None
        return False

    def look(self, file_id, folder, name, marks, text):
        """Whether this page is such a record that stays closed. Then the file is marked, and nothing of the page may be kept."""
        kind = tells(name, marks, text)
        if kind and not self.trusted(folder):
            self.mark(file_id, folder, kind)
            return True
        self._plain()[folder] += 1
        return False

    def _plain(self):
        """How many other files were opened in each folder."""
        if self.plain is None:
            there = {r[0] for r in self.readings.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            ids = {r[0] for t in ("opened", "outlines", "readings") if t in there for r in self.readings.execute("SELECT file_id FROM %s" % t)}
            self.plain = Counter(r["dir_id"] for r in self.db.execute("SELECT id, dir_id FROM files WHERE secret IS NULL") if r["id"] in ids)
        return self.plain

    def mark(self, file_id, folder, kind):
        self.db.execute("UPDATE files SET secret = ? WHERE secret IS NULL AND (id = ? OR id IN (SELECT c.file_id FROM copies c JOIN copies o ON o.copy_group = c.copy_group WHERE o.file_id = ?))", (kind, file_id, file_id))
        self.found[folder] += 1
        count = self.db.execute("SELECT COUNT(*) FROM files WHERE dir_id = ? AND secret IN %s" % LISTED, (folder,)).fetchone()[0]
        others = self._plain()[folder]
        if folder not in self.closed and (count >= 5 and count >= others or count >= 10 and count * 4 >= others):
            self._close([folder], folder, kind)
        up = self._folder(folder)["parent_id"]
        if up and up not in self.closed and count == 1:          # a folder for each patient
            with_some, all = self.db.execute("SELECT SUM(EXISTS (SELECT 1 FROM files f WHERE f.dir_id = d.id AND f.secret IN %s)), COUNT(*) FROM dirs d WHERE d.parent_id = ?" % LISTED, (up,)).fetchone()
            if with_some >= 5 and with_some * 2 >= all:
                self._close([r[0] for r in self.db.execute("WITH RECURSIVE below(id) AS (SELECT ? UNION ALL SELECT d.id FROM dirs d JOIN below b ON d.parent_id = b.id) SELECT id FROM below", (up,))], up, kind)

    def _close(self, ids, top, kind):
        self.db.executemany("UPDATE dirs SET secret = ? WHERE id = ? AND secret IS NULL", [(kind, i) for i in ids if not self.trusted(i)])
        self.closed.update((i, top) for i in ids)
        from . import closed
        if closed.guard:
            closed.guard.forget()

    def look_back(self):
        """Go once through all that was kept before the signs were known, or before they changed. Returns whether there was something to go through."""
        if self.readings.execute("PRAGMA user_version").fetchone()[0] >= VERSION:
            return False
        # Version 1 also took a person's own invoices and programs for records. Their text wasn't kept, so code may open them once more, and judges them before it keeps anything.
        self.db.execute("UPDATE files SET secret = NULL WHERE secret IN ('%s', '%s') AND dir_id IN (SELECT id FROM dirs WHERE secret IS NULL)" % (CLIENT, WORK))
        for id, name in self.db.execute("SELECT id, name FROM files WHERE secret = ? AND dir_id IN (SELECT id FROM dirs WHERE secret IS NULL)", (HEALTH,)).fetchall():
            if KIND_OF.get(name.rpartition(".")[2].lower()) == "code":
                self.db.execute("UPDATE files SET secret = NULL WHERE id = ?", (id,))
        there = {r[0] for r in self.readings.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        place = lambda id: self.db.execute("SELECT dir_id, name, secret FROM files WHERE id = ?", (id,)).fetchone()  # noqa: E731
        for table in ("opened", "outlines"):
            for r in self.readings.execute("SELECT file_id, marks, text FROM %s WHERE text IS NOT NULL OR marks != '{}'" % table).fetchall() if table in there else ():
                f = place(r["file_id"])
                if f and not f["secret"]:
                    kind = tells(f["name"], json.loads(r["marks"] or "{}"), r["text"] or "")
                    if kind and not self.trusted(f["dir_id"]):
                        self.mark(r["file_id"], f["dir_id"], kind)
        for r in self.readings.execute("SELECT file_id, facts FROM readings").fetchall():
            f, kind = place(r["file_id"]), called(json.loads(r["facts"]))
            if f and kind and not f["secret"] and not self.trusted(f["dir_id"]):
                self.mark(r["file_id"], f["dir_id"], kind)
        self.readings.execute("PRAGMA user_version = %d" % VERSION)
        self.db.commit()
        self.readings.commit()
        return True

    def tell(self):
        """Lines for the person about what was found since the last time, folder by folder."""
        if not self.found:
            return []
        tops = Counter()
        for folder, count in self.found.items():
            tops[self.closed.get(folder, folder)] += count
        lines = ["%d files look like records about patients, pupils, clients or employees. They stay closed: nothing of their text is kept, described or given to Claude." % sum(self.found.values())]
        for folder, count in tops.most_common(10):
            lines.append("  %s in \"%s\"%s" % (format(count, ","), self._folder(folder)["path"], ". Many were found there, so the other files in it stay closed too" if folder in self.closed.values() else ""))
        if len(tops) > 10:
            lines.append("  and more in %d other folders" % (len(tops) - 10))
        lines.append("Ask the person once for each folder. If these are their own papers, or may be read, `allow FOLDER --who claude --records` opens them, or `--who computer --records` for this computer alone. Without an answer they stay closed.")
        self.found.clear()
        return lines


def trust(db, readings, roots, folder):
    """The person said that such records in this folder may be read."""
    readings.executemany("INSERT OR IGNORE INTO trusted VALUES (?, ?)", [(r, folder) for r in roots])
    below = "(root_id = ? AND (? = '' OR path = ? OR substr(path, 1, ?) = ?))"
    for r in roots:
        some = (r, folder, folder, len(folder) + 1, folder + "/")
        db.execute("UPDATE files SET secret = NULL WHERE secret IN %s AND dir_id IN (SELECT id FROM dirs WHERE %s)" % (LISTED, below), some)
        db.execute("UPDATE dirs SET secret = NULL WHERE secret IN %s AND %s" % (LISTED, below), some)
    db.commit()

"""Whether an answer belongs to its file. A model that gets many files at once can mix them up, and a small one makes things up. Code notices much of both.

It notices no fluent sentence that is wrong in other ways, so a sample still has to be read.
"""
import re
from collections import Counter

from .facets.words import words

MONTHS = "january february march april may june july august september october november december".split()
LETTERS = 80            # less text than this gives nothing to compare
LANGUAGES = set("english portuguese spanish french german italian dutch swedish norwegian danish finnish polish czech russian ukrainian greek turkish arabic hebrew hindi chinese japanese korean latin".split())      # told of a text that doesn't name its own
FITS = 0.4              # of the words of an answer: with this part in its own file it is about that file. Right answers have 0.69 there as a rule, swapped ones hardly ever over 0.2
SPEAKS = 0.3            # and with less than this in another file, that one is no better home for it
ALIKE = 0.5             # files that share this part of all their words look alike, such as weekly reports
# Words that say what a file is or come from computers. In a title they have a capital, and a small packet doesn't show that they are no names.
PLAIN = set("""
    about account agenda all and annual application archive article bill book brief budget card certificate chapter checklist common contact contract copy cover daily data description directions
    document draft email estimate exam faq file final flyer for form from general guide handout help home homework html http https ids index information instructions internet introduction invoice
    issue item journal lecture lesson letter list log manual map may meeting memo minutes monthly new news newsletter note notes notice online order outline overview page paper pdf plan presentation
    press program project proposal question questions quarterly receipt recipe record reference release report request results review schedule section sheet source speech statement status study
    summary survey syllabus table template test text the to update url urls user version web website weekly with work worksheet xml yearly
    academy association board building center centre church class club college committee company council course department district division foundation group hospital institute level library men museum
    number office part school series service society state team union university volume women""".split())
A_YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")


def _claims(said):
    """(numbers, names) that a title and a description give. The first word of a sentence is a name only if it is one elsewhere, so it is left out."""
    answer = "%s. %s" % (said.get("title", ""), said.get("description", ""))
    names = [w for m in re.finditer(r"(?<![.!?:] )(?<!^)\b[^\W\d_a-z][^\W\d_]{2,}", answer) for w in words(m[0]) if w not in LANGUAGES]
    return re.findall(r"\d{2,}(?:(?<=\d\d\d0)s\b)?", answer), names


def _capitals(said):
    """The short names in capitals, such as FCC. A reader knows them from elsewhere more often than it makes them up."""
    return {m.lower() for m in re.findall(r"\b[^\W\d_a-z]{2,6}\b", "%s %s" % (said.get("title", ""), said.get("description", "")))}


def _lost(claims, have, source=""):
    """The numbers and names that stand nowhere in the file. With its text, a date counts in any form: 1/12/95 has January and 1995, and the 1930s have 1933."""
    numbers, names = claims
    together = " ".join(have)
    days = re.findall(r"(?<!\d)(\d{4}|\d\d?)([-/.])(\d\d?)\2(\d{4}|\d\d?)(?!\d)", source)
    short = {d[3] for d in days} | {y for m in re.findall(r"(?i)(?:\bFY ?|')(\d\d)(?:[-/](\d\d))?(?!\d)", source) for y in m if y}
    months = {int(n) for d in days for n in (d[0], d[2]) if len(n) < 3}
    months |= {i for i, m in enumerate(MONTHS, 1) if re.search(r"(?i)\b%s\.?[ -]{0,2}\d|\d[ -]?%s\b" % (m[:3], m[:3]), source)}
    number = lambda n: n in together or len(n) == 4 and n[:2] in ("19", "20") and n[2:] in short or n.endswith("s") and re.search(n[:3] + r"\d", together)  # noqa: E731
    month = lambda w: w in MONTHS and (MONTHS.index(w) + 1 in months or re.search(r"\b(?:19|20)\d\d[- ]0?%d\b" % (MONTHS.index(w) + 1), source))  # noqa: E731
    return [n for n in numbers if not number(n)] + [w for w in names if w not in have and not any(h.startswith(w[:5]) for h in have) and not month(w)]      # Lisbon, Lisboa


def foreign(said, source, packet=None):
    """
    The numbers and names in an answer that don't stand in the file, if they are too many or one is a year, or []. `packet` is what is known of all files of the packet.
    With it ordinary words don't count, a short name in capitals counts only if one of the files has it, since then it may come from there, and for a file that
    looks much like others of the packet only what stands in one of those counts, and two such are too many.
    """
    claims = _claims(said)
    lost = _lost(claims, set(words(source)), source)
    count = sum(map(len, claims))
    if packet is not None:
        known = packet.ordinary | _capitals(said) - packet.words
        count -= sum(w in known for w in lost)              # neither for nor against the answer
        lost = [w for w in lost if w not in known]
        alike = packet.alike(source) if lost else None
        if alike and len(lost) * 2 <= count:          # with more than half of them from nowhere, it is no answer about this file
            lost = [w for w in lost if w in alike]
            if len(set(lost)) > 1:          # reports of two weeks share most names, so two of the other week's are many
                return lost
    return lost if len(lost) * 5 > count or any(A_YEAR.match(w) for w in lost) else []           # one name in five may be a translation, but a year is right or wrong


def grounded(said, source):
    """Whether numbers and names in an answer stand in the file."""
    return not foreign(said, source)


def repeated(said, before, source):
    """Whether an answer names nothing foreign that the answer before it did not name too. Two readers who say the same translated it rather than mixed it up."""
    have = set(words(source))
    return set(_lost(_claims(said), have, source)) <= set(_lost(_claims(before), have, source))


def same_words(said, before):
    """Whether two answers use mostly the same words. Two readings of one file do, though the second had other files beside it."""
    one, two = (set(w for w in words("%s %s" % (a.get("title", ""), a.get("description", ""))) if len(w) > 3) for a in (said, before))
    return len(one & two) * 2 >= max(1, min(len(one), len(two)))


class Packet:
    """The files that a reader got together. `sources` is {id: all that the reader was given about the file} and `said` {id: answer}."""

    def __init__(self, sources, said=()):
        self.sources, self.said = sources, dict(said)
        self.have = {i: set(words(s)) for i, s in sources.items()}
        self.words = set().union(*self.have.values())
        self.ordinary = self._ordinary() | PLAIN | self._its_own()
        self.count = Counter(w for some in self.have.values() for w in some)

    def _ordinary(self):
        """
        Words that are no names, though a title gives them a capital: at least two of the files or answers write them small, and no more write them with a capital.
        A word in an address or a file name says nothing about that.
        """
        small, large = Counter(), Counter()
        for text in [*self.sources.values(), *(str(a.get("description", "")) for a in self.said.values())]:
            found = set(re.findall(r"(?<![^\s(\"'\u201c])[^\W\d_]{3,}(?=[\s,;:.!?)\"'\u201d]|$)", text))
            small.update({w for w in found if w.islower()})
            large.update({w.lower() for w in found if not w.islower()} - found)
        return {w for w, n in small.items() if n > 1 and n >= large[w]}

    def _its_own(self):
        """Names that a reader puts into three answers or more and that no file has are its own way to say something, such as "Association" for "Assn.". A mix-up gives a name that another file has."""
        found = Counter(w for a in self.said.values() for w in set(_claims(a)[1]))
        return {w for w, n in found.items() if n > 2 and w not in self.words}

    def alike(self, source):
        """The words of the other files that look much like this one, such as last week's report, or None if there is none."""
        own, out = set(words(source)), None
        for i, some in self.have.items():
            if self.sources[i] != source and len(own & some) >= ALIKE * len(own | some):
                out = (out or set()) | some
        return out

    def mixed(self):
        """{id: id of the file it seems to be about} for the answers that fit another file clearly better than their own."""
        out = {}
        for i, answer in self.said.items():
            if i not in self.have:
                continue
            own, claims = self.have[i], _claims(answer)
            names = (set(claims[0]) | set(claims[1])) - self.ordinary
            told = {w for w in words("%s %s" % (answer.get("title", ""), answer.get("description", ""))) if len(w) > 3 or w.isdigit()} | names
            fits = lambda j: len(told & self.have[j]) / max(1, len(told))  # noqa: E731
            if fits(i) >= FITS:           # a name that isn't in the file is told by foreign()
                continue
            weigh = lambda j: sum(1 / self.count[w] for w in told & self.have[j])  # noqa: E731       a word that few files have says more
            mine, best = weigh(i), max((j for j in self.have if j != i), key=weigh, default=None)
            if best is None or len(told & self.have[best]) < 3 or fits(best) < SPEAKS or weigh(best) <= 2 * mine + 0.3 or len(_lost(claims, self.have[best])) > len(_lost(claims, own)):
                continue
            theirs = (told & self.have[best]) - own             # one word that a reader chose and another file happens to have is no sign
            if theirs & names or len(theirs) >= 3 and len(own & self.have[best]) < ALIKE * len(own | self.have[best]):
                out[i] = best
        return out


def dated(date, source):
    """Whether the year of a date stands in what the file or its path says."""
    return date[:4] in A_YEAR.findall(source) or date[2:4] in re.findall(r"(?<!\d)\d\d(?!\d)", source)

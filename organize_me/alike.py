"""What the files that were read say about others with the same words. No model, and no network.

A reader's answers are the examples. A file that was only opened by code is compared with the few examples that share its rare
words. If those agree, it takes their answer. How alike is alike enough is measured on the examples themselves: each is judged by
the others, and only a likeness at which 95 of 100 come out right is trusted. What this can't tell is left for a reader.
"""
import math
import random
import zlib
from collections import Counter, defaultdict

from .facets.words import words

FIELDS = ("type", "project", "person", "place", "event")
RIGHT = 0.95        # the share that must come out right among the examples
ENOUGH = 20         # so many examples must have been judged at a likeness before it is trusted
JUDGED = 1500       # examples that are judged to find that out
CLOSEST = 5
MOST_WORDS = 150
FEWEST_WORDS = 8    # a file that says less than this, such as a photo with only its camera's name, is not judged


def trace(marks, text):
    """The words of a file as numbers, so that the text itself needn't be kept. Its name and folder are left out."""
    said = " ".join([str(v) for k, v in sorted(marks.items()) if k not in ("made", "place", "holds")] + [text])
    found = dict.fromkeys(zlib.crc32(w.encode()) for w in words(said) if len(w) > 1)
    return list(found)[:MOST_WORDS] if len(words(text)) >= FEWEST_WORDS else []


class Alike:
    def __init__(self, examples):
        """`examples` holds (trace, facts) of files that were read."""
        self.examples = [(set(t), f) for t, f in examples if t]
        self.having = defaultdict(list)
        for n, (t, _) in enumerate(self.examples):
            for w in t:
                self.having[w].append(n)
        self.size = [self._size(t) for t, _ in self.examples]
        self.limit = self._limits()

    def _weight(self, word):
        return math.log((len(self.examples) + 1) / (len(self.having.get(word, ())) + 0.5))

    def _size(self, trace):
        return math.sqrt(sum(self._weight(w) ** 2 for w in trace)) or 1.0

    def closest(self, trace, leave_out=None):
        """[(likeness from 0 to 1, example)], the few most alike."""
        shared = Counter()
        for w in trace:
            found = self.having.get(w, ())
            if len(found) * 2 <= len(self.examples) or len(self.examples) < 10:       # a word that most files have says nothing
                weight = self._weight(w) ** 2
                for n in found:
                    shared[n] += weight
        shared.pop(leave_out, None)
        own = self._size(trace)
        best = sorted(((s / own / self.size[n], n) for n, s in shared.items()), reverse=True)[:CLOSEST]
        return [(s, n) for s, n in best if s >= best[0][0] * 0.6]

    def _vote(self, near, field):
        """(value or None, how sure). The likeness of the closest, lowered by those that say something else."""
        votes = Counter()
        for s, n in near:
            votes[self.examples[n][1].get(field)] += s
        if not votes:
            return None, 0.0
        value, share = votes.most_common(1)[0]
        return value, near[0][0] * share / sum(votes.values())

    def _limits(self):
        """For each field, the lowest sureness from which on the examples judge each other rightly."""
        judged = defaultdict(list)
        for n in random.Random(1).sample(range(len(self.examples)), min(len(self.examples), JUDGED)):
            trace, facts = self.examples[n]
            near = self.closest(trace, leave_out=n)
            for f in FIELDS:
                value, sure = self._vote(near, f)
                if value is not None:
                    judged[f].append((sure, value == facts.get(f)))
        limits = {}
        for f, all in judged.items():
            right = 0
            for count, (sure, fits) in enumerate(sorted(all, reverse=True), 1):
                right += fits
                if count >= ENOUGH and right >= RIGHT * count:
                    limits[f] = sure
        return limits

    def judge(self, trace):
        """{field: (value, how sure)} for what the closest examples agree on, surely enough."""
        near = self.closest(set(trace))
        found = {}
        for f, limit in self.limit.items():
            value, sure = self._vote(near, f)
            if value is not None and sure >= limit:
                found[f] = (value, sure)
        return found

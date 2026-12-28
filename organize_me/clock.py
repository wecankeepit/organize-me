"""Which day a moment was, on the computer that has the file. Times are kept in UTC, but an evening photo belongs to that evening and not to the next day.

A list that travels to another computer takes its clock along, as the moments at which the time there jumped, because the other computer may not know the zone.
A camera writes its own local time into a picture. That is a day already and never comes here.
"""
import datetime
import json
import time
from bisect import bisect_right

LAST = 2145916800          # 2038
STEP = 7 * 86400
_FIRST = datetime.date(1970, 1, 1).toordinal()


class Clock:
    def __init__(self, jumps):
        """`jumps` is [[moment, seconds ahead of UTC from then on]], the first of them at 0."""
        self.jumps = [list(j) for j in jumps]
        self._at = [j[0] for j in self.jumps]

    def day(self, moment):
        """The date there, or None for a moment that no file can have."""
        if moment is None or not 0 < moment < 4e9:
            return None
        return datetime.date.fromordinal(_FIRST + int((moment + self._ahead(moment)) // 86400))

    def moment(self, local):
        """The moment at which a clock on the wall there showed `local`, given in seconds as if it were UTC. For putting things in order; an hour around a jump can be off."""
        return local - self._ahead(local)

    def _ahead(self, moment):
        return self.jumps[max(0, bisect_right(self._at, moment) - 1)][1]


UTC = Clock([[0, 0]])
_here = {}


def of_zone(zone=None):
    """The clock of a time zone from `zoneinfo`, or of this computer."""
    key = str(zone or (time.tzname, time.timezone))
    if key not in _here:
        def ahead(t):
            return int(datetime.datetime.fromtimestamp(t, zone).utcoffset().total_seconds()) if zone else int(time.localtime(t).tm_gmtoff)
        jumps = [[0, ahead(0)]]
        for t in range(STEP, LAST, STEP):
            if ahead(t) != jumps[-1][1]:
                low, high = t - STEP, t
                while high - low > 1:
                    middle = (low + high) // 2
                    low, high = (middle, high) if ahead(middle) == jumps[-1][1] else (low, middle)
                jumps.append([high, ahead(t)])
        _here[key] = Clock(jumps)
    return _here[key]


def here(db):
    """
    The clock for this computer's own files: the zone that the person named with --timezone, or that of the computer when it listed them, or else its zone now.
    So the days stay the same when the maps are made elsewhere, such as in a container that runs on UTC.
    """
    from .work import zone
    row = db.execute("SELECT value FROM meta WHERE key = 'setting.timezone'").fetchone()
    if row and row[0]:
        return of_zone(zone(row[0]))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'clocks'").fetchone():
        kept = db.execute("SELECT jumps FROM clocks WHERE root_id NOT IN (SELECT root_id FROM joined) LIMIT 1").fetchone()
        if kept:
            return Clock(json.loads(kept[0]))
    return of_zone()


def keep(db):
    """Write this computer's clock beside its own folders, for a list that goes elsewhere."""
    said = json.dumps(here(db).jumps)
    db.execute("DELETE FROM clocks WHERE root_id NOT IN (SELECT root_id FROM joined)")
    db.executemany("INSERT INTO clocks VALUES (?, ?)", [(r[0], said) for r in db.execute("SELECT id FROM roots WHERE id NOT IN (SELECT root_id FROM joined)").fetchall()])


def of_roots(db):
    """{root number: its clock}. A joined list from before clocks were kept goes by this computer's."""
    own, there = here(db), {}
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master")}
    if {"clocks", "joined"} <= names:
        there = {r[0]: Clock(json.loads(r[1])) for r in db.execute("SELECT root_id, jumps FROM clocks WHERE root_id IN (SELECT root_id FROM joined)")}
    return {r[0]: there.get(r[0], own) for r in db.execute("SELECT id FROM roots").fetchall()}

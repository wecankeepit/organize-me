"""What a person owns and rents, in one line: the processors and graphics of their computers, and the room on their drives and in their cloud.

Processors: every core times its clock, added up, in Hz. The clock is the one that all cores can hold together, where the system tells it, and not the short burst of a single core that
is printed on the box. Apple gives only the highest one. Graphics: every shading unit times its clock, also in Hz. The makers' TFLOPS are about twice that number. The two aren't added up,
because one core of a processor does far more than one shading unit. Both say how much there is, and not how fast a certain program will run.

The system is asked for names, numbers of cores and clocks, never for a serial number. It doesn't tell how many shading units a graphics card has, so graphics.tsv has that for the usual ones.
What isn't known is counted and said, so that a total is never quietly too low.
"""
import functools
import glob
import json
import os
import re
import subprocess
import sys
import time

from . import cloud, space
from .work import Refused

HERE = os.path.dirname(os.path.abspath(__file__))

# Apple's own chips: the clocks of their kinds of cores in GHz, fastest first, and of the graphics, each core of which has 128 shading units. Rounded, from Wikipedia's "Apple silicon", eclecticlight.co and notebookcheck.net.
APPLE = {
    "M1": ((3.2, 2.06), 1.278), "M1 Pro": ((3.23, 2.06), 1.296), "M1 Max": ((3.23, 2.06), 1.296), "M1 Ultra": ((3.23, 2.06), 1.296),
    "M2": ((3.49, 2.42), 1.398), "M2 Pro": ((3.49, 2.42), 1.398), "M2 Max": ((3.69, 2.42), 1.398), "M2 Ultra": ((3.69, 2.42), 1.398),
    "M3": ((4.05, 2.75), 1.38), "M3 Pro": ((4.05, 2.75), 1.38), "M3 Max": ((4.05, 2.75), 1.38), "M3 Ultra": ((4.05, 2.75), 1.38),
    "M4": ((4.4, 2.85), 1.47), "M4 Pro": ((4.51, 2.59), 1.578), "M4 Max": ((4.51, 2.59), 1.578),
    "M5": ((4.6, 3.05), 1.62), "M5 Pro": ((4.6, 4.38), 1.62), "M5 Max": ((4.6, 4.38), 1.62), "M5 Ultra": ((4.6, 4.38), 1.62),
    "M6": ((4.8, 4.5, 2.9), 1.7),
    "A11": ((2.39, 1.19), None), "A12": ((2.49, 1.59), None), "A13": ((2.66, 1.72), None), "A14": ((3.0, 1.82), None), "A15": ((3.23, 2.02), 1.338), "A16": ((3.46, 2.02), 1.398),
    "A17 Pro": ((3.78, 2.11), 1.398), "A18": ((4.05, 2.42), 1.49), "A18 Pro": ((4.05, 2.42), 1.49), "A19": ((4.26, 2.6), 1.62), "A19 Pro": ((4.26, 2.6), 1.62),
}
OLDER_GRAPHICS = {"A11": 0.205, "A12": 0.288, "A13": 0.346, "A14": 0.375}          # all shading units times the clock, in THz, because these have fewer in each core
# iPhones by the number that Apple gives a model: the chip and its graphics cores. All of them have 2 fast cores and 4 thrifty ones.
IPHONES = {"10,": ("A11", 3), "11,": ("A12", 4), "12,": ("A13", 4), "13,": ("A14", 4), "14,2": ("A15", 5), "14,3": ("A15", 5), "14,4": ("A15", 4), "14,5": ("A15", 4), "14,6": ("A15", 4), "14,7": ("A15", 5),
           "14,8": ("A15", 5), "15,": ("A16", 5), "16,": ("A17 Pro", 6), "17,1": ("A18 Pro", 6), "17,2": ("A18 Pro", 6), "17,3": ("A18", 5), "17,4": ("A18", 5), "17,5": ("A18", 4),
           "18,1": ("A19 Pro", 6), "18,2": ("A19 Pro", 6), "18,3": ("A19", 5), "18,4": ("A19 Pro", 5)}
MOST = 1e12                     # no clock is faster, so a larger number is a mistake


def _ask(*command):
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def _text(*path):
    try:
        with open(os.path.join(*path), encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _number(text, times=1):
    """A clock in Hz, or None."""
    text = str(text or "").strip()
    return int(text) * times if text.isdigit() and int(text) else None


# ---------- what the system says: {"cpus": [{"name", "cores": [{"count", "hz"}]}], "gpus": [{"name", "cores", "units", "hz"}]} ----------
# A plain list can say the same in the same words (LISTS.md). What isn't known is left out.


def _linux(sys_at="/sys", proc="/proc", ask=_ask):
    blocks = [dict((k.strip(), v.strip()) for k, _, v in (x.partition(":") for x in block.splitlines())) for block in _text(proc, "cpuinfo").split("\n\n")]
    said = {b["processor"]: b for b in blocks if "processor" in b}
    cpus = {}
    for at in sorted(glob.glob(os.path.join(sys_at, "devices/system/cpu/cpu[0-9]*"))):
        core = _text(at, "topology/core_id")
        if not core:            # it is switched off
            continue
        about = said.get(os.path.basename(at)[3:], {})
        name = about.get("model name") or _text(proc, "device-tree/model").strip("\0")
        plain = re.search(r"@ *([\d.]+) *GHz", name)
        hz = (_number(_text(at, "cpufreq/base_frequency"), 1000) or _number(_text(at, "acpi_cppc/nominal_freq"), 10 ** 6) or plain and round(float(plain[1]) * 1e9)
              or _number(_text(at, "cpufreq/cpuinfo_max_freq"), 1000) or _number(about.get("cpu MHz", "").partition(".")[0], 10 ** 6))
        cpus.setdefault(_text(at, "topology/physical_package_id"), (name, {}))[1].setdefault(core, hz)
    out = []
    for _, (name, cores) in sorted(cpus.items()):
        clocks = list(cores.values())
        out.append({"name": name, "cores": [{"count": clocks.count(hz), "hz": hz} for hz in sorted(set(clocks), key=lambda h: -(h or 0))]})
    units = {}                  # AMD's driver tells how many shading units there are
    for at in glob.glob(os.path.join(sys_at, "class/kfd/kfd/topology/nodes/*/properties")):
        p = dict(line.split(" ", 1) for line in _text(at).splitlines() if " " in line)
        if _number(p.get("simd_count")):
            units[int(p.get("domain", 0)), int(p.get("location_id", 0))] = int(p["simd_count"]) * (32 if int(p.get("gfx_target_version", 0)) >= 100000 else 16), _number(p.get("max_engine_clk_fcompute"), 10 ** 6)
    gpus = []
    for at in sorted(glob.glob(os.path.join(sys_at, "bus/pci/devices/*"))):
        if not _text(at, "class").startswith("0x03") or _text(at, "vendor") not in ("0x10de", "0x1002", "0x8086"):          # others are made up by a virtual machine, or only draw a server's console
            continue
        address = os.path.basename(at)
        name = re.search(r"Model:\s*(.+)", _text(proc, "driver/nvidia/gpus", address, "information")) or re.search(r'^\S+ "[^"]*" "([^"]*" "[^"]*)"', ask("lspci", "-mm", "-s", address))
        gpu = {"name": name[1].replace('" "', " ") if name else "%s %s" % (_text(at, "vendor"), _text(at, "device"))}
        place = re.match(r"^([0-9a-f]+):([0-9a-f]+):([0-9a-f]+)\.(\d)$", address)
        if place:
            domain, bus, slot, part = (int(x, 16) for x in place.groups())
            gpu["units"], gpu["hz"] = units.get((domain, bus << 8 | slot << 3 | part), (None, None))
        gpus.append(gpu)
    return {"cpus": out, "gpus": gpus}


def _mac(ask=_ask):
    said = lambda what: ask("/usr/sbin/sysctl", "-n", what).strip()  # noqa: E731
    levels = _number(said("hw.nperflevels")) or 0
    if levels:                  # Apple's own chips, which don't tell their clocks
        cores = [{"count": _number(said("hw.perflevel%d.physicalcpu" % n))} for n in range(levels)]
    else:
        cores = [{"count": _number(said("hw.physicalcpu")), "hz": _number(said("hw.cpufrequency"))}]
    try:
        shown = json.loads(ask("/usr/sbin/system_profiler", "-json", "SPDisplaysDataType"))["SPDisplaysDataType"]
    except (ValueError, KeyError):
        shown = []
    return {"cpus": [{"name": said("machdep.cpu.brand_string"), "cores": cores}], "gpus": [{"name": g.get("sppci_model") or g.get("_name"), "cores": _number(g.get("sppci_cores"))} for g in shown]}


WINDOWS = ("[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; "
           "$c = @(Get-CimInstance Win32_Processor | ForEach-Object { @{ name = $_.Name; cores = @(@{ count = [int]$_.NumberOfCores; hz = [long]$_.MaxClockSpeed * 1000000 }) } }); "
           "$g = @(Get-CimInstance Win32_VideoController | Where-Object { $_.PNPDeviceID -and $_.PNPDeviceID -notmatch '^(ROOT|SWD|USB)' } | ForEach-Object { @{ name = $_.Name } }); "
           "ConvertTo-Json -Compress -Depth 5 @{ cpus = $c; gpus = $g }")


def _windows(ask=_ask):
    return json.loads(ask("powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS))


def clean(said):
    """What a system or a list says, as far as it makes sense, or None. A strange value is left out and never stops anything."""
    def whole(x, most):
        return int(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x <= most else None

    def dicts(x):
        return [y for y in x if isinstance(y, dict)][:64] if isinstance(x, list) else []

    def slim(x):
        return {k: v for k, v in x.items() if v is not None}

    if not isinstance(said, dict):
        return None
    name = lambda x: " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", x["name"]).split())[:120] if isinstance(x.get("name"), str) else ""  # noqa: E731
    cpus = [{"name": name(c), "cores": [slim({"count": whole(k.get("count"), 4096), "hz": whole(k.get("hz"), MOST)}) for k in dicts(c.get("cores"))]} for c in dicts(said.get("cpus"))]
    gpus = [slim({"name": name(g), "cores": whole(g.get("cores"), 4096), "units": whole(g.get("units"), 10 ** 6), "hz": whole(g.get("hz"), MOST)}) for g in dicts(said.get("gpus"))]
    return {"cpus": cpus, "gpus": gpus} if cpus or gpus else None


@functools.lru_cache(maxsize=None)          # a computer stays the same while many folders are listed
def of(system=sys.platform):
    try:
        return clean(_windows() if system == "win32" else _mac() if system == "darwin" else _linux())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def iphone(model):
    """What is in an iPhone, by its model, such as "iPhone17,3"."""
    number = model[len("iPhone"):] if (model or "").startswith("iPhone") else ""
    chip, cores = next((v for k, v in IPHONES.items() if number == k or k.endswith(",") and number.startswith(k)), (None, None))
    return {"cpus": [{"name": "Apple " + chip, "cores": [{"count": 2}, {"count": 4}]}], "gpus": [{"name": "Apple " + chip, "cores": cores}]} if chip else None


# ---------- what that adds up to ----------


def _apple(name):
    found = re.match(r"^Apple ([AM]\d+(?: (?:Pro|Max|Ultra))?)$", name)
    return found[1] if found and found[1] in APPLE else None


def cpu_hz(cpu):
    """All cores times their clocks, or None when one is not known."""
    cores, chip = cpu["cores"], _apple(cpu["name"])
    if chip and len(cores) == len(APPLE[chip][0]):
        cores = [dict(c, hz=ghz * 1e9) for c, ghz in zip(cores, APPLE[chip][0])]
    return sum(c["count"] * c["hz"] for c in cores) if cores and all(c.get("count") and c.get("hz") for c in cores) else None


def _plain(name):
    """A card's name as graphics.tsv writes it."""
    name = re.sub(r"\((r|tm|c)\)|[®™]|\b(nvidia|amd|ati|intel|corporation|advanced micro devices, inc\.|\[amd/ati\])(?=\W|$)", " ", name.lower())
    name = re.sub(r"\blaptop gpu\b|\bnotebook gpu\b", "mobile", re.sub(r"\bwith max-q design\b", "max-q", name))
    return " ".join(re.sub(r"(\d) gb\b", r"\1gb", name).split())


def _table(known={}):  # noqa: B006
    if not known:
        with open(os.path.join(HERE, "graphics.tsv"), encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#"):
                    name, units, mhz = line.rstrip("\n").split("\t")
                    known[name] = int(units) * int(mhz) * 10 ** 6
    return known


MORE = re.compile(r"^( (mobile|\d+eu|\d+gb|\d+sp|igp|graphics|gddr\d\w?|ddr\d))+$")


def _of_name(name):
    """The shading units times the clock of the card with this name. A name that stands for several gives the middle, if they are not far apart."""
    table, inside = _table(), re.search(r"\[(?!AMD/ATI)([^\]]*)\]\s*$", name)      # Linux writes "GP102 [GeForce GTX 1080 Ti]", and several between slashes
    if inside and "/" in inside[1]:
        parts = [_plain(p) for p in inside[1].split("/")]
        first = parts[0].split(" ")
        names = [p if p.split(" ")[0] == first[0] else " ".join(first[:-1] + [p]) for p in parts]
        found = [table.get(n) for n in names]
        if not all(found):
            return None
    else:
        plain = _plain(inside[1] if inside else name)
        found = []
        for one in (plain, " ".join(w for w in plain.split() if w != "graphics")):       # Windows writes "AMD Radeon 780M Graphics"
            found = found or ([table[one]] if one in table else [v for k, v in table.items() if one and k.startswith(one) and MORE.match(k[len(one):])])
    return (min(found) + max(found)) / 2 if found and max(found) <= 1.7 * min(found) else None


def gpu_hz(gpu, cpus=()):
    """All shading units times their clock, or None."""
    chip = _apple(gpu["name"])
    if chip:
        if chip in OLDER_GRAPHICS:
            return OLDER_GRAPHICS[chip] * 1e12
        return gpu["cores"] * 128 * APPLE[chip][1] * 1e9 if gpu.get("cores") else None
    found = _of_name(gpu["name"])
    if not found and gpu.get("units") and gpu.get("hz"):
        found = gpu["units"] * gpu["hz"]
    if not found and _plain(gpu["name"]) in ("radeon graphics", "raphael", "granite ridge") and any(re.search(r"Ryzen [3579] [79]\d{3}(X3D|X)?\b(?! ?H)", c["name"]) for c in cpus):
        found = 128 * 2.2e9                 # the small graphics inside AMD's desktop processors since 2022, which have no name of their own
    return found


# ---------- what is kept ----------


def note(db, root, said):
    said = clean(said)
    if said:
        db.execute("INSERT OR REPLACE INTO machines VALUES (?, ?)", (root, json.dumps(said, ensure_ascii=False)))


def keep(db, of=of):
    """Notes what this computer has, beside each of its own folders that can be reached. `db` is open for writing."""
    own = [r[0] for r in db.execute("SELECT id, path FROM roots WHERE id NOT IN (SELECT root_id FROM joined)").fetchall() if os.path.isdir(r[1])]
    said = of() if own else None
    if said:                    # else what was noted before stays
        for root in own:
            note(db, root, said)
    db.commit()


SIZE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(MB|GB|TB)\s*$", re.I)
UNITS = {"MB": 1 << 20, "GB": 1 << 30, "TB": 1 << 40}         # Google counts so: its 15 GB are 16,106,127,360 bytes


def _said(words):
    said = SIZE.match(words)
    if not said:
        raise Refused('Give the sizes as in "15 GB" or "2 TB".')
    return round(float(said[1].replace(",", ".")) * UNITS[said[2].upper()])


def plan(db, name, size, used=None):
    """Notes how much room the person has in a cloud drive and how much of it is in use in all, in their words, such as "2 TB". Returns the two in bytes."""
    size, used = _said(size), None if used is None else _said(used)
    if not size:
        raise Refused("A plan has some room.")
    rows = [r[0] for r in db.execute("SELECT r.id FROM roots r JOIN joined j ON j.root_id = r.id WHERE j.source LIKE ? AND LOWER(?) IN (LOWER(r.label), LOWER(r.computer))", (cloud.SOURCE + "%", name.strip()))]
    if not rows:
        raise Refused("No cloud drive on the list is called %s. List it first." % name)
    for root in rows:
        db.execute("INSERT OR REPLACE INTO plans VALUES (?, ?, ?, ?)", (root, size, used, time.time()))
    db.commit()
    return size, used


# ---------- the line ----------


def amount(n, unit):
    """A rough number with its unit, such as 57 GHz or 1.6 TB."""
    steps = ["", "K", "M", "G", "T", "P", "E"]
    i = 0
    while n >= 999.5 and i < len(steps) - 1:
        n, i = n / 1000, i + 1
    return "%s %s%s" % ("%.1f" % n if i and n < 9.95 else "%.0f" % n, steps[i], unit)


def room(n):
    """The same for the room in a cloud, in the units of its maker."""
    step = next((s for s in (UNITS["TB"], UNITS["GB"]) if n >= 0.9995 * s), UNITS["MB"])
    return amount(n / step * {UNITS["TB"]: 1e12, UNITS["GB"]: 1e9}.get(step, 1e6), "B")


def _some(known, all, one, many):
    """Such as "4 CPUs", or "3 of 4 CPUs" when the sum has only three of them."""
    return "%s%d %s" % ("" if known == all else "%d of " % known, all, one if all == 1 else many)


def _has(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone())


def total(db, found, drives, on):
    """
    What the person owns and rents: {"owned": [...], "rented": "...", "more": [lines]}, or None when nothing is listed. `found` is several.shown_as(db), `drives` space.drives(db, found), and `on` has the
    disk that each folder on this side of the clouds lies on, by the folder's name on the maps, so that a disk with several volumes, or one that two computers show, counts once.
    """
    roots = {id: (name, computer) for (id, name), computer in zip(((id, f[0]) for id, f in found.items()), (db.execute("SELECT computer FROM roots WHERE id = ?", (id,)).fetchone()[0] for id in found))}
    clouds = {r[0] for r in db.execute("SELECT root_id FROM joined WHERE source LIKE ?", (cloud.SOURCE + "%",))} & set(found) if _has(db, "joined") else set()
    if not found:
        return None
    # A computer has one entry beside each of its folders, and they were made in the same moment or replaced each other, so the newest list speaks for it.
    said = {}
    if _has(db, "machines"):
        for root, facts in db.execute("SELECT m.root_id, m.facts FROM machines m JOIN roots r ON r.id = m.root_id ORDER BY COALESCE(r.finished, 0)"):
            if root in roots and root not in clouds:
                said[roots[root][1]] = json.loads(facts)
    computers = list(dict.fromkeys(computer for id, (_, computer) in roots.items() if id not in clouds))
    cpus = gpus = 0
    known_cpus, known_gpus, more, silent = [], [], [], []
    for computer in computers:
        has = said.get(computer)
        if not has:
            silent.append(computer)
            continue
        parts = []
        for what, kinds, hz_of, sums in (("CPU", has["cpus"], cpu_hz, known_cpus), ("GPU", has["gpus"], lambda g: gpu_hz(g, has["cpus"]), known_gpus)):  # noqa: B023
            for one in kinds:
                hz = hz_of(one)
                if hz:
                    sums.append(hz)
                parts.append("%s %s, %s" % (what, one["name"] or "no name", amount(hz, "Hz") if hz else "speed not known"))
        cpus, gpus = cpus + len(has["cpus"]), gpus + len(has["gpus"])
        more.append("%s: %s." % (computer, "; ".join(parts)))
    if silent:                  # each has a processor, and nearly always graphics
        cpus, gpus = cpus + len(silent), gpus + len(silent)
        more.append("Processors and graphics not known yet: %s. A new list of it adds them." % ", ".join(silent))
    disks, listed = {}, 0
    for d in drives:
        names = [r for r in d["roots"] if r in on]
        if names:
            disks.setdefault(on[names[0]], []).append(d)
    rooms = {name: sum(d["total"] for d in some) for name, some in disks.items() if all("total" in d for d in some)}
    if disks:
        more.append("Drives: %s." % ", ".join("%s (%s)" % (name, amount(rooms[name], "B") if name in rooms else "size not known") for name in sorted(disks, key=lambda n: -rooms.get(n, 0))))
    owned = [("%s (%s)" % (amount(sum(known), unit), _some(len(known), all, one, many)) if known else "%s, %s not known" % (_some(all, all, one, many), what))
             for known, all, unit, one, many, what in ((known_cpus, cpus, "Hz", "CPU", "CPUs", "speed"), (known_gpus, gpus, "Hz", "GPU", "GPUs", "speed"), (list(rooms.values()), len(disks), "B", "drive", "drives", "size")) if all]
    plans = {r[0]: (r[1], r[2]) for r in db.execute("SELECT root_id, bytes, used FROM plans")} if _has(db, "plans") else {}
    accounts, rented = {}, []
    for root in clouds:
        accounts.setdefault(roots[root][1], []).append(root)
    for name, some in sorted(accounts.items()):
        used = space.own(db, some)
        size, full = next((plans[r] for r in some if r in plans), (None, None))
        rented.append((size, used))
        more.append("%s: %s." % (name, "a plan of %s, with %s%s in listed files" % (room(size), "%s in use and " % room(full) if full is not None else "", amount(used, "B")) if size else "%s in listed files. The size of the plan isn't known yet" % amount(used, "B")))
    paid, open_ = sum(s for s, _ in rented if s), [u for s, u in rented if not s]
    words = ([room(paid)] if paid else []) + (["%s in use" % amount(sum(open_), "B")] if open_ else [])
    more.append("Drives, computers and clouds count here once they are on these maps. CPUs: cores times the clock that all of them can hold, or the highest clock where only that is known. "
                "GPUs: shading units times their clock, which is about half of the FLOPS that makers name. The numbers are rounded.")
    return {"owned": owned, "rented": " and ".join(words) or "nothing yet", "more": more}


def text(sums):
    return "Owned: %s\nRented: %s" % (", ".join(sums["owned"]) or "nothing yet", sums["rented"])

"""The commands of the facet maker and the maps: survey, check, selection and maps. docs/facets.md tells Claude how to use them."""

import sys
from pathlib import Path

from . import chosen, cloudlook, disks, inventory, media, power, several, space
from .facets import labels, survey
from .facets.rules import Facets, FacetsError
from .maps import build, depths, suggest

NO_FACETS = {"facets": []}


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    print(f"Written: {path}")


def _suggestions(labelled):
    lines = []
    named = suggest.advice(labelled)
    if named:
        lines += ["# The maps you named", ""]
        for line, better in named:
            lines += [f"- {line}", *(f"  - To improve: {b}." for b in better)]
        lines.append("")
    lines += ["# Paths that divide these files well", "", "A path is the order of grouping. Name the ones worth showing in the facets file, under maps.", ""]
    for s in suggest.suggest(labelled, 15):
        path = ", ".join(f"{id}:{depth}" if depth > 1 else id for id, depth in s["path"])
        lines.append(f"- {path}: score {s['score']:.2f}, {s['sorted']:.0%} sorted, largest top box {s['largest']:.0%}, {s['top']} top boxes, {s['ends']} end boxes")
    return "\n".join(lines) + "\n"


def run(command, folder, facets=None, title=None, note="", invented=False, after=0, answers=None, kind=None):
    """Runs one command on a work folder. None of them opens a person's files, and they write only in that folder."""
    where = Path(folder)
    path = Path(facets) if facets else where / "facets.json"
    if command == "check" and not path.exists():
        print(f"There is no {path} yet. Read survey.md and write it first; docs/facets.md says how.", file=sys.stderr)
        return 1
    try:
        if command != "survey" and (path.exists() or facets or command == "check"):
            rules = Facets.load(path)
        else:
            rules = Facets(NO_FACETS)
            if command == "maps":
                print(f"There is no {path} yet, so the maps use only dates and kinds.")
    except FacetsError as e:
        print(e, file=sys.stderr)
        return 1
    if command == "maps":
        db = inventory.connect(where, write=True)       # lists from before the disks were noted; and free space changes
        disks.keep(db)
        space.keep(db)
        media.keep(db)
        if not invented:            # an invented life has invented computers, not this one
            power.keep(db)
        db.close()
    labelled = labels.label_inventory(where, rules)
    if command == "for-cloud":
        db = inventory.connect(where, write=True)
        try:
            roots = {id: name for id, (name, _, _) in several.shown_as(db).items()}
            if answers is not None:
                doubtful, back = cloudlook.learn(db, labelled, roots, answers)
                print("Taken in. Doubtful: %d. Taken back: %d." % (len(doubtful), len(back)))
                labelled = labels.label_inventory(where, rules)
            if kind:
                count = cloudlook.answer(db, labelled, roots, *kind)
                print("Noted %s for %d folders: %s." % (kind[1], count, cloudlook.KINDS[kind[0]]))
                labelled = labels.label_inventory(where, rules)
            count, more = cloudlook.write(labelled, where)
            if count:
                print("%d lines with folders are in %s%s. Read their names as it says there, and give the answers to `for-cloud`." % (count, where / cloudlook.LIST, ", and %d more follow" % more if more else ""))
            else:
                print("Every folder that would get a copy in a cloud has been looked over. Make the maps again.")
                print("\n".join(cloudlook.ask(db, labelled, roots, where)))
        finally:
            db.close()
    elif command == "selection":
        text, more = chosen.listing(labelled, after)
        print(text)
        if more:
            print("%d more follow, with fewer signs: selection --after %d" % (more, after + chosen.LISTED), file=sys.stderr)
    elif command == "survey":
        _write(where / "survey.md", survey.survey(labelled))
    elif command == "check":
        _write(where / "fit.md", survey.report(labelled) + "\n" + _suggestions(labelled) + "\n" + depths.text(labelled))
        improve = sum(1 for _, better in suggest.advice(labelled) if better)
        if improve:
            print(f"{improve} of the {len(labelled.maps)} maps can be improved: see \"The maps you named\" in fit.md.")
    else:
        labels.save(labelled, where / "files.labels.sqlite")
        print(f"Written: {where / 'files.labels.sqlite'}")
        build.write(labelled, where / "maps.html", title=title or "Your files, many ways", note=note, invented=invented)
        print(f"Written: {where / 'maps.html'}")
        if labelled.owned:
            print(power.text(labelled.owned))
        left = len(cloudlook.waiting(labelled))
        if left:
            print("%d folders would get a copy in a cloud or in a place that can become one, and nobody has looked over their names: `for-cloud`. Until then the page says that private papers may be among them." % left)
    return 0

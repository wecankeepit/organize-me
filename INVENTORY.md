# The inventory

One SQLite file, `files.inventory.sqlite`, in the work folder. It describes files and never holds their contents.
`organize_me/inventory.py` creates it. It is the only thing that the facets and maps need: they never open the files.

```python
from organize_me import inventory
db = inventory.connect("private")          # a work folder or the file; opens it for reading only
for row in db.execute("SELECT * FROM inventory WHERE answer != 'theirs' AND sidecar = 0"):
    row["path"], row["size"]
```

## One row per file: the view `inventory`

| Column | What it holds |
|---|---|
| `id` | Number of the file. It stays the same when a scan stops and resumes. |
| `root_id`, `root`, `computer` | The scanned folder: number, short name, and the computer it is on. `roots.path` has its address. |
| `path` | From the root, always with `/`. |
| `folder`, `dir_id`, `name` | The path's folder, that folder's number in `dirs`, and the file's name. |
| `ext`, `kind` | Lowercase ending without a dot, and what it usually means (`photo`, `document`, `installer`, `other` …; `naming.py` has the list). |
| `size` | Bytes. Empty if the computer could not read it. |
| `modified`, `created` | Seconds since 1970, UTC. `created` is often empty. Table `clocks` keeps how far the computer's own time was from UTC, so that every map gives the day as it was there. |
| `secret` | Empty, or why the file must not be opened (`keys`, `password store` …). A mail archive with `mail database` may be looked into only to say what it is. |
| `cloud` | 1 when only a placeholder is here, so that opening it would download it. 2 when the file is on another computer, in a cloud drive or on a phone, whose list was joined. |
| `sidecar` | 1 for a `._name` file, which a Mac writes beside `name` on some drives. Leave these out of maps. |
| `hard_link` | The same text on two rows means one file under two names, taking space once. Always empty for files listed on Windows, so there such files count as copies, and their space counts twice in the totals of `status`. |
| `bundle_id`, `bundle`, `bundle_kind` | Set inside a folder that people see as one item, such as a photo library or an app: its number, path and kind. |
| `answer`, `confidence` | `mine`, `theirs` or `unsure`, and 0 to 1. A file not sorted yet is `unsure` with 0. |
| `rule`, `reason` | What decided, and a sentence for people. |
| `copy_group`, `copy_evidence` | Files with the same number are copies. `name`: same size, name and date, never opened. `order`: a numbered folder holds files of the same sizes in the same order as another folder, never opened. `likely`: same name and exact size with another date, where one of them can't be opened here, as in a cloud drive or on a phone. `parts`: the start, middle and end match too. `whole`: everything in them matches. Files that were opened and differ are never in one group, whatever else speaks for it. |

`theirs` means "you could get it again from somewhere else", not only "someone else made it". How many copies there are never decides it: a person's
own photo may be on all their computers and in the cloud. With the rule `collected`, each file is `theirs`, but somebody chose and kept them, such as
saved postcards. The choice exists only here, so the maps show each such folder as one box, "Collected by you".

## Other tables
`joined` says which roots came from other computers' lists, from a cloud drive's (`source` begins with `cloud:`), or from a phone (`phone:`), with the folder as that computer names it, and `brought` holds what was learned there (`several.py`).
`places` holds what the person said about places that aren't linked: still to come or left out (`covered.py`).

`disks` holds the disk that each root lies on, as its computer names it, so that two folders on one disk don't count as each other's backup (`disks.py`). It is empty where the computer couldn't tell.
`room` holds the size, free space and block size of the drive under each root, what its listed files add up to and what they take up in whole blocks, with the time of the measurement. Roots with the same `pool` share one free space (`space.py`).
`media` holds what kind of drive each root lies on (`solid`, `spins` or empty), how it is connected, and who said so: the system, a measurement or the person, whose word wins (`media.py`). Empty means that nobody knows.
`machines` holds the processors and graphics of the computer or phone that each root is on, as its system names them, in JSON. `plans` holds how many bytes the person has room for in a cloud drive, as they said, how many are in `used` in all, and when they `said` so. `power.py` adds both up for the line at the top of the maps.
`homes` holds where the person said that a root's drive is, `here` or `elsewhere`. Without a row it is here, and a cloud drive elsewhere.
`clouds` holds what the person said about copies of a folder in a cloud, `yes` or `no`, for all in it. Without a row, `offline.py` keeps closed files and possible records about other people from it.
`cloud_looks` holds the folders whose names Claude looked over before a copy in a cloud was suggested: `go` for that folder alone, or `hold` with a `kind` and a reason for a doubtful one and all in it, `loose` for one where only the files directly in it are doubtful, and `free` for an ordinary one inside a doubtful one, until the person says yes (`cloudlook.py`).
`cloud_kinds` holds the person's answers for whole kinds: `yes` for a folder that they were asked about, or `no` for all of the kind, with root 0 and no folder.
`picks` holds what the person or Claude put into the curated selection or took out, by root, folder and name (`chosen.py`). The person's answer wins.

`roots` and `dirs` hold the folders, also the ones that could not be read (`state` is `failed` or `skipped`, `why` says why; `again` or `gone` only while `refresh` works).
`answers` holds what Claude or the person said about a folder. `marks` holds what the person marked in the maps page: files, files alike, folders or a whole group (`marks.py`). `proofs` holds the files that were looked up in the public list of published files: their
SHA-1, whether they are on it, and whether a camera's or a publisher's details are in them (`known.py`). `matched` holds the pairs that `order` found. `reads` and `looked` remember which files were opened, so that
none is opened twice. `taken` holds the moment that a camera wrote into a photo, in the camera's own time and as it stands there: empty text where there is none, or where no camera model is named with it (`camera` is 2 where one is) (`taken.py` decides which can be believed). `meta` holds the settings.

A label may be more careful than `answer`: the maps count a file of a kind that people make as `unsure` when it is `theirs` with less than 0.6, or with less than 0.8 by a rule that knows only the folder or the format. What a copy or the person decided stays.

## Rules
- One program writes at a time. Anything may read meanwhile.
- Labels live in their own file in the work folder, matched by `id`, so labeling never waits for a scan.
- A change to the columns raises `FORMAT` in `inventory.py`. New columns may be added without that.
- An inventory of real files never goes into git. `.gitignore` refuses this file's name.

## Try it
`python3 examples/invented/make.py inventory private/invented` makes the inventory of an invented life: about 4,000 files over
17 years, with the true answers. `examples/invented/files.tsv` also says who and what each file is about (`about`), which
is the answer sheet for facets and is not in the inventory.

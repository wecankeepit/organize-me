# Facets and maps: the steps for Claude

This turns an inventory into maps a person recognizes their life in. You need a work folder that holds
`files.inventory.sqlite` ([INVENTORY.md](../INVENTORY.md)). Below, `WORK` is that folder.

Nothing here opens a person's files. The programs read the inventory and write only in `WORK`. The survey you read
holds names, folders, sizes and dates, so say to the person that those go to Claude.

## The steps

1. **Survey.** `python3 -m organize_me survey --work WORK`, then read `WORK/survey.md`. It has the folders, the words
   that names repeat, the years and a sample. It leaves out what is generally downloadable and the names of secret files.
2. **Propose facets.** Write `WORK/facets.json`: three to six questions about this person's files, and the values that answer
   them. Good ones come from their life, not from a list: people, places they lived, jobs, projects, events, parts of life.
   A facet is worth having when it sorts most files, or when a person would care about it even though it sorts few.
3. **Check.** `python3 -m organize_me check --work WORK`, then read `WORK/fit.md`. For each facet it gives the share of
   files sorted, the files each value took, and the largest folders left out. It also scores paths of facets.
4. **Improve.** Add rules for the largest folders left out, and correct values that took too many files or none. Two or three
   rounds are usually enough. A file that no name explains stays "not sorted": a gap is better than a guess.
5. **Name the maps.** Choose four to seven paths that show different sides of the same life, name each one in the person's
   own terms, and add them under `maps`. Then `python3 -m organize_me maps --work WORK` writes `WORK/maps.html`.
6. **Look at it, then show it.** Open the page yourself before the person does. It is one file that needs no server. [steps.md](steps.md) says what to ask then.

Two million files take under a minute for each step. When the inventory changes, run step 3 and `maps` again. The same
`facets.json` keeps working, and new folders show up among those left out.

When contents have been read, `project`, `person`, `place`, `event` and `type` are facets too, and a map's `path` may name them. If `facets.json` has a facet with one of these ids, the values
found in contents go into it: "Isle of Skye" goes to the value whose `words` have "skye", and a value that fits none is added.

## The facets file

```json
{
  "facets": [
    {"id": "person", "name": "Person", "asks": "Who is it about?", "values": [
      {"name": "Family/Maya", "words": ["maya", "recital*"], "folders": ["Old laptop/Users/maya"]},
      {"name": "Family/Dad", "words": ["dad"], "not": ["dad jokes"]}
    ]},
    {"id": "home", "name": "Home", "asks": "Where did we live?", "values": [
      {"name": "Boston", "words": ["boston", "elm street"]},
      {"name": "Boston", "from": "2003-09", "to": "2011-06"}
    ]}
  ],
  "maps": [
    {"name": "Everyone's own shelf", "says": "A folder for each person, by year.", "path": ["person:2", "when"], "size": "files"}
  ]
}
```

A value's name may hold levels, such as `Family/Maya`. The same name may appear twice, with different rules. A value says:

| Key | It matches |
|---|---|
| `words` | Whole words in a folder's or file's name, without regard to capitals or accents. `recital*` also matches "recitals". A phrase must be inside one name. |
| `folders` | A folder and everything in it, from the root, without the root's own name or regard to capitals or accents. `*` stands for any part of one name, `**` for any folders. |
| `names` | A regular expression, tried on each folder's and file's name. |
| `kinds` | Only these kinds, as the inventory names them: `photo`, `document`, `sheet` … |
| `from`, `to` | Only files made in these dates: `2009`, `2009-07` or `2009-07-14`. |
| `not` | Not when these words are anywhere in the path. `recital*` works here too. |

A file matches when one of `words`, `folders` and `names` fits and every other key fits too. When two values match, the name
closest to the file wins, then a folder rule, then the longer phrase, then the one written first. A value with only `kinds` or
dates is the last resort, which suits "where we lived then".

Three more appear when they find something: `role` (Final version, Latest version, Working version, Only in a backup, In an archive), `work` (the versions of one piece of work) and `kept` (the places that have a copy). A map's `path` may
name them. They come from names, folders, dates and places (`versions.py`), and up to three maps show them by themselves unless one of yours does. Look at **Finished and in progress** before the person does. Between the role and the work it groups by one of your facets when that sorts at least 60% of those files into 4 to 40 values, else by year. A group with more than 40 works is divided again, by the next best facet and then by year. Files without other versions are left out there; **Only in a backup or an archive** shows those that are kept nowhere else. To correct a role, add a
facet with the id `role` and give its values rules: they win, and what the program found fills the rest.

One more appears when any content is there more than once: `times` (Number of copies: once, 2 times, 3 times …, and with `times:2` also how sure that is). The page has a map of it by itself unless one of yours names it. A map with `times` in its path
always counts every copy, so its boxes add up to more than on the other maps.

Four facets are always there: `when` (year, then month), `kind` (then file type), `whose`, and `where` (the folders as they are today).
The date is the earlier of the modified date and a date in the file's or folder's name, because copying often resets the first. A folder's month counts, but its day only when the files agree with it.

Copies, as the inventory's `copy_group` records them, help each other. All take the earliest date that any of them has, so copies made
in one go don't pile up in the year they were made. A facet that one copy leaves blank, or answers by kind or date alone, takes
its label from another. Copies whose folders name two different values each keep their own, and
the file is then in both boxes. The totals still count it once, and the page says how many files that is. A copy that a `not` kept away from a value stays without it.

In a map, `path` is the order of grouping, and `person:2` means two levels. `size` is `size` (bytes), `files`, or `keep`: how
many files are probably only the person's. For `keep`, a file sorted as theirs counts one, an unsure one half, one that is generally
downloadable nothing, and copies share one count. It is a judgement, mostly from names and folders, not a check: copies on other drives, in the cloud
or with other people are not looked for. So a map's `says` must not claim that nobody else has the files, or that they can't be replaced. Write "probably only yours", and that copies outside the listed folders aren't checked.

The page counts copies once unless the person unticks that: it shows the copy that is most theirs,
outside backup folders, with the earliest date. Maps of today's folders and of the number of copies always show every copy. The person can build any other map there.

The page always begins with two maps of its own, so don't write them: "Where they are now", and "Originals, backup and curated selection". The second shows only files that aren't generally downloadable: the originals, a copy of each on another drive,
and a small selection. Copies that don't exist are gray and dashed. On every map the generally downloadable files are one block that never takes more than a fifth of the room, and one switch hides it everywhere. In "Where they are now" they stay in their folders, in gray.

## Try it on invented files

```
python3 examples/invented/make.py inventory private/invented
cp examples/invented/facets.json private/invented/
python3 -m organize_me maps --work private/invented --invented
```

`examples/invented/facets.json` was written from the survey. Its people are right for 99% of the files it sorts and its places
for 95%, against the true answers. It sorts 76% of the files that are about someone: the rest are numbered photos in folders that say nothing.

## How it is built

`organize_me/facets/` has the survey, the rules and the labels. `organize_me/maps/engine.js` groups files and lays out boxes,
`page.js` is the page, `keeping.js` draws the map of originals, backup and selection, whose content comes from `keeping.py`, `disks.py` and `chosen.py`, and `build.py` puts them and the labels into one file. `python3 -m unittest discover -s tests` runs all
tests; the ones for `engine.js` need Node, which nobody needs to use the map.

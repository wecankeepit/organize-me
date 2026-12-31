# Facets and maps: the steps for Claude

This turns an inventory into maps a person recognizes their life in. You need a work folder that holds
`files.inventory.sqlite` ([INVENTORY.md](../INVENTORY.md)). Below, `WORK` is that folder.

Nothing here opens a person's files. The programs read the inventory and write only in `WORK`. The survey you read
holds names, folders, sizes and dates, so say to the person that those go to Claude.

## The steps

1. **Survey.** `python3 -m organize_me survey --work WORK`, then read `WORK/survey.md`. It has the folders, the words
   that names repeat, the years and a sample. It leaves out what is generally downloadable and the names of secret files.
2. **Propose facets.** Write `WORK/facets.json`: three to six questions about this person's files, and the values that answer
   them. Good ones come from what these files are about, not from a list, and not from the invented person below. "Ideas for different people" has some to begin with.
   A facet is worth having when it sorts most files, or when a person would care about it even though it sorts few.
3. **Check.** `python3 -m organize_me check --work WORK`, then read `WORK/fit.md`. For each facet it gives the share of
   files sorted, the files each value took, and the largest folders left out. It also scores paths of facets.
4. **Improve.** Add rules for the largest folders left out, and correct values that took too many files or none. Two or three
   rounds are usually enough. A file that no name explains stays "not sorted": a gap is better than a guess.
5. **Name the maps.** Choose four to seven paths that show different sides of the same files, begin them with different facets, and add them under `maps`. [principles.md](principles.md) has a few ideas from Marie Kondo, researchers and archivists, with what each is worth: use one or two where they fit. Each needs a title, a motto and
   a description that somebody who never saw such a map understands at once: "Words for a map" says how. Run `check` again: "The maps you named" in `fit.md` says which can be improved. Then `python3 -m organize_me maps --work WORK` writes `WORK/maps.html`.
6. **Look deep, not only at the top.** Somebody's main folders can be in good order while a folder five levels down is not. The end of `fit.md` names such folders at any depth, why, and what is known of them. "Inside one folder" below says what to do with them.
7. **Look at it, then show it.** Open the page yourself before the person does. It is one file that needs no server. [steps.md](steps.md) says what to ask then.

With two million files, `check` and `maps` take several minutes each. When the inventory changes, run step 3 and `maps` again. The same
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
    {"name": "A drawer for each of us", "motto": "Everyone knows where to look.", "says": "A folder for each person, by year.", "path": ["person:2", "when"], "only": "person", "size": "files"}
  ]
}
```

### Words for a map
The page shows each map with its title, motto and description, and draws a picture of the idea from the person's own files. The picture needs nothing from you.

- `name`: a title of two to five words, at most 34 characters, that names what they would find: "Client files", "Two homes and two journeys". Not the facets: "Person, then year" says how it is built and not why.
- `motto`: one short line, at most 60 characters, for the moment when somebody would want this map: "When the phone rings, open one folder."
- `says`: one or two plain sentences on what is in the outer folders and what is inside them. Say it when files are left out.
- Write in the language of the person's own folders. Praise nothing and promise nothing: each map is one way among several, and none is the right one.
- `only` leaves out the files that a facet of the path can't sort. Use it for a map about something that only some files have, such as trips or clients. Without it one gray box can fill the map.

A map without these words still works: the page makes some from its path. Yours are better.

### Inside one folder
A map can be for one folder, at any depth, while everything around it stays as it is:

```json
{"name": "One shelf per voice", "motto": "Everything that one person told us.", "says": "A folder for each person who was interviewed, with drafts and final transcripts apart.",
 "path": ["teller", "role"], "inside": "Society laptop/Society/Archive/Oral history/Interviews/Transcripts", "loose": true}
```

`inside` is the folder as `fit.md` writes it, from the name of the listed folder on. `loose` means only the files that lie directly in it, not its folders. The page shows these maps in a part of their own, **Deep inside your folders**.

The program (`depths.py`) looks at every folder by itself and names one only for a sign that anybody can check: 100 loose files or more, several subjects among them, drafts beside finished versions, the same files twice, or a folder for each single file.
It suggests an arrangement when one divides the files well, so you don't have to write any. Write your own words for the few that matter most, and correct the path where you know better. Folders without a sign are well kept as far as anybody can tell: say so, and imagine nothing there.
An arrangement also has to divide the files clearly better than today's folders do, and in doubt the folder is left alone. So a folder with the photos of one event or day stays as it is while it has fewer than 300, a few photos are not parted by person, nor any where many show several people, and no folder is parted by kind of file.
Among papers and other work a subject comes before a date, whether names or readings tell it, and also when it sorts only four in ten files: the others stay where they are. Where nothing but dates can be told, the page says "for now", and what a first look into the files would take.
Files that gather at the top of a drive have little in common, so years are not suggested for them. A website or wiki that lies on a drive as files (a start page, its pages and what they show) stays in one piece on every map, as a software project does.
Values with levels work here too: where nearly all files of a folder are about `Garden`, it is divided by `Garden/Pond` and `Garden/Shed`.
Sets that somebody chose by hand are left alone: wallpapers, albums, portfolios, and photos of many days and many cameras side by side.
Files that belong together by name always stay together, on every map but today's folders and in what is saved of the chosen one, and bear one name: a photo and its edits, a Live Photo and its film, a raw picture and its JPEG, a film and its subtitles (`beside.py`). Keep to all of this in the maps you write for a folder.

**These maps grow from the bottom up.** Each says what it rests on: contents, names, or only dates and kinds. None has to be complete, and they needn't all be at the same stage:

1. After the first pass, over names and dates, `fit.md` lists words that several names have in folders without a subject. Where they are about something, add them to a facet and run `check` again: that costs nothing. It also lists the folders with a sign, those among them for which no arrangement is known yet, and those where reading would tell most.
2. Ask `gates --inside FOLDER` what a pass through one of them would take. When it says that no item may be opened, leave it. Otherwise `next --inside FOLDER`, or `pictures --inside FOLDER` for photos, and `learn`.
3. `check` and `maps` again. The folder has an arrangement by what is in the files, if they are about several things. If a project or an event turns out to lie in several folders, the folder around them is named too, so what was learned deep down changes what is imagined further up.
4. Look at the facets again: content may have shown a subject that belongs on the maps of everything.

### Ideas for different people
| Whose files | Facets that often fit | Maps they may like |
|---|---|---|
| A student | course and term, what a file is for, side of life | a shelf for each course; to learn, to hand in, to clear out |
| A family | who, trip or feast, when one would look for it | everybody's phone photos together by month; "the boiler broke" |
| A small business | client, job, step of the work, supplier, tax year | client files; from quote to paid; the accountant's box |
| Somebody who makes things | work, stage, material, show or publisher | works from sketch to final; what can be used again |
| Somebody with old papers and photos | person, generation, place, who should have it one day | the family by generation; to hand on |

These are only a start. Someone with 300 files needs two maps, not seven, and someone whose files are all from this year needs months: `when:2`.
Most photos on any phone are everyday photos. Where they fill a map about something else, give it `only`.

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

Four more tell of storage (`speed.py`): `pace` (Speed it needs, and with `pace:2` why), `speed` (Speed now, and with `speed:2` the drive), `fit` (whether the two agree) and `format` (File system). Don't build a map from them yourself: the page has it. In a map's `path` they make every copy count, because each takes room on its own drive.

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

The page has four parts. **What everyone asks** holds the maps that are the same for every person, so don't write them: "Where they are now", "Originals, backup, selection", "Fast, middle and slow storage", and "Drives in a better format" when a drive would clearly gain. **Ways to arrange your files** are yours. **Deep inside your folders** has single folders that could be arranged differently, see "Inside one folder". **More about copies**
has what the program found about copies by itself. The map of originals, backup and selection shows only files that aren't generally downloadable: the originals, a copy of each in another place (a second drive in the same place is marked as partly safe),
and a small selection. Copies that don't exist are gray and dashed. On every map the generally downloadable files are one block that never takes more than a fifth of the room, and one switch hides it everywhere. In "Where they are now" they stay in their folders, in gray.

## Try it on invented files

```
python3 examples/invented/make.py inventory private/invented
cp examples/invented/facets.json private/invented/
python3 -m organize_me maps --work private/invented --invented
```

`examples/invented/facets.json` was written from the survey. Its people are right for 99% of the files it sorts and its places
for 95%, against the true answers. It sorts 76% of the files that are about someone: the rest are numbered photos in folders that say nothing.

Five more invented people keep organize-me from fitting only one kind of life: a student with one laptop, a family and its phones, a joiner's workshop, a retired couple in Germany, and a local history society whose top folders are fine and whose trouble lies four to six levels down. `python3 examples/invented/people.py student private/student`
makes one of them, with facets, and `maps --work private/student --invented` its page. When you change a rule, a default or a word on the page, look at all of them.
`python3 examples/invented/people.py society private/society-read read` adds what a reader would have found in a folder of scans, so that the two pages show what a pass over contents changes.

## How it is built

`organize_me/facets/` has the survey, the rules and the labels. `organize_me/maps/engine.js` groups files and lays out boxes,
`page.js` is the page, `telling.js` writes words for a path that has none and draws the small pictures, `handover.js` describes the map that the person chose, beside today's state, as one ZIP file, `keeping.js` draws the map of originals, backup and selection, whose content comes from `keeping.py`, `disks.py` and `chosen.py`, `speed.js` colors and explains the maps of storage speed and formats, which come from `media.py`, `speed.py`, `formats.py` and `reform.py`, `depths.py` finds the folders whose inside could be different and `depths.js` works out ways for any folder that is opened, and `build.py` puts them and the labels into one file. `python3 -m unittest discover -s tests` runs all
tests; the ones for the page need Node, which nobody needs to use the map. `tests/open_page.js` opens a finished page without a browser: `tests/test_choosing.py` chooses every map with it, saves the description and reads it back. It says nothing about looks, so look at the page yourself too.

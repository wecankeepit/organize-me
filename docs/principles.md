# Ideas for maps, from people who tidy, study and archive

For Claude, when it imagines maps for someone (step 5 of [facets.md](facets.md)). Use one or two of these when they fit the person's files.
Most maps should still come from the person's own life. Each idea says how well it is supported, so that no map promises more than anyone knows.
Give credit in a map's `says`, as in "after an idea by Marie Kondo", never as if the person named had made or approved the map.

## Four maps to consider

**Every project in one place.** *Is each project whole, or in pieces?*
- Idea: people think in projects, while programs keep documents, photos and mail apart. Of the top folders of 20 people, about 80% were named after projects and 6% after formats ([Bergman and others](https://www.tau.ac.il/education/muse/publications/95.pdf), 2006). A small study.
- Path: `["project", "where"]`. Each project opens into the places its files are in today, so a scattered one shows many parts. `["project", "kind"]` shows what it is made of.
- Needs: a `project` facet, from names and from readings. Good when several projects lie in more than one top folder.

**In use, on record, to enjoy.** *What are you working on, and what is only being kept?*
- Idea: three shelves that Marie Kondo's co-author Scott Sonenshein [describes](https://www.artofmanliness.com/career-wealth/career/declutter-office-digital-work-life/) for email (current projects, records, saved work), close to Tiago Forte's [PARA](https://fortelabs.com/blog/para/), which sorts by how soon you will act on something. Authors' advice, not tested.
- Path: `["use:2", "when"]`, with a facet like the one below. The rest is called "Quiet", not "Archive" or "Old", because nobody decided that.
- Needs: dates, and folder names that tell records (tax, insurance, contracts, certificates) from things kept for pleasure. The inventory doesn't know when a file was last opened, so say "recently changed", not "recently used".

**Who it came from.** *Which computer, person or job did it arrive with?*
- Idea: archivists keep what came from one source together, and leave the order it had ([provenance](https://dictionary.archivists.org/entry/provenance.html), [original order](https://www.archives.gov/research/alic/reference/archives-resources/terminology.html)), because the surroundings explain a file. Long professional practice, not tested on people's own files.
- Path: `["source", "where"]`: a box for each old computer, relative or employer, and its old folders inside.
- Needs: a `source` facet, mostly `folders` rules. Good when a drive was filled from several computers or people. Leave what has no known source unsorted.

**Front row, back row.** *What could step back without being deleted?*
- Idea: when people could move files to a gray area at the bottom of the same folder, they cleared 33% away, against 20% when they could only keep or delete, and 81% of 96 people found it easier ([Bergman and others](https://microsoft.com/en-us/research/wp-content/uploads/2016/02/CHI2009-Bergman-GrayArea.pdf), 2009). One experiment, one cleaning session, usable records from 78.
- What it would show: each folder in two parts, with superseded versions, spare copies and leftovers behind.
- **Not built.** It needs a facet made by code from `role` and the copies. Until then `["project", "role"]` comes closest, for the few files that have a role.

## A facet to start from

Only the shape is general. The words and folders come from the person's survey, in their own language. The dates count back from the newest files, about a year.

```json
{"id": "use", "name": "What you do with it", "asks": "In use, on record or to enjoy?", "values": [
  {"name": "On record/Tax and money", "words": ["taxes", "invoices", "bank", "mortgage"]},
  {"name": "To enjoy/Photos and films", "kinds": ["photo", "video"]},
  {"name": "In use", "folders": ["Documents/Harrow Clay"], "from": "2019-06"},
  {"name": "Quiet", "kinds": ["document", "sheet", "slides", "design"], "to": "2019-05"}
]}
```

## What holds for every map

- **Folders matter, even with good search.** People said they reached 56 to 68% of their files through folders and searched for 4 to 15% ([Bergman and others](https://cris.openu.ac.il/en/publications/improved-search-engines-and-navigation-preference-in-personal-inf-2/), 2008). Well supported, though from before today's AI search. Email is different: there people search far more.
- **Neither too deep nor too full.** One more level cost as much time as about 21 more items in a folder, among 296 people who looked for files they had opened lately ([Bergman and others](https://www.tau.ac.il/education/muse/publications/101.pdf), 2010). So give a group of hundreds one more level, and don't add a level that sorts five files. Don't use their formula for folders of thousands: nobody tested it there.
- **Photos want time, people and events.** In folders people failed to find 71% of old family pictures, and with a phone's timeline, search and faces 29% ([Bergman's group](https://cris.biu.ac.il/en/publications/its-too-much-for-us-to-handlethe-effect-of-smartphone-use-on-long/), 2023).
- **What someone did with a file shows its value:** renamed it, copied it, sent it, kept its versions. So does whether it could be replaced ([Marshall](https://dlib.org/dlib/march08/marshall/03marshall-pt2.html), 2008). From interviews. Value also changes with time, so a map never calls a file worthless.
- **Name groups before single files.** Archivists describe a series or a folder first and go deeper only where it pays ([Greene and Meissner](https://siarchives.si.edu/blog/how-much-enough), 2004).
- **A copy counts as safe from fire only when it is somewhere else** ([three copies, two kinds of storage, one away](https://www.cisa.gov/back-government-data)). Widely given advice.

## What not to take over

- Throwing away. organize-me deletes nothing, and rules such as "not opened in three years" ignore that value changes.
- "Few folders, search does the rest", from *Joy at Work*: it goes against the first point above.
- Exactly ten folders, as in [Johnny.Decimal](https://johnnydecimal.com/documentation/introduction). Few choices at each step help. The number is a preference.
- Telling people that they hoard. Don't comment on how much someone keeps.
- A map of what the family would need after a death (Margareta Magnusson's Swedish death cleaning). Make it only when the person asks for it.

# Understanding files by content

Names, folders and dates are where organize-me starts. They are not enough to end with. This is the design for the rest: which files
to open, in what order, how deeply, and how what one file says helps the files that nobody opened.

**Built:** the gates and the sharing of answers (`understand.py`), the code that takes details and first pages out of files (`contents.py`), the way to
hand them to a reader (`reader.py`), several files side by side, code that judges files by those already read (`alike.py`), suggested names (`names.py`), and all of it in the maps. Tried on invented files.
A pass that looks at pictures (`pictures.py`, `looking.py`) works on drawn pictures.
Scans kept as PDF are read from a picture of their first page.
**Not built:** looking into films.

## What each file ends up with
| | |
|---|---|
| **Home** | Is its proper home somewhere else, such as a maker's site, a shop or a journal? With the evidence. |
| **Description** | One or two sentences. |
| **Facts** | Date made, kind of thing, who, where, project, event, sender, language: only those that apply. |
| **Names** | One suggestion in each candidate naming system. |
| **Places** | Its folder in each candidate folder system. These are the maps. |

Each fact says where it came from: *read* in this file, *shared* by files like it, or *guessed* from names. The page shows which, and a
gap stays a gap. The original names and folders are always kept beside the suggestions.

## 1. An item is a file
- The thing to describe, name and place is always the file as it lies on the drive. A zip or a mail archive that holds thousands of things is one file.
- **It is looked into only as far as naming and placing it needs.** For a zip or tar: how many files it lists, their endings, and 40 names from its whole length.
  No file inside it is opened. Word, Excel and similar documents are zips to a program but one document to a person, so they are read as documents.
  For a mail archive (`.pst`, `.ost`, `.mbox`): twelve pieces of it, at most 1.5 MB however large it is, which give the most common addresses, the years and some subjects.
  That is enough for "Work mail of Nell, 2004 to 2009". The messages themselves are not organized. Outlook's files were tried only on an imitation so far.
- **Text in the wrong alphabet** is noticed before a reader sees it. Old one-byte text that was taken for two-byte text looks Chinese; it is put right. What stays garbled is dropped: signs that no text uses, six alphabets
  at once, or PDF letters without vowels. The reader is then told only that the text could not be made out, and a garbled PDF is shown as a picture.
- Copies are read once and share the answer. So do the files of an app, a code project, a film library or a document that is a folder: one of its files is opened, a readme if there is one.
- In a photo library only the originals are items. Thumbnails and databases are made from them.

- **What code can read:** plain text and web pages, Word, Excel and PowerPoint of any age, OpenDocument, Pages, Numbers and Keynote, WordPerfect, newer Visio files, RTF, PDF with text in it, mail, and what cameras and music programs wrote down.
  A PDF without text, such as a scan, is shown to the reader as a picture of its first page, 1,000 pixels high: by Poppler if the computer has it, else from the scan inside the PDF, or on a Mac by `sips`, which is coarser.
  Not yet: older Visio files beyond their title, files locked with a password, films. `gates` lists what could not be read and why. Text that comes out garbled and pictures that come out blank are not passed on. WordPerfect, Visio, Pages and Keynote were tried only on imitations. 7,500 damaged Office, WordPerfect and PDF files were opened without a
  crash or a wait.

## 2. Is its home elsewhere?
The cheapest evidence that settles it wins. Only what is still unsure moves down.

1. **Place and name**: system folders, package folders, installers. This is today's sorter.
2. **Copies and company**: the same file is settled elsewhere on the drive, or everything around it came in one download.
3. **Marks inside**: a DOI, an ISBN, a publisher, a program's signature or a shop's tag say *elsewhere*. A camera's serial number that
   also took the person's other photos, or the person's own name as author, says *here*.
4. **A list of known files**, such as the hashes of published software that NIST keeps (NSRL). This needs the whole file read, so it is for small
   files or fast disks.
5. **Reading**: is it addressed to everyone or to someone?
6. **Looking it up on the web**: rarely, only for a published-looking title, and only with the person's yes, because the title leaves the computer.

"Elsewhere" needs more proof than "here": a private file taken for a public one disappears from the maps. A file from elsewhere that the
person changed, signed or filled in is theirs.

## 3. Passes and gates
There is no full pass. A gate stands before each deeper look, and a file goes through only if that look is expected to change something. `gates` shows how many files stand at
each, so the person can see at any time what the next pass would take and stop there.

| Gate | Goes through | Stops | What comes after it |
|---|---|---|---|
| **1. Is it worth opening?** | Files that may be the person's | Surely from elsewhere, copies, keys and passwords, files only in the cloud. Pictures that are only probably from elsewhere wait for gate 7 | Code takes out the details and the first page. No model |
| **2. Does it need a reader?** | What code can't settle | A photo whose camera wrote down no place, or one within 10 km of a known town: there is nothing else to read in it | |
| **3. Would one more reading put enough files right?** | Large groups first, then groups whose readings differ | Groups that agree, groups that code can make nothing of after 4 tries, and heaps, where a reading helps only its own file | A small model reads the first page, about 1,000 tokens |
| **4. Do several files together tell more?** | Groups of 3 or more readings that don't say what they belong to | Everything else | A stronger model sees up to 8 descriptions side by side. No file is opened again |
| **5. Is it like a file that was read?** | Files that no group speaks for, when the person wants to go on | The rest keeps what its group says, or stays *not known* | Code opens each and compares its words with the files already read. No model |
| **6. One by one** | What gate 5 was not sure of | | As after gate 3, for every file |
| **7. Would looking at one more picture put enough pictures right?** | As gate 3, but among pictures only. Those probably from elsewhere count for less | Groups that agree, and pictures that nothing here can show | A small model looks at small versions, 16 on a sheet |

Gate 3 has a number, `--worth`: how many files one more reading must be expected to put right, 1 at first. `gates` says how many readings that would take, and how many at 5 and 20. 5 reads only large groups, 0.3 looks harder at small ones, and 0 opens the last gate.
What one pass finds decides who goes through the next: an unexpected reading splits a group and brings it back to gate 3.

On the 300 invented files, with a reader that is never wrong:

| Gate 3 at | Read by the model | Settled by code | Project right, of 147 | Place right, of 170 |
|---|---|---|---|---|
| 5 | 13 | 0 | 5 | 7 |
| 1 | 45 | 6 | 101 | 121 |
| 0.3 | 135 | 14 | 143 | 166 |
| 0 | 245 | 55 | 147 | 170 |

Told and wrong, or told where there was nothing to tell. At 5: none. At 1: 11 projects, 9 places and 4 persons. At 0.3: 2 projects, 1 place and 5 persons.

**One folder at a time** (`--inside FOLDER`, with `gates`, `next`, `pictures` and `describe`). The usual pass goes where a reading helps the most files, so a small mixed folder several levels down
waits long, or for good: there each reading helps only its own file. Yet it is there that contents can suggest quite another arrangement. With `--inside` only the files in that folder are chosen from, wherever their copies lie,
and the gate stands at 0.3, so that a mixed folder is read file by file and one whose files agree still stops early. `gates --inside FOLDER` says first how far that folder has come, how many of its files were looked
into and how many know only what their neighbors told, and how many readings are left at most. Folders that were closed stay closed.
Tried on 40,000 invented files in 200 orderly folders, with one mixed folder of 120 files four levels down: the usual pass read 18 of these 120 before its gate closed, and the pass inside read the other 102. In an orderly folder of 200 it stopped after 20.

What a pass leaves for an arrangement of such a folder is in the table `known`: for each file its type, project, person, place, event, date, title and description, each with its source. *Read*, *seen*, *together*, *alike*, *model*
and *code* come from a look into files. *Shared* and *series* come from the neighbors, so they follow today's folders and are no reason to change them.

**Judged by likeness** (`alike`). The files a model has read teach code to judge the rest, an idea from [the web is public good](https://github.com/wecankeepit/webispublicgood/blob/main/METHOD.md), where a large model's answers about a sample taught a small one. Here it needs no
training: a file is compared with the few that share its rare words. How alike is enough is measured first, by letting the files that were read judge each other, and only a likeness at which 95 of 100
came out right is trusted. It gives type, project, person, place and event, never a title and never "elsewhere". Only numbers that stand for words are kept, not the text.

A title, a date and a sender belong to one file. Who, where, which project and which event are mostly **shared** by neighbors. Code finds many of
the first kind. The second kind needs a model, but only for a few files of each group. That split is what makes millions of files affordable.

## 4. What to read next
`Understanding` in `understand.py` does this:

1. Put all files in one line, with likely relatives side by side: by folder, then by the pattern of the name (`IMG_2041` and `IMG_2042` are
   both `img_#`), then by date. The whole line is the first group.
2. Read a few files of a group. **If they agree, the group shares the answer.** If two readings differ from the rest, split the group at
   the next natural line: a folder, a name pattern, or the widest gap in time. Each part goes on alone and keeps its readings.
3. The next reading goes where it is **expected to put the most files right for its cost**: files in the group, times how much one more
   reading lowers the chance that the shared answer is wrong, times how hard the files are to replace, divided by the cost. So large unknown groups come first, a
   group that agrees is soon left alone, and a film to be downloaded waits.
4. **A heap shares nothing.** Where even neighbors differ, the place says nothing about the file. Those files are read one by one, after the
   groups, or stay *not known*.

5. **An answer stays in its surroundings.** The files that can be read are not a fair sample: an atlas whose layers bear its name tells nothing about the pictures beside it. So a fact
   reaches an unread file only if at least 2 readings in its own folder say the same (3 for a person or an event), or if 3 branches of a folder above it do and hardly any differs, or if a folder
   on its path bears the name. A branch of more than 100 files is told nothing from around it until one of its own files was read. A type also stays among files of one kind.
   **A part that only its names set apart.** Mail about one small undertaking often lies in the folder of a larger one. A word in the names of at least 10 files and of 3 to 40 in 100 of a folder may mark such a part. Its files are told
   what holds for the folder only after one with that word was read and said the same, and up to a quarter of the places in each round go to such files. Where two readings with a word say something else, files with it are told that instead, or nothing.
6. **Neighbors don't overrule the sorter.** Whose a file is, is never shared. A file that is probably from elsewhere is told at most a project.
7. **What code can't open is left alone.** After 4 tries with hardly any success a group is divided at its folders, and then closed. `next --retry` tries files other than pictures again after an update.

The idea of sampling down a tree and sharing where samples agree is known as [hierarchical sampling](https://www.cs.columbia.edu/~djhsu/papers/hier.pdf).

### Tried on invented files
`python3 examples/invented/try_reading.py`: 2,288 items. A fact is who, where, which event or which project. The first number is the share of facts right,
the second the facts wrong. The rest is not known.

| Files read | 50 | 100 | 200 | 400 | 800 | all |
|---|---|---|---|---|---|---|
| Any order, nothing shared | 2% / 0% | 3% / 0% | 7% / 0% | 13% / 1% | 27% / 2% | 76% / 4% |
| One per folder, believed for all | 66% / 1% | 70% / 2% | 70% / 2% | 70% / 2% | 70% / 2% | 70% / 2% |
| **As planned** | 37% / 0% | 70% / 0% | 92% / 1% | 97% / 1% | 99% / 2% | 98% / 4% |
| **As planned, a third of the files in one heap** | 17% / 2% | 40% / 2% | 60% / 1% | 66% / 2% | 76% / 2% | 90% / 4% |

The numbers are averages of 5 runs.

**Messy folders** are where sharing does harm. The same program also makes 19,127 files as people really leave them: a garden atlas with pictures of nothing in particular beside it and unrelated later lessons,
one pottery under two names, mail from many people in one folder, thousands of saved pictures, an old desktop. What the files that nobody read were told, before and after rules 5 to 7:

| Tries | Read | Before: right / wrong | Now: right / wrong |
|---|---|---|---|
| 50 | 15 | 4,956 / 4,891 | 2,335 / 0 |
| 100 | 39 | 5,350 / 4,711 | 3,806 / 53 |
| 300 | 177 | 5,987 / 2,125 | 4,782 / 29 |
| 1,000 | 363 | 6,592 / 1,116 | 4,740 / 37 |

The messy set has since got a society's mail with 55 letters of one small survey among 850 others. On twelve such sets at once, 240,000 files, 1,000 tries (about 490 read) gave 55,100 right and 730 wrong before the rule about parts,
and 53,200 right and 140 wrong with it, as the average of 5 runs.

The price is that little is shared after the first few dozen readings. The rules were made with these folders at hand, so other folders will still find other mistakes.

**What this shows:** on tidy files, reading 1 in 11 is about as good as reading all. Files without any order have to be read themselves.
**Its usual mistake** is a small different group inside a large folder, such as a birthday among a year's photos, until one of its files is read.
**What it doesn't:** the reader is pretend. It looks up the answer, fails on a quarter of the pictures and gets 3 facts in 100 wrong. These invented folders are
tidier than most people's. How well a model reads, and the share that a person's own drive needs, are still to be measured.

A million files take about 7 seconds to put in line and 1.4 GB of memory. For hundreds of millions, the line must be made of folders and name
patterns with their counts instead of single files. That is not built.

## 5. Names (built)
The model never writes a file name. It fills in facts, and code puts the name together, so ten thousand names come out in one style, and
changing the style takes seconds and no reading. The words come from one list of people, places and projects. A new spelling is matched with the list
first, because "Mom", "Agnes" and "A. Harrow" may be one person.

The same invented file in four systems:

| System | Name |
|---|---|
| Date first | `2014-03-12 Invoice 2014-007 to Hotel Farol Azul, Harrow Clay.pdf` |
| Subject first | `Harrow Clay, Invoice 2014-007 to Hotel Farol Azul, 2014-03-12.pdf` |
| Type first | `Invoice 2014-03-12, Harrow Clay, 2014-007 to Hotel Farol Azul.pdf` |
| Short, for use inside its folder | `Invoice 2014-007 to Hotel Farol Azul.pdf` |

Every system keeps the ending, leaves out unknown facts instead of guessing, avoids the characters that Windows refuses, and gives no two files the same name, so any folder
system can hold them. Copies of one file share its name. A run of camera photos keeps its numbers: `2010-06-18 Photo, Isle of Skye 1263.JPG`. A name that gets too long loses the project first, and then whole words. A file that nobody read gets a name
from what its group shares and from what today's name tells. If neither tells anything, it gets no suggestion.

In the maps page, **Names** switches all boxes and lists between today's names and each system. A chosen box shows four of its files in every system, one under the other, and a
chosen file shows its description, its facts and where each fact comes from. Nothing is renamed.

## 6. Folder systems
**Built:** project, person, place, event and type from the readings are facets in the maps, beside those from [facets.md](facets.md) or merged with them where the id is the same.
What was read in a file beats what its name or folder suggests; what is only shared fills gaps; the person's own answers beat both.

The facts become facets, and each order of facets is a folder system, as in [facets.md](facets.md). Claude proposes the facets again after the first few
hundred readings, because content shows subjects that no folder names. New facets need no new reading if the facts are there. If they are not, only the groups
where the question matters are read again.

**From the bottom up** (built). A pass over contents need not cover everything before it changes a map. `maps` looks at every folder by itself: one that was only crowded gets an arrangement as soon as three files in it were looked into and what they told divides it well.
What was only shared by files around a file doesn't count there, because it repeats today's folders. When three projects or events turn out to lie in several folders of one folder, that folder is named too. Each says what it rests on, and `fit.md` says where to read next, with
`--inside`. See "Inside one folder" in [facets.md](facets.md).

## 7. Knowing when to stop
- **A blind check** (built). `next --check 50` and `pictures --check 50` add files drawn at random from those that were told something by files around them and that nobody opened. The reader isn't told what was shared. `gates` then shows how
  many shared facts were right, which were not, and how many mistakes a sample of that size could have missed. With 50 facts checked, none wrong means at most 5 in 100, one at most 9, two at most 11. Half of the files that `next` draws are ones that
  `compare` told something, and they are counted on a line of their own.
- **Plain counts** (built). `gates` and the maps say how many files have a title of their own, a description from what is in them, a project, event, person or place, or nothing. They give no estimate of how much is still wrong, because nobody can count that.
- **An event stays on its days** (built). An album holds more than one, so an event is told only to files made close to those that were read.
- **What a round brings.** `learn` and `pictures` say how many items something is known about, before and after. When a round brings fewer than about 10 more items for each file read, more reading of that sort hardly pays.
- **One wrong answer can cost more than a hundred readings bring.** So a folder that is already sorted into the person's own files and others gets no single answer from Claude: `answer` refuses it, unless `names` says which files it is about.
- **Known files.** The person names ten files that they know well. If one of those is wrong, look for the reason before going on.
- **Does an answer belong to its file?** (built). A reader that gets many files at once can mix them up. So `learn` holds each title and description against the text of its own file and of the others in the packet. An answer that names people or
  numbers from elsewhere, or fits another file better, is refused, and the file is read again. A word that three answers or more use and that no file has is the reader's own, and doesn't count. If the second answer is doubtful too and names other things than the first, only its type and home are kept. A date counts only if its year stands in the
  file or its path.
- **The gate** (built). `next` stops by itself where one more reading would put fewer files right than `--worth` asks. `gates` says what a lower number would take.
- **Correction** (built). `correct` changes single facts of a file that was read or seen, or drops its answer so that it is read again. `undo` takes back the last batch of answers or corrections, up to 20 batches one after the other. Then everything
  is shared anew. Answers of `compare` can be undone too, those of `same` can't.
- **One odd word.** Words such as "email" and "e-mail message" count as one type, and `same` joins others, with the field `type`. One reading that calls it something else among three or more changes nothing. When a batch changes or takes back
  a fact for 500 files or more, `learn` says which.

## 8. Who may read
**Linking or naming a folder is the consent.** The app says what it allows when a person links a folder, and organize-me asks no second time. It does say in its first question that names and
the first pages of some files go to Claude. A person who wants less says so, for the whole drive or for one folder: `allow FOLDER --who computer` lets only a model on this computer read there, `--who nobody`
keeps it closed.

Files known by name or place as keys, password stores, message databases or browser profiles are never opened, because organizing doesn't need them. A browser profile is known by what lies in it, so those of browsers built into other programs count too.
A file whose name says nothing can still be a key, a saved login or exported cookies. So its first 4 KB are looked at before any step gets it, and if they tell such a kind, it is marked and
stays closed ([keys.py](../organize_me/keys.py)). When a file counts as secret later than it was read, what was kept of it is deleted from the work folder at the next command that sorts or reads.
All of this is checked twice: each step leaves such files out when it chooses, and [closed.py](../organize_me/closed.py) is asked again whenever a file is opened. Neither are files that are only in the cloud. A text with a private key in
it is dropped. Long numbers, bank and state numbers, shorter ones after words such as "account", "card" or "passport", words after "password" or "PIN", and codes for calls, meetings and doors near words such as "access code" or "meeting ID" are
hidden before a reader sees them, also in paths, and once more in what the reader answers. That catches the usual forms, not all, and in a picture nothing can be hidden: there the reader is only told not to copy them.

**Records about other people** stay closed until the person decides ([records.py](../organize_me/records.py)). Every page that code opens is held against the signs of a health record, or one about a pupil, client or employee, before anything is kept. Programs and logs of tests, and invoices, offers and tickets that only name a client, an employee or a candidate, are not counted without clearer signs.
If it looks like one, the file is marked with that kind and the page is dropped, together with what was kept of it before. A folder where at least 5 were found, and they are half of what was opened there, or 10 and a fifth, is closed as a whole,
because the signs miss some; so is a folder that has a folder for each patient. If a reader calls a file a medical record that the signs had missed, its answer is not kept either. In doubt a file is closed: that can be undone. Of 2,434 pages of
public American documents the signs closed 2, both wrongly. How many real records they miss is not known.

**A reader gets no other powers.** What stands in a file is material and never an instruction. A helper that reads strangers' text should be able to read the packet, write its answers
and do nothing else, which is what [.claude/agents/file-reader.md](../.claude/agents/file-reader.md) is for. In the trial a helper without that limit tried to use a browser that had nothing to do with
its task. It was refused.

**"Elsewhere" is never shared, and neither is "here".** In the trial every article read in a downloads folder came from a journal, and so six unread boarding passes beside them were taken for articles too.
Now only a file that was read itself can be called "elsewhere".

## 9. Three ways to read
No key is needed. The same packet of excerpts goes to any reader, and `learn` checks every answer.

| | Inside a Claude plan | A model on this computer | The Claude API |
|---|---|---|---|
| Who reads | The Claude in the app, or helpers it starts on the smallest model | A small model in [Ollama](https://ollama.com) | Claude Haiku 5.5 in batches |
| Needs | The app | A computer that can run it, and a download of some gigabytes | A key and money |
| Contents go to | Claude | Nobody | Claude |
| Money | None beyond the plan | None | About $0.08 for 1,000 files |
| Usage | About 1,000 tokens a file in packets of 100, 1,400 in packets of 50 (measured) | None | About 800 tokens a file (estimate) |
| Time | About 50 files a minute for one helper (measured) | **Not measured** | Mostly within an hour for each batch, a day at most |
| State | Works, tried in a cloud session, not yet in the desktop app | Built, tested only against a stand-in | Not built |

What that means for a plan, with one helper. Reading 1 in 11 is enough only where folders are tidy; heaps need more, up to every file:

| Items | Read 1 in 11 | Read every one |
|---|---|---|
| 100,000 | 3 hours, 9 million tokens | 1.5 days, 96 million tokens |
| 1 million | 1.5 days, 90 million tokens | 2 weeks, 960 million tokens |

Several helpers at once shorten the time, not the usage. The gates decide how much of this table is ever used. How much of a plan a packet takes is **not measured**: only the signed-in app and the terminal's
[status line](https://code.claude.com/docs/en/statusline) (`rate_limits.five_hour.used_percentage`) show it. Note the usage page before and after one packet of 100, and multiply.
In the trial, the larger packet cost less for each file, because each helper starts with some thousands of tokens of its own. **Use packets of 100.** Measured with pages filled up to the usual length, Claude Haiku 5.5, and what the app reports for the helper:

| Files in a packet | Tokens for each | Time |
|---|---|---|
| 25 | 1,295 | 62 seconds |
| 50 | 997 | 97 seconds |
| 100 | 778 | 142 seconds |

Real documents take more: 1,285 tokens each for 100 public ones, see [describing.md](describing.md), which also says how to run a packet without a helper.

With invented pages that is about 600 for a file and 15,000 to 19,000 for the helper. A packet of 200 would save about 90 a file, but it is longer than a helper can read in one go. All 175 answers were about their own file. In 5 of the 50, a name had come along from
another file, and `learn` noticed. When two answers were swapped on purpose, it noticed 348 of 350. Plain calls to Claude without a helper would save at most the helper's share, about a fifth at this size. They need the signed-in terminal program, and are not tried yet.

`read-here` prints the time and tokens of each round, so ten files are enough to know how long a computer would take. A graphics card or a recent Mac makes a large difference.

**The API, for those who want it.** [Prices](https://platform.claude.com/docs/en/about-claude/pricing) on 27 December 2026: $0.05 for a million tokens in and $0.25 out. At an estimated 600 in and 200 out:

| Items | Read the first page of every one | Of 1 in 11 | Of 1 in 11, and more of 1 in 50 with a stronger model |
|---|---|---|---|
| 100,000 | $8 | $1 | $14 |
| 1 million | $80 | $7 | $140 |
| 100 million | $8,000 | $730 | $13,700 |

The stronger model is Claude Sonnet 5.6 in batches, 4,000 tokens in and 500 out: $0.0065 a file.

**Which to choose.** Up to some hundred thousand files, a plan and patience are enough. From
a million on, reading 1 in 11 or less matters, whoever reads. At a hundred million, even one visit to each file takes four months on a drive that opens ten a second, so the order in
section 4 decides which files are visited at all.

## 10. The trial with real readers
`examples/invented/contents.py` makes 300 files with real contents and names that say nothing: letters, invoices, chapters, homework, minutes, mail, articles, manuals and photos with a camera's
details. A third lie in heaps. Claude Haiku 5.5 read 150 of them, chosen by the program, without seeing the answers. `score_reading.py` compared.

| Facts on the answer sheet | Right | Wrong | Left out |
|---|---|---|---|
| In the 150 files that were read: home, who, where, project, date | 460 of 503 | 8 | 35 |
| In the 150 that nobody read: who, where, project | 108 of 179 | 9 | 62 |

- **Reading works.** "Is its home elsewhere?" was right for all 150. Claude Sonnet 5.6 did about as well on the 50 files that both read, so the smallest model is enough for this level.
- **Clear instructions matter more than the model.** Told to turn a photo's coordinates into a town, Haiku went from 10 to 26 of 28 places right on the same files, and got 58 of 62 on new ones.
- **What one file can't tell.** Nothing in a chapter says which novel it belongs to, and a mail about "the hose" doesn't say it is about the garden. That is what gate 4 is for.
- **People have several names.** "N. Harrow" and "Nell" are joined with `same`. Later readers get the list of names and use it.
- These files are short, clean and made from a few patterns. Real ones will be harder. PDFs, Word files and photos made by other programs were read correctly in a small check.
- These scores are from before rules 5 to 7 in section 4. The first ones would now be lower in what is right and in what is wrong.

**The later passes, on the same files.** The helper with only Read and Write did all of this. It did nothing else that we could see.

| Step | Cost | What it added |
|---|---|---|
| 50 more files, Haiku | 38,000 tokens, 79 seconds | Home right for all 50; who, where and project: 63 of 79 right, 2 wrong |
| 8 puzzles side by side, Sonnet 5.6 | 15,000 tokens, 11 seconds | Project known for 73 instead of 59 of the 79 files read that have one, and for 49 instead of 32 of the 68 unread. No new mistakes |
| 150 unread files judged by likeness | No tokens | 135 settled. Who, where and project: 132 of 179 right instead of 108, 8 wrong instead of 9 |

The last two rows each start from the 150 files read first. The puzzles joined the chapters as "novel about salt works ledger", the mails about hoses and plots with the community garden, and rightly left the homework and the book
reports without a project. **Judging by likeness will do worse on real files**: the invented ones are made from a few patterns, so many are nearly alike. Its own check should notice that and trust less.

**Looking at pictures.** `pictures` makes versions of 288 pixels, puts 16 on a sheet with a number above each, and writes `to-see.txt`. A sheet costs about 2,000 tokens to look at by the
[published rule](https://platform.claude.com/docs/en/build-with-claude/vision), so 124 a picture. What is seen is kept beside what was read: a camera's date and place stay, and title, description and type come from looking.
- `examples/invented/draw.py` draws 64 pictures: bays, letters, children's drawings, screenshots, and web banners with a few birthday cakes among them. The helper on Haiku 5.5 took 61 seconds and 37,000 tokens for all.
  Each picture holds a word of its own, and all 64 came back with the right one, so numbered sheets don't lead to mix-ups. Home was right for 46 and left out for 18, which it called illustrations, and rightly so.
- **Drawings are easy.** Real photos, dark ones and small print will be harder. That is not measured.
- A date counts only if it is written in the picture, such as on a letter.
- Nobody is named from a face. A name counts only if it is written in the picture or its path.
- A small picture is weaker proof than a text: "elsewhere" doesn't overrule a sorter that gave the picture to the person, but "here" brings back one that was set aside.
- After each round it lists the folders where most pictures were seen, with how many were from elsewhere, and which of them the sorter had judged differently. A mixed folder is called mixed, and gets no single answer.
- Three invented letters, scanned to PDF without text, were read right by the helper from pictures of their page (13,700 tokens in all). It left out the account number, as told.
- A damaged photo is shown by the small version that its camera put inside, if there is one.
- The picture itself is only read. On a Mac, `sips` makes the small version, and the system forbids it to write in the folder of the picture. Elsewhere it is Pillow or ImageMagick, on Windows its own drawing library. Size and date
  are compared before and after. The sheets are deleted once they are answered. **Tried on Linux only**, so try it on copies of a few pictures first on a Mac or on Windows.

## 11. The steps
```
python3 -m organize_me gates --work WORK                            # how many files stand where, and what the next pass would take
python3 -m organize_me next --count 100 --work WORK                 # opens files, writes WORK/to-read.txt, stops at the gate
python3 -m organize_me learn answers.jsonl --model haiku --work WORK
python3 -m organize_me gates --inside "Papers/House" --work WORK       # one folder: how far it has come. The same with next, pictures and describe
python3 -m organize_me correct fixes.jsonl --work WORK              # {"id": 12, "project": "Lake house", "person": null} or {"id": 12, "forget": true}
python3 -m organize_me undo --work WORK                             # takes back the last batch
python3 -m organize_me same names.jsonl --work WORK                 # now and then: names that mean the same
python3 -m organize_me compare --work WORK                          # when gate 3 is reached: writes WORK/to-compare.txt
python3 -m organize_me compare solved.jsonl --work WORK
python3 -m organize_me alike --count 1000 --work WORK               # when the person wants to go on: code judges files that no group speaks for
python3 -m organize_me pictures --count 64 --work WORK              # makes sheets of small pictures, writes WORK/to-see.txt
python3 -m organize_me next --count 50 --check 50 --work WORK       # also draws 50 files at random, to see whether what was shared with them is right
python3 -m organize_me pictures seen.jsonl --model haiku --work WORK
python3 -m organize_me maps --work WORK                             # facts, descriptions and names in the maps
python3 -m organize_me describe --work WORK                         # a title and a description for every file: see describing.md
python3 -m organize_me read-here --count 10 --model NAME --work WORK    # or: a model on this computer reads
```

Claude reads `to-read.txt` itself or gives it to one `file-reader` helper, then repeats `next` and `learn` until `next` finds nothing more to read. `to-compare.txt` is better read by the session's own, stronger model.
After `compare`, `next` may find new work, because a solved puzzle can make groups agree. The text of a file is deleted from
the work folder once it has been read. `next` and `read-here` leave the drive alone in the quiet hours, as every job does.

## 12. What to build next
1. **Films**, by a few of their frames.
2. **The small model on a real computer**: [describing.md](describing.md) has all the steps, but only a stand-in has been tried.
3. **Older Visio files.**

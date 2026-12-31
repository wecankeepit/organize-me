# organize-me

Many ways to see the same files. organize-me lists the files on your drives, tells the ones that are yours from the ones you
could get again, and draws maps of how yours could be organized. You choose the one you want, and that is where organize-me ends: it shows how your files are and how they could be, and never moves them.

**organize-me works alongside an AI desktop app and can't start without one.** Today that is the [Claude desktop app](https://claude.com/download), with a paid plan: Claude runs organize-me for you.

![Five maps of the same files: where they are now, originals with a backup and a selection, the inside of one folder arranged by year, by people, and by parts of a life](docs/maps.png)

*An invented person's files: where they are now, how they would look with a backup, and folders that they could live in.*

## Start
You need a computer with your files, the Claude desktop app and a paid Claude plan. No terminal, no server, no key.

1. **Get this folder.** On its GitHub page choose Code, then Download ZIP, and open the ZIP file. If you use git, clone it.
2. **Open it in Claude.** In the app's Code tab choose Local, not Cloud, and open the folder.
3. **Say "organize my files".** Claude asks which folders, such as Documents and Pictures, does the work, and opens your maps. The app takes single folders, not a whole disk or home folder.

To see it first with an invented person's files, say "show me the example".

It runs on Python 3.9 or newer, with nothing else to install. If your computer has none, Claude helps you get it.
The steps that Claude follows are in [docs/steps.md](docs/steps.md).

## What it does to your drives
- It lists names, sizes and dates **once**. It writes nothing in the folders it lists and never moves, renames or deletes a file.
- It opens a file only when names don't say enough: to compare files of the same size and ending whose names or dates differ
  (at most three pieces of 64 KB each), to read the small notes that say where a file came from, and to read git's own list of the files it keeps, in a software project.
- Where names don't say enough, it reads the start of a file, so that Claude or a model on your own computer can tell what it is. It reads a few files of each group, not all.
  You can keep any folder closed, or for a model on your computer only. Every step keeps to that, and a new list on the same computer does too.
- `taken` reads the first 200 KB of each photo of yours once, on your computer, for the day that the camera wrote there.
- It never opens a file that lies inside a zip or another packed file. It goes by the name, folder, size and date of the zip, and by the list of names that it holds.
- It looks into a mail archive only as far as it takes to say what that one file is: whose mail, from which years, about what.
- For a drive that doesn't say whether it is solid or spins, `speed` times 24 reads of 4 KB in large files and keeps only the times.
- It leaves closed what it knows as keys, saved logins, cookies, wallets, password stores, message databases or browser profiles (also those of the browsers built into other programs). It never opens files that are only in the cloud.
  Most of these are known by name or place. One with an ordinary name is known only by its first 4 KB, which your computer reads once and doesn't keep. Not every such file can be recognised, so close a folder yourself if it holds secrets.
- Records about other people stay closed until you decide: files that look like the health record of a patient, or like records about pupils, clients or employees. Their text is not kept, not described and not given to Claude. They are only
  marked, for example as "health record". Where many lie in one folder, the whole folder stays closed. Your own medical papers look the same, so you are asked once for each folder whether they may be read.
  **It can miss some.** It goes by words such as "patient name" or "findings:", on the first page only. It can't see them in scans and pictures, and names of files and folders are listed as they are. If you know of a folder with such records, close it before anything is read: `allow FOLDER --who nobody`.
- Before Claude reads the text of files, it looks over the names of their folders. Those that suggest other people's or an employer's work, such as papers to grade, applications or clients, stay back until you decide, and you are asked once for each.
  A name can hide what is inside, so say so if you know of such a folder. The steps that show Claude small pictures leave out these folders too, but don't ask about new ones.
- A Google Drive is listed by names, folders, sizes and dates only, when you ask for it. Claude's Google Drive connector gives that list, so it goes to Claude. No file there is opened, and the steps tell Claude not to ask the connector for contents.
- A phone is listed only when you ask for it, and only by names, folders, sizes and dates.
- It notes which processors and graphics each computer and phone has, for one line at the top of the maps, and no serial number.
- One job runs at a time, reading one thing after another, so an old slow drive is not overloaded.
- It leaves the drive alone from 02:30 to 06:00, when backups often run. `--pause` changes that.
- Everything it writes is in one work folder, which stays under 5 GB. A million files take about 130 MB.

What Claude reads goes to Claude: names and folders, also those that it looks over before a copy in a cloud is suggested, the first page of some files, and small versions of some pictures. A scan without text goes as a picture of its first page. The rest stays on your computer.
If you let a small model on another of your computers write descriptions, the names and first pages of those files travel there, and Claude gets only what that model was unsure of.

## Run, stop, go on
Claude does this for you. On Windows write `organize_me/with-python.cmd` in place of `python3`: it finds Python in the usual places.

Choose a work folder outside the folder you list, best on a fast disk. If you leave out `--work`, it is `private/` here.

```
python3 -m organize_me run "/Volumes/OLD DRIVE/Photos" --work /path/to/work
python3 -m organize_me status --work /path/to/work
python3 -m organize_me stop --work /path/to/work
python3 -m organize_me run --work /path/to/work          # goes on where it stopped
python3 -m organize_me refresh /path/to/folder/inside --work /path/to/work     # files changed there since: lists only this folder again
```

`run` lists, sorts, reads the notes, and compares. It can also be stopped with Ctrl-C, by turning the computer off or by
unplugging the drive; at most the last second or so is done again. It ends with code 0 when finished, 3 when it stopped and can go
on, and 1 when something needs fixing.

Useful with `run`: `--names-only` opens no file, which is a good first step. `--minutes 30` stops by itself. `--pause 02:00-07:30` or `--pause none`, `--timezone Europe/Lisbon` and
`--max-gb 5` are remembered. `--retry` tries folders again that could not be read, and with `next` files. `--me yourname` says who you are on code sites.

[docs/steps.md](docs/steps.md) says how to start a long run apart from the session, and what to do when it stops.

## Many folders, one collection
`run` takes any number of folders, and more can be added on any day. A folder linked twice or inside another one counts once. `covered` says what the maps cover and what they don't yet:

```
python3 -m organize_me run /path/to/Documents /path/to/Pictures --work /path/to/work
python3 -m organize_me covered --work /path/to/work
python3 -m organize_me covered "The old laptop" --work /path/to/work                # a note of what is still to come
```

To link many folders at once, double-click **Choose folders on Windows** or **Choose folders on Mac or Linux** in this folder. It shows your folders, and the ones you leave ticked go into one new folder to link in the Claude app.
Claude can then read them without asking. Leaving a folder out is not a privacy control: in some modes Claude can read other folders too.

Loose files directly in the user folder or at the top of a drive stay out, and so do the folders that the Claude app doesn't accept.

## Several computers, one map
Each computer lists its own files. `pack` puts that list into one file, and `join` takes it in on the computer that makes the maps:

```
python3 -m organize_me run /path/to/Documents --work private --computer "Linux PC"
python3 -m organize_me pack                                                         # writes private/list-of-Linux-PC.zip
python3 -m organize_me join list-of-Linux-PC.zip --work /path/to/work               # on the other computer; then maps
```

A list holds names, sizes, dates and what was learned, never contents. A million files take about 40 MB. Join a newer list of the same computer and it takes the place of the
older one. Other drives, network folders and second names of the same folder are left out,
folders that can't be read are counted in `status`, and folders that are only in the cloud are named there. `--cloud-names` lists those too, which fetches their names and never their contents.

## Google Drive on the same maps
Where you keep a copy says something. If only the finished manuscript is in your Google Drive and its nine drafts are on the laptop, you chose that one. So a Google Drive can join the maps:

```
python3 -m organize_me cloud page-1.json --work /path/to/work       # an answer of Claude's Google Drive connector, as it was saved
```

Tick Google Drive in "Choose folders", or say yes when Claude asks. You connect it to Claude once, at https://claude.ai/customize/connectors. Claude asks the connector for the list, page by page, and `cloud` takes the pages in. After the last one they join your
other files. A newer list takes the place of the older one. [docs/steps.md](docs/steps.md) has the steps. Google gives no fingerprints there, so copies are found by name and size, and by date where that is the same.

If Google's or Microsoft's own app shows your cloud drive as a folder on the computer, that folder can be linked and listed like any other. The maps know it as Google Drive, OneDrive, Dropbox or iCloud Drive.
On Windows, Google's app doesn't say which files are only in the cloud, so organize-me opens none on the drive that it shows.

## Your phone too
An iPhone, iPad or Android phone on a cable joins the maps like one more computer:

```
python3 -m organize_me phone --work /path/to/work
```

It lists names, folders, sizes and dates of the photos, videos and other files that the phone shows to a computer. Nothing on the phone is opened, copied off or changed. Photos that are on a computer too count as copies, so the maps show which ones are only on the phone.
What a phone keeps to itself, such as messages and the files of most apps, can't be listed. The maps show how much room it takes, and say about how many photos are only in iCloud. An Android phone on a Mac needs a small program from Google. [docs/phones.md](docs/phones.md) has the details for each phone and system.

To see it with an invented couple's phones, run `python3 examples/invented/phones.py private/phones`.

## Finished, in progress, or only kept
The maps get three more ways to group, from names, folders, dates and places alone:
- **Role:** final version, latest version (nothing says that it is finished), working version, only in a backup, in an archive. Most files show no sign of a role and get none. Files with one name and one size get one role, unless they were opened and differ. A Google Doc with the name of a Word file may be a converted copy or newer work, so its role stays open.
- **Work:** all versions of one piece of work, wherever they are. Click a file to see its role, the reason for it, and its other versions. **Find a piece of work by name**, above the maps, lists them all: search by any word, show only finished ones or those in progress, and open one to see the final version and the drafts behind it.
- **Kept in:** the places that have a copy, such as "Google Drive and Ada's laptop" or "Backups only". It stays right when copies count once.

A version is final when its name or folder says so, when it is the only one of its versions in a cloud drive, or when it is the PDF made from the last draft. A finished file whose name has nothing in common with its drafts is not linked to them.
To see it with an invented writer's files, try [cloud.py](examples/invented/cloud.py).

## How many times is it here?
**Number of copies** groups your files by how often the same content is there: once, 2 times, 3 times and so on, whatever the files are called. Every copy is counted there and takes its room, so a file that is there 3 times fills 3 times its size.
Each number is divided by how sure it is: compared by content, by name, size and date, or only likely, as with a Google Drive. A file is "surely" there once when no other file has its size, or when all of that size were compared. The others are shown as not compared yet, or as left uncompared where nothing would settle it: the other file is of another kind, or one of them can't be opened. Each has its color, those that aren't sure also a pattern, and a click on it above the map shows only those files.

`run` compares files only where that costs little. This looks further, for copies of your own files that are small, have another ending, or lie under another name on another computer:

```
python3 -m organize_me copies --every --estimate --work /path/to/work       # how many files it would open, and how long that may take
python3 -m organize_me copies --every --work /path/to/work                  # then maps
```

It opens only files that have the same size as another one, and reads at most 192 KB of each. For two computers, do it on both: `join` the list of the first on the second, `copies --every` and `pack` there, then `join` and `copies --every` on the first.

## Mine or theirs
"Theirs" means that you could get the file again from somewhere else. The rules go first and give each file an answer, a reason and
a confidence. For the rest:

```
python3 -m organize_me questions --work /path/to/work    # folders with the most unsure files, a few names each
python3 -m organize_me answer answers.jsonl --work /path/to/work
```

Claude answers one JSON line per folder, for it and everything inside. `names` is optional. Add `--by person` for the
person's own answers, which win over all others.
An `answer` is `mine`, `theirs`, `unsure`, `collected`, or `forget`, which takes an earlier one back.

```
{"folder": "stuff/recovered", "names": "*.chk", "answer": "theirs", "confidence": 0.9, "reason": "Fragments from a disk repair."}
```

Folders side by side whose names differ only in a number come as one question, such as `photos/roll#`, and the answer can use that name.

Copies pass answers on: when a tree was once poured into one folder under new numbers, the sizes in their order give it away, and
each file takes the answer of its original. How many copies there are never decides anything, because your own photo may be on all your
computers. A program's folder doesn't speak for copies of pictures and papers either.

## See what was set aside
On most computers nearly all files are generally downloadable: you could get them again. Every map shows them as one block beside your own files, drawn small so that it is easy to pass by, and one switch hides or shows it on all maps at once.
**When in doubt, a file counts as not downloadable.** A document, photo or other file of a kind that people make stays with yours, as "not sure", if what speaks against it is only the kind of folder or format, or an answer that isn't sure of itself. Reading it can settle it later.
The link above the maps shows the downloadable files in about ten groups, each with
its reason and how sure that is, then the files most worth a look, and a check of 50 picked by chance. One click brings back a file with those like it, a
folder, or a whole group. A folder of things that you could download but look hand-picked, such as saved postcards, stays on every map as one box; you can change that with a click.

Some of it can be proven. Institutions publish the fingerprints of hundreds of millions of files that come with systems and programs. `known get` downloads one such
list once, about 1 GB, and `known` reads a few files of each group and looks them up in it:

```
python3 -m organize_me known get --work /path/to/work
python3 -m organize_me known --work /path/to/work
```

The lookup happens on your computer, so nobody learns what you have. It begins with the files that look most personal, picks a few from each large folder, and reads more
only where that could change the answer. A match can't turn a file that is sorted as yours into someone else's. Such lists hold hardly any pictures or music. Of large folders of
those, `known` looks into some files for a camera's or a publisher's details, and the page shows what it found. **Check a few** then shows you 24 pictures from such a folder at once.

The list is the Bloom filter of [CIRCL hashlookup](https://www.circl.lu/services/hashlookup/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It holds, among others,
NIST's National Software Reference Library. About one unknown file in 10,000 matches it by accident.

The page can't write to your disk by itself, so it keeps your marks in the browser. Press **Save for Claude** and say "use my marks". Claude runs `marks`, and they
then hold for new maps and other drives too. To try it on four invented computers, see [computers.py](examples/invented/computers.py).

The result is one file that other programs can read: [INVENTORY.md](INVENTORY.md). Other programs can also hand in a list of files: [LISTS.md](LISTS.md) has the format, and `join` takes it in.

## Not done yet
- The description of a chosen map was tried on invented files only, with up to 2 million of them, and no assistant has carried one out yet. It doesn't say whether a new path is too long for a system.
- Phones were tried only on invented ones: a stand-in for Apple's service and one for `adb`, both on Linux. No real phone has been listed yet, and the way through Windows' own view was tried with made-up answers only.
- Reading what is in the files, and the names suggested from it, have been tried almost only on invented files. Looking at pictures has been tried only on drawn ones, and only on Linux. A small model for descriptions has not run yet, only a stand-in. The design and the trials are in [docs/understanding.md](docs/understanding.md).
- Download marks are read from the `._` files on exFAT and network drives, not yet from a Mac's or a PC's own disk.
- The list of published files has been tried with an invented list only, not with the real download.
- "Choose folders" worked on one real Windows computer. It has not been tried on a real Mac yet.
- On Windows, listing and sorting by names were tried on one real computer. Files with two names (hard links) are not recognised there and count as copies. Rules for a whole Mac were tried with made-up answers from the system only. A whole Linux computer was listed for real.
- Files that are the same but have different names are found by opening them. Between two computers that takes `copies --every` on both. It was tried on invented files only, and its times are guesses.
- Tried on a real Google Drive, by names, sizes and dates. Files that others shared are not tried yet, and nothing promises that Google's list is complete. Other cloud accounts can be listed only as folders on a computer.
- Which disk a folder lies on is asked from the computer once. That was tried on Linux only: for a Mac and for Windows with made-up answers. Where it can't be told, folders of one computer count as one drive, and the map says so.
- The size and free space of drives are asked again each time a folder is listed or maps are made. That was tried on Linux only: for a Mac with made-up answers, for Windows not at all.
- Which processors and graphics a computer has was asked on Linux only. For a Mac, Windows and phones it was tried with made-up answers. A drive that was plugged into two kinds of computers, such as a Mac and a PC, counts twice, because each names it differently.
- What kind of drive a folder lies on, and so its speed, was asked on Linux only, and there on a virtual computer that doesn't know. For a Mac and for Windows it was tried with made-up answers. Timing small reads was not tried on a real spinning disk.
- Better formats were worked out for invented drives only. The room is worked out from listed files, and no drive was formatted to check it.
- The signs for the curated selection were tried on invented files only.
- Versions are linked by name. What is in the files is not compared for that.
- A finished folder is not listed again by itself. `refresh FOLDER` compares that one folder with the disk: files that are gone leave the list, new ones come in, and labels, readings and marks of the others stay.

## The maps
```
python3 -m organize_me survey --work /path/to/work      # what the files are about, for Claude to read
python3 -m organize_me check --work /path/to/work       # how well Claude's facets fit
python3 -m organize_me maps --work /path/to/work        # writes maps.html
```

Claude reads the survey and proposes facets that fit this person, such as people, places, jobs and events. The program then labels
every file by them. `maps.html` opens with a double-click and shows the same files under many folder trees: drag the facets
into another order and the boxes regroup. A box tells you where its files are now.
When files have been read, a box also shows what they are, and **Names** shows them under four naming systems. No file is renamed.
Copies count once unless you untick that. The steps for Claude are in [docs/facets.md](docs/facets.md).

Each map has a title, a motto, a sentence and a small picture of the idea, drawn from your own files, so nobody has to know what a treemap is. **Watch a few files move** shows how some of them would get there from today's folders.
The maps in the middle of the page are imagined for you, and none is the right one. A student gets other maps than a family or a workshop.

Your main folders may be fine, and one folder five levels down may not. So **Deep inside your folders** goes through every folder by itself, at any depth. It names one only for a reason you can check, such as 192 loose files about eight people, or drafts beside finished versions,
and shows its inside today and another way, while everything around it stays. Another way has to be clearly better than today's folders, and it never parts a photo from its edits or a film from its subtitles. If none stands out, it says so. Each says what it rests on: names and dates, or what is in the files. The more Claude has read, the more of these there are, and they needn't all be ready at once.
You can also open any other folder on **Where they are now** and see other ways for it.

Under the page's title, one line sums up what the maps can cover: the processors, graphics and drives that you own, and the room you rent in the cloud. For example:

> **Owned:** 60 GHz (3 of 4 CPUs), 8.8 THz (3 of 4 GPUs), 6.0 TB (6 drives) **Rented:** 100 GB

A click shows each part. For processors, every core counts with the clock that all of them can hold. For graphics, every shading unit counts with its clock, which is about half of the FLOPS that makers name. These say how much there is, not how fast a program runs.
A drive counts once, also when several computers show it. What isn't known yet is said, as in "3 of 4". The clocks of graphics come from a list of usual cards (`organize_me/graphics.tsv`), which [dbgpu](https://github.com/painebenjamin/dbgpu) collected.

Three maps are always there, whoever you are:
- **Where they are now:** every listed file in the folder where it lies today, on all your drives.
  Each drive is drawn as large as it is, with its free space, so a box always shows its share of the whole drive. What is in use but not listed is a block of its own, and so is the room lost because
  a file takes up whole blocks: on some drives a tiny file takes 1 MB or more. Volumes that share their free space, as on a Mac, are one drive. Look inside a drive to see only its files, or hide the free space with the switch.
  A cloud drive is as large as its plan, once you have said how large that is and how much of it is in use. Mail, photos and people who share the plan are in use, but not listed. Until then it is drawn as large as its files.
- **Originals, backup, selection:** how it would look if every file of yours were in two places, so that a fire or a theft leaves one copy, and your best work once more in a small selection. Copies that exist are colored. What is only suggested is gray with a dashed line,
  even the whole second place if you have only one. A second drive in the same place counts as partly safe: it helps when a drive breaks, and no more. A copy in Google Drive counts as another place, but is shown as likely, because Google gives no fingerprint to prove it.
  organize-me can't see where a drive is, so it takes all your drives and computers to be in one place, and clouds in another. If you keep one at work or with family, choose **Elsewhere** beside the map, or tell Claude (`place "SPARE DISK" elsewhere`). A second folder on the same disk doesn't count: it would break together with the first.
  No cloud is suggested for what stays closed: keys, passwords, messages, records about patients, pupils, clients or employees, what looks like other people's work, and folders that you closed. The same goes for papers about identity, immigration, tax, money and insurance, such as a scan of a passport, a visa, a pay stub or a tax return, yours or anybody's; Claude may still read these. They are known by clear words in names and folders, in several languages, and by what was read. These files get a place of their own, **Another place, not in a cloud**, such as a disk at work or with family.
  A list of words always misses some. So a suggested copy in a cloud counts as looked over only when Claude has read the names of the folders it would come from, with a few file names each, the most telling first (`for-cloud`), and has asked you about the doubtful ones. Those names go to Claude. CVs, applications, contracts and budgets are asked about too, unless they are in a cloud already. The questions come in groups, such as "Health", and one answer for a group is enough. No answer counts as no, and a yes to a group doesn't free a passport or a tax paper in the same folder. Until then the map and the description of a chosen map say that private papers may be among the files.
  You decide: click a folder to allow a cloud for it, or to keep another one out, or tell Claude (`allow FOLDER --cloud yes`, or `no`). That Claude may read a folder doesn't mean that a cloud is suggested for it. Files are judged by names, folders and what was read, so records and papers in a file that nobody has read can be missed, above all a scan without a telling name, or a picture in a photo library.
  Files that are generally downloadable get no backup and no place in the selection. The map only suggests: organize-me copies nothing. Below it, bars show the room on each drive and whether the suggested copies would fit; a drive without enough free space is not suggested.

The selection holds what looks like the final product of a lot of work, or was published or praised. Names, folders, dates, versions and what was read give the signs, such as eight drafts over three years, or your own name as the author of a paper. A folder called "Portfolio" is one sign among several, and says little when hundreds of files lie in it. The selection stays small, at most 100 files that nobody asked for. Each file says why it was
picked, and you can take it out or add others. `selection` lists the files with the most signs for Claude, who judges them; your own choices always win:

```
python3 -m organize_me selection --work /path/to/work               # the 150 files with the most signs; --after 150 shows the next
python3 -m organize_me selection answers.jsonl --work /path/to/work # {"file": 12, "answer": "in", "reason": "Her first book."}
```

- **Fast, middle and slow storage:** what is used most belongs on the storage beside the processor, and what is only kept does just as well on a slow disk. Each file is in the speed it probably needs, and its color says whether it is there today.
  Fast is the solid drive (SSD) inside the computer, middle is another solid drive, and slow is a spinning disk, the network or an old cable. Clouds and phones are named as such. What a file needs goes by when it was last changed, what kind it is, its size and what it belongs to: a software project
  or a film in the making stays together with all it uses. It never suggests more for a drive than fits on it. When a file was last *opened* isn't used, because computers note that too rarely, and backups change it. It is a guess about whole folders, not a verdict on single files.

Some drives don't say what they are, above all in a box on a USB cable. The map then says so instead of guessing. `speed` settles it: it times 24 tiny reads in large files of that drive and keeps only the times. You can also just say it:

```
python3 -m organize_me speed --work /path/to/work                        # the speed of each drive, and which are not known
python3 -m organize_me speed "/Volumes/OLD DRIVE" --is disk --work /path/to/work    # or --is ssd; your word wins
```

A drive also has a **file system**, or format, such as APFS, NTFS or exFAT. Click a drive on "Where they are now" to see what its format means: which computers can write to it, the largest file, and the room lost to large blocks. Where another format clearly helps, one more map appears, **Drives in a better format**:
the drives as they could be, how much room that would win, which computers could still use them, also other kinds than yours, and whether there is room on another listed drive for their files in the meantime. Formatting erases a drive. Where a format that every kind of computer can use wins nearly as much, it comes first. organize-me only shows this and formats nothing.

To see the first two maps with an invented person's three drives, run [drives.py](examples/invented/drives.py). For speeds and formats, [speeds.py](examples/invented/speeds.py) has five invented sets of computers.

### Choose one
There is one way your files are today, and one way you want them to be. **Choose this map** on any map that you could want makes it the second one, also on an arrangement that you dragged together yourself. You can change your mind at any time.
If you like your folders and want only some of them to be different inside, choose a way for each of those. Together they are one future: today's folders, with the changes you picked. What nothing sorts stays where it is.
The page then says what would be different, what isn't decided and what isn't known, and saves a description of both states as one ZIP file:
- `START HERE.md`: a short summary in plain words, with what is unknown or only suggested.
- `changes.csv`: every file that would be somewhere else, or copied once more, with its place today and then.
- `not-decided.csv`: further copies of files that the map shows once, and libraries or projects that belong together but that the map spreads out.
- `stays.csv`: every file that stays, and why.

For storage speed, the lists say which kind of storage a file would be on, in the folder it is in today, and only for files that wait on slower storage than they need. For drives in a better format, every file stays, and the summary says what each drive would gain and that formatting erases it.

**organize-me ends there.** Getting from today to the map you chose is outside its scope: it writes no script, and it never moves, copies, deletes or formats anything. Give the description to whoever helps you with that, such as Claude, Gemini, ChatGPT or a person you trust.
It is private, because it holds the names and folders of your files, and whoever gets it can read them. Files that look like keys, saved logins or passwords, saved emails among them, are counted in it, but not named.
A photo library, an app, a software project, a saved website or a collection is one row, with everything in it. What is inside is not listed file by file, because it only works together.

## License
[CC0](LICENSE.md): do what you like with it.

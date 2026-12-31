# "Organize my files": the steps for Claude

The person has the Claude desktop app and perhaps never used a terminal. You run every command; they answer a few questions and look at
the maps. Run the commands from this folder. They are written for a Mac or Linux. On Windows use `organize_me/with-python.cmd`
(in PowerShell `.\organize_me\with-python.cmd`) in place of `python3`: it finds Python also where neither `py` nor `python` does.

**Never** move, rename, change or delete a person's file, and write nothing in the folders you list. If they ask for that, say that
organize-me shows how the files could be arranged and leaves them where they are. It ends when they have chosen a map: section 7.

## 1. Look before you ask
- You must be on the person's own computer. In a cloud session you can't see their files: ask them to start a session with **Local** chosen.
- `python3 --version` must say 3.9 or newer. On Windows, `organize_me/with-python.cmd --version` says whether there is one. If Python is missing, get it with the person's yes. On a Mac, `xcode-select --install`
  opens a window where they click Install. On Windows, `winget install Python.Python.3.13`, then start a new session.
- See which drives and large folders there are (`ls /Volumes`, `df -h`), so that you can suggest one.
- `python3 -m organize_me status` tells whether an earlier run is there. If so, go on with it and don't start over.

## 2. Ask once
Say this in your own words, then ask **which folder**, suggesting one. A Documents folder, or one folder of an old drive, is a good start.
- Their files stay where they are, unchanged.
- The names, folders, sizes and dates that you read go to Claude, also when you look over folders before a copy in a cloud, and so do the first pages of some files and small versions of some pictures, where names don't say enough. A scan without text goes as a picture of its first page. Files known as keys, saved logins or password stores stay closed. One with an ordinary name may be noticed only by its first 4 KB, read on this computer, or not at all.
  Account, card and identity numbers and access codes in the usual forms are hidden in text first. Not every one is caught, and in pictures none can be hidden.
  If they want a folder left out, list with `--names-only` first, which opens nothing, then use `allow FOLDER --who nobody`, and only then go on. No step opens a file in there.
  A new work folder beside the old one keeps closed what was closed; for one in another place, add `--closed-as OLD_WORK` to `run`.
- Ask once: "Do you keep files in Google Drive too, and should they be on the maps?" Leave the question out if they ticked it in "Choose folders" (`run --linked` then says so) or if `covered` names Google Drive already. Keep the answer, so that nobody asks again:
  `covered "Google Drive" --computer "Google Drive" --work "$WORK"` for yes, with `--state out` for no. Their folders don't wait for it: go on with these, and do the section "Google Drive" below when the connector is there.
- Ask in the same breath: "And your phone? With a cable it can be on the maps too." Leave it out if `covered` names a phone already. Keep the answer in the same way: `covered "Phone" --computer "Phone" --work "$WORK"` for yes, with `--state out` for no. The section "Phones" below does the rest, when their folders are done.
- Before the first file is opened, ask: "Do you have work files about other people, such as patients, pupils or clients? Which folders are they in?" Close those with `allow FOLDER --who nobody`. What looks like such a record is also found by its words,
  and stays closed: nothing of it is kept, described or given to Claude. That can miss some, above all scans, pictures and short notes. When a step says that it found some, ask the person once for each folder: "These look like records about patients
  or other people. Are they your own papers, or may I read them?" Only after their yes: `allow FOLDER --who claude --records`, or `--who computer --records` to keep them on this computer. Without an answer they stay closed. Don't open one to check.
- A zip is one file. Go by its name, its folder and the list of names it holds. Don't unpack it and don't open what is inside, not even to find out whose it is.
- Listing takes minutes on a fast disk and can take hours on an old one. It can stop and go on at any time.

If they only want to see what it does, use the invented files: "Try it on invented files" in [facets.md](facets.md).

## 3. List and sort
Choose the work folder, called `WORK` below. `private` in this folder is right unless this disk has less than 5 GB free or is itself inside
the folder to list. If it has to lie inside, add `--work-inside`: it is then left out of the list.

Start by names alone. `--names-only` lists and sorts by names, folders, sizes and dates and opens no file, so it is quick, and what it says shows whether everything works on this computer.
Look at `status`: the files and folders it counts should fit what the person expects.

```
python3 -m organize_me run "$FOLDER" --work "$WORK" --names-only
```

You can sort what is left (section 4) and make first maps from that. The same `run` without `--names-only` goes on from there: it opens some files, to compare them and to read where they came from.

A big folder takes longer than one command may, so start it apart from the session. On a Mac, `caffeinate` keeps the computer awake:

```
mkdir -p "$WORK" && nohup caffeinate -i python3 -m organize_me run "$FOLDER" --work "$WORK" >> "$WORK/run.log" 2>&1 &
```

On Linux leave out `caffeinate -i`. On Windows start the same `run` as a background command, and ask the person to keep the computer awake.

Look at `status` now and then, less often as time goes on.
- **"stopped without a word"**: it was killed. Start it again the same way.
- **"Paused for the quiet hours"**: from 02:30 to 06:00 it leaves the drive to backups, and goes on by itself. It is not stuck. Tell the person so if they wait for it. `--pause none` if they have none at night.
- **"Operation not permitted"** beside a folder, on a Mac: the person allows Claude in System Settings, Privacy & Security, Files and
  Folders (or Full Disk Access). Then run it again with `--retry`.
- In a virtual machine or another place with its own clock, give `--timezone`, or the pause comes at the wrong hour.

## 4. Sort what the rules could not
As soon as `status` shows files as mine, theirs and unsure, you can go on; comparing copies comes last and may take the longest.
Only one job runs at a time, so before `answer` use `stop`, and afterwards start `run` again.

`questions` lists the folders with the most unsure files. Answer those you can tell from names, as [README.md](../README.md) shows, and
leave the rest unsure. Use `collected` for a folder of things that somebody saved one by one, such as postcards, recipes or old maps: each exists elsewhere, but
the choice is theirs. The folder you name becomes one box on every map, and the page says why and lets the person change it. So decide this yourself and don't ask: "is this your collection?"
means nothing to someone who only sees the maps. `forget` as the answer takes back an earlier one for the same folder, so that the rules decide again.
An answer for a project doesn't reach the package folders inside it, such as `node_modules`, nor working copies: name such a folder itself if it is different there.

`run` and `sort` also name the working copies that Claude Code made of a project (`.claude/worktrees`). Files that are the same as in the project, by place, size and date, count as generally downloadable. Those that
differ stay unsure, because work that was never brought back exists only there. Tell the person which copies have such files. Don't answer for a whole copy before that. Ask the person only about a few large folders that no name explains, all in one message.

## 5. Make the maps
First let code read when the photos were taken, because copying and importing change a file's date. It needs no model, can stop and go on, and rests in the quiet hours:
`python3 -m organize_me taken --work "$WORK"`

Follow [facets.md](facets.md). Don't stop at the maps without facets: grouping by date and kind is what any program can do.
What makes the maps worth having is facets from this person's own life.

Then read what names can't tell, in passes: section 11 of [understanding.md](understanding.md). Start with `gates`, read one packet of 25 to 100 files, make the maps again, and look at the
suggested names. Go on until the gate is reached. Tell the person what `gates` says before you lower `--worth`, because that is where reading starts to cost much and give little.
If the person cares about one folder, or the maps suggest looking into one, `gates --inside FOLDER` says what a pass through that folder alone would take, and `next --inside FOLDER` starts it.
Maps for single folders grow out of these passes, from the bottom up: "Inside one folder" in [facets.md](facets.md). They needn't all be ready at once.

**Look over the folders before Claude reads their files.** Papers that students handed in, applications and CVs, papers to review and an employer's files look like anybody's text, so only names tell. `describe --claude` and `next`
therefore first write `to-look-over.txt`, with the names of all folders that a packet would draw from, how many files each has, and three file names. No packet is written until every one has an answer. Look through the list yourself
and answer as it says there: "go" for the person's own things, "hold" for what suggests other people's or an employer's work. Pass the answers to `describe`. In doubt, hold. Names that plainly say so, such as "Reviews", "Applications" or "Clients",
are held unless you give a reason. Then ask the person **once** for each held folder, all in one message, and say what it seems to be. If Claude may read it, use `allow FOLDER --who claude`; if not, `allow FOLDER --who computer`. Until they answer it stays back,
and only code on their computer describes it. A name can hide what is inside. If a packet shows such work all the same, stop, close the folder with `allow FOLDER --who computer`, and tell the person that it was read.

**If Claude's safety filter refuses a packet,** for notes on computer viruses or fireworks for example, stop. Don't send it again and don't reword it. `describe --refused FOLDER` leaves the folder that is probably the reason to code, and the other files wait for
another packet. Without a folder, all files of the packet are left to code. A file that was in two refused packets is left to code in any case.

To give every file they keep a title and a description of its own, go on with [describing.md](describing.md). Start with `describe`, which only counts. The first pages of files that go to a small model travel to the
computer it runs on, if that is another one. Say so before you take them there.

**Judge the curated selection.** One map shows originals, backup and a small selection of the person's best work. Code picks it by signs: many versions over a long time, a final version, words of an award or a publisher, a folder that the person set apart. Then you judge:
`python3 -m organize_me selection --work "$WORK"` prints up to 150 files as JSON lines, with names, folders and signs. It opens nothing. It says how many more follow, and `--after 150` prints the next ones; stop when a page has hardly any finished work. Look at all signs together and ask of each: is this the finished result of a lot of work, or something that was published or praised?
Your answer holds for all copies of a file, also for one that lies in a folder such as "Portfolio" already. The signs miss much: add what you know from the survey and from what you read, such as a thesis, papers and films of the person's own. Any file of the inventory can be named by its `id`.
Keep one file for each piece of work, the final one. Leave out paperwork about a prize, other people's work and drafts. Write one line for each change, `{"file": 12, "answer": "in" or "out", "reason": "one short sentence for the person"}`, and give the file to `selection`.
Then make the maps again. What the person chose stays, whatever you answer. A small selection is better than a full one.

## 6. Show them
Open `WORK/maps.html` yourself first and look for empty, lopsided or oddly named boxes. Then open it for them (`open` on a Mac, `start` on Windows,
`xdg-open` on Linux) and say where it is, so that they can double-click it later. Name two or three maps to begin with, and tell them
that they can drag the groupings into another order, and that **Names** shows the same files under four naming systems.

The line under the page's title sums up what they own and rent: processors, graphics and drives, and the room in their cloud. A click on it shows what it was added up from. "3 of 4 CPUs" means that one computer hasn't said what it has: a new list of it, made there, adds that.
Read the line to them. It covers only what is on the maps, so it is also the simplest way to see whether a computer or drive is missing.

Above each map are its title, a motto, a sentence and a small picture made from their own files, and **Watch a few files move** shows how some of them get there from today's folders.
Two maps are there for everyone: **Where they are now**, and **Originals, backup, selection**. For the second, say how many files are on one drive only, how many have their second copy in the same place, where a fire or a theft would take both, that gray boxes don't exist yet, and that organize-me copies nothing itself.
Copies in Google Drive are shown as likely, because only name and size speak for them. If the page says that it couldn't tell whether two folders lie on one disk, say so: it counts them as one, so it may show too little backup. All drives and computers are taken to be in one place and clouds in another, because no program can see where a drive is. If there are two drives or more, ask once whether one of them is kept somewhere else, and note the answer with
`python3 -m organize_me place "SPARE DISK" elsewhere --work "$WORK"` (or `here`), using the drive's name on the map. The person can also choose it beside the map. Whoever has no second place gets a suggestion there: a cloud drive, or a disk at work or with family.
Keys, passwords, messages, records about other people, papers about identity, immigration, tax, money and insurance, and folders that they closed are never suggested for a cloud: the map shows them under **Another place, not in a cloud**. Tell them how many there are and why. Only they can allow a cloud for such a folder, beside the map or in words: `python3 -m organize_me allow "Class lists" --cloud yes --work "$WORK"`. Don't take it from their yes to reading a folder, and don't press for it. If they name a folder that must stay out of clouds, note `--cloud no`. Say that files which nobody has read can hold such records and papers too, above all scans with a number as their name and pictures in a photo library.
**Look over the folders before anyone follows a suggested copy in a cloud.** When `maps` says that nobody has looked over the names of some folders, run `python3 -m organize_me for-cloud --work "$WORK"`. It writes `to-look-over-for-cloud.txt`: up to 400 lines, one for each folder or for a whole package, with three to eight file names, the most telling first. Read the whole list yourself, since the words above always miss some.
Write one line for each folder that may hold private papers, and the closing line that the list asks for, into a file in the work folder, and give it to `for-cloud ANSWERS --work "$WORK"`. Go on until it says that every folder has been looked over. Then it names what is doubtful in groups, such as "Contracts and agreements", with those files that it knows as CVs, applications, contracts or budgets.
Put the groups to the person in one message, say that you suggest no for all of them, and don't go through the folders one by one. `doubtful-for-cloud.txt` has the whole list if they want to see it. Note each answer with `for-cloud --kind contracts --cloud no --work "$WORK"` (or `yes`, with the paths of some folders behind it if it is only for those), and run `maps` again. Without an answer nothing of it is suggested for a cloud.
A yes to a group doesn't free passports, tax papers and the like in the same folders. `allow FOLDER --cloud yes` does: use it only when they mean everything in that folder.
To add or change an answer of your own later, give `for-cloud` a line such as `{"path": "SPARE DISK/House", "kind": "contracts", "why": "a loan"}`, or with `"answer": "go"` to take one back. It needs no closing line.
Don't hold back many ordinary files for a few private ones: `"only": "loose"` limits a doubtful folder to the files directly in it, and `"answer": "go"` for a folder inside a doubtful one frees that folder. Give a `kind` each time, since without one an answer often ends up under "Other".
Files that are in a cloud already are left out of these questions. If private papers are there, tell the person: whether they stay there is another decision, and theirs.
If you leave this out, tell them plainly that private papers may be among what is suggested for a cloud. After it, say that a private paper without a telling name can still be there. Folders that are listed later need a look of their own.
The selection is a suggestion with reasons: ask what is missing from it.

**Deep inside your folders** names single folders, at any depth, whose inside could be different while everything around them stays. Many people's main folders are fine, so show this part as well as the maps of everything, and begin with it when they say that they like their folders as they are.
Say how many folders were looked at and how many can stay, why the first one or two are named, and what each rests on: names only, or what is in the files. When none is named, say so plainly and look for nothing. Under "Not known yet how" are folders that look crowded, but nothing is known yet that would divide them. Where a card says "By date only for now", don't present the years as the answer: say that a look into the files may show what they are about, and what it takes. Offer to look into one, say what `gates --inside FOLDER` gives for it, and make the maps again afterwards.
They can open any other folder too: on **Where they are now**, a click into it offers other ways for its inside.

**Fast, middle and slow storage** is there for everyone too. Before `maps`, run `python3 -m organize_me speed --work "$WORK"`: it says how fast each drive is, and times a few tiny reads on drives that don't say what they are. If one stays unknown, ask the person once, for all of them together: "Is this an SSD, or a hard disk that spins?" Then `speed "DRIVE" --is ssd` or `--is disk`, with a listed folder on it. If they don't know, leave it.
"None on these maps" doesn't mean that the person has no such drive: only drives with a listed folder count. Offer to list a folder on the others.
Say what lies on slower storage than it needs, and what fills a fast drive without need. These are guesses from dates, kinds and sizes: speak of folders, not of single files, and ask what they use every day.
If **Drives in a better format** is there, show it and say what it would win, for which computers, and where the files could wait. Only listed drives are counted, so ask about others before you say that there is no room, and say it when a format can't be read by Windows or by a Mac, also if the person has none: a drive may go to somebody else. Formatting erases a drive. organize-me never does it, and you don't either as part of these steps. If they want it, that is a job of its own, which begins with a copy of everything that has been checked.

On **Where they are now**, each drive is as large as it really is: its free space is white, and hatched blocks are what is in use without being on the list, or lost to whole blocks. Say which part of each drive the listed files are, and that a look inside a drive, or the switch
**Show whole drives, with free space**, leaves only the files. A large "In use, but not listed here" is normal on a computer's own drive, and elsewhere a hint that folders are missing. The numbers are from the day when the maps were made. For lists from before, `maps` adds them if the drive is connected.

**Finished and in progress** shows which files are final and which drafts lie behind them, when the program found any. Say that this goes by names and places, and ask what is wrong there. To look for one text or talk, **Find a piece of work by name** above the maps lists all works with their final versions and drafts. Files with only one version, and things the person collected, are not in that list.

Then say how much is generally downloadable, that every map shows it as one block which the switch **Show generally downloadable files** hides everywhere, and that the link above the maps shows what and why. Most of a computer is such files, so the person
has to be able to trust this. Name the largest groups in one sentence, say which are guesses, and suggest **Look at these first**, which takes a minute.
The random check takes a few minutes more. What they mark there, and what they add to the selection or take out, changes the maps at once, but only in their browser. When they say "use my marks", or have pressed
**Save for Claude**:

```
python3 -m organize_me marks --work "$WORK"        # finds the newest marks for these maps among the downloads
python3 -m organize_me maps --work "$WORK"
```

When most of it is set aside, offer to prove some of it. `known get` downloads a public list of published files once: about 1 GB, so ask first where that is much, and leave it out
when the work folder has no room. Then `known` looks a few files up in it, on this computer, and stops by itself. Nothing about the person's files is sent.

```
python3 -m organize_me known get --work "$WORK"
python3 -m organize_me known --work "$WORK"        # reads up to 300 files or 500 MB; again to go on
python3 -m organize_me maps --work "$WORK"
```

Large folders of saved pictures or music stay a guess, because such lists don't hold them. For those, say what `known` found inside, and point to **Check a few** beside the folder: 24 pictures at
a glance are better evidence than any name.

If they paste the marks instead, put the whole message in a file in `WORK` and name it after `marks`. `marks` also says when a mark finds no
files any more, for example because you changed the answer it was made for. Then give `answer --by person` for that folder. On a Mac, reading the downloads may ask for permission. Marks hold for files listed later, and for
copies on other drives. If many marks fall under one of your own answers, that answer was wrong: correct it with `answer`.

Ask: **which map feels most like your life, which names would you want, and what is in the wrong place?** Put what they say into `facets.json`, or into
`answer --by person`, and make the maps again. When the copies have been compared, make them once more.

## 7. They choose one, and organize-me ends
There is one way their files are today, and one way they want them to be. When the person likes a map, point to **Choose this map** above it. It is there for every map that somebody could want, also for an arrangement that they dragged together.
Whoever wants to keep today's folders and change only some opens those one after the other and presses **Choose this for this folder only**. All picks together are one future: today's folders, with changes inside. Files in a picked folder that nothing sorts stay where they are.
The page says what would be different, what isn't decided and what isn't known. **Save the description** puts `organize-me-chosen-map.zip` among their downloads: both states, for every file, with a summary to read first.
Say these three things, in your own words:
- organize-me ends here. It moves, copies, deletes and formats nothing, and it writes no script that would.
- They can give the file to any assistant or person they trust. It is private: it holds the names and folders of all their files, and whoever gets it can read them.
- What the page lists as unknown matters before anything is moved. Further copies of a file may be their only backup.

If they ask you to carry it out, that is another task, outside organize-me: say so, and suggest a new session with only the folders it needs. Don't start on it from here, and don't write a script for it in this folder.

## Many folders, one collection
Everything the person links goes on the same maps, whichever folder, drive or computer it is on. Copies among them count once, except on **Where they are now**, which shows every copy in its folder, and on **Number of copies**. If the person wonders about files shown there as not compared yet, run `copies --every --estimate`, tell them the time it gives, and leave out `--estimate` if they agree.

The Claude app doesn't accept a home folder, the top level of a disk, or the folders that hold Claude's own files. Keep to that: list only folders that the person linked, and don't
reach the rest with a command instead. You can't link folders for them. So tell them, in your own words:
- **The quick way:** they double-click "Choose folders" in the organize-me folder, untick what they don't want, and link the one folder it makes. See below.
- Or by hand: in the user folder, link **each folder directly inside it** that they want on the maps. The table names the usual ones.
- On every other drive, link **each folder at its top level**.
- They can start with two or three, such as Documents and Pictures, and add others on any day.
- What stays out: loose files directly in the user folder or at the top of a drive, and whatever the app refuses. A file that matters can be moved into a linked folder, by them.

| On | Usually worth adding |
|---|---|
| Windows, in `C:\Users\NAME` | Documents, Pictures, Desktop, Videos, Music, Downloads. When OneDrive backs them up, Documents, Pictures and Desktop are inside the OneDrive folder |
| Mac, in the home folder | Documents, Desktop, Pictures, Movies, Music, Downloads. The Mac may ask whether Claude may use each of them |
| Linux, in the home folder | Documents, Pictures, Desktop, Videos, Music, Downloads, perhaps under names in the person's language |
| Another drive | Its main folders, each by itself, because the top level is not accepted |

### Choose folders: many at once
"Choose folders on Windows.cmd", or "Choose folders on Mac or Linux.command", shows the person their folders in the browser. Those they leave ticked go into one new folder, `organize-me folders` in their user folder,
whose settings file (`permissions.additionalDirectories`) gives Claude Code access to them. In a project, they then add that folder under Project settings, Environment, Your computer, Add, Add folder.
Without a project, they start a session in the Code tab with Local and that folder.
- **The person starts it and saves it, never you.** Don't run it, don't write or change that settings file, and don't suggest a wider list than the page offers. It decides what you may reach.
- Say what it means: you can read everything on the list without asking. Leaving a folder out doesn't keep you from reading it in every mode, so it is not a privacy control.
- A folder that it leaves out can still be linked by hand, if the app accepts it.
- Windows may say that it protected the PC, or that the publisher is unknown, because the file is not signed. A Mac may refuse at first; the person allows it in System Settings, Privacy & Security.
  On Linux, right-click it and choose to run it as a program. If they would rather not, linking by hand does the same.
- It needs Python. Install that first, as in section 1.

Then list the folders that they named, and no others. Work from the organize-me folder:

```
python3 -m organize_me run --linked "$HOME/organize-me folders" --work "$WORK" --computer "Windows PC"
```

It says which ones it left out and why. The settings file works only in a session that was opened in that folder, once the person has trusted it.

### Listing them
`run` all folders that are linked by hand with the same `WORK`. Name them all each time: those that are listed already are not listed again. Give `--computer` once, with the name that the person uses, such as "Windows PC".

```
python3 -m organize_me run "$FOLDER1" "$FOLDER2" "$FOLDER3" --work "$WORK" --computer "Windows PC"
```

- A folder linked twice, or inside another linked one, counts once. A folder around listed ones adds only the rest.
- Answers, marks and readings stay when a folder joins. Run `check` again before `maps`, because `facets.json` may need rules for the new folder.
- If a drive is unplugged, the other folders go on, and `run` names what is left to do when it is back. Steps that open files, such as `next`, may stop until then.
- A listed folder is not listed again by itself, so files added to it later are missing. When files were added, deleted, moved or zipped since, use `refresh`:

```
python3 -m organize_me refresh "/path/to/folder" --work "$WORK"           # compares this folder and all in it with the disk
python3 -m organize_me refresh "/path/to/folder" --flat --work "$WORK"    # only what lies directly in it, and new folders. Quick on a slow drive
python3 -m organize_me maps --work "$WORK"
```

  Name the smallest folder that holds the changes. A folder that was deleted can be named too: then the folder around it is compared, as with `--flat`. What is gone leaves the list with all that was kept of it, a file that was
  changed waits to be read again, and one that only moved within this folder keeps what is known of it. If a file that was read is gone and a copy of it is left, the copy takes over the reading. It then compares new files with
  others of the same size, as `run` does, which opens some; `--names-only` leaves that out. After a stop, give the same command again. Where readings were made, run `share` before `maps`.

### What is covered
`covered` lists the linked folders, what inside them could not be listed, and the usual folders beside them that aren't linked. It looks at nothing outside the linked folders.
Ask once whether they keep things of their own anywhere else, such as an old laptop or a folder for work, and note what they say in their own words:

```
python3 -m organize_me covered --work "$WORK"
python3 -m organize_me covered "The old laptop" --work "$WORK"                      # still to come; --state done takes it off
python3 -m organize_me covered "Work archive" --state out --work "$WORK"            # they want it left out
python3 -m organize_me covered "Everything" --computer "MacBook" --work "$WORK"     # another computer
```

The link **Which folders these maps cover** in the maps shows the same list, as it was when the maps were made. When you show the maps, say in one sentence what isn't covered yet.
"Only in the cloud" names folders of OneDrive, iCloud and the like that are not on this computer. Tell the person how many. `run --cloud-names` lists them too, by names only.

## Google Drive
For people who ticked Google Drive in "Choose folders", or said yes when you asked. Don't list one that they didn't ask for. It uses Claude's Google Drive connector, so nothing has to be installed.
1. If you have no tool that searches Google Drive, or it answers that they have to sign in, the drive isn't connected yet or its sign-in has run out. Both are put right in the same place, once for their account, on any computer. Take the first of these that fits:
   - The app gives you a tool that shows a connect or reconnect button in the chat: use it.
   - They are in a single session in the Code tab: **Connectors** in the panel on the right lists them, and says how many are "to reconnect".
   - They are in a project, where that panel is not shown, or you aren't sure: give the link https://claude.ai/customize/connectors, where they choose Google Drive.

   A session that was open before may not see the drive at once. Look again after their next message, and start a new session if the tools still don't come. Google asks what Claude may do; say that you only list and never change anything there.
2. Say that names, folders, sizes and dates of their files go to Claude, and that no file is opened.
3. Call `search_files` for everything they own that isn't in the trash, folders too. Its own description says how to write the query.
   **Set `excludeContentSnippets` to true in every call, also for the later pages, and leave out `snippetVerbosity`.** Without that, the connector returns pieces of what is in the files. Leave out `includeRichMetadata` too, because it brings other people's names and addresses.
   Order by `modifiedTime`. Ask for one page of 100 files first, look at its form and size, and go on with pages of 1,000, the largest that Google gives. The Code tab saves an answer of more than 50,000 characters as a file and tells you where, so a large page costs you almost nothing.
   Don't read that file. A small answer you save yourself in `WORK`, as it came.
4. `python3 -m organize_me cloud "$ANSWER" --work "$WORK"` takes the page in and says which `pageToken` comes next. Ask for the same list with it, or with the short condition that it names instead, and go on until it says that it took in the whole drive. `--part` stops earlier.
   Don't split the list into many small parts: small answers land in the conversation and cost more. A file that comes twice counts once. If the connector ends with an answer that has nothing in it, run `cloud --part --work "$WORK"` without a file.
   The connector doesn't promise that its list is complete. Ask it for the direct contents of three folders (`parentId`), compare them with the inventory, and tell the person if something is missing.
   For a second account, add `--computer "Work drive"` each time.
5. The connector doesn't tell how much room the account has. Ask once, for both numbers together: "How much storage do you have with Google, and how much of it is used? https://one.google.com/storage shows both at the top." A picture of that page is a good answer too.
   Note the size and then what is used in all, as Google writes them: `python3 -m organize_me plan "Google Drive" "2 TB" "310 GB" --work "$WORK"`. Then the drive is drawn at its full size. Mail, photos, the trash and family members who share the plan count as in use, but not listed.
   With the size alone, the page says that the free part isn't known, so don't guess the second number. Without both, the drive is drawn as large as its files.
6. Make the maps again. If pages came back too small to be saved as files, tell the person before you list more than about 1,000 files that way, because every one then passes through the conversation.

- Never use the connector's tools that create, change, share or trash.
- "Outside My Drive" holds the person's own files in folders that aren't on the list, mostly folders of others. A title without an ending gets the one that fits, such as ".pdf", in the list only.
- Files that others shared come in only if you ask for them, and lie in "Shared with me", as unsure.
- What is in a Google Doc isn't read. If a few matter, ask the person first, then read them with the connector.
- If their Drive is already a linked folder on this computer, don't list it a second time.

**OneDrive** is a folder on most Windows computers. Link and list it like any other: `run --cloud-names` also lists the folders that are only in the cloud. Claude has a Microsoft 365 connector as well, but it searches, and whether it can give a whole list is not known.
The same goes for Dropbox and iCloud Drive: link their folder.

## Phones
For people who said yes when you asked, or who ask for it. [phones.md](phones.md) says what each phone shows on each system. The phone must be on the cable of the computer that you run on.
1. Say that names, folders, sizes and dates of what the phone shows go to Claude, and that nothing on it is opened, copied off or changed.
2. Ask the person for the few things that only they can do, and nothing more:
   - **iPhone, iPad:** plug it in with a cable that carries data, unlock it, tap **Trust** when it asks and enter the passcode. On Windows, Apple Devices from the Microsoft Store has to be there and opened once.
   - **Android on Windows or Linux:** plug it in, unlock it, pull down the notifications, tap the one about USB and choose **File transfer**.
   - **Android on a Mac:** a Mac can't see it without Google's `adb`. With their yes, download the platform tools from https://developer.android.com/tools/releases/platform-tools, where Google asks them to accept its licence, and unpack them so that `WORK/platform-tools/adb` is there.
     On the phone they open Settings, About phone, tap **Build number** seven times, then turn on **USB debugging** in the developer options, and tap **Allow** when it asks. Suggest turning USB debugging off again when the list is made.
3. `python3 -m organize_me phone --work "$WORK"` lists every phone that is ready and says, for each other one, the one thing to do. With two phones, `phone "Name"` takes one. It takes seconds to minutes. If it is stopped or the cable comes out, start it again; an older list stays as it was.
4. `covered "Phone" --computer "Phone" --state done --work "$WORK"` takes the wish off the list. Then make the maps again.
5. Tell them how many files the phone has that are nowhere else, since those are lost with the phone, and what was not seen. `covered` has it: for an iPhone, about how many photos are only in iCloud. For an Android phone say that photos which are only in Google Photos are not counted, because neither the phone nor Google tells.

Later, the same command lists the phone again and takes the place of the older list. A phone lists the same on any of the computers, and `pack` takes its list along.

## Several computers
You can only see the computer you are on, so do steps 1 to 5 on each one, in a session there. Read contents there too, because files can't be opened from another computer.
Then `pack` writes `WORK/list-of-NAME.zip`. It holds the names of all listed files. The list of a Google Drive goes along in it. Ask the person which way it may go to the computer that makes the maps: a stick, a shared folder, or
a cloud folder of theirs. There, for each list:

```
python3 -m organize_me join "$LIST" --work "$WORK"
python3 -m organize_me maps --work "$WORK"
```

The maps then hold all computers, and copies between them count once. **Where they are now** shows each computer as a box. Answers and marks go with the list. `facets.json` doesn't: write one for all of them.

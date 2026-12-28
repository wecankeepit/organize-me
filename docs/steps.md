# "Organize my files": the steps for Claude

The person has the Claude desktop app and perhaps never used a terminal. You run every command; they answer a few questions and look at
the maps. Run the commands from this folder. They are written for a Mac or Linux. On Windows use `organize_me/with-python.cmd`
(in PowerShell `.\organize_me\with-python.cmd`) in place of `python3`: it finds Python also where neither `py` nor `python` does.

**Never** move, rename, change or delete a person's file, and write nothing in the folders you list. If they ask for that, say that
organize-me shows how the files could be arranged and leaves them where they are.

## 1. Look before you ask
- You must be on the person's own computer. In a cloud session you can't see their files: ask them to start a session with **Local** chosen.
- `python3 --version` must say 3.9 or newer. On Windows, `organize_me/with-python.cmd --version` says whether there is one. If Python is missing, get it with the person's yes. On a Mac, `xcode-select --install`
  opens a window where they click Install. On Windows, `winget install Python.Python.3.13`, then start a new session.
- See which drives and large folders there are (`ls /Volumes`, `df -h`), so that you can suggest one.
- `python3 -m organize_me status` tells whether an earlier run is there. If so, go on with it and don't start over.

## 2. Ask once
Say this in your own words, then ask **which folder**, suggesting one. A Documents folder, or one folder of an old drive, is a good start.
- Their files stay where they are, unchanged.
- The names, folders, sizes and dates that you read go to Claude, and so do the first pages of some files and small versions of some pictures, where names don't say enough. A scan without text goes as a picture of its first page. Files known as keys, saved logins or password stores stay closed. One with an ordinary name may be noticed only by its first 4 KB, read on this computer, or not at all.
  Account, card and identity numbers and access codes in the usual forms are hidden in text first. Not every one is caught, and in pictures none can be hidden.
  If they want a folder left out, list with `--names-only` first, which opens nothing, then use `allow FOLDER --who nobody`, and only then go on. No step opens a file in there.
  A new work folder beside the old one keeps closed what was closed; for one in another place, add `--closed-as OLD_WORK` to `run`.
- Before the first file is opened, ask: "Do you have work files about other people, such as patients, pupils or clients? Which folders are they in?" Close those with `allow FOLDER --who nobody`. What looks like such a record is also found by its words,
  and stays closed: nothing of it is kept, described or given to Claude. That can miss some, above all scans, pictures and short notes. When a step says that it found some, ask the person once for each folder: "These look like records about patients
  or other people. Are they your own papers, or may I read them?" Only after their yes: `allow FOLDER --who claude --records`, or `--who computer --records` to keep them on this computer. Without an answer they stay closed. Don't open one to check.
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
- **"Paused for the quiet hours"**: from 02:30 to 06:00 it leaves the drive to backups. `--pause none` if they have none at night.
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

`run` and `sort` also name the working copies that Claude Code made of a project (`.claude/worktrees`). Files that are the same as in the project, by place, size and date, count as available elsewhere. Those that
differ stay unsure, because work that was never brought back exists only there. Tell the person which copies have such files. Don't answer for a whole copy before that. Ask the person only about a few large folders that no name explains, all in one message.

## 5. Make the maps
First let code read when the photos were taken, because copying and importing change a file's date. It needs no model, can stop and go on, and rests in the quiet hours:
`python3 -m organize_me taken --work "$WORK"`

Follow [facets.md](facets.md). Don't stop at the maps without facets: grouping by date and kind is what any program can do.
What makes the maps worth having is facets from this person's own life.

Then read what names can't tell, in passes: section 11 of [understanding.md](understanding.md). Start with `gates`, read one packet of 25 to 100 files, make the maps again, and look at the
suggested names. Go on until the gate is reached. Tell the person what `gates` says before you lower `--worth`, because that is where reading starts to cost much and give little.

**Look over the folders before Claude reads their files.** Papers that students handed in, applications and CVs, papers to review and an employer's files look like anybody's text, so only names tell. `describe --claude` and `next`
therefore first write `to-look-over.txt`, with the names of all folders that a packet would draw from, how many files each has, and three file names. No packet is written until every one has an answer. Look through the list yourself
and answer as it says there: "go" for the person's own things, "hold" for what suggests other people's or an employer's work. Pass the answers to `describe`. In doubt, hold. Names that plainly say so, such as "Reviews", "Applications" or "Clients",
are held unless you give a reason. Then ask the person **once** for each held folder, all in one message, and say what it seems to be. If Claude may read it, use `allow FOLDER --who claude`; if not, `allow FOLDER --who computer`. Until they answer it stays back,
and only code on their computer describes it. A name can hide what is inside. If a packet shows such work all the same, stop, close the folder with `allow FOLDER --who computer`, and tell the person that it was read.

**If Claude's safety filter refuses a packet,** for notes on computer viruses or fireworks for example, stop. Don't send it again and don't reword it. `describe --refused FOLDER` leaves the folder that is probably the reason to code, and the other files wait for
another packet. Without a folder, all files of the packet are left to code. A file that was in two refused packets is left to code in any case.

To give every file they keep a title and a description of its own, go on with [describing.md](describing.md). Start with `describe`, which only counts. The first pages of files that go to a small model travel to the
computer it runs on, if that is another one. Say so before you take them there.

## 6. Show them
Open `WORK/maps.html` yourself first and look for empty, lopsided or oddly named boxes. Then open it for them (`open` on a Mac, `start` on Windows,
`xdg-open` on Linux) and say where it is, so that they can double-click it later. Name two or three maps to begin with, and tell them
that they can drag the groupings into another order, and that **Names** shows the same files under four naming systems.

Then say how much was set aside as available elsewhere, and that the link above the maps shows what and why. Most of a computer is such files, so the person
has to be able to trust this. Name the largest groups in one sentence, say which are guesses, and suggest **Look at these first**, which takes a minute.
The random check takes a few minutes more. What they mark there changes the maps at once, but only in their browser. When they say "use my marks", or have pressed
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

## Many folders, one collection
Everything the person links goes on the same maps, whichever folder, drive or computer it is on. Copies among them count once, except on **Where they are now**, which shows every copy in its folder.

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
- A listed folder is not listed again, so files added to it later are missing.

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

## Several computers
You can only see the computer you are on, so do steps 1 to 5 on each one, in a session there. Read contents there too, because files can't be opened from another computer.
Then `pack` writes `WORK/list-of-NAME.zip`. It holds the names of all listed files. Ask the person which way it may go to the computer that makes the maps: a stick, a shared folder, or
a cloud folder of theirs. There, for each list:

```
python3 -m organize_me join "$LIST" --work "$WORK"
python3 -m organize_me maps --work "$WORK"
```

The maps then hold all computers, and copies between them count once. **Where they are now** shows each computer as a box. Answers and marks go with the list. `facets.json` doesn't: write one for all of them.

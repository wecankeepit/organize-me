# "Organize my files": the steps for Claude

The person has the Claude desktop app and perhaps never used a terminal. You run every command; they answer a few questions and look at
the maps. Run the commands from this folder. They are written for a Mac or Linux. On Windows use `py -3` in place of `python3`.

**Never** move, rename, change or delete a person's file, and write nothing in the folders you list. If they ask for that, say that
organize-me shows how the files could be arranged and leaves them where they are.

## 1. Look before you ask
- You must be on the person's own computer. In a cloud session you can't see their files: ask them to start a session with **Local** chosen.
- `python3 --version` must say 3.9 or newer. If Python is missing, get it with the person's yes. On a Mac, `xcode-select --install`
  opens a window where they click Install. On Windows, `winget install Python.Python.3.13`, then start a new session.
- See which drives and large folders there are (`ls /Volumes`, `df -h`), so that you can suggest one.
- `python3 -m organize_me status` tells whether an earlier run is there. If so, go on with it and don't start over.

## 2. Ask once
Say this in your own words, then ask **which folder or drive**, suggesting one. An old drive or a Documents folder is a good start.
- Their files stay where they are, unchanged.
- The names, folders, sizes and dates that you read go to Claude. What is in the files stays on the computer.
- Listing takes minutes on a fast disk and can take hours on an old one. It can stop and go on at any time.

If they only want to see what it does, use the invented files: "Try it on invented files" in [facets.md](facets.md).

## 3. List and sort
Choose the work folder, called `WORK` below. `private` in this folder is right unless this disk has less than 5 GB free or is itself inside
the folder to list. For somebody's whole home folder, keep `private` and add `--work-inside`: it is then left out of the list.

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
leave the rest unsure. Ask the person only about a few large folders that no name explains, all in one message.

## 5. Make the maps
Follow [facets.md](facets.md). Don't stop at the maps without facets: grouping by date and kind is what any program can do.
What makes the maps worth having is facets from this person's own life.

## 6. Show them
Open `WORK/maps.html` yourself first and look for empty, lopsided or oddly named boxes. Then open it for them (`open` on a Mac, `start` on Windows,
`xdg-open` on Linux) and say where it is, so that they can double-click it later. Name two or three maps to begin with, and tell them
that they can drag the groupings into another order.

Ask: **which map feels most like your life, and what is in the wrong place?** Put what they say into `facets.json`, or into
`answer --by person`, and make the maps again. When the copies have been compared, make them once more.

## Another drive
`run` with another folder and the same `WORK` adds it to the same maps. Files of another computer can be listed when its drive or a shared
folder is connected to this one.

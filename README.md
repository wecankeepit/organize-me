# organize-me

Many ways to see the same files. organize-me lists the files on your drives, tells the ones that are yours from the ones you
could get again, and draws maps of how yours could be organized. Your files stay where they are, unchanged.

![Four maps of the same files: by people, by parts of a life, by place and by year](docs/maps.png)

*An invented person's files. Each map is a set of folders that these files could live in.*

## Start
You need a computer with your files, the [Claude desktop app](https://claude.com/download) and a paid Claude plan. No terminal, no server, no key.

1. **Get this folder.** On its GitHub page choose Code, then Download ZIP, and open the ZIP file. If you use git, clone it.
2. **Open it in Claude.** In the app's Code tab choose Local, not Cloud, and open the folder.
3. **Say "organize my files".** Claude asks which folder or drive, does the work, and opens your maps.

To see it first with an invented person's files, say "show me the example".

It runs on Python 3.9 or newer, with nothing else to install. If your computer has none, Claude helps you get it.
The steps that Claude follows are in [docs/steps.md](docs/steps.md).

## What it does to your drives
- It lists names, sizes and dates **once**. It writes nothing in the folders it lists and never moves, renames or deletes a file.
- It opens a file only when names don't say enough: to compare files of the same size and ending whose names or dates differ
  (at most three pieces of 64 KB each), and to read the small notes that say where a file came from.
- It never opens keys, password stores, mail, browser profiles, or files that are only in the cloud.
- One job runs at a time, reading one thing after another, so an old slow drive is not overloaded.
- It leaves the drive alone from 02:30 to 06:00, when backups often run. `--pause` changes that.
- Everything it writes is in one work folder, which stays under 5 GB. A million files take about 130 MB.

What Claude reads goes to Claude: names and folders of the files the rules cannot place. The rest stays on your computer.

## Run, stop, go on
Claude does this for you. On Windows write `py -3` in place of `python3`.

Choose a work folder outside the folder you list, best on a fast disk. If you leave out `--work`, it is `private/` here.

```
python3 -m organize_me run "/Volumes/OLD DRIVE" --work /path/to/work
python3 -m organize_me status --work /path/to/work
python3 -m organize_me stop --work /path/to/work
python3 -m organize_me run --work /path/to/work          # goes on where it stopped
```

`run` lists, sorts, reads the notes, and compares. It can also be stopped with Ctrl-C, by turning the computer off or by
unplugging the drive; at most the last second or so is done again. It ends with code 0 when finished, 3 when it stopped and can go
on, and 1 when something needs fixing.

Useful with `run`: `--minutes 30` stops by itself. `--pause 02:00-07:30` or `--pause none`, `--timezone Europe/Lisbon` and
`--max-gb 5` are remembered. `--retry` tries folders again that could not be read. `--me yourname` says who you are on code sites.

[docs/steps.md](docs/steps.md) says how to start a long run apart from the session, and what to do when it stops.

## Mine or theirs
"Theirs" means that you could get the file again from somewhere else. The rules go first and give each file an answer, a reason and
a confidence. For the rest:

```
python3 -m organize_me questions --work /path/to/work    # folders with the most unsure files, a few names each
python3 -m organize_me answer answers.jsonl --work /path/to/work
```

Claude answers one JSON line per folder, for it and everything inside. `names` is optional. Add `--by person` for the
person's own answers, which win over all others.

```
{"folder": "stuff/recovered", "names": "*.chk", "answer": "theirs", "confidence": 0.9, "reason": "Fragments from a disk repair."}
```

Folders side by side whose names differ only in a number come as one question, such as `photos/roll#`, and the answer can use that name.

Copies pass answers on: when a tree was once poured into one folder under new numbers, the sizes in their order give it away, and
each file takes the answer of its original.

The result is one file that other programs can read: [INVENTORY.md](INVENTORY.md).

## Not done yet
- Download marks are read from the `._` files on exFAT and network drives, not yet from a Mac's or a PC's own disk.
- Windows is written for but has not been tried.
- Each computer has its own list. Lists of two computers can't be joined yet.
- A finished folder is not listed again. To see changes, start a new work folder.

## The maps
```
python3 -m organize_me survey --work /path/to/work      # what the files are about, for Claude to read
python3 -m organize_me check --work /path/to/work       # how well Claude's facets fit
python3 -m organize_me maps --work /path/to/work        # writes maps.html
```

Claude reads the survey and proposes facets that fit this person, such as people, places, jobs and events. The program then labels
every file by them. `maps.html` opens with a double-click and shows the same files under many folder trees: drag the facets
into another order and the boxes regroup. A box tells you where its files are now.
Copies count once unless you untick that. The steps for Claude are in [docs/facets.md](docs/facets.md).

## License
[CC0](LICENSE.md): do what you like with it.

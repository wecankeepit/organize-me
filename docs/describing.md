# A description and a name for every file you keep

[understanding.md](understanding.md) tells what files share: whose, who, where, which project. This tells what each one is. `describe` takes the cheapest way that is good enough for each file, and never sends all of them through a model.

## Four ways, the cheapest first

| Way | For which files | What it gives | What it costs |
|---|---|---|---|
| 1. A place in a series | Photos that name the model of their camera, and films with a camera's name, by folder and day. Data and other files with numbers and a telling word, from 5 of one pattern | "Trip to Skye, 07 of 42". One look at 4 pictures describes the whole series | Nothing is opened. A look: about 650 tokens a series |
| 2. Code | Every other file, opened once | Subject and sender of a mail, the first lines, the sheets of a table, what an archive holds, the years of a mail archive | No model. One visit to the drive |
| 3. Claude | Documents, tables, slides and mail that have at least 80 letters of text, and no telling name | A title, one sentence, a type, and who, where and what it belongs to | About 1,300 tokens a file in a plan |
| Or a small model on your own computer | The same files. What it is unsure of, or says without ground, goes to Claude | A title, one sentence and a type | Time, and a trial first |

**Claude is the default for step 3.** A small model answers less, is probably less often right, and is slower:

| Files without a title | Claude in a plan | Claude's API in batches | One GTX 1080 Ti, estimated |
|---|---|---|---|
| 10,000 | about 13 million tokens; 5 hours with one helper | about $0.80 | 4 hours |
| 1 million | about 1,300 million tokens; 3 weeks | about $80 | 17 days |

All of this is for Claude Haiku 5.5, and the two columns count differently:
- *Plan:* everything the app reports for a helper, in packets of 100. One packet of real documents (public ones, see below) took 128,500 tokens and 191 seconds, so 1,285 a file. Invented pages had taken only 778, so don't plan with that. About 1 file in 20 is read twice, which the table leaves out.
- *API:* 600 tokens in and 200 out for each file and no helper, at the batch [prices](https://platform.claude.com/docs/en/about-claude/pricing) of 27 December 2026: $0.05 for a million in and $0.25 for a million out. Also an estimate.

So millions of tokens cost less than a dollar there, because a million cost cents. A small model is worth it when
- a folder may not go to Claude (`allow --who computer`);
- there are hundreds of thousands of files, the plan has no room for them, no money may be spent, and a computer stands idle anyway;
- a trial shows that it is as good as Claude for these files. For short, plain ones such as invoices that is likely, but not known.

Program source, data, archives and fonts get no sentence from a model: code says what they are, and their folder says more than a model could. A file that already has a telling name keeps it as its title.

**Three gates against a small model's mistakes.**
- *A trial first.* `--trial 100` makes a pack of files that Claude has read. The small model describes them without seeing Claude's answers, and `describe` shows the two side by side, the least alike first. Only a model that does well there gets the rest.
- *Ground.* Names and numbers in an answer must stand in the file. If not, the answer is not kept and the file waits for Claude.
- *No spreading.* What code or the small model says stays with its one file. It is never shared, and no other file is judged by it.

**Many pages that differ only in their numbers** are read once. If a program filled in 5 or more short pages, one goes to a model, and the others get its answer with their own numbers. Where a number of the answer can't be matched for
sure, a page gets the title without numbers and a description that says it is one of many. The day is not passed on.

**No description is better than a thin one.** A mail is described by its subject first, and one with neither a subject nor a sentence gets none. A table gets its kind, its rows if the kept page shows how many, and its columns; heads alone
are not enough. A first line that is only a name is left out.

**Code gives no titles.** Titles stored in files are often those of a template or of an older document that was used again, and a first line is often a letterhead or a name. A rule that wanted two signs to agree still gave wrong ones, and too few right ones to be worth it. So:
- A file's own name with two telling words stays its title, whatever is stored inside. "PaintingOldBoats.doc" counts as three words.
- A document, table, presentation or mail without such a name waits for a reader if it has at least 80 letters of text. Until then a document has no description from code either.
- Files with a telling name get their first lines as a description, without Word's field codes. It ends where a line is left out, such as an address or a piece of code, or marks the gap with [...], so that no sentence is made that the file doesn't have. "Begins" is said only of the real first line. If anything was left out before it, the description says "contains".
- What a program wrote from code, such as pages of Doxygen, lists of packages and squeezed scripts, gets no description and goes to no model. The file's name and folder stay.
- A mail archive gets its years, not one of its subjects. Its owner is named only if one address is among the most common ones in most of at least three archives, and no other address comes close. In a single archive, the owner can't be told from somebody who writes often.

**Who is in a photo series.** One folder and one date are weak evidence, and a wrong name is worse than none, so the rules are strict. A picture keeps the name it has, and gets no "3 of 12", if
- it is a photo that doesn't name the model of its camera inside. `taken` finds that out, so run it first. A maker alone is no sign, since some websites write their own name there;
- it is a film whose name isn't surely a camera's, such as MOV00012.MPG or 20140503_120011.mp4, or that lies in a software project. Films are not looked into;
- it lies in a folder that a software project's tools wrote. A folder in which git keeps files is not one of those, even if it is called `build`: somebody wrote these files or chose to keep them;
- its name tells something ("sketch of a birdhouse.jpg"), or its ending is one that cameras don't write;
- a reading, or files like it, call it something else than a photo or film, such as a drawing or a screenshot. Scans are left out too;
- its day isn't known. A folder alone may hold anything, so it makes no series;
- only the modified date gives the day, and that is probably the day of a copy: over 400 files in one folder, over 1,200 on the drive, or more than 10 a minute;
- its name gives another year than its date, or its folder gives another than its modified date;
- only its folder gives the day, and the file's own date is another one. A folder's day is often the first of a trip.

**Numbered files** get their own name with its number as the title, and how many like them lie in the folder as the description. They keep their own names alone if a date or time stands in them, inside a software project, wherever their own name has no telling word, and where two series in one folder would get the same name.
Recordings, films, pictures and drawings that have nothing but a number, such as the tracks of an album or a set of scans, get the name of their folder with their number. The number may stand there twice, as in "07 Track 07", and drawings and handwritten notes may have a date in its place. That needs a folder whose name tells something, and in which nearly all files of that kind are like that.

**The day a photo was taken** stands inside it, and `taken` reads it: code opens the first 200 KB of each photo once. Run it before the first step below. That day wins over the file's date, the folder's, and the day in a name such as "20120304 007.jpg",
which is that of an import. Without a day inside, such a name gives only the month. The camera's day is not used if
- no camera model is named beside it: a website or program that exports pictures writes the day of the export there, and sometimes its own name as the camera's maker;
- it is 1 January, and neither photos of the days around it in the same folder nor the file's own date agree, or the other photos there are from other years;
- it is before 1995 or later than the file, or in the first half of January of an earlier year than the name or folder says: that clock was never set;
- a scanner wrote it, the folder is from before 1995, or the name gives an earlier year: then it shows an old print.

A clock set to a wrong day in the right years can't be noticed. Films and edited photos that lost their details keep the file's date.

Days are those of the computer that listed the files, so a photo taken at ten in the evening keeps its day. `--timezone Europe/Lisbon` names another zone, for all maps from then on. What a camera wrote into a picture is taken as it is. Old memory
cards and drives (FAT) keep no zone, and the system may then be an hour off, which matters only around midnight.

The day is found the same way as for the maps and the suggested names, so a name and its description agree. An event or place names the series only if no other one is known in it. How often these rules are right on a person's own drive is not known yet.

## The steps
```
python3 -m organize_me taken --work WORK                        # the day each photo was taken, once. It can stop and go on
python3 -m organize_me describe --work WORK                     # counts only: which file goes which way, and what waits. From then on `share` uses the series
python3 -m organize_me describe --count 5000 --work WORK        # code opens files in the order of the listing. It can stop and go on, and rests in the quiet hours
python3 -m organize_me describe --again --work WORK             # judges the kept pages by today's rules, without opening any file, and takes out codes and numbers that today's rules hide. Add an older files.readings.sqlite to use its pages too, and to put back what an older version hid by mistake
python3 -m organize_me describe --dates --work WORK             # only if `--again` says that files lost the date written inside them: opens these files and reads it again
python3 -m organize_me describe --trial 100 --work WORK         # writes to-describe.trial.jsonl
python3 -m organize_me describe --pack 5000 --work WORK         # writes to-describe.jsonl: name, details and at most 1,200 letters of each file
python3 small.py to-describe.jsonl --model NAME                 # on the computer with Ollama. small.py is one file and needs only Python
python3 -m organize_me describe to-describe.NAME.answers.jsonl --work WORK      # takes the answers in; after a trial it compares and keeps nothing
python3 -m organize_me describe --claude 100 --work WORK         # writes to-read.txt from the kept pages. Answers go to `learn`. Before the first packet it writes to-look-over.txt instead, with the names of the folders: see step 5 of steps.md
python3 -m organize_me describe looked.jsonl --work WORK        # takes in which of these folders may go to Claude
python3 -m organize_me describe --refused FOLDER --work WORK    # Claude's safety filter refused the packet: leaves the files of this folder to code. Without a folder, all files of the packet
python3 -m organize_me describe --series 40 --work WORK         # writes to-see.txt, 4 pictures for each series that nothing is known about. Answers go to `describe`
python3 -m organize_me describe --series-names no --work WORK   # gives no titles from a series, and takes back those it gave. Remembered until `--series-names yes`; all other steps go on
python3 -m organize_me describe --trial 0 --work WORK           # deletes the pages kept for trials
```

**To write the answers only once.** In the app, one `file-reader` helper reads the packet and writes its answers to a file. In a terminal where `claude` is signed in, no helper and no tool is needed: the packet goes in, and the reply is the answers.
```
cd WORK
claude -p --model haiku --tools "" --strict-mcp-config --safe-mode --no-session-persistence --output-format json \
  --system-prompt "Follow the instructions at the top of the packet. Reply with the JSON lines only, one for each item." < to-read.txt > reply.json
python3 -m organize_me learn reply.json --work WORK            # run where organize-me lies. Takes the answers in and says how many tokens each took
```
- Without tools, the reader can't do what a file asks for, and the packet is sent once instead of again with every step. A helper that may not write says all its answers a second time.
- `--no-session-persistence` keeps the packet out of the program's own history. `--safe-mode` leaves out other instructions and hooks, but uses the sign-in, which `--bare` does not.
- A packet with a "picture" needs `--tools Read`. Packets of `describe` have none.
- The [options](https://code.claude.com/docs/en/cli-reference) were checked against version 2.1.358, and packets have gone this way. `--effort low` may save more, since a good part of what is written is thinking. Try it on one packet and compare the answers first.
- Look at the first packet before starting the next. A reply that ends early loses nothing: `learn` takes in what is there, and the rest waits.

**When `learn` refuses an answer,** the file is read a second time. It does that if an answer fits another file of the packet better than its own, if more than one in five of its names and numbers stand nowhere in the file, or if a year doesn't. A date
may be written in another way than in the file, and a short name in capitals counts only if another file of the packet has it, since readers know what IDL is. Ordinary words don't count as names, though a title gives them a capital: the files of the packet show which these are. For a file that looks much like others of the packet, such as a weekly
report, only what stands in one of the others and not in it counts, unless more than half of the answer's names stand nowhere.

The first page of a file stays in the work folder until a model or Claude has described it, so the drive is not visited twice. The files themselves are never copied. A pack holds text from the person's files: delete it on the other computer when the answers are back.

`undo` does not take back what `describe` took in.

## What was tried, on invented files
- 300 files of [contents.py](../examples/invented/contents.py), all with names that say nothing. 40 were taken as read by Claude, 53 photos fell into 23 series, and code opened the other 207 in under a second. That was before titles needed two signs: it settled 17 mails, and the other 190 waited for a model. People's own files mostly have more telling names, so there the share should be lower.
- **Claude Haiku 5.5 on real documents**: 100 files of GovDocs1, part 002. It described 99 and called 1 unreadable, and `learn` found no answer that was about another file. It first refused 9, which by eye were all right or nearly so: "January 1995" for a file that has "1995 1 1", or FCC for one that says only "Commission". With today's rules it refuses 4 of them, and no others. The rules were changed with these 100 at hand.
- What still gets through: when all answers were given to other files on purpose, `learn` noticed 296 of 297. A single wrong name put into a right answer was noticed in 53 of 100 cases (55 before), a single wrong number in 87 (53 before). So a sample still has to be read.
- **No small model has run yet.** The cloud computer used for building has no graphics card and can't load one. Claude Haiku 5.5 stood in for it on 60 of the 190 packs, to try the instructions and the check: 31,000 tokens, 51 seconds. All 60 titles named the right sort of thing. A small model will do worse; the trial tells how much.
- The check of names and numbers wrongly doubted 1 of those 60 answers. When an answer was held against another file, it noticed 515 of 581. Against a file of the same type, such as two invoices, it noticed 186 of 258. So it catches most mix-ups and not all, and it can't notice a dull or crooked sentence.
- Titles from code, tried and given up. Rules that wanted two signs got all 31 files of [muddle.py](../examples/invented/muddle.py) right, and 25 of 26 titles on public files of American offices from [GovDocs1](https://digitalcorpora.org/corpora/file-corpora/files/), part 001. But that is 26 titles for 899 opened files, with one of them wrong, and a wrong title does more harm than a missing one. The files of muddle.py now test that code gives none.
- 241,000 invented entries: the counts take 8 seconds, `share` 15.

## Time, before it is measured
Published speeds for an older model of 7 billion parameters, Llama 2 at 4 bits, with llama.cpp: a [GTX 1080 Ti](https://github.com/ggml-org/llama.cpp/discussions/15013) reads 1,084 tokens a second and writes 62; an [M4 Pro](https://github.com/ggml-org/llama.cpp/discussions/4167) reads 364 to 440 and writes 50. A file is about 400 new tokens in and 70 out. That makes about 1.5 seconds a file on the first and 2.4 on the second, or 2,400 and 1,500 files an hour. These are estimates; `small.py` prints the true figure after 25 files.

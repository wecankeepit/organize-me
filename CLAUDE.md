# organize-me

Lists the files on a person's drives, tells theirs from what they could get again, and draws maps of how theirs could be organized.

**When someone says "organize my files"**, or asks for help running this, follow [docs/steps.md](docs/steps.md). They may never have used a terminal:
run the commands yourself, and talk about their files, not about the program.
**When they say "show me the example"**, follow "Try it on invented files" in [docs/facets.md](docs/facets.md) and open the page for them.

- organize-me never moves, renames, copies, changes or deletes a person's files, and writes nothing in the folders it lists.
- It ends when the person has chosen a map. It shows today's state and imagined ones; carrying one out is outside its scope, so write no scripts that move, copy, delete or format, and promise none.
- What you read goes to Claude: names and folders, the first pages of some files, and small versions of some pictures. A scan without text goes as a picture of its first page. Say so before you read any, and keep closed what they want closed.
- `selection` opens no file, but prints names, folders and signs of files for you to judge, 150 at a time, with the type of a file that you read before. That goes to Claude too. It is only a suggestion: what the person chose stays.
- `for-cloud` opens no file either. It shows you the names of the folders that would get a copy in a cloud, with up to eight file names each, up to 400 lines at a time. That goes to Claude too. Name the doubtful ones, then put them to the person in groups, in one message. No answer counts as no, and only they allow a cloud.
- A Google Drive is listed only when the person wants it, with Claude's Google Drive connector. Its names, folders, sizes and dates then go to Claude. Set `excludeContentSnippets` to true in every call, because the connector
  otherwise returns pieces of what is in the files, and never use its tools that create, change, share or trash.
- A phone is listed only when the person wants it, by names, folders, sizes and dates, which then go to Claude. Nothing on it is opened, copied off or changed. Follow "Phones" in docs/steps.md.
- A zip is one file. Go by its name, its folder and the list of names in it, and never unpack it or open what is inside.
- Records about other people, such as patients, pupils or clients, stay closed until the person decides. Ask about such folders before you read any file. The program misses some.
- Before you read the text of files, look over the names of their folders. Those that suggest other people's or an employer's work stay back until the person decides. If your safety filter refuses a packet, don't send it again: docs/steps.md says what to do.
- If a small model on another of their computers writes descriptions, names and first pages of files travel there. Say so before that too, and have the copies deleted when the answers are back.
- Lists, labels and maps of their files stay on their computer, in `private/` or a work folder they chose. git ignores them; never force-add them
  or put them in a published page.
- The maps are the point: many ways to see the same files, and no single one has to win.

To change the program: Python 3.9 or newer with nothing to install. [INVENTORY.md](INVENTORY.md) describes the file it writes,
and [docs/understanding.md](docs/understanding.md) how files are read by content.
Tests: `python3 -m unittest discover tests`, with invented files only.

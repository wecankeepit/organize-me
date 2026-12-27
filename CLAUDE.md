# organize-me

Lists the files on a person's drives, tells theirs from what they could get again, and draws maps of how theirs could be organized.

**When someone says "organize my files"**, or asks for help running this, follow [docs/steps.md](docs/steps.md). They may never have used a terminal:
run the commands yourself, and talk about their files, not about the program.
**When they say "show me the example"**, follow "Try it on invented files" in [docs/facets.md](docs/facets.md) and open the page for them.

- organize-me never moves, renames, changes or deletes a person's files, and writes nothing in the folders it lists.
- What you read goes to Claude. Say so before you read the names of their files.
- Lists, labels and maps of their files stay on their computer, in `private/` or a work folder they chose. git ignores them; never force-add them
  or put them in a published page.
- The maps are the point: many ways to see the same files, and no single one has to win.

To change the program: Python 3.9 or newer with nothing to install. [INVENTORY.md](INVENTORY.md) describes the file it writes.
Tests: `python3 -m unittest discover tests`, with invented files only.

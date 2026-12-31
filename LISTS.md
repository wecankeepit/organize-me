# A plain list

What anything that can list files writes, so that its files get on the maps: a program or a source of your own. It says only what a folder says about its files.
Which files are keys, photos or parts of an app is worked out when the list is taken in (`organize_me/listed.py`), so every source goes by the same rules. No AI is needed to make a list, and none is named in it.

It is a zip named `list-of-NAME.zip` that holds one file, `files.jsonl`: UTF-8, one JSON object on each line. `join` takes it in. A Python program can also give the lines to `listed.build(path, lines)`.

```
{"format": "organize-me list", "version": 1, "by": "my lister 1.0", "id": "9f2c", "computer": "Ada's laptop", "host": "ada", "system": "darwin", "made": 1735500000, "jumps": [[0, 3600]], "machine": {"cpus": [{"name": "Apple M2", "cores": [{"count": 4}, {"count": 4}]}], "gpus": [{"name": "Apple M2", "cores": 10}]}}
{"source": 1, "path": "/", "name": "Macintosh HD", "kind": "drive", "disk": "6A1B", "room": {"pool": "77C0", "fs": "apfs", "total": 494384795648, "free": 91000000000, "block": 4096}}
{"dir": 1, "in": 0, "name": "", "source": 1}
{"dir": 2, "in": 1, "name": "Photos", "source": 1, "modified": 1600000000.5}
{"file": "beach.jpg", "in": 2, "size": 5000, "modified": 1600000000.5, "created": 1600000000.5}
{"dir": 3, "in": 1, "name": "Private", "source": 1}
{"failed": 3, "why": "permission denied"}
{"end": true, "files": 1}
```

| Line | What it holds |
|---|---|
| first | `id` is the same in every list of one computer and in no other, so that a newer list takes the place of the older one. `made` is the time, `jumps` how far the computer's clock was from UTC and since when. `also` may name cloud drives that the person wants on the maps, whose own lists come another way: `["Google Drive"]`. `machine` may name the processors and graphics, for the line that sums up what a person owns: for a processor the number of its real cores of each kind, fastest first, with the clock `hz` that all of them can hold; for graphics the `cores`, or the shading `units` and `hz`, where the system tells them. What is odd or missing there is passed over. |
| `source` | A drive or another place that is listed from its top. Its number is used in the lines below. `path` is its address there, or give an `id` when the address can change. `disk` is what the disk says of itself: the same text means the same disk, so a copy there is no backup. `room` has the size, free space and block size in bytes; the same `pool` on one disk means that free space is shared. Leave out `disk` and `room` when they aren't known. |
| `dir` | A folder with a number of its own. `in` is the folder around it, and 0 for the top of a source, whose name is empty. A folder comes before what lies in it. For one that wasn't gone into: `"state": "skipped"` and `why`: `other drive`, `again` (listed under another name), `cloud` (only in the cloud) or words of your own. |
| `file` | A file in the folder `in`. When it is so: `"cloud": 1` for a placeholder whose contents are elsewhere, `"link": 1`, `"special": 1` for a pipe or the like, and `hard`, a text that all names of one file share. |
| `failed` | The number of a folder that could not be read to the end, and `why`. |
| `end` | The last line, with the number of `file` lines. A list without it is not whole and is refused. |

Times are seconds since 1970, UTC. Sizes are bytes. What isn't known is left out. A byte of a name that is no valid text is written as `\xNN`.

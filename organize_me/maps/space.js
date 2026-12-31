/**
 * Whole drives on the map of today's folders. A drive is drawn as large as it is: around its folders lie its free space and what else takes room.
 * space.py measured the drives. `Space.wrap` puts them around the groups of the engine and touches no page.
 */
const Space = (() => {
  const PARTS = {
    free: "Free space",
    won: "Room won by the new format",
    rest: "Smaller files, too many to draw",
    other: "In use, but not listed here",
    lost: "Lost to whole blocks",
    hidden: "Downloadable files, hidden",
    unclear: "In use or free, not known which",
  };

  /** For every value of the facet "where", the number of its drive, or -1. */
  function onDrive(where, drives) {
    const of = new Map(drives.flatMap((d, k) => d.roots.map((r) => [r, k])));
    const out = new Int32Array(where.names.length).fill(-1);
    for (let v = 1; v < out.length; v++) out[v] = where.parent[v] ? out[where.parent[v]] : (of.get(where.names[v]) ?? -1);
    return out;
  }

  /** The zoom step that keeps the files of one drive and shows nothing else of it. */
  function stepOf(where, on, k) {
    const mine = [];
    const others = [];
    for (let v = 1; v < on.length; v++) if (!where.parent[v]) (on[v] === k ? mine : others).push(v);
    return mine.length === 1 ? { f: "where", v: mine[0] } : { f: "where", d: 1, not: others };
  }

  /**
   * The groups of `root` inside their drives, each with its other parts. `keep` has the files that are drawn, and `sizes` the bytes of all listed files of each drive, so that those left out of the map
   * keep their room. `fold` folds the groups of one drive. Values are bytes.
   */
  function wrap(data, root, keep, drives, sizes, fold = (g) => g) {
    const where = data.facet.where;
    const on = onDrive(where, drives);
    const inside = drives.map(() => []);
    // When all files lie in one folder, the groups are not folders, and they all belong to its drive.
    const only = on[where.code[keep.indexOf(1)]];
    for (const k of root.kids) inside[Math.max(0, k.row != null ? on[where.code[k.row]] : k.f === "where" && k.v ? on[k.v] : only)].push(k);
    const kids = [];
    drives.forEach((d, k) => {
      const some = inside[k];
      if (!some.length && !(d.total && sizes[k])) return;
      const sum = (key) => some.reduce((a, g) => a + g[key], 0);
      const node = { id: -1e9 - k * 10, drive: d, f: null, v: 0, step: stepOf(where, on, k), files: sum("files"), bytes: sum("bytes"), value: sum("value"), from: Infinity, to: -Infinity, kids: some };
      for (const g of some) {
        node.from = Math.min(node.from, g.from);
        node.to = Math.max(node.to, g.to);
      }
      // Of files without folders, only the largest are boxes. The others are there all the same.
      const rest = some[0]?.row != null && k === only ? Math.max(0, root.bytes - node.bytes) : 0;
      if (rest) Object.assign(node, { files: root.files, bytes: root.bytes });
      let box = fold(node);
      // Where the drive was listed from its top, that folder is the drive itself, so its box would be there twice.
      if (d.top && box.kids.length === 1 && box.kids[0].kids.length && box.kids[0].f === "where" && !where.parent[box.kids[0].v]) box = { ...box, kids: box.kids[0].kids };
      if (d.total) {
        const parts = { free: d.free ?? 0, unclear: d.unclear ?? 0, won: d.won ?? 0, rest, other: d.other, lost: d.lost, hidden: Math.max(0, sizes[k] - node.bytes) };
        Object.entries(parts).forEach(([part, bytes], i) => {
          if (bytes > 0) box.kids.push({ id: node.id - 1 - i, part, of: d, f: null, v: 0, files: 0, bytes, value: bytes, from: Infinity, to: -Infinity, kids: [] });
        });
        box.kids.sort((a, b) => b.value - a.value);
        box.value = box.kids.reduce((a, g) => a + g.value, 0);
      }
      kids.push(box);
    });
    kids.sort((a, b) => b.value - a.value);
    return { ...root, value: kids.reduce((a, g) => a + g.value, 0), kids };
  }

  /** Colours go by the outermost folder, so in the placed boxes a drive doesn't count as a level. */
  function skipDrives(placed) {
    let top = null;
    return placed.map((b) => {
      if (!b.top.drive || b.depth === 1) return b;
      if (b.depth === 2) top = b.g;
      return { ...b, top, depth: b.depth - 1 };
    });
  }

  /**
   * The room on all drives whose free part is known, as the sum of the numbers that the page shows for each.
   * It shows a cloud drive's room with 1,024 GB to a TB and that of others with 1,000, so 2 TB of either count as 2 TB here.
   */
  function together(drives) {
    const shown = (n, d) => {
      let i = 0;
      while (d.cloud && n >= 1024 && i < 4) {
        n /= 1024;
        i++;
      }
      return n * 1000 ** i;
    };
    const known = drives.filter((d) => d.free != null);
    return { free: known.reduce((a, d) => a + shown(d.free, d), 0), total: known.reduce((a, d) => a + shown(d.total, d), 0) };
  }

  /** What to say about one part of a drive. */
  function says(part, d, bytes) {
    if (part === "free") return "Nothing is stored here.";
    if (part === "rest") return "Only the largest files have a box of their own here.";
    if (part === "won") return "This much more would be free after formatting, because files would no longer fill such large blocks.";
    if (part === "other" && d.cloud) return "This much of the plan is in use, but not by the files on these maps. It can be mail, photos, the trash, backups of phones, and what others keep there who share the plan.";
    if (part === "unclear") return "How much of the plan is in use in all isn’t known here. Mail, photos, the trash and people who share the plan can take a part of this. Tell Claude how much the storage page of your cloud drive says is used.";
    if (part === "other") return "This much of the drive is in use, but not by the files on these maps: files in folders that weren’t listed, the system, and the drive’s own tables.";
    if (part === "lost") return `This drive gives out room in blocks of ${bytes(d.block)}. A file always takes up whole blocks, even a tiny one, so the files take more room than their sizes add up to. This was worked out from the sizes, so it is about right.`;
    return "Listed files that you could download again. The switch above the maps hides them, but they still take up this room.";
  }

  return { PARTS, onDrive, wrap, skipDrives, together, says };
})();
if (typeof module !== "undefined") module.exports = Space;

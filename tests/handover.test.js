const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../organize_me/maps/engine.js");
const H = require("../organize_me/maps/handover.js");
const zlib = require("node:zlib");

/** Invented files as [name, folder, person, size, set of copies, whose, in a library]. */
function make(rows) {
  const facet = (id, texts) => {
    const names = [""];
    const parent = [0];
    const at = new Map([["", 0]]);
    const code = Uint32Array.from(texts, function add(text) {
      if (!at.has(text)) {
        const cut = text.lastIndexOf("/");
        const p = cut < 0 ? 0 : add(text.slice(0, cut));
        at.set(text, names.push(text.slice(cut + 1)) - 1);
        parent.push(p);
      }
      return at.get(text);
    });
    return E.prepareFacet({ id, label: id, names, parent, code });
  };
  const seen = new Set();
  return {
    n: rows.length,
    names: rows.map((r) => r[0]),
    size: Float64Array.from(rows, (r) => r[3] ?? 1),
    day: new Int32Array(rows.length),
    whose: Uint8Array.from(rows, (r) => r[5] ?? 0),
    bundled: Uint8Array.from(rows, (r) => r[6] ?? 0),
    copies: new Uint16Array(rows.length).fill(1),
    sets: Uint32Array.from(rows, (r) => r[4] ?? 0),
    rank: Uint16Array.from(rows, (r) => (r[4] && seen.has(r[4]) ? 1 : (seen.add(r[4]), 0))),
    once: true,
    facet: { person: facet("person", rows.map((r) => r[2])), where: facet("where", rows.map((r) => r[1])) },
  };
}
function chosen(data, path, more = {}) {
  const own = data.whose.map((w) => (w === 2 ? 0 : 1));
  const label = (g) => (g.v ? data.facet[g.f].names[g.v] : `No ${g.f} found`);
  return H.plan(data, path, E.copiesOnce(data, own, path), own, { label, nameOf: (i) => data.names[i], ...more });
}
const folderOf = (p, i) => (p.to[i] < 0 ? null : p.shelves[p.to[i]].path);
const ctx = (data) => ({
  today: (i) => data.names[i], nameOf: (i) => data.names[i], on: () => "Disk", folder: (v) => `/${E.valuePath(data.facet.where, v).join("/")}`,
  knownBy: () => "compared", why: (i) => (data.whose[i] === 2 ? "It is generally downloadable." : "This map has no place for it."), note: () => "",
});
const written = (data, p) => {
  const out = {};
  for (const { name, text } of H.lists(data, p, ctx(data))) out[name] = (out[name] ?? "") + text;
  return out;
};

test("each file is where its box is, and no two files get one name", () => {
  const data = make([
    ["a.jpg", "D/x", "Family/Maya"],
    ["A.JPG", "D/y", "Family/Maya"],
    ["a (2).jpg", "D/z", "Family/Maya"],
    ["maya", "D/x", "Family"],
    ["b.jpg", "D/x", "Work"],
    ["c.jpg", "D/x", ""],
  ]);
  const p = chosen(data, [{ f: "person", d: 2 }]);
  assert.deepEqual([0, 1, 2, 3, 4, 5].map((i) => folderOf(p, i)), ["Family/Maya", "Family/Maya", "Family/Maya", "Family", "Work", "No person found"]);
  assert.deepEqual([...p.renamed], [[3, "maya (2)"], [1, "A (3).JPG"]], "a file can't have the name of a folder beside it either");
});

test("the map's folders can exist on every system", () => {
  assert.equal(H.folderName("Trip: Oslo/Bergen?"), "Trip, Oslo-Bergen");
  assert.equal(H.folderName("con"), "con_");
  assert.equal(H.folderName("..."), "Without a name");
  const data = make([["a", "D/x", "Maya"], ["a", "D/y", "maya"], ["b", "D/z", "Ivo"]]);
  const p = chosen(data, [{ f: "person", d: 1 }]);
  assert.equal(p.to[0], p.to[1], "two boxes that differ only in capitals are one folder on most computers");
  assert.equal(p.renamed.get(1), "a (2)");
});

test("further copies stay undecided, and what the map doesn't show stays", () => {
  const data = make([["a", "D/x", "Maya", 5, 1], ["a", "D/backup", "Maya", 5, 1], ["app.exe", "D/x", "Ivo", 9, 0, 2], ["id_rsa", "D/keys", "Maya", 1], ["b", "D/x", "Ivo", 2]]);
  const p = chosen(data, [{ f: "person", d: 1 }], { closed: [0, 0, 0, 1, 0] });
  assert.deepEqual([...p.what], [H.PLACED, H.COPY, H.STAYS, H.CLOSED, H.PLACED]);
  const c = H.count(data, p, ctx(data));
  assert.deepEqual([c.placed, c.placedBytes, c.copies, c.stays, c.closed], [2, 7, 1, 1, 1]);
  const lists = written(data, p);
  assert.deepEqual(Object.keys(lists), ["changes.csv", "not-decided.csv", "stays.csv"]);
  assert.match(lists["changes.csv"], /\r\n1,file,Disk,\/D\/x,a,,Maya,a,5,c1,compared,\r\n/);
  assert.match(lists["not-decided.csv"], /\r\n2,another copy,Disk,\/D\/backup,a,,,,5,c1,/);
  assert.ok(!Object.values(lists).join("").includes("id_rsa"), "keys are not named");
});

test("a folder that belongs together is one row, and stays open when the map spreads it", () => {
  const rows = [["index.html", "D/site", "Ivo", 3], ["logo.png", "D/site/img", "Ivo", 4], ["lib.js", "D/site/node_modules", "", 50, 0, 2], ["x", "D/other", "Maya", 1]];
  const whole = make(rows);
  const site = E.findValue(whole.facet.where, ["D", "site"]);
  const p = chosen(whole, [{ f: "person", d: 1 }], { tops: [site] });
  assert.deepEqual([...p.what], [H.PART, H.PART, H.PART, H.PLACED]);
  assert.deepEqual(p.items.map((x) => [x.then, x.files, x.bytes, x.spread, p.shelves[x.to].path]), [["site", 3, 57, 1, "Ivo"]]);
  assert.match(written(whole, p)["changes.csv"], /\r\nw\d+,whole folder,Disk,\/D,site,,Ivo,site,57,/);
  const spread = make([rows[0], ["logo.png", "D/site/img", "Maya", 4], rows[2], rows[3]]);
  const q = chosen(spread, [{ f: "person", d: 1 }], { tops: [site] });
  assert.equal(q.items[0].spread, 2);
  assert.match(written(spread, q)["not-decided.csv"], /2 different folders/);
  const library = make([["1.jpg", "D/My.photoslibrary", "Ivo", 3, 0, 0, 1], ["1.jpg", "D/My.photoslibrary", "Ivo", 3, 0, 0, 1], rows[3]]);
  assert.equal(chosen(library, [{ f: "person", d: 1 }]).items[0].files, 2);
});

test("a map that adds copies moves nothing", () => {
  const data = make([["a", "D/x", "", 5], ["a", "D/y", "", 6], ["1.jpg", "D/My.photoslibrary", "", 7, 0, 0, 1], ["2.jpg", "D/My.photoslibrary", "", 8, 0, 0, 1], ["key", "D/x", "", 1]]);
  const names = ["", "Originals", "Disk", "Backup", "Spare", "Not there yet", "x", "My.photoslibrary", "Curated selection", "Cloud", "Picked"];
  const parents = [0, 0, 1, 0, 3, 4, 5, 5, 0, 8, 9];
  const rows = { n: 6, files: [0, 0, 2, 0, 1, 4], spots: [2, 6, 7, 10, 10, 6], states: [0, 2, 2, 2, 2, 2] };
  const p = H.planCopies(data, rows, { names, parents, planned: 2, waiting: "Not there yet", nameOf: (i) => data.names[i], closed: [0, 0, 0, 0, 1] });
  assert.deepEqual([...p.what], [0, 0, 0, 0, H.CLOSED]);
  const text = written(data, p)["changes.csv"].split("\r\n").slice(1, -1);
  assert.equal(text.length, 4);
  assert.match(text[0], /^w\d+,whole folder,Disk,\/D,My\.photoslibrary,Spare,Backup,My\.photoslibrary,15,,,The whole folder\. 1 of its 2 files/);
  assert.match(text[1], /^1,new copy,Disk,\/D\/x,a,Spare,Backup\/x,a,5,/);
  assert.match(text[2], /,Cloud,Curated selection\/Picked,a,5,/);
  assert.match(text[3], /,Cloud,Curated selection\/Picked,a \(2\),6,/);
  assert.equal(H.count(data, p, ctx(data)).extra, 5);
});

test("a kind of storage is a place, with today's folders in it", () => {
  const data = make([["a", "D/x", "Fast"], ["b", "D/y", "Slow"], ["c", "D/y", "Fast"]]);
  const where = data.facet.where;
  const p = chosen(data, [{ f: "person", d: 1 }], { outer: { to: (g) => data.facet.person.names[g.v], now: (i) => i === 1, folders: (v) => E.valuePath(where, v) } });
  assert.deepEqual([...p.what], [H.PLACED, H.STAYS, H.PLACED]);
  assert.equal(p.there[1], 1);
  assert.deepEqual([p.shelves[p.to[2]].on, p.shelves[p.to[2]].path], ["Fast", "D/y"]);
});

test("a folder that belongs together goes to another kind of storage whole, or not at all", () => {
  const data = make([["a", "D/x/app", "Fast"], ["b", "D/x/app/src", "Fast"], ["c", "D/x/app/src", "Fast"], ["d", "D/set", "Fast"], ["e", "D/set", "Fast"], ["f", "D/set", "Slow"]]);
  const where = data.facet.where;
  const at = (name) => where.names.indexOf(name);
  const outer = { to: (g) => data.facet.person.names[g.v], now: (i) => i === 2 || i > 3, folders: (v) => E.valuePath(where, v) };
  const p = chosen(data, [{ f: "person", d: 1 }], { outer, tops: [at("app"), at("set")] });
  assert.deepEqual([...p.what], [H.PART, H.PART, H.PART, H.STAYS, H.STAYS, H.STAYS]);
  assert.equal(p.there[3], 2);
  assert.equal(p.items.length, 1);
  assert.deepEqual([p.items[0].then, p.items[0].spread, p.shelves[p.items[0].to].on, p.shelves[p.items[0].to].path], ["app", 1, "Fast", "D/x"]);
  assert.match(written(data, p)["changes.csv"], /whole folder,Disk,\/D\/x,app,Fast,D\/x,app,3,/);
});

test("a map that changes drives leaves every file where it is", () => {
  const data = make([["a", "D/x", "Fast"], ["b", "D/y", "Slow", 1, 4], ["b", "D/z", "Slow", 1, 4]]);
  const p = chosen(data, [{ f: "where", d: 2 }], { still: true });
  assert.equal(p.kind, "drives");
  assert.deepEqual([...p.what], [H.STAYS, H.STAYS, H.STAYS]);
  assert.deepEqual(Object.keys(written(data, p)), ["stays.csv"]);
});

test("names with commas, quotes and line breaks come back as they were", () => {
  const data = make([['a, "b"\nc.txt', "D/x", "Maya"], ["=1+1", "D/x", "Ivo"]]);
  const text = written(data, chosen(data, [{ f: "person", d: 1 }]))["changes.csv"];
  assert.ok(text.includes('"a, ""b""\nc.txt"'));
  assert.equal(H.quoted("a`b\n# c"), "`a'b'# c`", "a name can't end the summary's own formatting");
});

test("the ZIP file holds what went in", async () => {
  const pieces = [["a.csv", "é1\r\n"], ["a.csv", "2".repeat(100000)], [H.START, "# hello"]].map(([name, text]) => ({ name, text }));
  const all = Buffer.concat((await H.zip(pieces, new Date(2026, 0, 2))).map((x) => Buffer.from(x)));
  const found = {};
  for (let at = 0; all.readUInt32LE(at) === 0x04034b50; ) {
    const [crc, packed, size, name] = [all.readUInt32LE(at + 14), all.readUInt32LE(at + 18), all.readUInt32LE(at + 22), all.readUInt16LE(at + 26)];
    const from = at + 30 + name;
    const bytes = zlib.inflateRawSync(all.subarray(from, from + packed));
    assert.equal(bytes.length, size);
    assert.equal(zlib.crc32?.(bytes) ?? crc, crc);
    found[all.toString("utf8", at + 30, from)] = bytes.toString("utf8");
    at = from + packed;
  }
  assert.deepEqual(found, { "a.csv": `é1\r\n${"2".repeat(100000)}`, [H.START]: "# hello" });
  assert.equal(all.readUInt16LE(all.length - 12), 2);
});

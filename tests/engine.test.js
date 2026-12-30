const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../organize_me/maps/engine.js");

/** Files as [person, folder, size, whose, copies]; values are paths with "/", and "" is not sorted. */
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
  return {
    n: rows.length,
    size: Float64Array.from(rows, (r) => r[2]),
    day: Int32Array.from(rows, (_, i) => i),
    whose: Uint8Array.from(rows, (r) => r[3] ?? 0),
    copies: Uint16Array.from(rows, (r) => r[4] ?? 1),
    facet: { person: facet("person", rows.map((r) => r[0])), where: facet("where", rows.map((r) => r[1])) },
  };
}
const data = make([
  ["Family/Maya", "D/pics/a", 10],
  ["Family/Maya", "D/pics/b", 20, 1],
  ["Family", "D/pics/b", 5],
  ["Work", "D/docs", 40, 0, 4],
  ["", "D", 25, 2],
]);
const name = (g) => (g.v ? data.facet[g.f].names[g.v] : "none") + (g.only ? "!" : "");
const tree = (g) => (g.kids.length ? g.kids.map((k) => [name(k), k.value, ...(k.kids.length ? [tree(k)] : [])]) : []);

test("files are grouped by one facet, then by the next", () => {
  assert.deepEqual(tree(E.group(data, [{ f: "person", d: 1 }], "size")), [["Work", 40], ["Family", 35], ["none", 25]]);
  assert.deepEqual(tree(E.group(data, [{ f: "person", d: 1 }, { f: "where", d: 1 }], "files")), [
    ["Family", 3, [["pics", 3]]],
    ["none", 1, [["D!", 1]]],
    ["Work", 1, [["docs", 1]]],
  ]);
});

test("a group's own files are a group beside the ones inside it", () => {
  assert.deepEqual(tree(E.group(data, [{ f: "person", d: 2 }], "size"))[1], ["Family", 35, [["Maya", 30], ["Family!", 5]]]);
});

test("a group's own files stay apart when another facet follows", () => {
  const family = tree(E.group(data, [{ f: "person", d: 2 }, { f: "where", d: 2 }], "files"))[0];
  assert.deepEqual(family, ["Family", 3, [["Maya", 2, [["pics", 2, [["a", 1], ["b", 1]]]]], ["Family!", 1, [["pics", 1, [["b", 1]]]]]]]);
});

test("every measure adds up, whatever the path", () => {
  for (const measure of E.MEASURES) {
    const whole = E.group(data, [], measure);
    for (const path of [[{ f: "person", d: 2 }], [{ f: "where", d: 3 }, { f: "person", d: 1 }]]) {
      const check = (g) => {
        if (!g.kids.length) return;
        for (const k of ["files", "bytes", "value"]) assert.ok(Math.abs(g[k] - g.kids.reduce((a, x) => a + x[k], 0)) < 1e-9);
        g.kids.forEach(check);
      };
      const root = E.group(data, path, measure);
      check(root);
      assert.ok(Math.abs(root.value - whole.value) < 1e-9);
    }
  }
  assert.equal(E.group(data, [], "keep").value, 1 + 0.5 + 1 + 0.25 + 0);
});

test("looking inside any box shows exactly its files", () => {
  const path = [{ f: "person", d: 2 }, { f: "where", d: 2 }];
  const visit = (g, steps) => {
    for (const k of g.kids) {
      const inside = [...steps, E.stepFor(k)];
      const keep = E.rowsInside(data, inside);
      assert.equal(keep.reduce((a, b) => a + b, 0), k.files, JSON.stringify(inside));
      visit(k, inside);
    }
  };
  visit(E.group(data, path, "size"), []);
  for (const measure of ["size", "files"]) for (const most of [2, 3]) visit(E.fold(E.group(data, path, measure), most, 0), []);
});

test("small groups fold into one that says how many it holds", () => {
  const many = make(Array.from({ length: 60 }, (_, i) => [`p${i}`, "D", 60 - i]));
  const root = E.fold(E.group(many, [{ f: "person", d: 1 }], "size"), 10, 0);
  assert.equal(root.kids.length, 10);
  assert.equal(root.kids[9].more.length, 51);
  assert.equal(root.kids.reduce((a, k) => a + k.files, 0), 60);
});

test("hundreds of equal groups still show the first ones", () => {
  const many = make(Array.from({ length: 600 }, (_, i) => [`p${i}`, `D${i}`, 5]));
  const root = E.fold(E.group(many, [{ f: "person", d: 1 }], "size"));
  assert.equal(root.kids.length, 9);
  assert.equal(E.rowsInside(many, [E.stepFor(root.kids[8])]).reduce((a, b) => a + b, 0), 592);
  assert.ok(E.foldersOf(many, null).every((x) => x.v > 0));
});

test("the folders of some files are few and exact", () => {
  const list = E.foldersOf(data, null, 3).map((x) => [E.valuePath(data.facet.where, x.v).join("/"), x.files]);
  assert.deepEqual(list, [["D", 5]]); // D holds a file of its own, so it can't be opened
  const pics = E.rowsInside(data, [{ f: "person", v: E.findValue(data.facet.person, ["Family"]) }]);
  assert.deepEqual(E.foldersOf(data, pics).map((x) => E.valuePath(data.facet.where, x.v).join("/")), ["D/pics/b", "D/pics/a"]);
});

test("copies count once, whichever of them the search leaves", () => {
  const d = make([["", "D/a", 10, 0, 3], ["", "D/b", 10, 0, 3], ["", "D/c", 10, 2, 3], ["", "D/d", 4]]);
  d.sets = Uint32Array.from([1, 1, 1, 0]);
  d.rank = Uint16Array.from([1, 0, 2, 0]);
  assert.deepEqual([...E.copiesOnce(d, [1, 1, 1, 1])], [0, 1, 0, 1]);
  assert.deepEqual([...E.copiesOnce(d, [1, 0, 1, 1])], [1, 0, 0, 1]);
  assert.deepEqual([...E.withCopies(d, [0, 1, 0, 0], [1, 1, 0, 1])], [1, 1, 0, 0]);
  d.once = true;
  assert.equal(E.group(d, [], "keep", E.copiesOnce(d, [1, 1, 1, 1])).value, 2);
});

test("a copy in two people's folders is in both people's boxes, and once elsewhere", () => {
  const d = make([["Family/Maya", "D/a", 10], ["Family/Zoe", "D/b", 10], ["Family/Zoe", "D/c", 10], ["Work", "D/d", 4]]);
  d.sets = Uint32Array.from([1, 1, 1, 0]);
  d.rank = Uint16Array.from([0, 2, 1, 0]);
  const all = [1, 1, 1, 1];
  assert.deepEqual([...E.copiesOnce(d, all, [{ f: "person", d: 2 }])], [1, 0, 1, 1]);
  assert.deepEqual([...E.copiesOnce(d, all, [{ f: "person", d: 1 }])], [1, 0, 0, 1]);
});

test("a file in two boxes counts once in every total around them", () => {
  const d = make([["Family/Maya", "D/a", 10], ["Family/Zoe", "D/b", 10], ["Work", "D/c", 10], ["Work", "D/d", 4], ["Family/Maya", "D/e", 1]]);
  d.sets = Uint32Array.from([1, 1, 1, 0, 0]);
  d.rank = Uint16Array.from([0, 1, 2, 0, 0]);
  d.once = true;
  const path = [{ f: "person", d: 2 }];
  const all = [1, 1, 1, 1, 1];
  const keep = E.copiesOnce(d, all, path);
  const root = E.group(d, path, "size", keep);
  const of = (g) => [g.files, g.bytes, g.value];
  assert.deepEqual(of(root), [3, 15, 35]);
  assert.deepEqual(root.kids.map(of), [[2, 11, 21], [2, 14, 14]]);
  assert.deepEqual(root.kids[0].kids.map(of), [[2, 11, 11], [1, 10, 10]]);
  assert.deepEqual(of(E.fold(root, 1, 0).kids[0]), [3, 15, 35]); // Family and Work as one "2 more" box
  assert.equal(E.inMoreBoxes(d, keep), 1);
  assert.equal(E.copiesOnce(d, all).reduce((a, b) => a + b, 0), root.files);
});

test("the largest files come first", () => {
  assert.deepEqual(E.largestFiles(data, null, 3), [3, 4, 1]);
});

test("boxes fill the space in proportion and never overlap", () => {
  const sizes = [50, 0, 30, 10, 5, 5, NaN];
  const tiles = E.squarify(sizes, { x: 0, y: 0, w: 200, h: 100 });
  assert.equal(tiles.length, 5);
  for (const t of tiles) assert.ok(Math.abs(t.w * t.h - sizes[t.index] * 200) < 1e-6);
  for (const a of tiles) for (const b of tiles) if (a !== b) assert.ok(a.x + a.w <= b.x + 1e-6 || b.x + b.w <= a.x + 1e-6 || a.y + a.h <= b.y + 1e-6 || b.y + b.h <= a.y + 1e-6);
});

test("what is inside a box stays inside it", () => {
  const boxes = E.layout(E.group(data, [{ f: "person", d: 2 }, { f: "where", d: 3 }], "size"), { x: 0, y: 0, w: 600, h: 400 });
  for (const b of boxes) {
    const kids = boxes.filter((k) => b.g.kids.includes(k.g));
    for (const k of kids) assert.ok(k.x >= b.x && k.y >= b.y && k.x + k.w <= b.x + b.w + 1e-6 && k.y + k.h <= b.y + b.h + 1e-6);
  }
});

test("a step can divide only the groups that hold too many of the last facet", () => {
  const some = make([["Ada", "2020/a", 1], ["Ada", "2020/b", 1], ["Ada", "2021/c", 1], ["Bo", "2020/d", 1], ["Bo", "2021/d", 1]]);
  const years = E.prepareFacet({ id: "year", label: "Year", names: ["", "2020", "2021"], parent: [0, 0, 0], code: Uint32Array.from([1, 1, 2, 1, 2]) });
  const works = E.prepareFacet({ id: "work", label: "Work", names: ["", "a", "b", "c", "d"], parent: [0, 0, 0, 0, 0], code: Uint32Array.from([1, 2, 3, 4, 4]) });
  const all = { ...some, facet: { ...some.facet, year: years, work: works } };
  const shape = (g) => g.kids.map((k) => [all.facet[k.f].names[k.v], ...(k.kids.length ? [shape(k)] : [])]);
  const path = (over) => [{ f: "person", d: 1 }, { f: "year", d: 1, ...(over ? { over } : {}) }, { f: "work", d: 1 }];
  assert.deepEqual(shape(E.group(all, path(2), "files")), [["Ada", [["2020", [["a"], ["b"]]], ["2021", [["c"]]]]], ["Bo", [["d"]]]]);
  assert.deepEqual(shape(E.group(all, path(9), "files")), [["Ada", [["a"], ["b"], ["c"]]], ["Bo", [["d"]]]]);
  assert.deepEqual(shape(E.group(all, path(0), "files"))[1], ["Bo", [["2020", [["d"]]], ["2021", [["d"]]]]]);
});

test("a map of every copy says how many different contents there are, and what one of each takes", () => {
  const d = { n: 6, sets: Uint32Array.from([0, 1, 1, 1, 2, 2]), size: Float64Array.from([5, 10, 10, 10, 7, 0]) }; // the last is a second name, which takes no space
  assert.deepEqual(E.contents(d, new Uint8Array(6).fill(1)), { files: 6, bytes: 42, contents: 3, once: 22 });
  assert.deepEqual(E.contents(d, Uint8Array.from([0, 1, 0, 0, 0, 0])), { files: 1, bytes: 10, contents: 1, once: 10 });
});

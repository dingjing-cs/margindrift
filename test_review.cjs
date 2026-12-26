// Run the actual review script with a small DOM stand-in. No packages or network.
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const assert = require("node:assert/strict");

const page = readFileSync(join(__dirname, "review.html"), "utf8");
const script = page.split("<script>")[1].split("</script>")[0];
const row = (id, status, n = 0) => ({
  id,
  page: 1,
  kind: "Highlight",
  reason: "Example",
  status,
  comment: "comment " + id,
  quote: ["before", "quote " + id, "after"],
  options: Array.from({ length: n }, (_, i) => ({
    page: i + 2,
    quote: ["", "target", ""],
    exact: true,
    left: 1,
    right: 1,
  })),
});
const data = {
  old: "a.pdf",
  new: "b.pdf",
  plan: "pair",
  items: [
    row("1", "ready", 2),
    row("2", "review", 2),
    row("3", "unresolved"),
    row("4", "existing"),
    row("5", "review", 1),
  ],
};

function run({ studio = false, confirm = () => true, language = "en" } = {}) {
  const fields = {},
    downloads = [];
  class Element {
    children = [];
    append(...els) {
      this.children.push(...els);
    }
    replaceChildren(...els) {
      this.children = els;
    }
    setAttribute() {}
    getBoundingClientRect() {
      return { top: 0, bottom: 1, left: 0, right: 1 };
    }
    scrollIntoView() {}
    add(el) {
      this.append(el);
    }
    click() {
      downloads.push({ name: this.download, blob: this.href });
    }
  }
  for (const [, name] of page.matchAll(/ id="(\w+)"/g)) fields[name] = new Element();
  const env = {
    document: {
      documentElement: {},
      querySelectorAll: () => [],
      getElementById: (id) => fields[id],
      createElement: () => new Element(),
      querySelector: () => fields.queue,
    },
    window: { dispatchEvent() {}, addEventListener() {}, removeEventListener() {} },
    navigator: { language },
    Event: class {},
    Option: class {},
    confirm,
    Blob,
    URL: { createObjectURL: (blob) => blob },
    setTimeout() {},
  };
  vm.runInNewContext(script, env);
  const submissions = [];
  env.start(data, studio ? async (body) => submissions.push(JSON.parse(body)) : null);
  async function load(content) {
    fields.pick.files = [
      typeof content === "string" ? { size: content.length, text: async () => content } : content,
    ];
    await fields.pick.onchange();
  }
  return { ui: fields, downloads, load, submissions, parse: (raw) => env.restoreChoices(raw, data) };
}

test("a decision made in a portable review can resume in Studio", async () => {
  const { ui, downloads } = run();
  assert.equal(ui.checkpoint.hidden, true);
  ui.filter.value = "review";
  ui.filter.onchange();
  ui.options.children[1].onclick();
  ui.choose.onclick();
  await ui.save.onclick();
  assert.equal(downloads[0].name, "decisions.json");
  const json = await downloads[0].blob.text();
  assert.deepEqual(JSON.parse(json), {
    plan: "pair",
    choices: { 1: 0, 2: 1 },
    reviewed: ["2"],
    at: "2",
    view: "review",
  });
  const second = run({ studio: true });
  await second.load(json);
  assert.equal(second.ui.filter.value, "review");
  assert.match(second.ui.selection.textContent, /option 2 on page 3/);
  await second.ui.save.onclick();
  assert.deepEqual(second.submissions, [{ plan: "pair", choices: { 1: 0, 2: 1 } }]);
});

test("legacy decisions infer changes to the defaults", () => {
  const { parse } = run();
  const { manual, view } = parse(JSON.stringify({ plan: "pair", choices: { 2: 1 } }));
  assert.deepEqual([...manual], ["1", "2"]);
  assert.equal(view, "all");
});

test("a saved skip stays out of the pending queue", async () => {
  const { ui, downloads } = run({ studio: true });
  ui.unchecked.onclick();
  assert.equal(ui.headline.textContent, "quote 2");
  assert.equal(ui.skip.disabled, false);
  ui.skip.onclick();
  ui.checkpoint.onclick();
  const second = run();
  await second.load(await downloads[0].blob.text());
  assert.equal(second.ui.skip.disabled, true);
  assert.match(second.ui.unchecked.textContent, /\(1\)/);
  second.ui.unchecked.onclick();
  assert.equal(second.ui.headline.textContent, "quote 5");
  second.ui.choose.onclick();
  assert.equal(second.ui.unchecked.hidden, true);
});

test("bad choices, stale plans and invalid navigation never overwrite edits", async () => {
  const { ui, load } = run({ studio: true });
  ui.unchecked.onclick();
  ui.choose.onclick();
  const base = { plan: "pair", choices: {} };
  const corrupt = [
    { plan: "other" },
    { choices: [1] },
    { choices: null },
    { choices: { 1: 0, 2: -1 } },
    { choices: { 2: 2 } },
    { choices: { 1: 0.5 } },
    { choices: { 1: true } },
    { choices: { 1: "1" } },
    { choices: { 3: 0 } },
    { choices: { bad: 0 } },
    { reviewed: null },
    { reviewed: ["4"] },
    { reviewed: [1] },
    { reviewed: ["bad"] },
    { at: "bad" },
    { view: "bad" },
    { view: "ready", at: "2" },
    { view: null },
  ];
  for (const raw of [
    "bad json",
    "null",
    { size: 2097153 },
    ...corrupt.map((change) => JSON.stringify({ ...base, ...change })),
  ]) {
    await load(raw);
    assert.match(ui.progressStatus.textContent, /Invalid|different|exceeds/);
    assert.equal(ui.meter.textContent, "2 of 5 selected");
    assert.equal(ui.save.disabled, false);
    assert.equal(ui.headline.textContent, "quote 2");
  }
});

test("cancelling replacement preserves unsaved changes", async () => {
  const { ui, load } = run({ confirm: () => false });
  ui.skip.onclick();
  await load(JSON.stringify({ plan: "pair", choices: { 1: 0 } }));
  assert.equal(ui.meter.textContent, "0 of 5 selected");
  assert.equal(ui.feedback.textContent, "Changes not saved");
});

test("omissions include explicit skips and unresolved comments across filters", async () => {
  const { ui, downloads } = run({ language: "zh-CN" });
  ui.unchecked.onclick();
  ui.skip.onclick();
  ui.filter.value = "ready";
  ui.filter.onchange();
  ui.omitted.onclick();
  assert.equal(downloads[0].name, "omitted-notes.txt");
  const notes = await downloads[0].blob.text();
  assert.match(notes, /未迁移的批注 \(3\)/);
  assert.match(notes, /复核后不迁移/);
  for (const id of [2, 3, 5]) assert.ok(notes.includes("comment " + id));
  assert.doesNotMatch(notes, /comment [14]/);
});

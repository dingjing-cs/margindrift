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
  span: [0, 5],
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

function run({ studio = false, confirm = () => true, language = "en", search, model = data } = {}) {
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
    checkValidity() {
      return true;
    }
    getBoundingClientRect() {
      return { top: 0, bottom: 1, left: 0, right: 1 };
    }
    scrollIntoView() {}
    focus() {
      this.focused = true;
    }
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
      createElement: (tag) => Object.assign(new Element(), { tag }),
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
  env.start(model, studio ? async (body) => submissions.push(JSON.parse(body)) : null, null, search);
  async function load(content) {
    fields.pick.files = [
      typeof content === "string" ? { size: content.length, text: async () => content } : content,
    ];
    await fields.pick.onchange();
  }
  return { ui: fields, downloads, load, submissions, parse: (raw) => env.restoreChoices(raw, data) };
}

test("filter the source queue without changing hidden choices or saving a private query", async () => {
  const sample = structuredClone(data);
  const [a, b] = sample.items;
  a.zotero = { tags: ["Next week", "待核对"] };
  b.author = "A. Smith";
  b.replies = [{ parent: 0, title: "Sam", content: "下次请 带上清单" }];
  const { ui, submissions, load, downloads } = run({ studio: true, model: sample });
  function type(query, n) {
    ui.narrow.value = query;
    ui.narrow.oninput();
    assert.equal(ui.queue.children.length, n);
  }
  type("NEXT  week", 1);
  assert.equal(ui.headline.textContent, a.quote[1]);
  type("quote ２", 1);
  type("a. SMITH", 1);
  type("sam", 1);
  type("请   带上", 1);
  assert.equal(ui.headline.textContent, b.quote[1]);
  ui.choose.onclick();
  type("待核对", 1);
  ui.filter.value = "review";
  ui.filter.onchange();
  assert.equal(ui.empty.hidden, false);
  assert.match(ui.matchCount.textContent, /0 matches/);
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: 0, 2: 0 });
  ui.showall.onclick();
  assert.equal(ui.narrow.value, "");
  assert.equal(ui.queue.children.length, 5);
  type("comment 2", 1);
  ui.checkpoint.onclick();
  const raw = await downloads[0].blob.text();
  assert.doesNotMatch(raw, /comment 2|待核对|Smith/);
  type("absent", 0);
  await load(raw);
  assert.equal(ui.headline.textContent, b.quote[1]);
  assert.equal(ui.narrow.value, "");
  type("absent", 0);
  ui.unchecked.onclick();
  assert.equal(ui.narrow.value, "");
  assert.equal(ui.headline.textContent, "quote 5");
});

test("Zotero export is opt-in and saved progress cannot switch it on", async () => {
  const mark = row("1", "ready", 1);
  mark.zotero = { author: "Expert", tags: ["Read next", "<label>"] };
  const model = { ...data, items: [mark, row("2", "ready", 1)] };
  const { ui, submissions, downloads, load } = run({ model, studio: true });
  assert.equal(ui.zLabel.hidden, false);
  assert.equal(ui.zKeep.checked, false);
  assert.deepEqual(
    ui.zFields.children.map((el) => el.textContent),
    ["Zotero", "Expert", "Read next", "<label>"],
  );
  await ui.save.onclick();
  assert.equal(submissions[0].zotero, undefined);
  ui.zKeep.checked = true;
  ui.zKeep.onchange();
  assert.match(ui.zHint.textContent, /1 selected/);
  ui.next.onclick();
  assert.equal(ui.zFields.hidden, true);
  assert.equal(ui.zFields.children.length, 0);
  await ui.save.onclick();
  assert.equal(submissions[1].zotero, true);
  ui.checkpoint.onclick();
  const saved = await downloads[0].blob.text();
  assert.doesNotMatch(saved, /zotero|Expert|Read next/i);
  await load(JSON.stringify({ ...JSON.parse(saved), zotero: true }));
  assert.equal(ui.zKeep.checked, false);
  await ui.save.onclick();
  assert.deepEqual(submissions[2], submissions[0]);
});

test("the reader distinguishes existing marks, skipped fields and the CLI preview", async () => {
  assert.equal(run({ studio: true }).ui.zOptions.hidden, true);
  const mark = row("1", "existing");
  mark.zotero = { tags: ["Original"] };
  const model = { ...data, items: [mark] };
  const { ui } = run({ studio: true, model });
  assert.equal(ui.zOptions.hidden, true);
  assert.match(ui.zFields.children.at(-1).textContent, /stay unchanged/);
  mark.status = "ready";
  mark.options = row("1", "ready", 1).options;
  const file = run({ model });
  assert.equal(file.ui.zLabel.hidden, true);
  assert.match(file.ui.zHint.textContent, /apply --zotero/);
  mark.zotero = { skipped: true };
  const zh = run({ model, studio: true, language: "zh" });
  assert.equal(zh.ui.zLabel.hidden, true);
  assert.match(zh.ui.zHint.textContent, /无法保留/);
  assert.match(zh.ui.zFields.children.at(-1).textContent, /略过/);
});

test("deferred pictures cover both parts, cache a return and never change the export", async () => {
  const one = row("1", "review", 1);
  one.clip = [1, 1, 6];
  one.options[0].parts = [
    { page: 3, clip: [3, 75, 79], quote: ["", "last", ""] },
    { page: 4, clip: [4, 0, 4], quote: ["", "line", ""] },
  ];
  const two = row("2", "ready", 1);
  const model = { ...data, previewFor: ["old", "new"], items: [one, two] };
  let calls = 0;
  const search = async (route, details) => {
    calls++;
    assert.equal(route, "/preview");
    assert.deepEqual(JSON.parse(JSON.stringify(details)), {
      previewFor: model.previewFor,
      clips: [
        [0, 1, 1, 6],
        [1, 3, 75, 79],
        [1, 4, 0, 4],
      ],
    });
    return details.clips.map((_, i) => ({ png: String(i), boxes: [] }));
  };
  const { ui, submissions } = run({ studio: true, search, model });
  assert.equal(ui.excerpts.hidden, false);
  await ui.excerpts.onclick();
  assert.equal(ui.src.children[0].tag, "figure");
  assert.equal(ui.dst.children.filter((e) => e.tag === "figure").length, 2);
  ui.next.onclick();
  assert.equal(ui.excerpts.hidden, true);
  ui.prev.onclick();
  assert.equal(ui.src.children[0].tag, "figure");
  assert.equal(calls, 1);
  await ui.excerpts.onclick();
  assert.equal(ui.src.children[0].tag, "blockquote");
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 2: 0 });
  assert.equal(run({ model }).ui.excerpts.hidden, true);
});

test("failed preview is retryable and unavailable page crops fall back to text", async () => {
  const one = row("1", "unresolved");
  one.clip = [1, 2, 8];
  one.gap = { clip: [2, 4, 4], page: 2, quote: ["now", "", "gone"], gap: true };
  let calls = 0;
  const search = async () => {
    if (!calls++) throw Error("No connection");
    return [null, null];
  };
  const { ui } = run({ studio: true, search, model: { ...data, items: [one], previewFor: ["a", "b"] } });
  await ui.excerpts.onclick();
  assert.equal(ui.excerptStatus.textContent, "No connection");
  assert.equal(ui.queue.inert, false);
  await ui.excerpts.onclick();
  assert.match(ui.excerptStatus.textContent, /text previews/);
  assert.equal(ui.excerpts.hidden, true);
  assert.equal(ui.save.disabled, true);
});

test("printed labels help compare rival passages but never choose one", async () => {
  const rule = row("1", "review", 2);
  rule.label = "B2c)";
  rule.options[0].label = "A4b1)";
  rule.options[1].label = "B2c)";
  rule.options[1].changes = [["modal-before", "must not", "should not"]];
  const { ui, submissions } = run({ studio: true, model: { ...data, items: [rule] } });
  assert.match(ui.srcpage.textContent, /B2c/);
  assert.match(ui.reason.textContent, /printed labels/);
  assert.match(ui.options.children[0].textContent, /A4b1/);
  assert.match(ui.options.children[1].textContent, /B2c/);
  assert.match(ui.dstpage.textContent, /A4b1/);
  ui.options.children[1].onclick();
  assert.match(ui.dstpage.textContent, /B2c/);
  assert.equal(ui.changes.children[0].children[0].textContent, "Wording just before");
  assert.equal(ui.save.disabled, true);
  ui.choose.onclick();
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: 1 });
});

test("two page crops require one explicit decision and report two new marks", async () => {
  const split = row("1", "review", 1);
  Object.assign(split.options[0], {
    page: 7,
    footer: "7",
    parts: [
      { page: 7, quote: ["before", "first half", ""] },
      { page: 8, quote: ["", "second half", "after"] },
    ],
  });
  const model = { ...data, items: [split] };
  const { ui, submissions } = run({ studio: true, model });
  assert.equal(ui.save.disabled, true);
  assert.equal(ui.dstpage.textContent, "Pages 7–8");
  assert.match(ui.dst.children[0].textContent, /page number “7”/);
  assert.equal(ui.dst.children[2].children.find((el) => el.tag === "mark").textContent, "first half");
  assert.equal(ui.dst.children[4].children.find((el) => el.tag === "mark").textContent, "second half");
  ui.choose.onclick();
  assert.match(ui.meter.textContent, /additional marks 1/);
  assert.match(ui.selection.textContent, /on pages 7–8/);
  await ui.save.onclick();
  assert.match(ui.feedback.textContent, /2 added annotations/);
  assert.deepEqual(submissions[0].choices, { 1: 0 });
  const zh = run({ language: "zh-CN", model }).ui;
  assert.match(zh.dst.children[0].textContent, /疑似页码「7」/);
});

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

test("replies are visible before consent and remain in the omitted-notes list until selected", async () => {
  const model = structuredClone(data);
  const replies = [
    { parent: 0, title: "Lee", content: "First suggestion" },
    { parent: 1, title: "Sam", content: "<tag>Changed my mind</tag>" },
  ];
  Object.assign(model.items[1], { author: "Field team", replies });
  const { ui, downloads, submissions } = run({ studio: true, model });
  ui.unchecked.onclick();
  assert.equal(ui.thread.hidden, false);
  assert.match(ui.comment.textContent, /Field team/);
  assert.match(ui.thread.children[2].children[0].textContent, /Sam replied to #1/);
  assert.equal(ui.thread.children[2].children[1].textContent, replies[1].content);
  ui.omitted.onclick();
  assert.match(await downloads[0].blob.text(), /First suggestion/);
  assert.equal(ui.meter.textContent, "1 of 5 selected");
  ui.choose.onclick();
  assert.match(ui.meter.textContent, /2 replies/);
  ui.omitted.onclick();
  assert.doesNotMatch(await downloads[1].blob.text(), /First suggestion/);
  await ui.save.onclick();
  assert.match(ui.feedback.textContent, /copied 2 replies/);
  assert.deepEqual(submissions[0].choices, { 1: 0, 2: 0 });
  ui.next.onclick();
  assert.equal(ui.thread.hidden, true);
});

const hit = {
  manual: "11.16." + "b".repeat(24),
  quote: ["surrounding ", "words", " change"],
  page: 7,
};

test("a revision note follows the selected location, not the visible preview", async () => {
  const { ui, submissions } = run({ studio: true, confirm: () => false });
  const note = "Meet on Sunday 🧭\nBring the map.";
  ui.noteText.value = note;
  ui.noteText.oninput();
  assert.match(ui.meter.textContent, /new notes 1/);
  assert.match(ui.queue.children[0].children[1].textContent, /note added/);
  ui.options.children[1].onclick();
  assert.equal(ui.addendum.hidden, true);
  assert.equal(ui.noteText.value, "");
  ui.choose.onclick(); // User declines to discard the correction.
  ui.skip.onclick();
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: { location: 0, note } });
  ui.options.children[0].onclick();
  assert.equal(ui.noteText.value, note);
  ui.next.onclick();
  assert.equal(ui.addendum.hidden, true);
  ui.choose.onclick();
  assert.equal(ui.addendum.hidden, false);
  assert.equal(ui.noteText.value, "");
  ui.prev.onclick();
  assert.equal(ui.noteText.value, note);
  ui.noteText.value = " ";
  ui.noteText.oninput();
  await ui.save.onclick();
  assert.deepEqual(submissions[1].choices, { 1: 0, 2: 0 });
});

test("deleting or relocating a note has no effect on other selections", async () => {
  let prompts = 0;
  const { ui, submissions } = run({
    studio: true,
    confirm: () => {
      prompts++;
      return true;
    },
  });
  ui.noteText.value = "Remove";
  ui.noteText.oninput();
  ui.options.children[1].onclick();
  ui.choose.onclick();
  assert.equal(ui.noteText.value, "");
  ui.next.onclick();
  ui.choose.onclick();
  ui.noteText.value = "Test";
  ui.noteText.oninput();
  ui.skip.onclick();
  assert.equal(prompts, 2);
  assert.equal(ui.addendum.hidden, true);
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: 1 });
  assert.equal(ui.meter.textContent, "1 of 5 selected");
});

test("plain-text export requires confirmation and restores text literally", async () => {
  let consent = false;
  const { ui, downloads } = run({
    confirm: (msg) => {
      assert.match(msg, /plain text/);
      return consent;
    },
  });
  const note = "<b>trial</b>\n现场改到北门。";
  ui.noteText.value = note;
  ui.noteText.oninput();
  await ui.save.onclick();
  assert.equal(downloads.length, 0);
  consent = true;
  await ui.save.onclick();
  const raw = await downloads[0].blob.text();
  assert.deepEqual(JSON.parse(raw).choices, { 1: { location: 0, note } });
  assert.ok(!raw.includes("comment 1"));
  const dest = run({ language: "zh-CN", studio: true });
  await dest.load(raw);
  assert.equal(dest.ui.addendum.open, true);
  assert.equal(dest.ui.noteText.value, note);
  assert.match(dest.ui.meter.textContent, /新增补充 1/);
  await dest.ui.save.onclick();
  assert.deepEqual(dest.submissions[0].choices, { 1: { location: 0, note } });
});

test("bad notes cannot be written or silently replace existing decisions", async () => {
  const { ui, submissions, downloads, load } = run({ studio: true });
  const tooLong = "🐦".repeat(141);
  ui.noteText.value = tooLong;
  ui.noteText.oninput();
  ui.next.onclick();
  await ui.save.onclick();
  assert.equal(ui.noteText.focused, true);
  assert.equal(ui.noteText.value, tooLong);
  assert.equal(submissions.length, 0);
  ui.checkpoint.onclick();
  assert.equal(downloads.length, 0);
  const note = "🐦".repeat(140);
  ui.noteText.value = note;
  ui.noteText.oninput();
  for (const bad of [null, 1, {}, [], false, tooLong, "a\ud800", "x\u0000y", "  ", "\r", "a\r\nb"]) {
    await load(JSON.stringify({ plan: "pair", choices: { 1: { location: 0, note: bad } } }));
    assert.match(ui.progressStatus.textContent, /Invalid/);
  }
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: { location: 0, note } });
});

test("a manual location is checked before restoring a matching note", async () => {
  const note = "Confirm this wording.";
  const raw = JSON.stringify({ plan: "pair", at: "3", choices: { 3: { location: hit.manual, note } } });
  const { ui, load, submissions } = run({
    studio: true,
    search: async (route, details) => {
      assert.equal(route, "/restore");
      assert.equal(JSON.stringify(details), JSON.stringify({ choices: { 3: hit.manual } }));
      return { 3: hit };
    },
  });
  await load(raw);
  assert.equal(ui.noteText.value, note);
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 3: { location: hit.manual, note } });
  const other = run({ studio: true, search: async () => ({}) });
  await other.load(raw);
  assert.match(other.ui.progressStatus.textContent, /no longer matches/);
  assert.equal(other.ui.noteText.value, "");
});
const search = async (route, body) => {
  if (route === "/find") {
    assert.equal(body.query, "words");
    return { hits: [hit], more: false, skipped: 0 };
  }
  assert.equal(route, "/restore");
  const [id] = Object.keys(body.choices);
  return { [id]: hit };
};

test("rewrite suggestions ignore typed filters and require explicit approval", async () => {
  const model = structuredClone(data);
  model.items[2].span = [30, 94];
  model.items[2].lookup = "bound";
  const { ui, submissions } = run({
    studio: true,
    model,
    search: async (path, request) => {
      assert.equal(path, "/find");
      assert.deepEqual({ ...request }, { id: "3", lookup: "bound", rewrite: true });
      return { hits: [{ ...hit, method: "sentence" }], sentenceOnly: true };
    },
  });
  assert.equal(ui.rewriting.hidden, true);
  ui.queue.children[2].onclick();
  assert.equal(ui.rewriting.hidden, false);
  ui.query.value = "unrelated";
  ui.findPage.value = "200";
  await ui.rewrite.onclick();
  assert.match(ui.findStatus.textContent, /skipped for length/);
  assert.match(ui.hits.children[0].children[0].textContent, /Similar sentence/);
  ui.hits.children[0].onclick();
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: 0 });
  ui.choose.onclick();
  await ui.save.onclick();
  assert.equal(submissions[1].choices["3"], hit.manual);
  const offline = run({ model });
  offline.ui.queue.children[2].onclick();
  assert.equal(offline.ui.rewriting.hidden, true);
});

test("a manual search previews first, then writes the same location after a restart", async () => {
  const { ui, submissions, downloads } = run({ studio: true, search });
  ui.queue.children[2].onclick();
  assert.equal(ui.finder.hidden, false);
  assert.equal(ui.choose.disabled, true);
  ui.query.value = "words";
  await ui.find.onclick();
  assert.equal(ui.hits.children.length, 1);
  ui.hits.children[0].onclick();
  assert.equal(ui.choose.disabled, false);
  assert.match(ui.reason.textContent, /found this passage/);
  ui.options.children[0].onclick();
  assert.equal(ui.choose.disabled, true);
  ui.options.children[1].onclick();
  assert.equal(ui.choose.disabled, false);
  await ui.save.onclick();
  assert.deepEqual(submissions[0].choices, { 1: 0 });
  ui.choose.onclick();
  assert.match(ui.selection.textContent, /Manual selection.*Page 7/);
  ui.next.onclick();
  assert.equal(ui.finder.hidden, true);
  ui.prev.onclick();
  assert.equal(ui.dstpage.textContent, "Page 7");
  ui.checkpoint.onclick();
  const raw = await downloads[0].blob.text();
  assert.equal(JSON.parse(raw).choices["3"], hit.manual);
  assert.equal(raw.includes("words"), false);
  const portable = run();
  await portable.load(raw);
  assert.match(portable.ui.progressStatus.textContent, /local studio/);
  const restored = run({ studio: true, search });
  await restored.load(raw);
  assert.equal(restored.ui.dstpage.textContent, "Page 7");
  await restored.ui.save.onclick();
  assert.equal(restored.submissions[0].choices["3"], hit.manual);
  restored.ui.skip.onclick();
  assert.equal(restored.ui.meter.textContent, "1 of 5 selected");
  restored.ui.checkpoint.onclick();
  await restored.load(await restored.downloads[0].blob.text());
  assert.match(restored.ui.progressStatus.textContent, /restored/);
  assert.equal(restored.ui.choose.disabled, true);
});

test("a manual location can replace an automatic pick and be replaced in turn", async () => {
  const { ui, submissions } = run({ studio: true, search });
  ui.query.value = "words";
  await ui.find.onclick();
  ui.hits.children[0].onclick();
  assert.match(ui.selection.textContent, /option 1/);
  ui.choose.onclick();
  await ui.save.onclick();
  assert.equal(submissions[0].choices["1"], hit.manual);
  ui.options.children[1].onclick();
  ui.choose.onclick();
  await ui.save.onclick();
  assert.equal(submissions[1].choices["1"], 1);
  assert.equal(ui.options.children.length, 3);
  ui.next.onclick();
  ui.prev.onclick();
  assert.equal(ui.options.children.length, 2);
});

test("a stale manual location cannot replace the active choices", async () => {
  const { ui, load } = run({ studio: true, search: async () => ({}) });
  ui.unchecked.onclick();
  ui.choose.onclick();
  await load(JSON.stringify({ plan: "pair", choices: { 3: hit.manual } }));
  assert.match(ui.progressStatus.textContent, /no longer matches/);
  assert.equal(ui.meter.textContent, "2 of 5 selected");
  assert.equal(ui.headline.textContent, "quote 2");
  assert.equal(ui.save.disabled, false);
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

const wordEngine = () => {
  const context = {};
  const body = script.slice(script.indexOf("function textEdits("), script.indexOf("function start("));
  vm.runInNewContext(body, context);
  return context.textEdits;
};
function wordingModel() {
  const source = row("1", "ready", 2);
  source.quote = ["凭票入场。", "周末活动", "，安排在周六下午。请提前到达。"];
  source.options[0].quote = ["凭票入场。", "周末活动", "，安排在周日下午。请提前到达。"];
  source.options[1].quote = source.quote;
  const other = row("2", "ready", 1);
  other.options[0].quote = other.quote;
  return { ...data, items: [other, source] };
}
const differences = (el) =>
  el.className === "difference" ? [el.textContent] : (el.children || []).flatMap(differences);

test("unchanged numbers around a replacement do not obscure the new value", () => {
  const item = row("1", "review", 1);
  item.options[0].changes = [
    ["numbers-after", "2026 · 2 · 04", "2026 · 3 · 04"],
    ["numbers-before", "2 · 2", "2"],
    ["selection", "Zone · 04", "Hall · 04"],
  ];
  const { ui } = run({ model: { ...data, items: [item] } });
  const changed = ui.changes.children.map((el) =>
    el.children.filter((c) => ["del", "ins"].includes(c.tag)).map((c) => c.textContent),
  );
  assert.deepEqual(changed, [
    ["2", "3"],
    ["2 · 2", "2"],
    ["Zone · 04", "Hall · 04"],
  ]);
});

test("the optional edits filter keeps the defaults and saves a backwards-compatible view", async () => {
  const model = wordingModel();
  const { ui, downloads } = run({ model, language: "zh" });
  assert.equal(ui.editHint.hidden, true);
  ui.filter.value = "nearby";
  ui.filter.onchange();
  assert.equal(ui.queue.children.length, 1);
  assert.equal(ui.headline.textContent, "周末活动");
  assert.deepEqual(differences(ui.src), ["六"]);
  assert.deepEqual(differences(ui.dst), ["日"]);
  assert.match(ui.editHint.textContent, /下划线/);
  assert.equal(ui.editHint.hidden, false);
  assert.match(ui.meter.textContent, /2 \/ 2/);
  ui.options.children[1].onclick();
  assert.equal(ui.editHint.hidden, true);
  assert.deepEqual(differences(ui.src), []);
  ui.options.children[0].onclick();
  ui.skip.onclick();
  await ui.save.onclick();
  const saved = await downloads[0].blob.text();
  assert.deepEqual(JSON.parse(saved), {
    plan: "pair",
    choices: { 2: 0 },
    reviewed: ["1"],
    at: "1",
    view: "ready",
    nearby: true,
  });
  const reopened = run({ model, studio: true });
  await reopened.load(saved);
  assert.equal(reopened.ui.filter.value, "nearby");
  assert.equal(reopened.ui.counter.textContent, "1 / 1");
  assert.equal(reopened.ui.selection.textContent, "Excluded from export");
  await reopened.ui.save.onclick();
  assert.deepEqual(reopened.submissions, [{ plan: "pair", choices: { 2: 0 } }]);
});

test("highlight long changed passages, including grouped numbers, as text only", () => {
  const item = row("1", "review", 1);
  const head = "Total sentences in the collection ".repeat(5);
  item.quote = ["", head + "7,451 from <old> batches.", ""];
  item.options[0].quote = ["", head + "7,961 from <new> batches.", ""];
  const { ui } = run({ model: { ...data, items: [item] } });
  assert.deepEqual(differences(ui.src), ["7,451", "old"]);
  assert.deepEqual(differences(ui.dst), ["7,961", "new"]);
  assert.equal(ui.choose.disabled, false);
});

test("diff boundaries face the selection and are capped. Unmatched edges are inconclusive", () => {
  const edits = wordEngine();
  const changes = (a, b, side) =>
    Array.from(edits(a, b, side), (ranges, index) =>
      Array.from(ranges, ([l, r]) => (index ? b : a).slice(l, r)),
    );
  assert.deepEqual(changes("pdf A", "Some text pdf A", 0), [[], []]);
  assert.deepEqual(changes("new book ending", "new book shortened", 2), [[], []]);
  assert.deepEqual(changes("old text the cat and dog", "the bird and turtle", 0), [
    ["cat", "dog"],
    ["bird", "turtle"],
  ]);
  assert.deepEqual(changes("offer valid today", "offer only valid today", 2), [[], ["only"]]);
  assert.deepEqual(
    changes(
      "a longer passage from a distant corner. blue sky.",
      "a longer passage from a distant corner. red sky.",
      2,
    ),
    [[], []],
  );
  assert.deepEqual(changes("ĳ ﬁeld e\u0301 蓝🍂颜色", "ĳ field é 绿🍂颜色", 1), [["蓝"], ["绿"]]);
  assert.deepEqual(changes("😀".repeat(4097), "a", 1), [[], []]);
  assert.deepEqual(changes("字".repeat(600), "词".repeat(600), 1), [[], []]);
  assert.deepEqual(changes("proof for result", "", 2), [[], []]);
  assert.deepEqual(changes("2副。请归还", "3副。请归还", 0), [[], []]);
  assert.deepEqual(changes("now! Use east gate.", "now! Use north gate.", 2), [[], []]);
  assert.deepEqual(changes("有12.5小时。", "有12.6小时。", 2), [["12.5"], ["12.6"]]);
  assert.deepEqual(changes("周六。新通知", "周日。旧通知", 2), [["六"], ["日"]]);
});

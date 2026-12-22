// Dijalankan: node --test tests/gui_reducer.test.js
const test = require("node:test");
const assert = require("node:assert");
const R = require("../src/magi/gui/static/reducer.js");
const NAMES = ["SHINJI", "ASUKA", "REI"];

function run(events) {
  const v = R.emptyView(NAMES);
  events.forEach((e) => R.apply(v, e));
  return v;
}

test("token disusun bertahap dan tidak diubah sama sekali", () => {
  const raw = ["Sebagai REI: ", "<b>tebal</b> ", "[SHINJI] ", "  spasi\nbaris2 &amp;"];
  const v = run([
    { t: "run_start", user: "hai" }, { t: "stage", stage: "A" }, { t: "agent_start", agent: "REI", stage: "A" },
    ...raw.map((x) => ({ t: "token", agent: "REI", stage: "A", text: x })),
  ]);
  assert.strictEqual(v.agents.REI.A.text, raw.join(""));
  assert.strictEqual(v.agents.REI.A.status, "working");
  assert.strictEqual(v.active, "REI");
  assert.strictEqual(v.status, "running");
});

test("selesai, terpotong, dan terputus punya status berbeda dan tidak bercampur antar agen", () => {
  const v = run([
    { t: "run_start", user: "x" },
    { t: "agent_start", agent: "SHINJI", stage: "A" }, { t: "token", agent: "SHINJI", stage: "A", text: "satu" }, { t: "agent_done", agent: "SHINJI", stage: "A" },
    { t: "agent_start", agent: "ASUKA", stage: "A" }, { t: "token", agent: "ASUKA", stage: "A", text: "dua" }, { t: "agent_truncated", agent: "ASUKA", stage: "A" },
    { t: "agent_start", agent: "REI", stage: "A" }, { t: "token", agent: "REI", stage: "A", text: "tiga" }, { t: "agent_abort", agent: "REI", stage: "A" },
    { t: "run_end", status: "failed", error: "boom", seq: 1 },
  ]);
  assert.deepStrictEqual([v.agents.SHINJI.A.status, v.agents.ASUKA.A.status, v.agents.REI.A.status], ["complete", "truncated", "aborted"]);
  assert.deepStrictEqual([v.agents.SHINJI.A.text, v.agents.ASUKA.A.text, v.agents.REI.A.text], ["satu", "dua", "tiga"]);
  assert.strictEqual(v.calls, 1); // hanya respons lengkap yang dihitung
  assert.strictEqual(v.status, "failed");
  assert.strictEqual(v.error, "boom");
  assert.strictEqual(v.active, null);
  assert.strictEqual(v.agents.SHINJI.B.status, "empty");
});

test("replay dari awal menghasilkan tampilan yang sama (pemulihan setelah reload)", () => {
  const evs = [
    { t: "run_start", user: "x" }, { t: "stage", stage: "A" }, { t: "agent_start", agent: "REI", stage: "A" },
    { t: "token", agent: "REI", stage: "A", text: "ab" }, { t: "token", agent: "REI", stage: "A", text: "cd" },
  ];
  const full = run(evs);
  const partial = run(evs.slice(0, 4));
  partial.agents.REI.A.text += "cd";
  assert.deepStrictEqual(run(evs), full);
  assert.strictEqual(partial.agents.REI.A.text, full.agents.REI.A.text);
});

test("fromCycle: hanya respons tersimpan; terpotong ditandai dan tidak dihitung lengkap", () => {
  const v = R.fromCycle({ seq: 2, user: "u", status: "failed", error: "e", responses: [
    { agent: "REI", stage: "A", status: "complete", text: "ok" },
    { agent: "ASUKA", stage: "A", status: "truncated", text: "pot" },
  ] }, NAMES);
  assert.strictEqual(v.agents.REI.A.status, "complete");
  assert.strictEqual(v.agents.ASUKA.A.status, "truncated");
  assert.strictEqual(v.calls, 1);
  assert.strictEqual(v.source, "stored");
  assert.strictEqual(v.seq, 2);
});

test("agen tak dikenal ditangani tanpa error; label status ada", () => {
  const v = run([{ t: "agent_start", agent: "BARU", stage: "B" }, { t: "token", agent: "BARU", stage: "B", text: "x" }]);
  assert.strictEqual(v.agents.BARU.B.text, "x");
  for (const k of ["idle", "running", "completed", "failed", "stopped", "interrupted"]) assert.ok(R.STATUS_LABEL[k]);
});

test("urutan agen per tahap mengikuti giliran bicara (live dan tersimpan)", () => {
  const v = run([
    { t: "agent_start", agent: "ASUKA", stage: "A" }, { t: "agent_done", agent: "ASUKA", stage: "A" },
    { t: "agent_start", agent: "REI", stage: "A" }, { t: "agent_done", agent: "REI", stage: "A" },
    { t: "agent_start", agent: "SHINJI", stage: "A" }, { t: "agent_start", agent: "ASUKA", stage: "B" },
  ]);
  assert.deepStrictEqual(v.order.A, ["ASUKA", "REI", "SHINJI"]);
  assert.deepStrictEqual(v.order.B, ["ASUKA"]);
  const s = R.fromCycle({ seq: 1, user: "u", status: "completed", responses: [
    { agent: "REI", stage: "B", position: 4, status: "complete", text: "b" },
    { agent: "ASUKA", stage: "A", position: 0, status: "complete", text: "a" },
    { agent: "REI", stage: "A", position: 1, status: "complete", text: "c" },
  ] }, NAMES);
  assert.deepStrictEqual(s.order.A, ["ASUKA", "REI"]);
  assert.deepStrictEqual(s.order.B, ["REI"]);
});

test("tahap C: jawaban akhir terpisah dari agen, dihitung sebagai respons ketujuh", () => {
  const v = R.emptyView(NAMES, true);
  assert.strictEqual(v.total, 7);
  [
    { t: "run_start", user: "hai" },
    { t: "stage", stage: "C" }, { t: "agent_start", agent: "MAGI", stage: "C" },
    { t: "token", agent: "MAGI", stage: "C", text: "Jawaban " }, { t: "token", agent: "MAGI", stage: "C", text: "akhir" },
  ].forEach((e) => R.apply(v, e));
  assert.strictEqual(v.synth.text, "Jawaban akhir");
  assert.strictEqual(v.synth.status, "working");
  assert.strictEqual(v.active, "MAGI");
  assert.deepStrictEqual(Object.keys(v.agents).sort(), ["ASUKA", "REI", "SHINJI"]); // bukan persona keempat
  R.apply(v, { t: "agent_done", agent: "MAGI", stage: "C" });
  assert.strictEqual(v.synth.status, "complete");
  assert.strictEqual(v.calls, 1);
  assert.strictEqual(R.emptyView(NAMES).total, 6);
});

test("siklus tersimpan: sesi lama 6, sesi baru 7, jawaban terpotong tidak dihitung", () => {
  const base = { seq: 1, user: "x", status: "completed", error: null, responses: [] };
  assert.strictEqual(R.fromCycle({ ...base, has_synthesis: false, synthesis: null }, NAMES).total, 6);
  const v7 = R.fromCycle({ ...base, has_synthesis: true, synthesis: { text: "akhir", status: "complete" } }, NAMES);
  assert.deepStrictEqual([v7.total, v7.calls, v7.synth.text, v7.stage], [7, 1, "akhir", "C"]);
  const cut = R.fromCycle({ ...base, status: "failed", has_synthesis: true, synthesis: { text: "pot", status: "truncated" } }, NAMES);
  assert.deepStrictEqual([cut.calls, cut.synth.status], [0, "truncated"]);
});

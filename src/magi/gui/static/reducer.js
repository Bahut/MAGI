/* Reducer murni: peristiwa dari server -> model tampilan. Tanpa DOM, bisa diuji dengan node.
   Teks model diteruskan apa adanya (tidak diubah, tidak dibersihkan). */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.MagiReducer = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  var STAGES = ["A", "B"];

  var SYNTH = "MAGI"; /* penanda tahap C (jawaban akhir). Bukan persona keempat: tidak ada di view.agents. */

  /* withSynth: siklus direncanakan 7 panggilan (jawaban akhir). Sesi lama = 6. */
  function emptyView(names, withSynth) {
    var agents = {};
    (names || []).forEach(function (n) {
      agents[n] = { A: slot(), B: slot() };
    });
    return { seq: null, user: "", status: "idle", error: null, stage: null, active: null, calls: 0, agents: agents, order: { A: [], B: [] },
             source: "none", synth: slot(), total: 2 * (names || []).length + (withSynth ? 1 : 0) };
  }
  function slot() { return { text: "", status: "empty" }; }

  function ensure(view, name) {
    if (!view.agents[name]) view.agents[name] = { A: slot(), B: slot() };
    return view.agents[name];
  }

  function applySynth(view, ev) {
    var s = view.synth;
    switch (ev.t) {
      case "agent_start": view.synth = { text: "", status: "working" }; view.active = SYNTH; break;
      case "token": s.text += ev.text; s.status = "working"; break;
      case "agent_done": s.status = "complete"; view.calls += 1; view.active = null; break;
      case "agent_truncated": s.status = "truncated"; view.active = null; break;
      case "agent_abort": s.status = "aborted"; view.active = null; break;
    }
  }

  function apply(view, ev) {
    if (ev.agent === SYNTH && ev.stage === "C") { applySynth(view, ev); return view; }
    switch (ev.t) {
      case "run_start":
        view.user = ev.user; view.status = "running"; view.error = null; view.source = "live"; break;
      case "stage": view.stage = ev.stage; break;
      case "agent_start":
        ensure(view, ev.agent)[ev.stage] = { text: "", status: "working" }; view.active = ev.agent;
        if (view.order[ev.stage] && view.order[ev.stage].indexOf(ev.agent) < 0) view.order[ev.stage].push(ev.agent);
        break;
      case "token": { var s = ensure(view, ev.agent)[ev.stage]; s.text += ev.text; s.status = "working"; break; }
      case "agent_done": ensure(view, ev.agent)[ev.stage].status = "complete"; view.calls += 1; view.active = null; break;
      case "agent_truncated": ensure(view, ev.agent)[ev.stage].status = "truncated"; view.active = null; break;
      case "agent_abort": ensure(view, ev.agent)[ev.stage].status = "aborted"; view.active = null; break;
      case "run_end": view.status = ev.status; view.error = ev.error || null; view.seq = ev.seq || view.seq; view.active = null; break;
    }
    return view;
  }

  /* Siklus dari database (hanya respons yang tersimpan). */
  function fromCycle(cycle, names) {
    var v = emptyView(names);
    v.seq = cycle.seq; v.user = cycle.user; v.status = cycle.status; v.error = cycle.error; v.source = "stored";
    (cycle.responses || []).slice().sort(function (a, b) { return a.position - b.position; }).forEach(function (r) {
      ensure(v, r.agent)[r.stage] = { text: r.text, status: r.status === "truncated" ? "truncated" : "complete" };
      if (v.order[r.stage] && v.order[r.stage].indexOf(r.agent) < 0) v.order[r.stage].push(r.agent);
      if (r.status !== "truncated") v.calls += 1;
    });
    v.stage = cycle.responses && cycle.responses.length ? cycle.responses[cycle.responses.length - 1].stage : null;
    v.total = 2 * (names || []).length + (cycle.has_synthesis ? 1 : 0);
    if (cycle.synthesis) {
      v.synth = { text: cycle.synthesis.text, status: cycle.synthesis.status === "truncated" ? "truncated" : "complete" };
      if (cycle.synthesis.status !== "truncated") v.calls += 1;
      v.stage = "C";
    }
    return v;
  }

  var STATUS_LABEL = {
    idle: "SIAGA", running: "BERJALAN", completed: "SELESAI", failed: "GAGAL", stopped: "DIHENTIKAN", interrupted: "TERINTERUPSI",
  };
  var SLOT_LABEL = {
    empty: "menunggu", working: "memproses", complete: "selesai", truncated: "TERPOTONG (bukan pendapat lengkap)", aborted: "terputus (tidak disimpan)",
  };

  return { SYNTH: SYNTH, emptyView: emptyView, apply: apply, fromCycle: fromCycle, STATUS_LABEL: STATUS_LABEL, SLOT_LABEL: SLOT_LABEL, STAGES: STAGES };
});

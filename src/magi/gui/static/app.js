/* MAGI GUI (prototipe eksperimental). Semua teks dinamis ditulis lewat textContent (tanpa sink HTML).
   Teks model diteruskan apa adanya. DOM percakapan dibangun sekali per siklus lalu diperbarui inkremental. */
(function () {
  "use strict";
  var R = window.MagiReducer;
  var $ = function (id) { return document.getElementById(id); };
  var POS = { REI: "top", SHINJI: "left", ASUKA: "right" };
  var STAGE_TITLE = { A: "Pendapat awal", B: "Tanggapan", C: "Jawaban akhir" };
  var STAGE_HINT = { A: "Tiap agen menjawab tanpa melihat jawaban agen lain.", B: "Tiap agen membaca ketiga pendapat awal lalu menanggapi." };
  var STATUS_ICON = { idle: "○", running: "▶", completed: "✓", failed: "✕", stopped: "■", interrupted: "⚠" };
  /* Status "selesai" tidak ditampilkan per respons (ramai); hanya yang perlu perhatian. */
  var REPLY_STATE = { working: "▶ memproses", complete: "", truncated: "⚠ terpotong (bukan pendapat lengkap)", aborted: "■ terputus (tidak disimpan)" };
  var ANS_STATE = { working: "▶ Menyusun jawaban akhir…", complete: "", truncated: "⚠ terpotong (bukan jawaban lengkap)", aborted: "■ terputus (tidak disimpan)" };
  var KIND_LABEL = { fact: "Fakta", note: "Catatan" };
  var MEM_MAX = 600;
  var FLUSH_MS = 150;
  var NEAR = 80;

  var S = {
    personas: [], names: [], settings: {}, model: null, ollama: { checked: false }, sessionId: null,
    cycles: [], sessions: [], view: null, running: false, runId: null, follow: 0,
    dbPath: null, configPath: null, autoModelPrompted: false, uid: 0,
    memAll: [], memOwner: "", memInactive: false,
  };
  var T = { scroller: null, host: null, empty: null, live: null, stick: true, pend: {}, timer: null };

  /* ---------- API ---------- */
  function ApiError(status, code, message) { this.status = status; this.code = code; this.message = message; }
  function api(method, path, body) {
    var opt = { method: method, credentials: "same-origin", headers: { "X-Magi-Request": "1" } };
    if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    return fetch(path, opt).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new ApiError(r.status, j.code || "error", j.error || ("Kesalahan " + r.status));
        return j;
      });
    });
  }

  /* ---------- util ---------- */
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function setText(node, text) { if (node.textContent !== text) node.textContent = text; }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function announce(msg) { $("srStatus").textContent = msg; } /* hanya perubahan status, tidak per token */
  function isNarrow() { return window.matchMedia("(max-width: 900px)").matches; }

  var BANNER_LABEL = { error: "✕ Galat", warn: "⚠ Perhatian", ok: "✓ Info" };
  function banner(msg, kind) {
    kind = kind || "warn";
    setText($("bannerLabel"), BANNER_LABEL[kind]);
    setText($("bannerText"), msg);
    $("banner").className = "banner " + kind;
    $("banner").hidden = false;
  }
  function hideBanner() { $("banner").hidden = true; }

  var lastFocus = null;
  function openDlg(dlg, opener) {
    lastFocus = opener || document.activeElement;
    var back = function () { dlg.removeEventListener("close", back); if (lastFocus && lastFocus.focus) lastFocus.focus(); };
    dlg.addEventListener("close", back);
    dlg.showModal();
  }

  /* ---------- diagram unit (hanya nama + status) ---------- */
  function buildDiagram() {
    var d = $("diagram"); clear(d);
    var svgNS = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
    var path = document.createElementNS(svgNS, "path");
    path.setAttribute("d", "M50 25 L17 75 M50 25 L83 75 M17 75 L83 75");
    svg.appendChild(path); d.appendChild(svg);
    var used = {}, free = ["top", "left", "right"];
    S.personas.forEach(function (p) { if (POS[p.name]) used[POS[p.name]] = true; });
    free = free.filter(function (s) { return !used[s]; });
    S.personas.forEach(function (p) {
      var u = el("div", "unit"); u.dataset.agent = p.name; u.dataset.slot = POS[p.name] || free.shift() || "extra";
      u.appendChild(el("span", "unit-name", p.name));
      var st = el("span", "unit-state", "○ menunggu"); st.dataset.role = "state"; u.appendChild(st);
      d.appendChild(u);
    });
    var bar = $("cdBar"); clear(bar);
    for (var i = 0; i < 2 * S.names.length + 1; i++) bar.appendChild(document.createElement("i")); /* 6 respons + jawaban akhir */
  }

  function unitState(view, name) {
    var a = view && view.agents[name];
    if (!a) return "○ menunggu";
    if (view.active === name) return "▶ memproses";
    var all = [a.A.status, a.B.status];
    if (all.indexOf("truncated") >= 0) return "⚠ terpotong";
    if (all.indexOf("aborted") >= 0) return "■ terputus";
    if (all.indexOf("working") >= 0) return "▶ memproses";
    if (a.A.status === "complete" && a.B.status === "complete") return "✓ selesai";
    if (a.A.status === "complete") return "✓ A selesai";
    return "○ menunggu";
  }

  /* ---------- CENTRAL DOGMA ---------- */
  function renderBar() {
    var v = S.view, total = v ? v.total : 2 * Math.max(S.names.length, 1) + 1;
    var key = v ? v.status : "idle";
    setText($("cdStatus"), (STATUS_ICON[key] || "") + " " + (R.STATUS_LABEL[key] || key.toUpperCase()));
    setText($("cdStage"), v && v.stage && S.running ? v.stage + " · " + STAGE_TITLE[v.stage].toLowerCase() : "—");
    setText($("cdTurn"), v && v.active && S.running ? (v.active === R.SYNTH ? "Menyusun jawaban akhir" : v.active + " memproses") : "—");
    var calls = v ? v.calls : 0;
    setText($("cdCalls"), calls + "/" + total);
    Array.prototype.forEach.call($("cdBar").children, function (seg, i) { seg.className = i < calls ? "on" : ""; seg.hidden = i >= total; });
    Array.prototype.forEach.call($("diagram").querySelectorAll(".unit"), function (u) {
      setText(u.querySelector("[data-role=state]"), unitState(v, u.dataset.agent));
      u.classList.toggle("active", !!(v && v.active === u.dataset.agent && S.running));
    });
    var stopFocused = document.activeElement === $("btnCancel") || document.activeElement === $("btnStop");
    $("btnCancel").hidden = !S.running; $("btnStop").hidden = !S.running; $("btnSend").hidden = S.running;
    if (!S.running && stopFocused) $("composerText").focus();
    setText($("modelName"), S.model || "belum dipilih");
    var o = S.ollama, c = $("connStatus");
    if (!o.checked) { c.dataset.ok = ""; setText($("connGlyph"), "○"); setText($("connText"), "memeriksa Ollama"); }
    else if (o.ok) { c.dataset.ok = "yes"; setText($("connGlyph"), "●"); setText($("connText"), "Ollama terhubung"); }
    else { c.dataset.ok = "no"; setText($("connGlyph"), "✕"); setText($("connText"), "Ollama tidak terhubung"); }
  }

  /* ---------- percakapan: pembangun DOM ---------- */
  function mkCycle(seq, user, status, dbId) {
    var root = el("article", "cycle"); root.setAttribute("aria-label", "Siklus " + seq);
    var ut = el("div", "user-turn"), head = el("div", "user-head");
    head.appendChild(el("span", "who", "Kamu"));
    var no = el("span", "cycle-no", "Siklus " + seq); head.appendChild(no);
    var tools = el("span", "tools"); head.appendChild(tools);
    var ptxt = el("p", "user-text", user);
    ut.appendChild(head); ut.appendChild(ptxt); root.appendChild(ut);
    var cyc = { root: root, no: no, tools: tools, userText: ptxt, stages: {}, replies: {}, note: null, id: ++S.uid, dbId: dbId || null, status: status, answer: null, extras: false };
    var dRoot = el("div", "disc"), dBtn = el("button", "disc-toggle"), dBody = el("div", "disc-body");
    dBtn.type = "button"; dBody.id = "disc-" + cyc.id; dBtn.setAttribute("aria-controls", dBody.id);
    var dCaret = el("span", "stage-caret", "▾"), dLabel = el("span", "disc-label", "Sembunyikan diskusi");
    dBtn.appendChild(dCaret); dBtn.appendChild(dLabel);
    dRoot.appendChild(dBtn); dRoot.appendChild(dBody); dRoot.hidden = true; root.appendChild(dRoot);
    cyc.disc = { root: dRoot, btn: dBtn, body: dBody, caret: dCaret, label: dLabel };
    dBtn.addEventListener("click", function () { setDiscOpen(cyc, cyc.disc.body.hidden); });
    setDiscOpen(cyc, true);
    setCycleStatus(cyc, status);
    return cyc;
  }
  function discCount(cyc) {
    return Object.keys(cyc.replies).filter(function (k) { return cyc.replies[k].stage !== "C"; }).length;
  }
  function setDiscOpen(cyc, open) {
    var d = cyc.disc;
    d.body.hidden = !open; d.btn.setAttribute("aria-expanded", open ? "true" : "false");
    setText(d.caret, open ? "▾" : "▸");
    setText(d.label, (open ? "Sembunyikan diskusi" : "Lihat diskusi") + " (" + discCount(cyc) + " respons)");
  }
  function setCycleStatus(cyc, status) { cyc.status = status; } /* status siklus ditampilkan di CENTRAL DOGMA dan catatan, bukan di pesan pengguna */
  function hasWorking(cyc, stage) {
    return Object.keys(cyc.replies).some(function (k) { return cyc.replies[k].stage === stage && cyc.replies[k].status === "working"; });
  }
  function setExpanded(stg, open) {
    stg.body.hidden = !open;
    stg.btn.setAttribute("aria-expanded", open ? "true" : "false");
    setText(stg.caret, open ? "▾" : "▸");
  }
  function ensureStage(cyc, stage) {
    if (cyc.stages[stage]) return cyc.stages[stage];
    var sec = el("section", "stage"); sec.dataset.stage = stage;
    var btn = el("button", "stage-toggle"); btn.type = "button";
    var bodyId = "stg-" + cyc.id + "-" + stage; btn.setAttribute("aria-controls", bodyId);
    var caret = el("span", "stage-caret", "▾");
    btn.appendChild(caret); btn.appendChild(el("span", "stage-chip", stage)); btn.appendChild(el("span", "stage-title", STAGE_TITLE[stage]));
    var meta = el("span", "stage-meta", ""); btn.appendChild(meta);
    var body = el("div", "stage-body"); body.id = bodyId;
    body.appendChild(el("p", "stage-hint", STAGE_HINT[stage]));
    var list = el("div", "replies"); body.appendChild(list);
    sec.appendChild(btn); sec.appendChild(body);
    var stg = { sec: sec, btn: btn, caret: caret, meta: meta, body: body, list: list, stage: stage };
    btn.setAttribute("aria-expanded", "true");
    btn.addEventListener("click", function () {
      if (hasWorking(cyc, stage)) { announce("Tahap " + stage + " sedang berjalan dan tidak bisa diciutkan."); return; }
      setExpanded(stg, stg.body.hidden);
    });
    cyc.disc.body.appendChild(sec); cyc.disc.root.hidden = false;
    cyc.stages[stage] = stg;
    return stg;
  }
  function updateStageMeta(cyc, stage) {
    var stg = cyc.stages[stage]; if (!stg) return;
    var done = 0;
    Object.keys(cyc.replies).forEach(function (k) { var r = cyc.replies[k]; if (r.stage === stage && r.status === "complete") done++; });
    setText(stg.meta, done + "/" + S.names.length);
    stg.btn.setAttribute("aria-disabled", hasWorking(cyc, stage) ? "true" : "false");
  }
  function mkReply(cyc, stage, agent) {
    var key = stage + "|" + agent;
    if (cyc.replies[key]) return cyc.replies[key];
    if (stage === "C") return mkAnswer(cyc);
    var stg = ensureStage(cyc, stage);
    var root = el("div", "reply"); root.dataset.agent = agent;
    var head = el("div", "reply-head"), mark = el("span", "mark"); mark.setAttribute("aria-hidden", "true");
    head.appendChild(mark); head.appendChild(el("span", "reply-name", agent));
    var state = el("span", "reply-state", ""); head.appendChild(state);
    var tools = el("span", "tools"); head.appendChild(tools);
    var p = el("p", "reply-text"), tn = document.createTextNode(""); p.appendChild(tn);
    root.appendChild(head); root.appendChild(p); stg.list.appendChild(root);
    var rep = { root: root, state: state, tn: tn, stage: stage, agent: agent, status: "working", tools: tools, textEl: p };
    cyc.replies[key] = rep;
    setDiscOpen(cyc, !cyc.disc.body.hidden);
    return rep;
  }
  function mkAnswer(cyc) {
    var root = el("section", "answer"); root.setAttribute("aria-label", "Jawaban MAGI");
    var head = el("div", "ans-head"), state = el("span", "reply-state", ""), tools = el("span", "tools");
    head.appendChild(el("h3", "ans-title", "Jawaban MAGI")); head.appendChild(state); head.appendChild(tools);
    var copy = el("button", "btn small", "Salin jawaban"); copy.type = "button"; copy.hidden = true; tools.appendChild(copy);
    var p = el("p", "answer-text"), tn = document.createTextNode(""); p.appendChild(tn);
    root.appendChild(head); root.appendChild(p);
    root.appendChild(el("p", "answer-foot", "Disusun dari keenam respons oleh model yang sama. Ini bukan fakta terverifikasi; periksa hal penting sendiri."));
    if (cyc.note) cyc.root.insertBefore(root, cyc.note); else cyc.root.appendChild(root);
    var rep = { root: root, state: state, tn: tn, stage: "C", agent: "MAGI", status: "working", tools: tools, textEl: p, copy: copy, isAnswer: true };
    copy.addEventListener("click", function () { copyText(rep.tn.data, copy); });
    cyc.replies["C|MAGI"] = rep; cyc.answer = rep;
    return rep;
  }
  function setReplyStatus(rep, status) {
    rep.status = status; rep.root.dataset.status = status; setText(rep.state, (rep.isAnswer ? ANS_STATE : REPLY_STATE)[status]);
    if (rep.copy) rep.copy.hidden = status !== "complete";
  }
  function copyText(text, btn) {
    var label = "Salin jawaban";
    function done(ok) {
      announce(ok ? "Jawaban disalin." : "Gagal menyalin.");
      setText(btn, ok ? "Tersalin ✓" : "Gagal menyalin");
      setTimeout(function () { setText(btn, label); }, 1800);
    }
    function fallback() {
      var ta = document.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      var ok = false; try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta); done(ok);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
    else fallback();
  }
  function addNote(cyc, error, label, text) {
    if (cyc.note) { cyc.root.removeChild(cyc.note); }
    var n = el("div", "note" + (error ? " error" : ""));
    n.appendChild(el("span", "note-label", label)); n.appendChild(el("span", "note-text", text));
    cyc.root.appendChild(n); cyc.note = n;
  }
  /* Ekstra untuk siklus yang sudah tersimpan: tombol Simpan ke ingatan dan daftar ingatan yang dipakai. */
  function attachExtras(cyc, c) {
    if (cyc.extras || !c || !c.id) return;
    cyc.extras = true; cyc.dbId = c.id;
    saveButton(cyc.tools, { cycle: c.id, part: "user", kind: "fact", owner: "shared", node: cyc.userText, text: function () { return c.user; }, from: "pesanmu" });
    (c.responses || []).forEach(function (r) {
      var rep = cyc.replies[r.stage + "|" + r.agent]; if (!rep) return;
      saveButton(rep.tools, { cycle: c.id, part: r.stage + ":" + r.agent, kind: "note", owner: r.agent, short: true, node: rep.textEl, text: function () { return rep.tn.data; }, from: "respons " + r.agent });
      memUseButton(rep, r.memory_ids || []);
    });
    var a = cyc.answer;
    if (a && c.synthesis) {
      saveButton(a.tools, { cycle: c.id, part: "C", kind: "note", owner: "shared", node: a.textEl, text: function () { return a.tn.data; }, from: "Jawaban MAGI" });
      memUseButton(a, c.synthesis.memory_ids || []);
      if (!(c.synthesis.memory_ids || []).length) {
        var none = el("span", "muted small-text", "Tanpa ingatan"); none.title = "Tidak ada ingatan yang dikirim pada permintaan jawaban akhir ini (tidak ada yang berlaku atau tidak ada yang dipilih)."; a.tools.appendChild(none);
      }
    }
  }
  function saveButton(host, opt) {
    var b = el("button", "btn small ghost", opt.short ? "Ingat" : "Simpan ke ingatan"); b.type = "button"; host.appendChild(b);
    b.setAttribute("aria-label", "Simpan ke ingatan: " + opt.from); b.title = "Simpan ke ingatan: " + opt.from;
    b.addEventListener("click", function () {
      var sel = window.getSelection ? window.getSelection() : null, picked = "";
      if (sel && !sel.isCollapsed && opt.node && opt.node.contains(sel.anchorNode) && opt.node.contains(sel.focusNode)) picked = sel.toString().trim();
      openMemDialog({ mode: "add", kind: opt.kind, owner: opt.owner, scope: "session", content: picked || opt.text(), lockKind: opt.part !== "user",
                      source: { source_cycle: opt.cycle, source_part: opt.part }, sourceText: "Dari " + opt.from + (picked ? " (bagian yang kamu blok)" : "") + ". Sunting seperlunya." , opener: b });
    });
  }
  function memUseButton(rep, ids) {
    if (!ids.length) return;
    var b = el("button", "btn small ghost", "Ingatan dipakai (" + ids.length + ")"); b.type = "button"; b.setAttribute("aria-expanded", "false");
    var box = el("div", "memuse"); box.hidden = true; rep.root.appendChild(box);
    rep.tools.appendChild(b);
    b.addEventListener("click", function () {
      var open = box.hidden;
      function draw() {
        clear(box); box.appendChild(el("p", "memuse-title", "Ingatan yang dikirim bersama prompt ini (data, bukan instruksi):"));
        ids.forEach(function (id) { box.appendChild(el("p", "memuse-item", memUseText(id))); });
      }
      if (open) loadMemories().then(draw); box.hidden = !open; b.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }
  function memUseText(id) {
    var m = S.memAll.filter(function (x) { return x.id === id; })[0];
    if (!m) return "#" + id + " (sudah dihapus)";
    var t = m.content.length > 90 ? m.content.slice(0, 90) + "…" : m.content;
    return "#" + id + " · " + KIND_LABEL[m.kind] + " · " + ownerLabel(m.owner) + " · " + (m.scope === "global" ? "Semua sesi" : "Sesi #" + m.session_id) + (m.status === "active" ? "" : " · nonaktif sekarang") + " · " + t;
  }
  function noteFor(cyc, status, error) {
    if (status === "failed") addNote(cyc, true, "✕ GAGAL", (error || "Alasan tidak diketahui.") + " Respons lengkap yang sudah ada tetap tersimpan; siklus tidak diulang otomatis.");
    else if (status === "stopped") addNote(cyc, false, "■ DIHENTIKAN", "Respons yang belum lengkap tidak disimpan. Ollama mungkin masih menghitung sesaat.");
    else if (status === "interrupted") addNote(cyc, true, "⚠ TERINTERUPSI", "Aplikasi ditutup saat siklus berjalan; respons yang belum lengkap tidak tersimpan.");
  }

  function renderStoredCycle(c) {
    var cyc = mkCycle(c.seq, c.user, c.status, c.id);
    (c.responses || []).slice().sort(function (a, b) { return a.position - b.position; }).forEach(function (r) {
      var rep = mkReply(cyc, r.stage, r.agent);
      rep.tn.data = r.text; setReplyStatus(rep, r.status === "truncated" ? "truncated" : "complete");
    });
    if (c.synthesis) {
      var a = mkReply(cyc, "C", "MAGI");
      a.tn.data = c.synthesis.text; setReplyStatus(a, c.synthesis.status === "truncated" ? "truncated" : "complete");
    }
    Object.keys(cyc.stages).forEach(function (st) { updateStageMeta(cyc, st); });
    /* Ada jawaban akhir: diskusi tertutup (tersedia lewat "Lihat diskusi"). Sesi lama tanpa jawaban akhir: diskusi terbuka. */
    setDiscOpen(cyc, !c.synthesis);
    noteFor(cyc, c.status, c.error);
    attachExtras(cyc, c);
    return cyc;
  }

  function renderThread(cycles) {
    clear(T.host); T.live = null; T.pend = {};
    var shown = cycles.filter(function (c) { return !(S.running && c.status === "running"); });
    shown.forEach(function (c) { T.host.appendChild(renderStoredCycle(c).root); });
    T.empty.hidden = shown.length > 0 || S.running;
    toBottom();
  }

  /* ---------- scroll ---------- */
  function nearBottom() { var t = T.scroller; return t.scrollHeight - t.scrollTop - t.clientHeight < NEAR; }
  function toBottom() { T.scroller.scrollTop = T.scroller.scrollHeight; T.stick = true; $("btnJump").hidden = true; }
  function grew() {
    if (T.stick) T.scroller.scrollTop = T.scroller.scrollHeight;
    else if (S.running) $("btnJump").hidden = false;
  }

  /* ---------- streaming ---------- */
  function queueToken(ev) {
    var k = ev.stage + "|" + ev.agent;
    T.pend[k] = (T.pend[k] || "") + ev.text;
    if (!T.timer) T.timer = setTimeout(flushTokens, FLUSH_MS);
  }
  function flushTokens() {
    if (T.timer) { clearTimeout(T.timer); T.timer = null; }
    var any = false;
    Object.keys(T.pend).forEach(function (k) {
      var rep = T.live && T.live.replies[k];
      if (rep) { rep.tn.appendData(T.pend[k]); any = true; }
    });
    T.pend = {};
    if (any) grew();
  }
  function nextSeq() { return S.cycles.filter(function (c) { return c.status !== "running"; }).length + 1; }

  function onEvent(ev) {
    var cyc = T.live;
    switch (ev.t) {
      case "run_start":
        T.live = mkCycle(nextSeq(), ev.user, "running"); T.host.appendChild(T.live.root); T.empty.hidden = true;
        T.stick = true; announce("Siklus dimulai."); grew(); break;
      case "agent_start": {
        if (!cyc) break; flushTokens();
        if (ev.stage !== "C") { var stg = ensureStage(cyc, ev.stage); if (stg.body.hidden) setExpanded(stg, true); }
        setReplyStatus(mkReply(cyc, ev.stage, ev.agent), "working"); updateStageMeta(cyc, ev.stage);
        announce(ev.stage === "C" ? "Menyusun jawaban akhir." : ev.agent + " memproses, tahap " + ev.stage + "."); grew(); break;
      }
      case "token": if (cyc) queueToken(ev); break;
      case "agent_done": case "agent_truncated": case "agent_abort": {
        if (!cyc) break; flushTokens();
        var rep = cyc.replies[ev.stage + "|" + ev.agent];
        if (rep) setReplyStatus(rep, ev.t === "agent_done" ? "complete" : ev.t === "agent_truncated" ? "truncated" : "aborted");
        updateStageMeta(cyc, ev.stage);
        if (ev.t === "agent_done" && ev.stage === "C") announce("Jawaban akhir siap.");
        else if (ev.t !== "agent_done") announce((ev.stage === "C" ? "Jawaban akhir" : ev.agent) + (ev.t === "agent_truncated" ? ": terpotong." : ": terputus."));
        grew(); break;
      }
      case "run_end":
        if (!cyc) break; flushTokens();
        setCycleStatus(cyc, ev.status); if (ev.seq) setText(cyc.no, "Siklus " + ev.seq); cyc.dbId = ev.cycle_id || cyc.dbId;
        noteFor(cyc, ev.status, ev.error);
        announce("Siklus " + (R.STATUS_LABEL[ev.status] || ev.status).toLowerCase() + "."); grew(); break;
    }
  }

  /* ---------- sesi (TERMINAL DOGMA) ---------- */
  function renderSessions() {
    var ul = $("sessionList"), top = ul.scrollTop;
    var fid = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.sid : null;
    clear(ul);
    $("sessionEmpty").hidden = S.sessions.length > 0;
    S.sessions.forEach(function (s) {
      var li = document.createElement("li");
      var b = el("button", "session"); b.type = "button"; b.dataset.sid = String(s.id); b.disabled = S.running;
      if (s.current) b.setAttribute("aria-current", "true");
      b.title = s.created_at ? new Date(s.created_at).toLocaleString() : "";
      b.appendChild(el("span", "s-top", "#" + s.id + " · " + s.cycles + " siklus" + (s.current ? " · aktif" : "")));
      b.appendChild(el("span", "s-prev", s.first_message || "(kosong)"));
      b.addEventListener("click", function () { selectSession(s.id); });
      li.appendChild(b); ul.appendChild(li);
    });
    ul.scrollTop = top;
    if (fid) { var f = ul.querySelector('[data-sid="' + fid + '"]'); if (f && !f.disabled) f.focus(); }
  }

  function selectSession(id) {
    if (S.running) return;
    if (id === S.sessionId) { closeDrawer(); $("composerText").focus(); return; }
    api("POST", "/api/session/load", { id: id }).then(function () { return refreshState(false); })
      .then(function () { hideBanner(); renderThread(S.cycles); renderBar(); renderSessions(); closeDrawer(); $("composerText").focus(); })
      .catch(function (e) { banner(e.message, "error"); });
  }
  function newSession() {
    if (S.running) return;
    api("POST", "/api/session/new", {}).then(function () { return refreshState(false); })
      .then(function () { S.view = null; hideBanner(); renderThread([]); renderBar(); renderSessions(); closeDrawer(); $("composerText").focus(); })
      .catch(function (e) { banner(e.message, "error"); });
  }

  function setCollapsed(on) {
    $("app").classList.toggle("sb-collapsed", on);
    $("btnExpand").hidden = !on; $("btnExpand").setAttribute("aria-expanded", on ? "false" : "true");
    $("btnCollapse").setAttribute("aria-expanded", on ? "false" : "true");
    try { localStorage.setItem("magi.sb", on ? "1" : "0"); } catch (e) { /* abaikan */ }
  }
  function openDrawer() {
    $("terminalDogma").classList.add("open"); $("scrim").hidden = false;
    $("btnDogmaToggle").setAttribute("aria-expanded", "true"); $("btnNewSession").focus();
  }
  function closeDrawer(restore) {
    if (!$("terminalDogma").classList.contains("open")) return;
    $("terminalDogma").classList.remove("open"); $("scrim").hidden = true;
    $("btnDogmaToggle").setAttribute("aria-expanded", "false");
    if (restore) $("btnDogmaToggle").focus();
  }

  /* ---------- state ---------- */
  function applyState(st) {
    S.personas = st.personas; S.names = st.personas.map(function (p) { return p.name; });
    S.settings = st.settings; S.model = st.model; S.ollama = st.ollama && st.ollama.checked ? st.ollama : S.ollama;
    S.sessionId = st.session_id; S.cycles = st.cycles; S.sessions = st.sessions;
    S.dbPath = st.db_path; S.configPath = st.config_path;
    if ($("diagram").querySelectorAll(".unit").length !== S.personas.length) buildDiagram();
    if ($("memOwner").options.length !== S.names.length + 2) buildOwnerOptions();
  }
  function refreshState(keepView) {
    return api("GET", "/api/state").then(function (st) {
      applyState(st);
      if (!keepView) {
        var last = null;
        st.cycles.forEach(function (c) { if (!(st.active && c.status === "running")) last = c; });
        S.view = last ? R.fromCycle(last, S.names) : null;
      }
      return st;
    });
  }

  /* ---------- mengikuti siklus (long-poll) ---------- */
  function follow(runId) {
    var token = ++S.follow;
    S.running = true; S.runId = runId; S.view = R.emptyView(S.names, true);
    var after = 0, fails = 0;
    renderBar(); renderSessions();
    function step() {
      if (token !== S.follow) return;
      api("GET", "/api/events?run=" + runId + "&after=" + after + "&wait=10").then(function (r) {
        fails = 0;
        if (r.gone) return finish();
        r.events.forEach(function (ev) { R.apply(S.view, ev); onEvent(ev); });
        after = r.next;
        renderBar();
        if (r.done) return finish();
        step();
      }).catch(function (e) {
        fails += 1;
        if (e instanceof ApiError && e.status === 403) { banner("Akses ditolak. Buka ulang MAGI lewat alamat yang dicetak di terminal.", "error"); return; }
        if (fails > 6) { banner("Koneksi ke server MAGI terputus. Siklus mungkin masih berjalan di server; muat ulang halaman untuk menyambung kembali.", "error"); S.running = false; renderBar(); renderSessions(); return; }
        setTimeout(step, 600 * fails);
      });
    }
    step();
  }
  function finish() {
    flushTokens(); S.running = false;
    var live = T.live;
    refreshState(true).then(function () {
      renderBar(); renderSessions();
      if (live && live.dbId) {
        var c = S.cycles.filter(function (x) { return x.id === live.dbId; })[0];
        loadMemories().then(function () { attachExtras(live, c); }); /* tombol ingatan ditambahkan di tempat; tampilan tidak dibangun ulang */
      }
    }).catch(function () { renderBar(); renderSessions(); });
    renderBar();
  }

  /* ---------- composer ---------- */
  var hintTimer = null;
  function hint(msg, warn) {
    var h = $("composerHint"); h.textContent = msg; h.classList.toggle("warn", !!warn);
    clearTimeout(hintTimer);
    hintTimer = setTimeout(function () { h.textContent = "Enter kirim · Shift+Enter baris baru"; h.classList.remove("warn"); }, 4000);
  }
  function fit() { var ta = $("composerText"); ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight + 2, 168) + "px"; }
  function trySend() {
    var ta = $("composerText"), t = ta.value;
    if (!t.trim()) return;
    if (S.running) { hint("Siklus sedang berjalan. Tunggu selesai atau tekan Berhenti.", true); return; }
    hideBanner();
    api("POST", "/api/send", { text: t }).then(function (r) {
      S.sessionId = r.session_id; ta.value = ""; fit(); T.stick = true;
      follow(r.run_id); ta.focus();
    }).catch(function (e) {
      banner(e.message || "Gagal mengirim.", e.code === "busy" ? "warn" : "error");
      if (e.code === "busy") refreshState(true).then(function (st) { if (st.active) follow(st.active.run_id); });
    });
  }
  function stop() {
    api("POST", "/api/cancel", {}).then(function () { announce("Menghentikan siklus."); }).catch(function (e) { banner(e.message, "error"); });
  }

  /* ---------- model ---------- */
  var OLLAMA_HELP = "Pastikan Ollama aktif (`ollama serve` atau aplikasi Ollama), lalu tekan Segarkan. Pasang model sendiri dengan `ollama pull <model>`; MAGI tidak mengunduh apa pun.";
  function checkOllama(openIfNeeded) {
    return api("GET", "/api/models").then(function (st) {
      S.ollama = st;
      if (st.ok && st.model_ok === false && S.settings.model) banner("Model '" + S.settings.model + "' tidak ada di Ollama. Pilih model lain di menu Model.", "warn");
      else if (!st.ok) banner("Ollama tidak bisa dihubungi: " + (st.error || "") + " " + OLLAMA_HELP, "error");
      else if (st.none_installed) banner("Ollama aktif tetapi belum ada model terpasang. Jalankan `ollama pull <model>` sendiri, lalu tekan Segarkan di menu Model.", "warn");
      return api("GET", "/api/state").then(function (s) {
        S.model = s.model; S.settings = s.settings; renderBar();
        if (openIfNeeded && st.need_choice && !S.autoModelPrompted) { S.autoModelPrompted = true; openModel(); }
        return st;
      });
    }).catch(function (e) { S.ollama = { checked: true, ok: false, error: e.message }; renderBar(); banner(e.message, "error"); });
  }
  function renderModelDialog() {
    var body = $("modelBody"); clear(body);
    var st = S.ollama;
    if (!st || !st.ok) {
      body.appendChild(el("p", "form-error", (st && st.error) ? st.error : "Belum diperiksa."));
      body.appendChild(el("p", "muted", OLLAMA_HELP)); return;
    }
    if (st.none_installed) { body.appendChild(el("p", "muted", "Belum ada model terpasang. " + OLLAMA_HELP)); return; }
    var ul = el("ul", "model-list");
    st.models.forEach(function (m) {
      var li = document.createElement("li"), b = el("button", "btn block", (m === S.model ? "✓ " : "") + m + (m === S.model ? " (aktif)" : ""));
      b.type = "button"; b.disabled = S.running; li.appendChild(b); ul.appendChild(li);
      b.addEventListener("click", function () {
        api("POST", "/api/model", { model: m }).then(function (r) { S.ollama = r; S.model = m; hideBanner(); renderBar(); renderModelDialog(); })
          .catch(function (e) { banner(e.message, "error"); });
      });
    });
    body.appendChild(ul);
    if (S.running) body.appendChild(el("p", "muted", "Model tidak bisa diganti saat siklus berjalan."));
  }
  function openModel() { renderModelDialog(); if (!$("dlgModel").open) openDlg($("dlgModel"), $("btnModel")); checkOllama(false).then(renderModelDialog); }

  /* ---------- pengaturan ---------- */
  function openSettings() {
    $("setEndpoint").value = S.settings.endpoint; $("setCtx").value = S.settings.num_ctx;
    $("setPredict").value = S.settings.num_predict; $("setNoThink").checked = !!S.settings.no_think;
    $("settingsError").hidden = true;
    setText($("pathDb"), S.dbPath || "—"); setText($("pathConfig"), S.configPath || "tidak disimpan");
    openDlg($("dlgSettings"), $("btnSettings"));
  }
  function saveSettings(ev) {
    ev.preventDefault();
    var patch = { endpoint: $("setEndpoint").value.trim(), num_ctx: parseInt($("setCtx").value, 10),
                  num_predict: parseInt($("setPredict").value, 10), no_think: $("setNoThink").checked };
    api("POST", "/api/settings", patch).then(function (r) {
      S.settings = r.settings; $("dlgSettings").close(); banner("Pengaturan disimpan; berlaku mulai siklus berikutnya.", "ok"); checkOllama(false);
    }).catch(function (e) { setText($("settingsError"), e.message); $("settingsError").hidden = false; });
  }

  /* ---------- ingatan (TERMINAL DOGMA) ---------- */
  function ownerLabel(o) { return o === "shared" ? "Bersama" : o; }
  function loadMemories() {
    return api("GET", "/api/memory").then(function (r) { S.memAll = r.memories; renderMemories(); return r; })
      .catch(function (e) { banner(e.message, "error"); });
  }
  function buildOwnerOptions() {
    var f = $("memOwner"), d = $("memOwnerSel"); clear(f); clear(d);
    var opts = [["", "Semua pemilik"], ["shared", "Bersama (ketiga agen)"]].concat(S.names.map(function (n) { return [n, "Hanya " + n]; }));
    opts.forEach(function (o) {
      var a = el("option", null, o[1]); a.value = o[0]; f.appendChild(a);
      if (o[0]) { var b = el("option", null, o[1]); b.value = o[0]; d.appendChild(b); }
    });
    f.value = S.memOwner;
  }
  function renderMemories() {
    var ul = $("memList"), fid = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.mem : null;
    clear(ul);
    var rows = S.memAll.filter(function (m) { return (!S.memOwner || m.owner === S.memOwner) && (S.memInactive || m.status === "active"); });
    rows.sort(function (a, b) { return (a.auto ? 1 : 0) - (b.auto ? 1 : 0) || b.id - a.id; }); /* yang kamu simpan sendiri dulu, lalu posisi otomatis */
    var empty = $("memEmpty"); empty.hidden = rows.length > 0;
    setText(empty, S.memAll.length ? "Tidak ada ingatan untuk filter ini." : "Belum ada ingatan. Pakai Simpan ke ingatan pada pesan atau respons, atau Tambah ingatan.");
    rows.forEach(function (m) {
      var li = el("li", "mem"); li.dataset.status = m.status;
      var body = el("p", "mem-text clamp", m.content); li.appendChild(body);
      if (m.content.length > 170) {
        var more = el("button", "btn small ghost more", "Selengkapnya"); more.type = "button"; more.setAttribute("aria-expanded", "false");
        more.addEventListener("click", function () {
          var open = body.classList.toggle("clamp"); /* clamp dilepas = terbuka */
          more.setAttribute("aria-expanded", open ? "false" : "true"); setText(more, open ? "Selengkapnya" : "Ringkas");
        });
        li.appendChild(more);
      }
      var kind = m.auto ? "Posisi otomatis" : KIND_LABEL[m.kind];
      li.appendChild(el("p", "mem-meta", "#" + m.id + " · " + kind + " · " + ownerLabel(m.owner) + " · " + (m.scope === "global" ? "Semua sesi" : "Sesi #" + m.session_id) + (m.status === "active" ? "" : " · NONAKTIF")));
      li.appendChild(el("p", "mem-src", "Sumber: " + m.source_text + " · " + (m.updated_at || "").slice(0, 10)));
      if (m.conflicts && m.conflicts.length) li.appendChild(el("p", "mem-warn", "⚠ Mungkin bertentangan dengan " + m.conflicts.map(function (i) { return "#" + i; }).join(", ") + ". Edit atau nonaktifkan salah satunya."));
      var act = el("div", "mem-actions");
      [["edit", "Edit"], ["toggle", m.status === "active" ? "Nonaktifkan" : "Aktifkan"], ["del", "Hapus"]].forEach(function (a) {
        var b = el("button", "btn small" + (a[0] === "del" ? " danger" : ""), a[1]); b.type = "button"; b.dataset.mem = a[0] + m.id;
        b.setAttribute("aria-label", a[1] + " ingatan " + m.id);
        b.addEventListener("click", function () { memAction(a[0], m, b); });
        act.appendChild(b);
      });
      li.appendChild(act); ul.appendChild(li);
    });
    if (fid) { var f = ul.querySelector('[data-mem="' + fid + '"]'); if (f) f.focus(); }
  }
  function memAction(kind, m, btn) {
    if (kind === "edit") {
      openMemDialog({ mode: "edit", id: m.id, kind: m.kind, owner: m.owner, scope: m.scope, sessionId: m.session_id, content: m.content, opener: btn,
                      sourceText: "Sumber: " + m.source_text + ". Mengedit tidak mengubah percakapan sumbernya." });
    } else if (kind === "toggle") {
      api("POST", "/api/memory/update", { id: m.id, status: m.status === "active" ? "superseded" : "active" })
        .then(function (r) { showConflicts(r, "toggle"); return loadMemories(); }).catch(function (e) { banner(e.message, "error"); });
    } else {
      var yes = $("btnConfirmYes");
      setText($("confirmText"), "Hapus ingatan #" + m.id + "? Hanya ingatan ini yang dihapus. Pesan dan respons di percakapan tetap ada, dan agen tidak memakainya lagi mulai siklus berikutnya. " +
              "Penghapusan tidak bisa dibatalkan; bila ragu, pilih Nonaktifkan.");
      yes.onclick = function () {
        api("POST", "/api/memory/delete", { id: m.id }).then(function (r) { $("dlgConfirm").close(); banner(r.note, "ok"); return loadMemories(); })
          .catch(function (e) { $("dlgConfirm").close(); banner(e.message, "error"); });
      };
      openDlg($("dlgConfirm"), btn);
    }
  }
  /* Ringkasan apa yang tersimpan: jenis, pemilik, dan lingkup yang BENAR-BENAR dipilih. */
  function memSummary(m) {
    var scope = m.scope === "global" ? "Semua sesi" : "Sesi #" + m.session_id + " saja";
    return "#" + m.id + " (" + (m.auto ? "Posisi otomatis" : KIND_LABEL[m.kind]) + " · " + ownerLabel(m.owner) + " · " + scope + ")";
  }
  function showConflicts(r, verb) {
    var m = r && r.memory, what = m ? "Ingatan " + memSummary(m) : "Ingatan";
    if (verb === "toggle" && m) { banner(what + (m.status === "active" ? " diaktifkan." : " dinonaktifkan.") + " Berlaku mulai siklus berikutnya.", "ok"); return; }
    if (r && r.conflicts && r.conflicts.length) banner(what + " tersimpan, tetapi mungkin bertentangan dengan " + r.conflicts.map(function (c) { return "#" + c.id; }).join(", ") + ". Buka tab Ingatan lalu edit atau nonaktifkan salah satunya.", "warn");
    else if (m && m.scope === "session") banner(what + " tersimpan. Hanya dibaca di sesi ini; sesi baru tidak akan melihatnya. Pakai Edit bila maksudmu Semua sesi.", "ok");
    else banner(what + " tersimpan. Dibaca di semua sesi mulai siklus berikutnya.", "ok");
  }
  var PREF_RE = /lebih suka|preferensi|jawab(?:an)?\s+(?:yang\s+)?(?:singkat|panjang|santai|formal|detail|ringkas)|gaya\s+(?:bicara|jawab|bahasa)|bahasa\s+(?:indonesia|santai|formal)|panggil\s+(?:aku|gua|gue|saya)|santai|formal/i;
  function getScope() { var c = document.querySelector("input[name=memScope]:checked"); return c ? c.value : ""; }
  function setScope(v) { $("memScopeSession").checked = v === "session"; $("memScopeGlobal").checked = v === "global"; updateScopeHint(); }
  function updateScopeHint() { $("memScopeHint").hidden = !(PREF_RE.test($("memContent").value) && getScope() !== "global"); }
  var MD = { mode: "add", id: null, source: null };
  function openMemDialog(o) {
    MD.mode = o.mode; MD.id = o.id || null; MD.source = o.source || null;
    setText($("dmemTitle"), o.mode === "edit" ? "Edit ingatan #" + o.id : "Simpan ke ingatan");
    var c = o.content || "", note = o.sourceText || "";
    if (c.length > MEM_MAX) { c = c.slice(0, MEM_MAX).replace(/\s+\S*$/, ""); note += " Teks dipotong ke " + MEM_MAX + " karakter."; }
    $("memContent").value = c; $("memKind").value = o.kind; $("memKind").disabled = !!o.lockKind || o.mode === "edit";
    $("memOwnerSel").value = o.owner;
    /* Opsi "Sesi ini" hanya bila ada sesi untuk dirujuk: sesi aktif, sesi asal pesan/respons, atau sesi asal ingatan (edit). */
    var sid = o.mode === "edit" ? o.sessionId : (o.source ? null : S.sessionId), hasSession = o.mode === "edit" ? o.scope === "session" || S.sessionId != null : (!!o.source || S.sessionId != null);
    setText($("memScopeSessionLabel"), o.source && o.mode === "add" ? "Sesi asal pesan ini saja" : "Sesi ini saja" + (sid != null ? " (#" + sid + ")" : ""));
    $("memScopeSession").disabled = !hasSession;
    setScope(hasSession ? o.scope : "global");
    var src = $("memSource"); src.hidden = !note; setText(src, note);
    $("memError").hidden = true;
    openDlg($("dlgMemory"), o.opener || $("btnMemAdd"));
  }
  function submitMemory(ev) {
    ev.preventDefault();
    var body = { content: $("memContent").value, kind: $("memKind").value, owner: $("memOwnerSel").value, scope: getScope() }, req;
    if (MD.mode === "edit") { body.id = MD.id; delete body.kind; req = api("POST", "/api/memory/update", body); }
    else { if (MD.source) { body.source_cycle = MD.source.source_cycle; body.source_part = MD.source.source_part; } req = api("POST", "/api/memory/add", body); }
    if (!body.scope) { setText($("memError"), "Pilih dulu lingkupnya: Sesi ini saja atau Semua sesi."); $("memError").hidden = false; return; }
    req.then(function (r) { $("dlgMemory").close(); announce("Ingatan disimpan."); showConflicts(r); return loadMemories(); })
      .catch(function (e) { setText($("memError"), e.message); $("memError").hidden = false; });
  }
  function selectTab(name, focus) {
    var sesi = name === "sesi";
    $("tabSesi").setAttribute("aria-selected", sesi ? "true" : "false"); $("tabSesi").tabIndex = sesi ? 0 : -1;
    $("tabIngatan").setAttribute("aria-selected", sesi ? "false" : "true"); $("tabIngatan").tabIndex = sesi ? -1 : 0;
    $("panelSesi").hidden = !sesi; $("panelIngatan").hidden = sesi;
    if (!sesi) loadMemories();
    if (focus) (sesi ? $("tabSesi") : $("tabIngatan")).focus();
  }

  /* ---------- init ---------- */
  function init() {
    T.scroller = $("thread"); T.host = $("cycles"); T.empty = $("emptyState");
    T.scroller.addEventListener("scroll", function () { T.stick = nearBottom(); if (T.stick) $("btnJump").hidden = true; }, { passive: true });
    $("btnJump").addEventListener("click", function () { toBottom(); });

    var ta = $("composerText");
    $("composer").addEventListener("submit", function (ev) { ev.preventDefault(); trySend(); });
    ta.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing && ev.keyCode !== 229) { ev.preventDefault(); trySend(); }
    });
    ta.addEventListener("input", fit);
    $("btnCancel").addEventListener("click", stop); $("btnStop").addEventListener("click", stop);
    $("btnNewSession").addEventListener("click", newSession);
    $("tabSesi").addEventListener("click", function () { selectTab("sesi"); });
    $("tabIngatan").addEventListener("click", function () { selectTab("ingatan"); });
    [$("tabSesi"), $("tabIngatan")].forEach(function (t) {
      t.addEventListener("keydown", function (ev) {
        if (ev.key === "ArrowRight" || ev.key === "ArrowLeft" || ev.key === "Home" || ev.key === "End") { ev.preventDefault(); selectTab(t === $("tabSesi") ? "ingatan" : "sesi", true); }
      });
    });
    $("btnMemAdd").addEventListener("click", function () {
      openMemDialog({ mode: "add", kind: "fact", owner: "shared", scope: S.sessionId != null ? "session" : "global", content: "", opener: $("btnMemAdd"),
                      sourceText: "Tulis hal tentang dirimu yang ingin diingat, dengan kata-katamu sendiri." });
    });
    $("memOwner").addEventListener("change", function () { S.memOwner = $("memOwner").value; renderMemories(); });
    $("memInactive").addEventListener("change", function () { S.memInactive = $("memInactive").checked; renderMemories(); });
    $("memoryForm").addEventListener("submit", submitMemory);
    $("memContent").addEventListener("input", updateScopeHint);
    [$("memScopeSession"), $("memScopeGlobal")].forEach(function (r) { r.addEventListener("change", updateScopeHint); });
    $("btnHintGlobal").addEventListener("click", function () { setScope("global"); $("memScopeGlobal").focus(); announce("Lingkup dipilih: Semua sesi."); });
    $("btnMemCancel").addEventListener("click", function () { $("dlgMemory").close(); });
    $("btnConfirmNo").addEventListener("click", function () { $("dlgConfirm").close(); });

    $("btnHelp").addEventListener("click", function () { openDlg($("dlgHelp"), $("btnHelp")); });
    $("btnBadge").addEventListener("click", function () { openDlg($("dlgHelp"), $("btnBadge")); });
    $("btnHelpClose").addEventListener("click", function () { $("dlgHelp").close(); });
    $("btnModel").addEventListener("click", openModel);
    $("btnModelRefresh").addEventListener("click", function () { checkOllama(false).then(renderModelDialog); });
    $("btnModelClose").addEventListener("click", function () { $("dlgModel").close(); });
    $("btnSettings").addEventListener("click", openSettings);
    $("btnSettingsClose").addEventListener("click", function () { $("dlgSettings").close(); });
    $("settingsForm").addEventListener("submit", saveSettings);
    $("bannerClose").addEventListener("click", hideBanner);

    $("btnCollapse").addEventListener("click", function () { setCollapsed(true); $("btnExpand").focus(); });
    $("btnExpand").addEventListener("click", function () { setCollapsed(false); $("btnCollapse").focus(); });
    $("btnDogmaToggle").addEventListener("click", function () { $("terminalDogma").classList.contains("open") ? closeDrawer(true) : openDrawer(); });
    $("btnDrawerClose").addEventListener("click", function () { closeDrawer(true); });
    $("scrim").addEventListener("click", function () { closeDrawer(true); });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && $("terminalDogma").classList.contains("open")) { ev.preventDefault(); closeDrawer(true); } });
    try { if (localStorage.getItem("magi.sb") === "1") setCollapsed(true); } catch (e) { /* abaikan */ }

    refreshState(false).then(function (st) {
      buildDiagram();
      if (st.interrupted_on_open) banner(st.interrupted_on_open + " siklus dari sebelumnya ditandai 'terinterupsi' (aplikasi ditutup saat berjalan).", "warn");
      (st.notes || []).forEach(function (n) { banner(n, "warn"); });
      S.running = !!st.active;
      renderThread(S.cycles); renderBar(); renderSessions();
      if (st.active) follow(st.active.run_id);
      checkOllama(true); loadMemories();
    }).catch(function (e) { banner(e.message || "Tidak bisa terhubung ke server MAGI.", "error"); });
  }

  init();
})();

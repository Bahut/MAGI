// Verifikasi GUI dengan MODEL ASLI (Ollama sungguhan) di Chrome headless. Pakai: node check_real.js <url> <outdir> [berkas-payload-debug]
// Database dan konfigurasi sementara; pesan uji fiktif.
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const [, , URL_, OUT, PAYLOADS] = process.argv;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const port = 9400 + Math.floor(Math.random() * 400);
  const prof = fs.mkdtempSync("/tmp/chrome-prof-");
  const chrome = spawn("google-chrome", ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, "--no-first-run", "--disable-gpu", "--no-sandbox", "about:blank"], { stdio: "ignore" });
  let targets;
  for (let i = 0; i < 60; i++) { try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); if (targets.find((t) => t.type === "page")) break; } catch (e) {} await sleep(200); }
  const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0; const pend = new Map(); const errors = [];
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); }
    if (d.method === "Runtime.exceptionThrown") errors.push("exception: " + d.params.exceptionDetails.text + " " + (d.params.exceptionDetails.exception?.description || ""));
    if (d.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(d.params.type)) errors.push("console." + d.params.type + ": " + d.params.args.map((a) => a.value || a.description).join(" "));
    if (d.method === "Log.entryAdded" && d.params.entry.level === "error") errors.push("log: " + d.params.entry.text + " " + (d.params.entry.url || ""));
  };
  const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400)); return r.result.result.value; };
  const shot = async (name, full = false) => { const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: full }); fs.writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.result.data, "base64")); };
  const view = (w, h, o = {}) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: o.dsf || 1, mobile: !!o.mobile });
  const waitFor = async (expr, ms = 30000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await ev(expr)) return true; await sleep(100); } return false; };
  const key = async (k, o = {}) => {
    const base = { key: k, code: o.code || k, windowsVirtualKeyCode: o.vk || 0, modifiers: o.mod || 0 };
    await send("Input.dispatchKeyEvent", { type: "keyDown", ...base, ...(o.text ? { text: o.text } : {}) });
    await send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  };
  const typeText = (t) => send("Input.insertText", { text: t });
  const fakeCount = async () => (await (await fetch(`http://127.0.0.1:${FAKE}/_count`)).json()).chat;
  const metrics = () => ev(`(() => { const r = (s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {top: Math.round(b.top), bottom: Math.round(b.bottom), left: Math.round(b.left), right: Math.round(b.right), w: Math.round(b.width), h: Math.round(b.height)}; };
    const de = document.documentElement; const c = r('#composer'), t = r('#thread');
    return JSON.stringify({vw: innerWidth, vh: innerHeight, hscroll: de.scrollWidth > de.clientWidth + 1, pageScroll: de.scrollHeight > de.clientHeight + 1, header: r('.topbar'), central: r('.central'), diagram: r('#diagram'), sidebar: r('#terminalDogma'), thread: t, composer: c,
      composerVisible: !!c && c.top >= 0 && c.bottom <= innerHeight + 1, inputVisible: (() => { const b = document.getElementById('composerText').getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight + 1; })(),
      centralFrac: +(((r('.central')||{h:0}).h + (r('.topbar')||{h:0}).h) / innerHeight).toFixed(3), diagramFrac: +(((r('#diagram')||{h:0}).h) / innerHeight).toFixed(3)}); })()`).then(JSON.parse);
  const snap = () => ev(`JSON.stringify({status: cdStatus.textContent, stage: cdStage.textContent, turn: cdTurn.textContent, calls: cdCalls.textContent, stop: !btnStop.hidden, send: !btnSend.hidden, jump: !btnJump.hidden, conn: connText.textContent, model: modelName.textContent, banner: banner.hidden ? '' : bannerLabel.textContent + ' ' + bannerText.textContent, cycles: document.querySelectorAll('#cycles .cycle').length, units: [...document.querySelectorAll('.unit')].map(u => u.dataset.agent + ':' + u.querySelector('.unit-state').textContent), active: document.activeElement && (document.activeElement.id || document.activeElement.className || document.activeElement.tagName)})`).then(JSON.parse);
  const dist = () => ev(`(() => { const t = document.getElementById('thread'); return Math.round(t.scrollHeight - t.scrollTop - t.clientHeight); })()`);
  const sendMsg = async (text) => { await ev(`(() => { const ta = document.getElementById('composerText'); ta.focus(); ta.value = ${JSON.stringify(text)}; ta.dispatchEvent(new Event('input')); document.getElementById('composer').requestSubmit(); return 1; })()`); };
  const R = { checks: {} }; const ok = (k, v, extra) => { R.checks[k] = extra === undefined ? !!v : { pass: !!v, ...extra }; };

  await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");

  const txt = (s) => ev(`(document.querySelector(${JSON.stringify(s)}) || {}).textContent || ''`);
  const q = (s) => ev(`document.querySelectorAll(${JSON.stringify(s)}).length`);
  try {
    await view(1366, 768);
    await send("Page.navigate", { url: URL_ }); await sleep(2500);
    ok("R0 Ollama terhubung dan model terpilih", (await txt("#connText")).includes("terhubung") && (await txt("#modelName")) !== "belum dipilih", { conn: await txt("#connText"), model: await txt("#modelName") });
    const t0 = Date.now();
    await sendMsg("Aku sedih banget, nilai ujianku cuma 70 padahal sudah belajar seminggu penuh.");
    ok("R1 siklus berjalan", await waitFor("cdStatus.textContent.includes('BERJALAN')", 15000));
    const turns = new Set();
    for (let i = 0; i < 900; i++) { turns.add(await txt("#cdTurn")); const st = await txt("#cdStatus"); if (!st.includes("BERJALAN")) break; await sleep(200); }
    R.seconds = Math.round((Date.now() - t0) / 1000);
    const st = await snap(); R.final = st;
    ok("R2 siklus selesai dengan model asli (bukan GAGAL)", st.status.includes("SELESAI"), st);
    ok("R3 progres 7/7 dan tahap C tampil 'Menyusun jawaban akhir'", st.calls === "7/7" && [...turns].some((t) => t.includes("Menyusun jawaban akhir")), { calls: st.calls, turns: [...turns] });
    const ans = await txt(".answer-text");
    R.jawaban = ans;
    ok("R4 kartu Jawaban MAGI berisi teks, tombol Salin tampil", ans.length > 40 && !(await ev("document.querySelector('.answer .btn:not(.ghost)').hidden")), { len: ans.length });
    ok("R5 enam respons di diskusi (terbuka setelah siklus hidup)", (await q(".disc-body .reply")) === 6 && (await ev("!document.querySelector('.disc-body').hidden")));
    await shot("r1_siklus_asli");
    await send("Page.reload"); await sleep(2500);
    ok("R6 setelah reload: satu siklus, satu jawaban, teks sama, diskusi tertutup", (await q("#cycles .cycle")) === 1 && (await q(".answer")) === 1 && (await txt(".answer-text")) === ans && (await ev("document.querySelector('.disc-body').hidden")));
    // simpan ke ingatan dari pesan pengguna lalu hapus
    await ev("document.querySelector('.user-head .btn').click(); 1"); await sleep(300);
    await ev("memContent.value = 'Nilai ujianku 70 padahal belajar seminggu.'; memoryForm.requestSubmit(); 1"); await sleep(700);
    await ev("tabIngatan.click(); 1"); await sleep(600);
    const memTxt = await txt("#memList");
    ok("R7 ingatan dari pesan tersimpan dan tampil", memTxt.includes("Nilai ujianku 70"), { memTxt: memTxt.slice(0, 120) });
    await ev("[...document.querySelectorAll('#memList .mem')].find(m => m.textContent.includes('Nilai ujianku 70')).querySelector('[data-mem^=del]').click(); 1"); await sleep(300);
    await ev("btnConfirmYes.click(); 1"); await sleep(600);
    ok("R8 ingatan terhapus; transkrip tetap utuh", !(await txt("#memList")).includes("Nilai ujianku 70 padahal") && (await q(".answer")) === 1);
    await shot("r2_setelah_reload_ingatan");
    if (PAYLOADS) {
      // ===== S. preferensi lintas sesi: dialog -> sesi baru -> payload AKTUAL (rekaman --debug-payload)
      const PREF = "Aku lebih suka jawaban ringkas dengan nada formal.";
      await ev("tabIngatan.click(); 1"); await sleep(300); await ev("btnMemAdd.click(); 1"); await sleep(300);
      await ev(`(() => { const t = document.getElementById('memContent'); t.value = ${JSON.stringify(PREF)}; t.dispatchEvent(new Event('input')); return 1; })()`); await sleep(150);
      ok("S1 petunjuk preferensi muncul dan lingkup belum berubah sendiri", !(await ev("memScopeHint.hidden")) && (await ev("memScopeSession.checked")) && !(await ev("memScopeGlobal.checked")));
      await ev("btnHintGlobal.click(); 1"); await sleep(150);
      await ev("memoryForm.requestSubmit(); 1"); await sleep(800);
      const bn = await txt("#bannerText");
      ok("S2 konfirmasi menyebut pemilik dan lingkup yang dipilih", /Fakta · Bersama · Semua sesi/.test(bn), { bn });
      await ev("btnNewSession.click(); 1"); await sleep(500);
      const before = fs.existsSync(PAYLOADS) ? fs.readFileSync(PAYLOADS, "utf8").trim().split("\n").length : 0;
      await sendMsg("Gaya menjawab apa yang sudah kusimpan?");
      ok("S3 siklus sesi baru berjalan dengan model asli", await waitFor("cdStatus.textContent.includes('BERJALAN')", 15000));
      for (let i = 0; i < 900; i++) { if (!(await txt("#cdStatus")).includes("BERJALAN")) break; await sleep(200); }
      ok("S4 siklus sesi baru selesai", (await txt("#cdStatus")).includes("SELESAI"), await snap());
      const lines = fs.readFileSync(PAYLOADS, "utf8").trim().split("\n").slice(before).map((l) => JSON.parse(l));
      ok("S5 PAYLOAD AKTUAL: 7 request, semuanya memuat preferensi dan id ingatan", lines.length === 7 && lines.every((p) => p.messages[1].content.includes("jawaban ringkas dengan nada formal") && p.memory_ids.length >= 1), { n: lines.length });
      R.payload_pref = { jawaban: await txt(".answer-text") };
      await shot("r3_preferensi_sesi_baru");
      await ev("[...document.querySelectorAll('#cycles .cycle:last-child .tools .btn')].find(b => b.textContent.startsWith('Ingatan dipakai')).click(); 1"); await sleep(600);
      ok("S6 'Ingatan dipakai' menampilkan ingatan itu dengan pemilik dan lingkup", /Bersama · Semua sesi/.test(await txt("#cycles .cycle:last-child .memuse:not([hidden])")));
    }

  } catch (e) { R.exception = String(e); }
  R.errors = errors;
  R.summary = { pass: Object.values(R.checks).filter((v) => (v && v.pass !== undefined ? v.pass : v)).length, total: Object.keys(R.checks).length, failed: Object.entries(R.checks).filter(([, v]) => !(v && v.pass !== undefined ? v.pass : v)).map(([k]) => k) };
  fs.writeFileSync(`${OUT}/hasil_real.json`, JSON.stringify(R, null, 1));
  console.log(JSON.stringify(R.summary, null, 1)); console.log("errors:", JSON.stringify(R.errors)); if (R.exception) console.log("EXCEPTION:", R.exception);
  chrome.kill();
})();

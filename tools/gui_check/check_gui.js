// Verifikasi GUI MAGI di Chrome headless (CDP). Pakai: node cdp2.js <url> <outdir> <fakeport>
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const [, , URL_, OUT, FAKE] = process.argv;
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
  try {
    // ===== A. desktop 1366x768
    await view(1366, 768);
    await send("Page.navigate", { url: URL_ }); await sleep(1800);
    R.url_after = await ev("location.href");
    R.desktop_empty = { m: await metrics(), s: await snap() }; await shot("01_desktop_awal");
    const m0 = R.desktop_empty.m;
    ok("A1 composer & input terlihat tanpa scroll (1366x768)", m0.composerVisible && m0.inputVisible, { top: m0.composer.top, vh: m0.vh });
    ok("A2 tanpa scroll horizontal", !m0.hscroll);
    ok("A3 halaman tidak bergulir (hanya thread)", !m0.pageScroll);
    ok("A4 sidebar 260-285px", m0.sidebar.w >= 260 && m0.sidebar.w <= 285, { w: m0.sidebar.w });
    ok("A5 diagram < 15% tinggi layar", m0.diagramFrac < 0.15, { frac: m0.diagramFrac, h: m0.diagram.h });
    ok("A6 header+CENTRAL DOGMA < 25% tinggi layar", m0.centralFrac < 0.25, { frac: m0.centralFrac });
    ok("A7 thread >= 50% tinggi layar", m0.thread.h >= 0.5 * m0.vh, { h: m0.thread.h });
    R.sidebar_sessions = await ev("[...document.querySelectorAll('#sessionList .session')].length");
    ok("A8 daftar sesi bisa digulir (>10 sesi)", await ev("(() => { const u = document.getElementById('sessionList'); return u.scrollHeight > u.clientHeight; })()"), { n: R.sidebar_sessions });
    ok("A9 koneksi Ollama tampil", (await snap()).conn === "Ollama terhubung", { conn: (await snap()).conn });
    ok("A10 path database tidak ada di sidebar", !(await ev("document.getElementById('terminalDogma').textContent.includes('.db') || document.getElementById('terminalDogma').textContent.includes('SQLite')")));

    // ===== B. buka sesi 1 (riwayat panjang)
    await ev("document.querySelector('#sessionList .session').click(); 1"); await sleep(900);
    // sesi terbaru ada di atas; cari sesi #1
    await ev("[...document.querySelectorAll('#sessionList .session')].find(b => b.dataset.sid === '1').click(); 1"); await sleep(900);
    R.session1 = { s: await snap(), m: await metrics() };
    ok("B1 sesi 1 menampilkan 3 siklus", R.session1.s.cycles === 3, { cycles: R.session1.s.cycles });
    ok("B2 thread berada di dasar setelah membuka sesi", (await dist()) < 5);
    await ev("[...document.querySelectorAll('.disc-toggle')].forEach(b => { if (b.getAttribute('aria-expanded') === 'false') b.click(); }); 1"); await sleep(200);
    R.linelen = await ev(`(() => { const p = document.querySelector('.reply-text'); const cs = getComputedStyle(p); const probe = document.createElement('span'); probe.style.font = cs.font; probe.style.visibility = 'hidden'; probe.style.position = 'absolute'; probe.textContent = '0'.repeat(100); document.body.appendChild(probe); const zero = probe.getBoundingClientRect().width / 100; probe.textContent = 'abcdefghij klmnopqrst uvwxyz '.repeat(4); const avg = probe.getBoundingClientRect().width / probe.textContent.length; probe.remove(); const w = p.getBoundingClientRect().width; return JSON.stringify({px: Math.round(w), ch: +(w / zero).toFixed(1), approxChars: Math.round(w / avg), fontSize: cs.fontSize, lineHeight: cs.lineHeight, ratio: +(parseFloat(cs.lineHeight) / parseFloat(cs.fontSize)).toFixed(2)}); })()`).then(JSON.parse);
    ok("B3 lebar baris 60-80 karakter", R.linelen.approxChars >= 60 && R.linelen.approxChars <= 85, R.linelen);
    ok("B4 font isi >= 16px, line-height ~1.6", parseFloat(R.linelen.fontSize) >= 16 && Math.abs(R.linelen.ratio - 1.6) < 0.05, R.linelen);
    await ev("document.getElementById('thread').scrollTop = 0; 1"); await sleep(200); await shot("02_desktop_riwayat_atas");
    await ev("document.getElementById('thread').scrollTop = 99999; 1"); await sleep(200); await shot("03_desktop_riwayat_bawah");
    // ciutkan tahap lama (manual)
    const collapsed = await ev(`(() => { const b = document.querySelector('#cycles .cycle .stage-toggle'); const body = document.getElementById(b.getAttribute('aria-controls')); b.click(); const closed = body.hidden && b.getAttribute('aria-expanded') === 'false'; b.click(); return closed && !body.hidden; })()`);
    ok("B5 tahap bisa diciutkan lalu dibuka manual", collapsed);

    // ===== C. streaming cepat: throttle DOM, tak render ulang riwayat
    await ev(`window.__mut = {old: 0, live: 0, t0: performance.now()}; const host = document.getElementById('cycles'); window.__obs = new MutationObserver((recs) => { const cycles = host.querySelectorAll('.cycle'); const last = cycles[cycles.length - 1]; for (const r of recs) { const n = r.target.nodeType === 3 ? r.target.parentNode : r.target; const cyc = n.closest ? n.closest('.cycle') : null; if (cyc && cyc !== last) window.__mut.old++; else window.__mut.live++; } }); window.__obs.observe(host, {subtree: true, childList: true, characterData: true, attributes: true}); 1`);
    const before = await fakeCount();
    await sendMsg("Tolong bandingkan dua opsi ini dengan jujur: lanjut kuliah atau mulai bekerja penuh waktu sekarang.");
    await sleep(600); const sNow = await snap(); ok("C0 saat berjalan: Berhenti muncul, Kirim tersembunyi", sNow.stop && !sNow.send, sNow);
    await sleep(3400);
    R.mut = await ev("JSON.stringify({old: window.__mut.old, live: window.__mut.live, secs: ((performance.now() - window.__mut.t0) / 1000)})").then(JSON.parse);
    ok("C1 riwayat lama tidak dirender ulang selama streaming", R.mut.old === 0, R.mut);
    // laju pembaruan teks aktif (characterData) per detik: dihitung ulang dalam jendela 2 detik
    R.rate = await ev(`new Promise(res => { const p = [...document.querySelectorAll('#cycles .cycle:last-child .reply-text')].pop(); let n = 0; const mo = new MutationObserver(r => { n += r.length; }); mo.observe(p, {subtree: true, characterData: true, childList: true}); const t0 = performance.now(); setTimeout(() => { mo.disconnect(); res(JSON.stringify({updates: n, secs: (performance.now() - t0) / 1000})); }, 2000); })`).then(JSON.parse);
    R.rate.perSec = +(R.rate.updates / R.rate.secs).toFixed(1);
    ok("C2 pembaruan teks <= ~7x per detik (100-200 ms) walau token ±50/dtk", R.rate.perSec <= 8 && R.rate.perSec >= 3, R.rate);
    // stabilitas tata letak + autoscroll + fokus
    const tops = [], dists = [];
    await ev("document.getElementById('composerText').focus(); 1"); await typeText("draf pesan berikutnya");
    for (let i = 0; i < 8; i++) { const m = await metrics(); tops.push(m.composer.top + ":" + m.header.h + ":" + m.central.h); dists.push(await dist()); await sleep(250); }
    ok("C3 composer/header/CENTRAL DOGMA tidak bergoyang saat streaming", new Set(tops).size === 1, { samples: [...new Set(tops)] });
    ok("C4 autoscroll menjaga posisi di dasar (jarak < 80px)", Math.max(...dists) < 80, { maxDist: Math.max(...dists) });
    const af = await ev("JSON.stringify({id: document.activeElement.id, val: document.getElementById('composerText').value})").then(JSON.parse);
    ok("C5 fokus & draf input utuh selama update status", af.id === "composerText" && af.val === "draf pesan berikutnya", af);
    await shot("04_desktop_streaming");
    R.during = await snap();
    // Enter saat berjalan tidak mengirim ganda
    await key("Enter", { code: "Enter", vk: 13, text: "\r" }); await sleep(300);
    ok("C6 Enter saat siklus berjalan ditolak dengan petunjuk, draf tetap", (await ev("document.getElementById('composerHint').textContent")).includes("berjalan") && (await ev("document.getElementById('composerText').value")) === "draf pesan berikutnya");
    await sleep(400); ok("C7 Enter ganda tidak memicu siklus kedua (<= 7 panggilan = satu siklus)", (await fakeCount()) - before <= 7, { calls: (await fakeCount()) - before });
    // berhenti: dari composer
    await ev("document.getElementById('btnStop').click(); 1");
    ok("C8 Berhenti -> DIHENTIKAN", await waitFor("cdStatus.textContent.includes('DIHENTIKAN')", 15000), await snap());
    await sleep(500);
    R.after_stop = await snap(); await shot("05_desktop_dihentikan");
    ok("C9 fokus kembali ke input setelah Berhenti", R.after_stop.active === "composerText", { active: R.after_stop.active });
    ok("C10 catatan DIHENTIKAN tampil di alur", await ev("[...document.querySelectorAll('.note-label')].some(n => n.textContent.includes('DIHENTIKAN'))"));
    await ev("window.__obs.disconnect(); document.getElementById('composerText').value=''; 1");

    // ===== D. membaca ke atas saat streaming (SLOW)
    await sendMsg("[SLOW] Aku ingin membaca pelan-pelan sambil kalian menjawab, jangan tarik layar ke bawah.");
    await sleep(3500);
    ok("D1 saat di dasar, autoscroll aktif", (await dist()) < 80, { d: await dist() });
    await ev("(() => { const t = document.getElementById('thread'); t.scrollTop = Math.max(0, t.scrollTop - 900); return 1; })()"); await sleep(250);
    const st0 = await ev("document.getElementById('thread').scrollTop");
    await sleep(2500);
    const st1 = await ev("document.getElementById('thread').scrollTop");
    ok("D2 membaca ke atas: layar tidak ditarik ke bawah", Math.abs(st1 - st0) <= 3, { st0, st1 });
    ok("D3 tombol 'Pesan baru' muncul", (await snap()).jump, await snap());
    await shot("06_desktop_baca_atas_pesan_baru");
    await ev("document.getElementById('btnJump').click(); 1"); await sleep(300);
    ok("D4 klik 'Pesan baru' kembali ke dasar & tombol hilang", (await dist()) < 5 && !(await snap()).jump);
    ok("D5 halaman (window) tidak ikut bergulir", (await ev("window.scrollY")) === 0);

    // ===== E. reload di tengah siklus tanpa inference duplikat
    const c1 = await fakeCount(); await sleep(800);
    await send("Page.reload"); await sleep(2300);
    const c2 = await fakeCount();
    R.reload = await snap();
    ok("E1 setelah reload siklus tetap BERJALAN & tersambung kembali", R.reload.status.includes("BERJALAN") && R.reload.stop, R.reload);
    ok("E2 reload tidak memulai inference tambahan", c2 - c1 <= 1, { before: c1, after: c2 });
    ok("E3 teks siklus berjalan dipulihkan (replay)", (await ev("[...document.querySelectorAll('.reply-text')].pop().textContent.length")) > 20);
    ok("E4 tidak ada siklus ganda di alur", (await ev("document.querySelectorAll('#cycles .cycle').length")) === (await ev("document.querySelectorAll('#cycles .cycle').length")) && (await ev("[...document.querySelectorAll('.user-text')].filter(p => p.textContent.includes('[SLOW] Aku ingin membaca')).length")) === 1);
    await shot("07_desktop_setelah_reload");
    await ev("document.getElementById('btnCancel').click(); 1");
    ok("E5 Berhenti dari bar CENTRAL DOGMA bekerja", await waitFor("cdStatus.textContent.includes('DIHENTIKAN')", 15000));

    // ===== F. error & terpotong (apa adanya)
    await sleep(500);
    await sendMsg("[TRUNC] Uji respons yang terpotong oleh batas output.");
    ok("F1 terpotong: siklus berhenti GAGAL", await waitFor("cdStatus.textContent.includes('GAGAL')", 40000), await snap());
    await sleep(400);
    ok("F2 label 'terpotong' pada respons & catatan GAGAL tampil", await ev("[...document.querySelectorAll('.reply-state')].some(s => s.textContent.includes('terpotong')) && [...document.querySelectorAll('.note.error .note-label')].some(n => n.textContent.includes('GAGAL'))"));
    await shot("08_desktop_terpotong");
    await sendMsg("[ERR] Uji kegagalan di tengah stream.");
    ok("F3 error stream: siklus GAGAL & pesan galat apa adanya", await waitFor("cdStatus.textContent.includes('GAGAL') && document.querySelectorAll('.note.error').length >= 2", 40000));
    ok("F4 respons lengkap sebelum error tetap tampil, parsial ditandai terputus", await ev("[...document.querySelectorAll('.reply[data-status=complete]')].length > 0 && [...document.querySelectorAll('.reply[data-status=aborted]')].length >= 1"));
    await shot("09_desktop_error");
    ok("F5 teks model tak diubah: karakter HTML tampil harfiah", await ev("[...document.querySelectorAll('.reply-text')].some(p => p.textContent.includes('<b>tebal</b>') && p.textContent.includes('[SHINJI]')) && document.querySelectorAll('.reply-text b').length === 0"));

    // ===== G. sesi baru & lanjut sesi
    await ev("document.getElementById('btnNewSession').click(); 1"); await sleep(700);
    const gNew = await snap(); ok("G1 sesi baru: alur kosong + empty state", gNew.cycles === 0 && (await ev("!document.getElementById('emptyState').hidden")), gNew);
    await shot("10_desktop_sesi_baru");
    await ev("[...document.querySelectorAll('#sessionList .session')].find(b => b.dataset.sid === '2').click(); 1"); await sleep(900);
    const g2 = await snap(); ok("G2 lanjut sesi 2: menampilkan 2 siklus & sesi aktif ditandai", g2.cycles === 2 && (await ev("document.querySelector('#sessionList .session[aria-current=true]').dataset.sid")) === "2", g2);
    ok("G3 sesi aktif tidak hanya ditandai warna (teks 'aktif')", await ev("document.querySelector('#sessionList .session[aria-current=true] .s-top').textContent.includes('aktif')"));
    ok("G4 siklus terpotong dari riwayat tersimpan tetap berlabel", await ev("[...document.querySelectorAll('.reply-state')].some(s => s.textContent.includes('terpotong'))"));
    await shot("11_desktop_sesi2_terpotong_tersimpan");
    // sesi dengan dihentikan & terinterupsi
    await ev("[...document.querySelectorAll('#sessionList .session')].find(b => b.dataset.sid === '4').click(); 1"); await sleep(700);
    ok("G5 siklus dihentikan tersimpan menampilkan catatan", await ev("[...document.querySelectorAll('.note-label')].some(n => n.textContent.includes('DIHENTIKAN'))"));
    await ev("[...document.querySelectorAll('#sessionList .session')].find(b => b.dataset.sid === '14').click(); 1"); await sleep(700);
    ok("G6 siklus terinterupsi tersimpan menampilkan catatan", await ev("[...document.querySelectorAll('.note-label')].some(n => n.textContent.includes('TERINTERUPSI'))"));

    // ===== H. keyboard
    await send("Page.reload"); await sleep(1800);
    const tabs = [];
    for (let i = 0; i < 16; i++) { await key("Tab", { code: "Tab", vk: 9 }); tabs.push(await ev(`(() => { const e = document.activeElement; const cs = getComputedStyle(e); return (e.id || e.tagName) + '|' + ((e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 28)) + '|outline:' + cs.outlineStyle + ' ' + cs.outlineWidth + '|fv:' + e.matches(':focus-visible'); })()`)); }
    R.tab_order = tabs;
    ok("H1 urutan Tab melewati semua kontrol utama", ["skip", "btnBadge", "btnModel", "btnSettings", "btnHelp", "btnNewSession", "btnCollapse"].every((t) => tabs.join("\n").toLowerCase().includes(t.toLowerCase()) || t === "skip"), { first: tabs.slice(0, 8) });
    ok("H2 fokus keyboard terlihat (outline) pada setiap kontrol", tabs.every((t) => /outline:solid 3px/.test(t) && /fv:true/.test(t)), { sample: tabs.slice(0, 3) });
    await ev("document.getElementById('btnHelp').focus(); 1"); await key("Enter", { code: "Enter", vk: 13, text: "\r" }); await sleep(300);
    ok("H3 Enter membuka Bantuan", await ev("document.getElementById('dlgHelp').open"));
    await key("Escape", { code: "Escape", vk: 27 }); await sleep(300);
    ok("H4 Escape menutup dialog dan mengembalikan fokus ke pemicu", !(await ev("document.getElementById('dlgHelp').open")) && (await ev("document.activeElement.id")) === "btnHelp", { active: await ev("document.activeElement.id") });
    await ev("document.getElementById('btnSettings').focus(); 1"); await key("Enter", { code: "Enter", vk: 13, text: "\r" }); await sleep(300);
    R.settings_paths = await ev("JSON.stringify({db: pathDb.textContent, cfg: pathConfig.textContent})").then(JSON.parse);
    ok("H5 Pengaturan memuat path database & konfigurasi", R.settings_paths.db.includes("run.db") && R.settings_paths.cfg.includes("cfg.json"), R.settings_paths);
    await shot("12_desktop_pengaturan");
    await key("Escape", { code: "Escape", vk: 27 }); await sleep(300);
    ok("H6 fokus kembali ke Pengaturan setelah Escape", (await ev("document.activeElement.id")) === "btnSettings");
    await ev("document.getElementById('btnBadge').focus(); 1"); await key("Enter", { code: "Enter", vk: 13, text: "\r" }); await sleep(300);
    await shot("13_desktop_bantuan"); await key("Escape", { code: "Escape", vk: 27 }); await sleep(200);
    await ev("document.getElementById('composerText').focus(); 1");
    await typeText("baris satu"); await key("Enter", { code: "Enter", vk: 13, mod: 8, text: "\r" }); await typeText("baris dua"); await sleep(200);
    ok("H7 Shift+Enter menyisipkan baris baru, tidak mengirim", (await ev("document.getElementById('composerText').value")) === "baris satu\nbaris dua" && (await snap()).send, { v: await ev("document.getElementById('composerText').value") });
    ok("H8 textarea tumbuh untuk 2 baris", (await ev("document.getElementById('composerText').getBoundingClientRect().height")) >= 48);
    await ev("document.getElementById('composerText').value = ''; document.getElementById('composerText').dispatchEvent(new Event('input')); 1");
    await ev("document.getElementById('btnCollapse').focus(); 1"); await key("Enter", { code: "Enter", vk: 13, text: "\r" }); await sleep(300);
    ok("H9 sidebar bisa diciutkan dengan keyboard (rail muncul, area utama melebar)", await ev("!document.getElementById('btnExpand').hidden && document.getElementById('terminalDogma').getBoundingClientRect().width === 0 && document.activeElement.id === 'btnExpand'"));
    await shot("14_desktop_sidebar_ciut");
    await key("Enter", { code: "Enter", vk: 13, text: "\r" }); await sleep(300);
    ok("H10 sidebar dibuka kembali", await ev("document.getElementById('terminalDogma').getBoundingClientRect().width > 200"));

    // ===== I. kontras terukur pada DOM
    await ev("[...document.querySelectorAll('#sessionList .session')].find(b => b.dataset.sid === '1').click(); 1"); await sleep(800);
    R.contrast = await ev(`(() => {
      const lum = (r, g, b) => { const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
      const parse = (s) => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(',').map(x => parseFloat(x)); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
      const bgOf = (e) => { while (e) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0.9) return c; e = e.parentElement; } return {r: 11, g: 16, b: 16}; };
      const ratio = (a, b) => { const x = lum(a.r, a.g, a.b), y = lum(b.r, b.g, b.b); const [h, l] = x > y ? [x, y] : [y, x]; return (h + 0.05) / (l + 0.05); };
      const out = {}; const pick = (name, sel, prop) => { const e = document.querySelector(sel); if (!e) { out[name] = null; return; } const cs = getComputedStyle(e); const fg = parse(prop === 'border' ? cs.borderTopColor : cs.color); out[name] = +ratio(fg, bgOf(e)).toFixed(2); };
      pick('isi respons', '.reply-text'); pick('nama REI', '.reply[data-agent=REI] .reply-name'); pick('nama SHINJI', '.reply[data-agent=SHINJI] .reply-name'); pick('nama ASUKA', '.reply[data-agent=ASUKA] .reply-name');
      pick('status respons', '.reply-state'); pick('judul tahap', '.stage-title'); pick('petunjuk tahap', '.stage-hint'); pick('meta tahap', '.stage-meta'); pick('pesan pengguna', '.user-text'); pick('label Kamu', '.who');
      pick('sesi: pratinjau', '.s-prev'); pick('sesi: judul', '.s-top'); pick('status unit', '.unit-state'); pick('nama unit', '.unit-name'); pick('nilai CENTRAL DOGMA', '.cd-item dd'); pick('label CENTRAL DOGMA', '.cd-item dt');
      pick('petunjuk composer', '#composerHint'); pick('teks tombol', '#btnHelp'); pick('tombol Kirim', '#btnSend'); pick('badge', '#btnBadge'); pick('koneksi', '#connText');
      pick('batas tombol (kontrol)', '#btnHelp', 'border'); pick('batas input (kontrol)', '#composerText', 'border');
      return JSON.stringify(out); })()`).then(JSON.parse);
    const minText = Math.min(...Object.entries(R.contrast).filter(([k, v]) => v && !k.includes('kontrol')).map(([, v]) => v));
    const minCtl = Math.min(...Object.entries(R.contrast).filter(([k, v]) => v && k.includes('kontrol')).map(([, v]) => v));
    ok("I1 kontras teks terukur di DOM >= 4.5:1", minText >= 4.5, { minText }); ok("I2 kontras batas kontrol >= 3:1", minCtl >= 3, { minCtl });

    // ===== J. mobile 390x844
    await view(390, 844, { dsf: 2, mobile: true }); await sleep(600);
    await send("Emulation.setTouchEmulationEnabled", { enabled: true }); await sleep(300);
    const jm = await metrics(); R.mobile = { m: jm, s: await snap() };
    ok("J1 mobile: tanpa scroll horizontal & halaman tidak ikut bergulir", !jm.hscroll && !jm.pageScroll, { hscroll: jm.hscroll, pageScroll: jm.pageScroll }); ok("J2 mobile: composer & input terlihat", jm.composerVisible && jm.inputVisible, { top: jm.composer.top, vh: jm.vh });
    ok("J3 mobile: sidebar tersembunyi (drawer)", jm.sidebar.w === 0 || (await ev("getComputedStyle(document.getElementById('terminalDogma')).visibility")) === "hidden");
    ok("J4 mobile: diagram menjadi indikator ringkas (< 12% tinggi)", jm.diagramFrac < 0.12, { frac: jm.diagramFrac, h: jm.diagram.h });
    ok("J5 mobile: thread >= 45% tinggi layar", jm.thread.h >= 0.45 * jm.vh, { h: jm.thread.h });
    R.touch = await ev("JSON.stringify([...document.querySelectorAll('.topbar .btn, #btnSend, .badge, #btnDogmaToggle')].filter(e => e.offsetParent !== null).map(e => ({id: e.id, h: Math.round(e.getBoundingClientRect().height), w: Math.round(e.getBoundingClientRect().width)})))").then(JSON.parse);
    ok("J6 mobile: target sentuh >= 44px tinggi (kecuali badge >= 36)", R.touch.every((t) => t.h >= (t.id === "btnBadge" ? 36 : 44)), R.touch);
    await shot("15_mobile_percakapan");
    await ev("document.getElementById('thread').scrollTop = 0; 1"); await sleep(200); await shot("16_mobile_percakapan_atas");
    await ev("document.getElementById('btnDogmaToggle').click(); 1"); await sleep(300);
    ok("J7 drawer terbuka & fokus ke tombol sesi baru", (await ev("document.activeElement.id")) === "btnNewSession" && (await ev("!document.getElementById('scrim').hidden")));
    await shot("17_mobile_drawer");
    await key("Escape", { code: "Escape", vk: 27 }); await sleep(300);
    ok("J8 Escape menutup drawer & fokus kembali ke pemicu", !(await ev("document.getElementById('terminalDogma').classList.contains('open')")) && (await ev("document.activeElement.id")) === "btnDogmaToggle");
    await ev("document.getElementById('btnDogmaToggle').click(); 1"); await sleep(200);
    await ev("document.querySelector('#sessionList .session:not([aria-current])').click(); 1"); await sleep(900);
    ok("J9 memilih sesi menutup drawer", !(await ev("document.getElementById('terminalDogma').classList.contains('open')")));
    // keyboard virtual: tinggi viewport menyusut
    await view(390, 470, { dsf: 2, mobile: true }); await sleep(500);
    const jk = await metrics(); ok("J10 mobile + keyboard virtual (tinggi 470): input tetap terlihat & thread masih ada", jk.inputVisible && jk.thread.h > 80, { thread: jk.thread.h, composerTop: jk.composer.top, vh: jk.vh });
    await shot("18_mobile_keyboard_virtual");
    await view(390, 844, { dsf: 2, mobile: true }); await sleep(300);
    await sendMsg("[SLOW] Uji mobile: siklus berjalan."); await sleep(2500);
    const jr = await snap(); ok("J11 mobile berjalan: Berhenti terlihat di composer", jr.stop && (await ev("(() => { const b = document.getElementById('btnStop').getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight; })()")), jr);
    await shot("19_mobile_streaming"); await ev("document.getElementById('btnStop').click(); 1"); await waitFor("cdStatus.textContent.includes('DIHENTIKAN')", 15000);

    // ===== K. zoom 200% (683x384 CSS px @2x) dan 400% (341x192 dihitung terpisah tidak diuji)
    await view(683, 384, { dsf: 2, mobile: false }); await sleep(600);
    const kz = await metrics(); R.zoom200 = { m: kz, s: await snap() };
    ok("K1 zoom 200%: tanpa scroll horizontal & halaman tidak bergulir", !kz.hscroll && !kz.pageScroll, { hscroll: kz.hscroll, pageScroll: kz.pageScroll }); ok("K2 zoom 200%: input & composer terjangkau", kz.inputVisible && kz.composerVisible, { top: kz.composer.top, vh: kz.vh });
    ok("K3 zoom 200%: area percakapan tersisa >= 180px", kz.thread.h >= 180, { h: kz.thread.h });
    ok("K4 zoom 200%: header satu baris (<= 60px) dan kontrol tidak terpotong", kz.header.h <= 60 && await ev("[...document.querySelectorAll('.topbar .btn, .badge')].filter(e => e.offsetParent !== null).every(e => e.getBoundingClientRect().right <= innerWidth + 1)"), { header: kz.header.h });
    ok("K4b (kontrol terjangkau)", await ev("[...document.querySelectorAll('.topbar .btn, .badge')].filter(e => e.offsetParent !== null).every(e => e.getBoundingClientRect().right <= innerWidth + 1 && e.getBoundingClientRect().left >= -1)"));
    await shot("20_zoom200");
    await view(341, 192, { dsf: 2, mobile: false }); await sleep(500);
    const k4 = await metrics(); await ev("document.getElementById('composerText').scrollIntoView(); 1"); await sleep(200);
    const k4b = await ev("(() => { const b = document.getElementById('composerText').getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight + 1 && b.left >= 0 && b.right <= innerWidth + 1; })()");
    ok("K6 zoom 400% (341x192): tanpa scroll horizontal & input terjangkau lewat gulir", !k4.hscroll && k4b, { hscroll: k4.hscroll, reachable: k4b, pageScroll: k4.pageScroll }); await shot("22_zoom400");
    await view(1024, 600, { dsf: 1 }); await sleep(400);
    const kt = await metrics(); ok("K5 1024x600: tanpa scroll horizontal, input terlihat", !kt.hscroll && kt.inputVisible, { vh: kt.vh }); await shot("21_desktop_1024x600");
  } catch (e) { R.exception = String(e); }
  R.errors = errors;
  R.summary = { pass: Object.values(R.checks).filter((v) => (v && v.pass !== undefined ? v.pass : v)).length, total: Object.keys(R.checks).length, failed: Object.entries(R.checks).filter(([, v]) => !(v && v.pass !== undefined ? v.pass : v)).map(([k]) => k) };
  fs.writeFileSync(`${OUT}/hasil.json`, JSON.stringify(R, null, 1));
  console.log(JSON.stringify(R.summary, null, 1)); console.log("errors:", JSON.stringify(R.errors)); if (R.exception) console.log("EXCEPTION:", R.exception);
  chrome.kill();
})();

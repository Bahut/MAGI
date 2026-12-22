// Verifikasi fitur v0.4 (jawaban akhir, ingatan) di Chrome headless (CDP). Pakai: node check_v04.js <url> <outdir> <fakeport>
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const [, , URL_, OUT, FAKE, PAYLOADS] = process.argv;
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

  const q = (s) => ev(`document.querySelectorAll(${JSON.stringify(s)}).length`);
  const txt = (s) => ev(`(document.querySelector(${JSON.stringify(s)}) || {}).textContent || ''`);
  const click = (s) => ev(`(() => { const e = document.querySelector(${JSON.stringify(s)}); if (!e) return false; e.click(); return true; })()`);
  const openSession = async (sid) => { await ev(`[...document.querySelectorAll('#sessionList .session')].find(b => b.dataset.sid === '${sid}').click(); 1`); await sleep(900); };
  const waitStatus = (word, ms = 40000) => waitFor(`cdStatus.textContent.includes('${word}')`, ms);
  const startRun = async (msg) => { await sendMsg(msg); const ok1 = await waitFor("cdStatus.textContent.includes('BERJALAN')", 8000); return ok1; };
  const realClick = async (sel) => { const b = await ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(); return JSON.stringify({x: r.left + r.width / 2, y: r.top + r.height / 2}); })()`).then(JSON.parse);
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: b.x, y: b.y }); await send("Input.dispatchMouseEvent", { type: "mousePressed", x: b.x, y: b.y, button: "left", clickCount: 1 }); await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: b.x, y: b.y, button: "left", clickCount: 1 }); };
  const fillMem = async (content, o = {}) => {
    await ev(`(() => { const t = document.getElementById('memContent'); t.value = ${JSON.stringify(content)}; ${o.kind ? `document.getElementById('memKind').value = '${o.kind}';` : ""} ${o.owner ? `document.getElementById('memOwnerSel').value = '${o.owner}';` : ""} ${o.scope ? `document.getElementById('memScope${o.scope === 'global' ? 'Global' : 'Session'}').checked = true; document.getElementById('memScope${o.scope === 'global' ? 'Global' : 'Session'}').dispatchEvent(new Event('change'));` : ""} return 1; })()`);
  };
  try {
    await send("Browser.grantPermissions", { permissions: ["clipboardReadWrite", "clipboardSanitizedWrite"] }).catch(() => {});
    await send("Emulation.setFocusEmulationEnabled", { enabled: true });
    await view(1366, 768);
    await send("Page.navigate", { url: URL_ }); await sleep(1800);

    // ===== L. sesi tersimpan dengan jawaban akhir
    await openSession(1);
    ok("L1 sesi 1: tiga siklus, tiga kartu Jawaban MAGI", (await q("#cycles .cycle")) === 3 && (await q(".answer")) === 3, { cycles: await q("#cycles .cycle"), answers: await q(".answer") });
    ok("L2 diskusi tertutup secara bawaan dan berlabel 'Lihat diskusi (6 respons)'", await ev("[...document.querySelectorAll('.disc-body')].every(b => b.hidden) && [...document.querySelectorAll('.disc-toggle')].every(b => b.textContent.trim() === '▸Lihat diskusi (6 respons)' || b.textContent.includes('Lihat diskusi (6 respons)'))"));
    ok("L3 judul 'Jawaban MAGI' dan catatan sintesis tampil", (await txt(".ans-title")).includes("Jawaban MAGI") && (await txt(".answer-foot")).includes("bukan fakta terverifikasi"));
    ok("L4 CENTRAL DOGMA siklus tersimpan: 7/7 SELESAI", (await txt("#cdCalls")) === "7/7" && (await txt("#cdStatus")).includes("SELESAI"), await snap());
    await shot("30_jawaban_tersimpan");
    await click(".disc-toggle"); await sleep(300);
    const open1 = await ev("(() => { const b = document.querySelector('.disc-body'); return !b.hidden && b.querySelectorAll('.reply').length; })()");
    ok("L5 'Lihat diskusi' membuka enam respons", open1 === 6, { n: open1 });
    await sleep(1500);
    ok("L6 diskusi tidak menutup sendiri saat dibaca", await ev("!document.querySelector('.disc-body').hidden"));
    await shot("31_diskusi_terbuka");
    ok("L7 status 'selesai' tidak diulang per respons (hemat label)", (await ev("[...document.querySelectorAll('.reply-state')].filter(s => s.textContent.includes('selesai')).length")) === 0 && (await ev("document.querySelector('.user-head .cycle-status')")) === null);
    // salin
    const ans = await txt(".answer-text");
    await realClick(".answer .btn:not(.ghost)"); await sleep(500);
    const clip = await ev("navigator.clipboard.readText().catch(e => 'ERR:' + e.message)");
    const lab = await txt(".answer .btn:not(.ghost)");
    ok("L8 'Salin jawaban' menyalin teks jawaban persis", clip === ans, { clip: clip.slice(0, 60), ans: ans.slice(0, 60) });
    ok("L9 tombol memberi umpan balik 'Tersalin'", lab.includes("Tersalin"), { lab });

    // ===== sesi lama (6 panggilan) dan sesi dengan tahap C gagal
    const fOld = await fakeCount();
    await openSession(13); await sleep(1500);
    ok("L11 membuka sesi lama tidak memicu inference (tanpa sintesis otomatis)", (await fakeCount()) === fOld, { before: fOld, after: await fakeCount() });
    ok("L10 sesi lama: tanpa kartu jawaban, diskusi terbuka, progres 6/6", (await q(".answer")) === 0 && (await ev("!document.querySelector('.disc-body').hidden")) && (await txt("#cdCalls")) === "6/6", { calls: await txt("#cdCalls") });
    await shot("32_sesi_lama");
    await openSession(15);
    ok("L12 tahap C gagal: enam respons tetap tampil, tanpa kartu jawaban, catatan GAGAL, progres 6/7", (await q(".reply")) === 6 && (await q(".answer")) === 0 && (await ev("[...document.querySelectorAll('.note-label')].some(n => n.textContent.includes('GAGAL'))")) && (await txt("#cdCalls")) === "6/7", { calls: await txt("#cdCalls"), replies: await q(".reply") });

    // ===== siklus hidup: tahap C
    await openSession(1);
    const fb = await fakeCount();
    ok("L12b siklus hidup benar-benar mulai (BERJALAN)", await startRun("Bagaimana rencana waktu proyek kuliah dan asumsi biaya mundurnya?"));
    const turns = new Set();
    for (let i = 0; i < 160; i++) { turns.add(await txt("#cdTurn")); if ((await txt("#cdStatus")).includes("SELESAI")) break; await sleep(150); }
    ok("L13 siklus hidup: tahap C menampilkan 'Menyusun jawaban akhir'", [...turns].some((t) => t.includes("Menyusun jawaban akhir")), { turns: [...turns] });
    await waitStatus("SELESAI", 20000); await sleep(1200);
    ok("L14 siklus hidup memakai 7 panggilan dan progres 7/7", (await fakeCount()) - fb === 7 && (await txt("#cdCalls")) === "7/7", { calls: (await fakeCount()) - fb, bar: await txt("#cdCalls") });
    const live = await ev(`(() => { const c = [...document.querySelectorAll('#cycles .cycle')].pop(); const kids = [...c.children].map(k => k.className.split(' ')[0]); return JSON.stringify({kids, discOpen: !c.querySelector('.disc-body').hidden, answerState: c.querySelector('.answer .reply-state').textContent, copyVisible: !c.querySelector('.answer .btn:not(.ghost)').hidden}); })()`).then(JSON.parse);
    ok("L15 urutan: pesan, diskusi, jawaban; diskusi TIDAK menutup sendiri setelah selesai", live.kids.join(",") === "user-turn,disc,answer" && live.discOpen, live);
    ok("L16 jawaban selesai: tanpa label 'selesai', tombol Salin tampil", live.answerState === "" && live.copyVisible, live);
    await shot("33_siklus_hidup_selesai");
    ok("L17 tombol Ingat/Simpan muncul di tempat setelah siklus tersimpan (tanpa render ulang)", (await ev("[...document.querySelectorAll('#cycles .cycle:last-child .reply .tools .btn')].filter(b => b.textContent === 'Ingat').length")) === 6 && (await q("#cycles .cycle:last-child .answer .tools .btn")) >= 2);
    const used = await ev("[...document.querySelectorAll('#cycles .cycle:last-child .tools .btn')].filter(b => b.textContent.startsWith('Ingatan dipakai')).length");
    ok("L18 'Ingatan dipakai' tampil pada respons yang menerima ingatan", used >= 1, { used });
    await ev("[...document.querySelectorAll('#cycles .cycle:last-child .tools .btn')].find(b => b.textContent.startsWith('Ingatan dipakai')).click(); 1"); await sleep(500);
    const useTxt = await txt("#cycles .cycle:last-child .memuse:not([hidden])");
    ok("L19 daftar ingatan dipakai menyebut id, jenis, pemilik, isi (tanpa payload mentah)", /#\d+ · (Fakta|Catatan) · /.test(useTxt) && !useTxt.includes("=== PESAN"), { useTxt: useTxt.slice(0, 160) });

    ok("M11 jawaban akhir tanpa ingatan diberi keterangan 'Tanpa ingatan'; daftar 'Ingatan dipakai' memuat lingkup", (await ev("[...document.querySelectorAll('.answer .tools .muted')].some(e => e.textContent === 'Tanpa ingatan')")) && /· (Semua sesi|Sesi #\d+) ·/.test(useTxt), { useTxt: useTxt.slice(0, 140) });
    // gagal & terpotong di tahap C (hidup)
    await startRun("[SYNERR] Uji kegagalan tahap C setelah enam respons lengkap."); await waitStatus("GAGAL", 40000); await sleep(800);
    const se = await ev(`(() => { const c = [...document.querySelectorAll('#cycles .cycle')].pop(); const a = c.querySelector('.answer'); return JSON.stringify({replies: c.querySelectorAll('.reply').length, answerState: a && a.querySelector('.reply-state').textContent, copyHidden: a && a.querySelector('.btn:not(.ghost)').hidden, note: !!c.querySelector('.note.error')}); })()`).then(JSON.parse);
    ok("L20 [SYNERR]: enam respons utuh, jawaban 'terputus (tidak disimpan)', tanpa Salin, catatan GAGAL", se.replies === 6 && /terputus/.test(se.answerState || "") && se.copyHidden && se.note, se);
    await startRun("[SYNTRUNC] Uji jawaban akhir terpotong."); await waitStatus("GAGAL", 40000); await sleep(800);
    const stt = await ev(`(() => { const c = [...document.querySelectorAll('#cycles .cycle')].pop(); const a = c.querySelector('.answer'); return JSON.stringify({answerState: a && a.querySelector('.reply-state').textContent, copyHidden: a && a.querySelector('.btn:not(.ghost)').hidden}); })()`).then(JSON.parse);
    ok("L21 [SYNTRUNC]: ditandai terpotong (bukan jawaban lengkap), tanpa Salin", /terpotong/.test(stt.answerState || "") && stt.copyHidden, stt);
    await shot("34_tahap_c_terpotong");
    await send("Page.reload"); await sleep(1800); await openSession(1);
    const rl = await ev(`(() => { const cs = [...document.querySelectorAll('#cycles .cycle')]; return JSON.stringify(cs.map(c => ({a: c.querySelectorAll('.answer').length, st: (c.querySelector('.answer .reply-state')||{}).textContent || ''}))); })()`).then(JSON.parse);
    ok("L22 muat ulang: tidak ada jawaban ganda; siklus [SYNERR] tanpa jawaban (parsial tidak disimpan); yang terpotong tersimpan dan berlabel", rl.length === 6 && rl.map((x) => x.a).join() === "1,1,1,1,0,1" && rl.filter((x) => /terpotong/.test(x.st)).length === 1 && rl.filter((x) => /terputus/.test(x.st)).length === 0, rl);

    // ===== ingatan: panel
    await click("#tabIngatan"); await sleep(600);
    ok("L23 tab Ingatan terbuka (aria-selected, panel sesi tersembunyi)", (await ev("tabIngatan.getAttribute('aria-selected')")) === "true" && (await ev("panelSesi.hidden")) && !(await ev("panelIngatan.hidden")));
    const total = await q("#memList .mem");
    ok("L24 daftar ingatan menampilkan fakta, catatan, dan posisi otomatis dengan sumber", total >= 3 && (await ev("[...document.querySelectorAll('.mem-src')].some(e => e.textContent.includes('dari pesanmu') || e.textContent.includes('posisi yang pernah dihasilkan'))")) && (await ev("[...document.querySelectorAll('.mem-meta')].some(e => e.textContent.includes('Posisi otomatis'))")), { total });
    ok("L24b ingatan buatan pengguna tampil sebelum posisi otomatis", await ev("(() => { const ms = [...document.querySelectorAll('#memList .mem')].map(m => m.querySelector('.mem-meta').textContent.includes('Posisi otomatis')); const firstAuto = ms.indexOf(true); const lastManual = ms.lastIndexOf(false); return firstAuto === -1 || lastManual < firstAuto; })()"));
    const clampInfo = await ev(`(() => { const b = document.querySelector('#memList .mem .more'); if (!b) return JSON.stringify({none: true}); const t = b.parentElement.querySelector('.mem-text'); const lh = parseFloat(getComputedStyle(t).lineHeight); const h0 = t.getBoundingClientRect().height; b.click(); const h1 = t.getBoundingClientRect().height; const expanded = b.getAttribute('aria-expanded'); b.click(); return JSON.stringify({lh, h0, h1, expanded, back: Math.abs(t.getBoundingClientRect().height - h0) < 1}); })()`).then(JSON.parse);
    ok("L24c teks panjang dipangkas 4 baris; 'Selengkapnya' membuka penuh; 'Ringkas' menutup lagi", !clampInfo.none && clampInfo.h0 <= clampInfo.lh * 4 + 2 && clampInfo.h1 > clampInfo.h0 && clampInfo.expanded === "true" && clampInfo.back, clampInfo);
    await shot("35_panel_ingatan");
    await ev("memOwner.value = 'shared'; memOwner.dispatchEvent(new Event('change')); 1"); await sleep(200);
    ok("L25 filter pemilik 'Bersama' hanya menampilkan ingatan bersama", (await ev("[...document.querySelectorAll('.mem-meta')].every(e => e.textContent.includes('Bersama'))")) && (await q("#memList .mem")) >= 1);
    await ev("memOwner.value = 'REI'; memOwner.dispatchEvent(new Event('change')); 1"); await sleep(200);
    ok("L26 filter pemilik 'REI' hanya ingatan REI", (await ev("[...document.querySelectorAll('.mem-meta')].every(e => e.textContent.includes('REI'))")) && (await q("#memList .mem")) >= 1);
    await ev("memOwner.value = 'shared'; memOwner.dispatchEvent(new Event('change')); 1");
    // tambah
    await click("#btnMemAdd"); await sleep(300);
    ok("L27 dialog Tambah ingatan terbuka dengan petunjuk batas", await ev("dlgMemory.open") && (await txt("#memoryForm")).includes("maksimum 600"));
    await shot("36_dialog_ingatan");
    await fillMem("Aku punya waktu 5 jam per minggu untuk proyek kuliah.", { scope: "global" });
    await ev("memoryForm.requestSubmit(); 1"); await sleep(700);
    ok("L28 ingatan tersimpan; peringatan konflik dengan fakta waktu 10 jam", !(await ev("dlgMemory.open")) && (await txt("#bannerText")).includes("bertentangan"), { banner: await txt("#bannerText") });
    ok("L29 konflik juga ditandai permanen di daftar", await ev("[...document.querySelectorAll('.mem-warn')].some(e => e.textContent.includes('bertentangan'))"));
    // sunting
    await ev("[...document.querySelectorAll('#memList .mem')].find(m => m.textContent.includes('5 jam')).querySelector('[data-mem^=edit]').click(); 1"); await sleep(300);
    ok("L30 Edit membuka dialog terisi; jenis tidak bisa diganti", (await ev("memContent.value")).includes("5 jam") && (await ev("memKind.disabled")));
    await fillMem("Aku punya waktu 8 jam per minggu untuk proyek kuliah.");
    await ev("memoryForm.requestSubmit(); 1"); await sleep(600);
    ok("L31 hasil sunting tampil", await ev("[...document.querySelectorAll('#memList .mem-text')].some(e => e.textContent.includes('8 jam'))"));
    // nonaktifkan
    await ev("[...document.querySelectorAll('#memList .mem')].find(m => m.textContent.includes('8 jam')).querySelector('[data-mem^=toggle]').click(); 1"); await sleep(500);
    ok("L32 Nonaktifkan menyembunyikan dari daftar bawaan", !(await ev("[...document.querySelectorAll('#memList .mem-text')].some(e => e.textContent.includes('8 jam'))")));
    await ev("memInactive.click(); 1"); await sleep(300);
    ok("L33 'Tampilkan yang nonaktif' menampilkannya berlabel NONAKTIF", await ev("[...document.querySelectorAll('#memList .mem')].some(m => m.textContent.includes('8 jam') && m.textContent.includes('NONAKTIF'))"));
    // hapus: batal lalu hapus
    await ev("[...document.querySelectorAll('#memList .mem')].find(m => m.textContent.includes('8 jam')).querySelector('[data-mem^=del]').click(); 1"); await sleep(300);
    const ct = await txt("#confirmText");
    ok("L34 konfirmasi hapus menjelaskan dampak (percakapan tetap ada)", await ev("dlgConfirm.open") && ct.includes("Pesan dan respons di percakapan tetap ada"), { ct: ct.slice(0, 120) });
    await key("Escape", { code: "Escape", vk: 27 }); await sleep(300);
    ok("L35 Escape membatalkan hapus; ingatan masih ada", !(await ev("dlgConfirm.open")) && (await ev("[...document.querySelectorAll('#memList .mem-text')].some(e => e.textContent.includes('8 jam'))")));
    await ev("[...document.querySelectorAll('#memList .mem')].find(m => m.textContent.includes('8 jam')).querySelector('[data-mem^=del]').click(); 1"); await sleep(300);
    await click("#btnConfirmYes"); await sleep(600);
    ok("L36 hapus berhasil; transkrip siklus tidak berubah", !(await ev("[...document.querySelectorAll('#memList .mem-text')].some(e => e.textContent.includes('8 jam'))")) && (await txt("#bannerText")).includes("Percakapan sumbernya tidak berubah"));
    // keyboard tab
    await ev("tabIngatan.focus(); 1"); await key("ArrowLeft", { code: "ArrowLeft", vk: 37 }); await sleep(300);
    ok("L37 panah kiri/kanan berpindah tab (keyboard)", (await ev("tabSesi.getAttribute('aria-selected')")) === "true" && (await ev("document.activeElement.id")) === "tabSesi");

    // ===== simpan dari pesan / respons
    await ev("[...document.querySelectorAll('#cycles .cycle')][0].querySelector('.user-head .btn').click(); 1"); await sleep(300);
    ok("L38 Simpan dari pesan: dialog terisi pesan, jenis Fakta bisa dipilih, sumber tertulis", (await ev("memContent.value")).startsWith("Aku bingung memilih") && !(await ev("memKind.disabled")) && (await txt("#memSource")).includes("pesanmu"));
    await fillMem("Aku belum pernah ikut lab.", { kind: "fact", owner: "shared", scope: "session" });
    await ev("memoryForm.requestSubmit(); 1"); await sleep(600);
    await click("#tabIngatan"); await sleep(500);
    ok("L39 ingatan dari pesan tercatat dengan sumber 'dari pesanmu (sesi #1, siklus 1)'", await ev("[...document.querySelectorAll('#memList .mem')].some(m => m.textContent.includes('Aku belum pernah ikut lab') && m.textContent.includes('dari pesanmu (sesi #1, siklus 1)') && m.textContent.includes('Sesi #1'))"));
    await click("#tabSesi"); await sleep(200);
    await click(".disc-toggle"); await sleep(300);
    await ev("document.querySelector('.disc-body .reply .tools .btn').click(); 1"); await sleep(300);
    ok("L40 Simpan dari respons agen: jenis terkunci Catatan, pemilik = agen itu", (await ev("memKind.disabled")) && (await ev("memKind.value")) === "note" && ["SHINJI", "ASUKA", "REI"].includes(await ev("memOwnerSel.value")), { owner: await ev("memOwnerSel.value") });
    await shot("37_simpan_dari_respons");
    await key("Escape", { code: "Escape", vk: 27 }); await sleep(300);
    ok("L41 Escape menutup dialog dan mengembalikan fokus ke tombol pemicu", !(await ev("dlgMemory.open")) && (await ev("document.activeElement.textContent")) === "Ingat");


    // ===== M. lingkup ingatan di dialog dan payload sesi baru
    await send("Page.reload"); await sleep(1500); await openSession(1);
    await click("#tabIngatan"); await sleep(300); await click("#btnMemAdd"); await sleep(300);
    const sc = await ev(`JSON.stringify({radios: [...document.querySelectorAll('input[name=memScope]')].map(r => ({v: r.value, checked: r.checked, disabled: r.disabled, desc: r.closest('label').querySelector('small').textContent})), legend: document.querySelector('#memScopeSet legend').textContent, hintHidden: document.getElementById('memScopeHint').hidden})`).then(JSON.parse);
    ok("M1 dua pilihan lingkup terlihat sebagai radio dengan penjelasan dampak", sc.radios.length === 2 && sc.radios.every((r) => r.desc.length > 30) && sc.radios.find((r) => r.v === "session").desc.includes("Sesi baru tidak akan melihatnya") && sc.radios.find((r) => r.v === "global").desc.includes("sesi baru"), sc);
    ok("M2 bawaan 'Sesi ini' (tidak otomatis lintas sesi) dan petunjuk tersembunyi untuk teks biasa", sc.radios.find((r) => r.v === "session").checked && sc.hintHidden);
    const PREF = "Aku lebih suka jawaban ringkas dengan nada formal.";
    await ev(`(() => { const t = document.getElementById('memContent'); t.value = ${JSON.stringify(PREF)}; t.dispatchEvent(new Event('input')); return 1; })()`); await sleep(150);
    ok("M3 teks preferensi memunculkan petunjuk, tetapi lingkup TIDAK berubah sendiri", !(await ev("document.getElementById('memScopeHint').hidden")) && (await ev("document.getElementById('memScopeSession').checked")) && !(await ev("document.getElementById('memScopeGlobal').checked")));
    await shot("41_dialog_lingkup_petunjuk");
    await click("#btnHintGlobal"); await sleep(150);
    ok("M4 tombol petunjuk memilih 'Semua sesi' secara eksplisit dan petunjuk hilang", (await ev("document.getElementById('memScopeGlobal').checked")) && (await ev("document.getElementById('memScopeHint').hidden")));
    await ev("memoryForm.requestSubmit(); 1"); await sleep(700);
    const bn = await txt("#bannerText");
    ok("M5 konfirmasi menyebut jenis, pemilik, dan lingkup yang dipilih", /Ingatan #\d+ \(Fakta · Bersama · Semua sesi\)/.test(bn) && bn.includes("semua sesi"), { bn });
    await shot("42_konfirmasi_lingkup");
    await click("#btnMemAdd"); await sleep(300);
    await fillMem("Catatan hanya untuk sesi ini saja.", { kind: "note", owner: "REI", scope: "session" });
    await ev("memoryForm.requestSubmit(); 1"); await sleep(700);
    const bn2 = await txt("#bannerText");
    ok("M6 lingkup sesi: konfirmasi menyebut sesi baru tidak akan melihatnya", /REI · Sesi #1 saja/.test(bn2) && bn2.includes("sesi baru tidak akan melihatnya"), { bn2 });
    ok("M7 ingatan lama (#fakta contoh seed) tetap berlingkup semula (tidak diubah otomatis)", await ev("[...document.querySelectorAll('#memList .mem')].some(m => m.textContent.includes('Aku punya waktu 10 jam') && m.textContent.includes('Semua sesi'))"));
    if (PAYLOADS) {
      await click("#btnNewSession"); await sleep(400);
      const nb = fs.existsSync(PAYLOADS) ? fs.readFileSync(PAYLOADS, "utf8").trim().split("\n").length : 0;
      ok("M8 siklus sesi baru berjalan", await startRun("Gaya menjawab apa yang sudah kusimpan?") && await waitStatus("SELESAI", 60000));
      const lines = fs.readFileSync(PAYLOADS, "utf8").trim().split("\n").slice(nb).map((l) => JSON.parse(l));
      const prefIn = lines.filter((p) => p.messages[1].content.includes("jawaban ringkas dengan nada formal"));
      ok("M9 PAYLOAD AKTUAL (rekaman --debug-payload): preferensi ada di semua 7 request sesi baru, dengan id ingatan", lines.length === 7 && prefIn.length === 7 && lines.every((p) => p.memory_ids.length >= 1), { n: lines.length, withPref: prefIn.length });
      ok("M10 catatan sesi-1 milik REI tidak ikut ke sesi baru", lines.every((p) => !p.messages[1].content.includes("hanya untuk sesi ini saja")));
    }

    // ===== mobile
    await view(390, 844, { dsf: 2, mobile: true }); await sleep(600);
    await ev("document.getElementById('thread').scrollTop = 0; 1");
    const mm = await metrics();
    ok("L42 mobile: tanpa scroll horizontal dengan kartu jawaban", !mm.hscroll && !mm.pageScroll, { h: mm.hscroll });
    await shot("38_mobile_jawaban");
    await click("#btnDogmaToggle"); await sleep(300); await click("#tabIngatan"); await sleep(500);
    const dm = await metrics();
    ok("L43 mobile: drawer + tab Ingatan tanpa scroll horizontal; daftar tidak melebihi lebar drawer", !dm.hscroll && (await ev("(() => { const d = document.getElementById('terminalDogma').getBoundingClientRect(); return [...document.querySelectorAll('#memList .mem, #memList .mem-actions .btn')].every(e => e.getBoundingClientRect().right <= d.right + 1); })()")));
    await shot("39_mobile_ingatan");
    await click("#btnMemAdd"); await sleep(400);
    const dlg = await ev("JSON.stringify((() => { const r = document.getElementById('dlgMemory').getBoundingClientRect(); return {l: Math.round(r.left), r: Math.round(r.right), t: Math.round(r.top), b: Math.round(r.bottom), vw: innerWidth, vh: innerHeight}; })())").then(JSON.parse);
    ok("L44 mobile: dialog ingatan muat di layar", dlg.l >= 0 && dlg.r <= dlg.vw && dlg.t >= 0 && dlg.b <= dlg.vh, dlg);
    await shot("40_mobile_dialog_ingatan");
    await key("Escape", { code: "Escape", vk: 27 }); await sleep(200);
    await view(1366, 768);
  } catch (e) { R.exception = String(e); }
  R.errors = errors;
  R.summary = { pass: Object.values(R.checks).filter((v) => (v && v.pass !== undefined ? v.pass : v)).length, total: Object.keys(R.checks).length, failed: Object.entries(R.checks).filter(([, v]) => !(v && v.pass !== undefined ? v.pass : v)).map(([k]) => k) };
  fs.writeFileSync(`${OUT}/hasil_v04.json`, JSON.stringify(R, null, 1));
  console.log(JSON.stringify(R.summary, null, 1)); console.log("errors:", JSON.stringify(R.errors)); if (R.exception) console.log("EXCEPTION:", R.exception);
  chrome.kill();
})();

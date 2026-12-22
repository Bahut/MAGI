// Membuat tangkapan layar untuk dokumentasi dari GUI sungguhan + Ollama TIRUAN (jawaban buatan, pesan fiktif).
// Pakai: node screenshots.js <url> <outdir>   (database harus kosong; lihat README.md di folder ini)
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const [, , URL_, OUT] = process.argv;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const port = 9400 + Math.floor(Math.random() * 400);
  const prof = fs.mkdtempSync("/tmp/chrome-prof-");
  const chrome = spawn("google-chrome", ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, "--no-first-run", "--disable-gpu", "--no-sandbox", "about:blank"], { stdio: "ignore" });
  let targets;
  for (let i = 0; i < 60; i++) { try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); if (targets.find((t) => t.type === "page")) break; } catch (e) {} await sleep(200); }
  const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0; const pend = new Map();
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); } };
  const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true })).result.result.value;
  const shot = async (name) => { const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${OUT}/${name}.png`, Buffer.from(r.result.data, "base64")); };
  const view = (w, h, mobile) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: !!mobile });
  const waitFor = async (expr, ms = 40000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await ev(expr)) return true; await sleep(100); } return false; };
  const sendMsg = async (text) => {
    await ev(`(() => { const ta = document.getElementById('composerText'); ta.focus(); ta.value = ${JSON.stringify(text)}; ta.dispatchEvent(new Event('input')); document.getElementById('btnSend').click(); })()`);
    await waitFor("cdStatus.textContent.includes('BERJALAN')", 8000); await waitFor("cdStatus.textContent.includes('SELESAI')");
  };
  await send("Page.enable"); await send("Runtime.enable");
  await send("Emulation.setFocusEmulationEnabled", { enabled: true });
  await view(1366, 768);
  await send("Page.navigate", { url: URL_ }); await sleep(1800);
  const msgs = ["Aku punya 10 jam per minggu untuk proyek kuliah. Sebaiknya mulai kecil dulu atau langsung rencana penuh?",
    "Baik. Apa risiko terbesar dari pilihan itu, dan bagaimana cara mengujinya dalam dua minggu pertama?"];
  await ev("btnNewSession.click(); 1"); await sleep(400);
  for (const m of msgs) await sendMsg(m);
  await ev("btnNewSession.click(); 1"); await sleep(400);
  await sendMsg("Laptop lama mulai lambat. Perbaiki dulu atau beli yang baru?");
  await ev("btnNewSession.click(); 1"); await sleep(400);
  await sendMsg("Bagaimana cara menyusun jadwal belajar untuk ujian bulan depan?");
  await ev("[...document.querySelectorAll('#sessionList .session')][0].click(); 1"); await sleep(700);
  const closed = () => ev("[...document.querySelectorAll('.disc-body')].every((b) => b.hidden)");
  if (!(await closed())) { await ev("document.querySelector('.disc-toggle').click(); 1"); await sleep(300); }
  await ev("document.getElementById('thread').scrollTop = document.getElementById('thread').scrollHeight; 1"); await sleep(300);
  await shot("answer");
  await ev("document.querySelector('.disc-toggle').click(); 1"); await sleep(400);
  await ev("document.querySelector('.disc-toggle').scrollIntoView({block: 'start'}); 1"); await sleep(300);
  await shot("discussion");
  await ev("tabIngatan.click(); 1"); await sleep(300); await ev("btnMemAdd.click(); 1"); await sleep(300);
  await ev(`(() => { const t = document.getElementById('memContent'); t.value = 'Aku lebih suka jawaban singkat dan santai.'; t.dispatchEvent(new Event('input')); return 1; })()`); await sleep(200);
  await shot("memory-scope");
  await ev("document.getElementById('memoryForm').closest('dialog').close(); 1").catch(() => {}); await sleep(200);
  await view(390, 844, true); await ev("document.getElementById('memoryDialog') && document.getElementById('memoryDialog').close && document.getElementById('memoryDialog').close(); 1").catch(() => {}); await sleep(500);
  await send("Page.navigate", { url: URL_ }); await sleep(1500);
  await ev("[...document.querySelectorAll('#sessionList .session')][0] && [...document.querySelectorAll('#sessionList .session')][0].click(); 1"); await sleep(800);
  await ev("document.querySelector('.answer') && document.querySelector('.answer').scrollIntoView({block: 'start'}); 1"); await sleep(300);
  await shot("mobile-answer");
  ws.close(); chrome.kill();
})();

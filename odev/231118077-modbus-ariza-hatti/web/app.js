// Modbus Arıza Hattı — arayüz: soru → bekleme döngüsü (osiloskop) → klip.
// Sunucu gerektirmez: katalog fetch ile yüklenir, seçim tarayıcıda router.js ile yapılır.
import { analyzeFrame, createRouter, crc16, extractFrame, normalize } from "./router.js";

const $ = (id) => document.getElementById(id);
const catalogReady = fetch(new URL("../data/catalog.json", import.meta.url)).then((r) => r.json());
const routerReady = catalogReady.then(createRouter);
const screens = { idle: $("idle"), waiting: $("waiting"), clip: $("clip") };
const MIN_WAIT_MS = 1400; // Bekleme döngüsü en az bu kadar oynar ("teknisyen hattı dinliyor" anı).
const asset = (p) => new URL(`../${p}`, import.meta.url).href;

const WAIT_LINES = [
  "$ hat dinleniyor... 19200 8E1",
  "Diferansiyel gerilim ölçülüyor...",
  "t3.5 sessizlik aralıkları taranıyor...",
  "CRC hesaplanıyor...",
  "Uygun arıza klibi aranıyor...",
];

let waitTimer = null;
let scopeRaf = null;
let audioCtx = null;

function show(name) {
  Object.entries(screens).forEach(([k, el]) => el.classList.toggle("hidden", k !== name));
}

function tick() {
  // Hattaki bayt sesi: kısa, kuru bir tık (WebAudio, dosya gerektirmez).
  if (!$("voice").checked) return;
  try {
    audioCtx = audioCtx || new AudioContext();
    const o = audioCtx.createOscillator(), g = audioCtx.createGain();
    o.type = "square"; o.frequency.value = 1200; g.gain.value = 0.02;
    o.connect(g).connect(audioCtx.destination);
    o.start(); o.stop(audioCtx.currentTime + 0.03);
  } catch { /* ses yoksa sessiz devam */ }
}

// ---- Osiloskop: sorunun baytlarını gerçek UART/RS-485 çerçevesi (8E1) olarak çizer ----
function uartBits(bytes) {
  const bits = Array(12).fill(1); // boşta hat = 1 (A > B)
  for (const b of bytes) {
    const data = Array.from({ length: 8 }, (_, i) => (b >> i) & 1); // LSB önce
    const parity = data.reduce((a, x) => a ^ x, 0); // çift parite
    bits.push(0, ...data, parity, 1); // start + 8 veri + parite + stop = 11 bit
  }
  return bits.concat(Array(12).fill(1));
}

function startScope(query) {
  const canvas = $("scope");
  const ctx = canvas.getContext("2d");
  const frame = extractFrame(normalize(query));
  const bytes = frame ?? Array.from(new TextEncoder().encode(query.slice(0, 24)));
  $("scopeInfo").textContent = frame
    ? `çerçeve: ${frame.map((b) => b.toString(16).toUpperCase().padStart(2, "0")).join(" ")} · 8E1`
    : `"${query.slice(0, 24)}${query.length > 24 ? "…" : ""}" → ${bytes.length} bayt · 19200 8E1`;
  const bits = uartBits(bytes);
  const bitW = 9;
  let offset = 0;
  const draw = () => {
    const { width: w, height: h } = canvas;
    ctx.fillStyle = "#06100b";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(80,255,160,.08)";
    for (let x = 0; x < w; x += 40) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 0; y < h; y += 30) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
    const trace = (color, hi, lo, invert) => {
      ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.beginPath();
      for (let x = 0; x <= w; x++) {
        const i = Math.floor((x + offset) / bitW) % bits.length;
        const bit = invert ? 1 - bits[i] : bits[i];
        const y = bit ? hi : lo;
        x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      }
      ctx.stroke();
    };
    trace("#50ffa0", 40, 80, false); // A
    trace("#ffb347", 140, 100, false); // B = A'nın tersi (diferansiyel)
    offset += 3;
    scopeRaf = requestAnimationFrame(draw);
  };
  draw();
}

function startWaiting(query) {
  show("waiting");
  const term = $("waitTerm");
  term.textContent = "";
  catalogReady.then((cat) => {
    const v = $("waitVideo");
    if (cat.wait_video && waitTimer) { // hâlâ bekliyorsak çekilmiş bekleme döngüsü videosunu oynat
      v.src = asset(cat.wait_video);
      v.classList.remove("hidden");
      screens.waiting.classList.add("has-video"); // videoda terminal ve sinyal zaten var
      v.play().catch(() => {});
    }
  });
  startScope(query);
  let i = 0;
  const step = () => { term.textContent += WAIT_LINES[i++ % WAIT_LINES.length] + "\n"; tick(); };
  step();
  waitTimer = setInterval(step, 400);
}

function stopWaiting() {
  clearInterval(waitTimer);
  waitTimer = null;
  cancelAnimationFrame(scopeRaf);
  const v = $("waitVideo");
  v.pause(); v.removeAttribute("src"); v.classList.add("hidden");
  screens.waiting.classList.remove("has-video");
}

function speak(text) {
  speechSynthesis.cancel();
  if (!$("voice").checked || !("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "tr-TR";
  u.rate = 1.05;
  speechSynthesis.speak(u);
}

function typeSteps(steps) {
  const term = $("clipSteps");
  term.innerHTML = "";
  steps.forEach((step, idx) => {
    setTimeout(() => {
      const line = document.createElement("div");
      if (step.startsWith("#")) {
        line.className = "cmt";
        line.textContent = step;
      } else {
        const ps = document.createElement("span");
        ps.className = "ps";
        ps.textContent = "› ";
        line.append(ps, document.createTextNode(step));
      }
      term.appendChild(line);
    }, 380 * idx);
  });
}

function renderFrame(query, decision) {
  // Çerçeve katmanı karar verdiyse baytları renklendirip göster: adres · fonksiyon · veri · CRC.
  const box = $("frameBox");
  box.replaceChildren();
  const f = extractFrame(normalize(query));
  if (!f) return box.classList.add("hidden");
  const info = analyzeFrame(normalize(query));
  const crcOk = crc16(f.slice(0, -2)) === (f[f.length - 2] | (f[f.length - 1] << 8));
  const role = (i) => (i === 0 ? "addr" : i === 1 ? "fc" : i >= f.length - 2 ? (crcOk ? "crc ok" : "crc bad") : "data");
  const labels = { addr: "adres", fc: "fonksiyon", data: "veri", crc: crcOk ? "CRC ✓" : "CRC ✗" };
  f.forEach((b, i) => {
    const cell = document.createElement("span");
    cell.className = `byte ${role(i)}`;
    cell.textContent = b.toString(16).toUpperCase().padStart(2, "0");
    cell.title = labels[role(i).split(" ")[0]];
    box.appendChild(cell);
  });
  const legend = document.createElement("div");
  legend.className = "frame-legend";
  legend.textContent = info?.reason ?? decision.reason;
  box.appendChild(legend);
  box.classList.remove("hidden");
}

function playClip(query, decision, clip, totalMs) {
  show("clip");
  $("clipCat").textContent = `${clip.clip_id} · ${clip.category}`;
  $("clipTitle").textContent = clip.title;
  $("clipScript").textContent = clip.script;
  $("clipWarn").textContent = clip.warning || "";
  $("clipWarn").classList.toggle("hidden", !clip.warning);
  $("clipJson").textContent = JSON.stringify(decision, null, 2);
  $("whyReason").textContent = decision.reason;
  $("whyLayer").textContent = decision.layer;
  $("whyConf").textContent = decision.confidence.toFixed(2);
  $("whyRouter").textContent = `${decision.latency_ms.toFixed(2)} ms`;
  $("whyTotal").textContent = `${Math.round(totalMs)} ms`;
  renderFrame(query, decision);

  const video = $("clipVideo");
  stopMedia();
  if (clip.video) {
    video.src = asset(clip.video);
    video.classList.remove("hidden");
    video.play().catch(() => {});
  } else {
    speak(clip.script); // Video henüz yoksa sesli anlatım + terminal klibi.
  }
  typeSteps(clip.steps || []);
}

function stopMedia() {
  speechSynthesis.cancel();
  const video = $("clipVideo");
  video.pause();
  video.removeAttribute("src");
  video.classList.add("hidden");
}

async function ask(query) {
  const btn = $("askBtn");
  btn.disabled = true;
  stopMedia();
  startWaiting(query);
  const started = performance.now();
  try {
    const router = await routerReady;
    const decision = router.route(query);
    const clip = router.clip(decision.clip_id);
    const left = MIN_WAIT_MS - (performance.now() - started);
    if (left > 0) await new Promise((r) => setTimeout(r, left));
    stopWaiting();
    playClip(query, decision, clip, performance.now() - started);
  } catch (err) {
    stopWaiting();
    show("idle");
    screens.idle.querySelector("p").textContent = "Klip kataloğu yüklenemedi. Sayfayı bir HTTP sunucusu üzerinden açtığından emin ol.";
    console.error(err);
  } finally {
    btn.disabled = false;
    $("q").focus();
  }
}

$("askForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("q").value.trim();
  if (q) ask(q);
});

$("chips").addEventListener("click", (e) => {
  if (e.target.tagName !== "BUTTON") return;
  $("q").value = e.target.textContent;
  ask(e.target.textContent);
});

$("voice").addEventListener("change", () => { if (!$("voice").checked) speechSynthesis.cancel(); });

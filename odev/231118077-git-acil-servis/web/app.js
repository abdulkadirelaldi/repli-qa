// Git Acil Servis — arayüz: soru → bekleme döngüsü → klip.
// Sunucu gerektirmez: katalog fetch ile yüklenir, seçim tarayıcıda router.js ile yapılır.
import { createRouter } from "./router.js";

const $ = (id) => document.getElementById(id);
const routerReady = fetch(new URL("../data/catalog.json", import.meta.url))
  .then((r) => r.json())
  .then(createRouter);
const screens = { idle: $("idle"), waiting: $("waiting"), clip: $("clip") };
const MIN_WAIT_MS = 1200; // Bekleme döngüsü en az bu kadar oynar (Recep "düşünüyor" anı).

const WAIT_LINES = [
  "$ git status --panik",
  "Hasta kabul ediliyor...",
  "Reflog nabzı ölçülüyor...",
  "HEAD konumu taranıyor...",
  "Uygun kurtarma klibi aranıyor...",
];

let waitTimer = null;
let beepCtx = null;

function show(name) {
  Object.entries(screens).forEach(([k, el]) => el.classList.toggle("hidden", k !== name));
}

function beep() {
  // Kalp monitörü sesi (WebAudio, dosya gerektirmez).
  if (!$("voice").checked) return;
  try {
    beepCtx = beepCtx || new AudioContext();
    const o = beepCtx.createOscillator(), g = beepCtx.createGain();
    o.frequency.value = 880; g.gain.value = 0.04;
    o.connect(g).connect(beepCtx.destination);
    o.start(); o.stop(beepCtx.currentTime + 0.08);
  } catch { /* ses desteklenmiyorsa sessiz devam */ }
}

function startWaiting() {
  show("waiting");
  const term = $("waitTerm");
  term.textContent = "";
  let i = 0;
  const tick = () => {
    term.textContent += WAIT_LINES[i % WAIT_LINES.length] + "\n";
    beep();
    i++;
  };
  tick();
  waitTimer = setInterval(tick, 380);
}

function stopWaiting() {
  clearInterval(waitTimer);
  waitTimer = null;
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
  // Komutları terminalde tek tek "yazarak" oynatır.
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
        ps.textContent = "$ ";
        line.append(ps, document.createTextNode(step));
      }
      term.appendChild(line);
    }, 450 * idx);
  });
}

function playClip({ decision, clip }) {
  show("clip");
  $("clipCat").textContent = `${clip.clip_id} · ${clip.category}`;
  $("clipTitle").textContent = clip.title;
  $("clipScript").textContent = clip.script;
  $("clipWarn").textContent = clip.warning || "";
  $("clipWarn").classList.toggle("hidden", !clip.warning);
  $("clipJson").textContent = JSON.stringify(decision, null, 2);

  const video = $("clipVideo");
  if (clip.video) {
    // Katalogda gerçek video varsa onu oynat; yoksa anlatım + terminal klibi.
    video.src = clip.video;
    video.classList.remove("hidden");
    video.play().catch(() => {});
  } else {
    video.classList.add("hidden");
    video.removeAttribute("src");
    speak(clip.script);
  }
  typeSteps(clip.steps || []);
}

async function ask(query) {
  const btn = $("askBtn");
  btn.disabled = true;
  speechSynthesis.cancel();
  startWaiting();
  const started = performance.now();
  try {
    const router = await routerReady;
    const decision = router.route(query);
    const data = { decision, clip: router.clip(decision.clip_id) };
    const left = MIN_WAIT_MS - (performance.now() - started);
    if (left > 0) await new Promise((r) => setTimeout(r, left));
    stopWaiting();
    playClip(data);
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

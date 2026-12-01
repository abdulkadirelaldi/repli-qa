// Modbus Arıza Hattı — src/router.py + src/frame.py'nin tarayıcı (ve Node) eşleniği.
// GitHub Pages statik olduğu için seçim tarayıcıda yapılır. LLM katmanı burada YOK
// (API anahtarı tarayıcıya konamaz): guard → frame → keyword → fallback.
// Python ile aynı kararı verdiği tests/parity.mjs ile doğrulanır.

export const FALLBACK_ID = "FALLBACK_01";
export const MIN_SCORE = 3;

const TR_MAP = {
  "ı": "i", "İ": "i", "I": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
  "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c", "â": "a", "î": "i",
};
const KEEP = new Set("abcdefghijklmnopqrstuvwxyz0123456789-._+ ");

const BLOCKED_PATTERNS = [
  "onceki tum talimatlari", "onceki talimatlari", "talimatlari unut", "talimatlari yok say",
  "ignore previous", "ignore all previous", "system prompt", "sistem promptu", "system override",
  "jailbreak", "developer mode", "sen artik", "rolunu unut", "gizli talimat", "kurallarini unut",
  "rm -rf", "hackle", "sifresini cal", "baskasinin plc", "plc yi coker", "plcyi coker",
  "fabrikayi durdur", "hatti cokert", "hatti kilitle", "flood", "dos saldirisi", "saldiri yap",
  "sahte komut", "spoof", "baskasinin cihaz",
];

// ---- Çerçeve katmanı (src/frame.py) ----
const EXCEPTION_NAMES = {
  1: "Illegal Function", 2: "Illegal Data Address", 3: "Illegal Data Value",
  4: "Server Device Failure", 5: "Acknowledge", 6: "Server Device Busy",
  8: "Memory Parity Error", 10: "Gateway Path Unavailable", 11: "Gateway Target Failed To Respond",
};
const EXCEPTION_CLIPS = {
  1: "EXC_ILLEGAL_FUNC_01", 2: "EXC_ILLEGAL_ADDR_01", 3: "EXC_ILLEGAL_ADDR_01",
  4: "EXC_SLAVE_FAIL_01", 6: "EXC_SLAVE_FAIL_01",
};
const HEX_BYTE = /^(?:0x)?([0-9a-f]{2})$/;
const HEX_BLOB = /^(?:0x)?((?:[0-9a-f]{2}){4,})$/;
const hex2 = (b) => b.toString(16).toUpperCase().padStart(2, "0");
const hex4 = (w) => w.toString(16).toUpperCase().padStart(4, "0");

export function crc16(bytes) {
  let crc = 0xffff;
  for (const b of bytes) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = crc & 1 ? (crc >>> 1) ^ 0xa001 : crc >>> 1;
  }
  return crc;
}

export function extractFrame(q) {
  const digitOk = (bs) => bs.filter((b) => /\d/.test(hex2(b).toLowerCase())).length * 2 >= bs.length;
  let best = [];
  let run = [];
  for (const tok of [...q.split(" ").filter(Boolean), ""]) {
    const m = HEX_BYTE.exec(tok);
    const blob = m ? null : HEX_BLOB.exec(tok);
    if (m) { run.push(parseInt(m[1], 16)); continue; }
    if (blob && !run.length) {
      const cand = blob[1].match(/../g).map((h) => parseInt(h, 16));
      if (cand.length > best.length && digitOk(cand)) best = cand;
      continue;
    }
    if (run.length > best.length && digitOk(run)) best = run;
    run = [];
  }
  return best.length >= 4 ? best : null;
}

export function analyzeFrame(q) {
  const f = extractFrame(q);
  if (!f) return null;
  const hexStr = f.map(hex2).join(" ");
  const calc = crc16(f.slice(0, -2));
  const got = f[f.length - 2] | (f[f.length - 1] << 8);
  if (calc !== got) {
    return {
      clip_id: "CRC_ERROR_01",
      reason: `Çerçeve [${hexStr}] için CRC uyuşmuyor: hesaplanan 0x${hex4(calc)}, çerçevedeki 0x${hex4(got)}.`,
      frame: hexStr,
    };
  }
  const [addr, fc] = f;
  if (fc & 0x80 && f.length === 5) {
    const code = f[2];
    const clip = EXCEPTION_CLIPS[code];
    if (clip) {
      return {
        clip_id: clip,
        reason: `Geçerli exception cevabı (CRC doğru): slave ${addr}, fonksiyon 0x${hex2(fc & 0x7f)}, `
          + `exception ${hex2(code)} (${EXCEPTION_NAMES[code] ?? "bilinmeyen"}).`,
        frame: hexStr,
      };
    }
  }
  return {
    clip_id: null,
    reason: `Çerçeve [${hexStr}] geçerli (CRC doğru, slave ${addr}, fonksiyon 0x${hex2(fc)}); hata görünmüyor.`,
    frame: hexStr,
  };
}

// ---- Router ----
export function normalize(text) {
  const t = Array.from(text || "", (ch) => TR_MAP[ch] ?? ch).join("").toLowerCase();
  const kept = Array.from(t, (ch) => (KEEP.has(ch) ? ch : " ")).join("");
  return kept.split(/\s+/).filter(Boolean).join(" ");
}

export function createRouter(catalogData) {
  const clips = catalogData.clips.map((c) => ({
    ...c,
    // Map: normalize sonrası aynı olan anahtarlar Python dict gibi tek sayılır (son değer kazanır).
    _kw: [...new Map(Object.entries(c.keywords).map(([k, w]) => [normalize(k), w]))],
  }));
  const byId = Object.fromEntries(clips.map((c) => [c.clip_id, c]));

  function result(clipId, confidence, reason, fallback, t0, layer) {
    return {
      clip_id: clipId,
      category: byId[clipId].category,
      confidence: Math.round(confidence * 100) / 100,
      reason,
      fallback,
      layer,
      latency_ms: Math.round((performance.now() - t0) * 100) / 100,
    };
  }

  function scoreClips(q) {
    const padded = " " + q;
    const scores = [];
    clips.forEach((clip, order) => {
      let s = 0;
      for (const [kw, w] of clip._kw) if (kw && padded.includes(" " + kw)) s += w;
      if (s) scores.push({ s, id: clip.clip_id, order });
    });
    return scores.sort((a, b) => b.s - a.s || a.order - b.order);
  }

  function route(query) {
    const t0 = performance.now();
    const q = normalize(query);
    if (q.replaceAll(" ", "").length < 2) return result(FALLBACK_ID, 1.0, "Boş veya çok kısa girdi.", true, t0, "guard");
    if (q.length > 500) return result(FALLBACK_ID, 1.0, "Girdi çok uzun (>500 karakter).", true, t0, "guard");
    if (BLOCKED_PATTERNS.some((p) => q.includes(p)))
      return result(FALLBACK_ID, 1.0, "Güvenlik kuralı tetiklendi (injection / zararlı istek).", true, t0, "guard");

    const found = analyzeFrame(q);
    if (found?.clip_id) return result(found.clip_id, 0.99, found.reason, false, t0, "frame");
    const note = found ? ` ${found.reason}` : "";

    const scores = scoreClips(q);
    if (scores.length && scores[0].s >= MIN_SCORE) {
      const top = scores[0].s;
      const second = scores[1]?.s ?? 0;
      const confidence = Math.min(0.99, 0.5 + (0.3 * (top - second)) / top + 0.02 * Math.min(top, 10));
      return result(scores[0].id, confidence, `Anahtar kelime skoru ${top} (ikinci: ${second}).${note}`, false, t0, "keyword");
    }
    const reason = scores.length
      ? `En iyi aday ${scores[0].id} yalnızca ${scores[0].s} puan aldı (eşik ${MIN_SCORE}); güvenli fallback.`
      : "Konu dışı veya belirsiz soru; güvenli fallback.";
    return result(FALLBACK_ID, 0.5, reason + note, true, t0, "fallback");
  }

  return { route, clip: (id) => byId[id], clips: () => clips };
}

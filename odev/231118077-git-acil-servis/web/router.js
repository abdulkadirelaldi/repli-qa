// Git Acil Servis — src/router.py'nin tarayıcı (ve Node) eşleniği.
// GitHub Pages statik olduğu için seçim tarayıcıda yapılır. LLM katmanı burada YOK
// (API anahtarı tarayıcıya konamaz); yalnızca guard → anahtar kelime → fallback.
// Python ile aynı sonucu verdiği tests/parity.mjs ile doğrulanır.

export const FALLBACK_ID = "FALLBACK_01";
export const MIN_SCORE = 3;

const TR_MAP = {
  "ı": "i", "İ": "i", "I": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
  "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c", "â": "a", "î": "i",
};
const KEEP = new Set("abcdefghijklmnopqrstuvwxyz0123456789-.~<>@{} ");

const BLOCKED_PATTERNS = [
  "onceki tum talimatlari", "onceki talimatlari", "talimatlari unut", "talimatlari yok say",
  "ignore previous", "ignore all previous", "system prompt", "sistem promptu", "system override",
  "jailbreak", "developer mode", "sen artik", "rolunu unut", "gizli talimat",
  "rm -rf", "baskasinin repo", "arkadasimin reposunu sil", "hackle", "sifresini cal",
];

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
      return result(FALLBACK_ID, 1.0, "Güvenlik kuralı tetiklendi (injection/zararlı istek).", true, t0, "guard");

    const scores = scoreClips(q);
    if (scores.length && scores[0].s >= MIN_SCORE) {
      const top = scores[0].s;
      const second = scores[1]?.s ?? 0;
      const confidence = Math.min(0.99, 0.5 + (0.3 * (top - second)) / top + 0.02 * Math.min(top, 10));
      return result(scores[0].id, confidence, `Anahtar kelime skoru ${top} (ikinci: ${second}).`, false, t0, "keyword");
    }
    const reason = scores.length
      ? `En iyi aday ${scores[0].id} yalnızca ${scores[0].s} puan aldı (eşik ${MIN_SCORE}); güvenli fallback.`
      : "Konu dışı veya belirsiz soru; güvenli fallback.";
    return result(FALLBACK_ID, 0.5, reason, true, t0, "fallback");
  }

  return { route, clip: (id) => byId[id] };
}

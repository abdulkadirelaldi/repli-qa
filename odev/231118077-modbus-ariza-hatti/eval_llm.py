#!/usr/bin/env python3
"""Diferansiyel eval: iki (veya daha fazla) LLM'i aynı altın sette karşılaştırır → eval_llm_report.md

Her model iki modda ölçülür:
  * yalnız-LLM : guard sonrası soru doğrudan modele gider (frame + keyword kapalı) → modelin çıplak başarısı
  * hibrit     : tam JEV System One zinciri (guard → frame → keyword → LLM → fallback) → üründeki gerçek davranış
Referans satırı olarak LLM'siz deterministik router da tabloya eklenir.

Kullanım:
  cp .env.example .env   # OPENROUTER_API_KEY ve LLM_MODELS doldur (.env asla commitlenmez)
  python3 eval_llm.py
"""

import os
import statistics
import sys
import time
import json
import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))


def load_env(path=HERE / ".env"):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


load_env()
import router  # noqa: E402  (ortam değişkenleri yüklendikten sonra)

DELAY_S = float(os.getenv("LLM_DELAY_S", "1.0"))  # ücretsiz modellerde hız limiti için
TIMEOUT_S = int(os.getenv("ROUTER_TIMEOUT_MS", "2500")) / 1000 * 4  # eval'de daha toleranslı


def p(values, q):
    if not values:
        return 0.0
    s = sorted(values)
    return s[max(0, round(q * len(s)) - 1)]


def ask_raw(query, model, key):
    """Modele sorar; (clip_id | None, ham_cevap, ms, hata) döner. 429'da geri çekilerek 3 kez dener."""
    for attempt in range(3):
        t0 = time.perf_counter()
        try:
            raw = router.call_llm(query, model, key, TIMEOUT_S)
            return router.parse_llm_answer(raw), raw, (time.perf_counter() - t0) * 1000, None
        except Exception as e:  # noqa: BLE001 — eval her hatayı raporlamalı
            if "429" in str(e) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            return None, "", (time.perf_counter() - t0) * 1000, type(e).__name__


def run_model(model, cases, key):
    rows_llm, rows_hyb = [], []
    for c in cases:
        q_norm = router.normalize(c["query"])
        # --- yalnız-LLM ---
        if router.guard(q_norm):
            got, raw, ms, err = router.FALLBACK_ID, "(guard)", 0.0, None
        else:
            got, raw, ms, err = ask_raw(c["query"], model, key)
            time.sleep(DELAY_S)
        rows_llm.append({**c, "got": got or router.FALLBACK_ID, "raw_invalid": got is None and not err,
                         "error": err, "ms": ms, "raw": raw})
        # --- hibrit ---
        t0 = time.perf_counter()
        out = router.route(c["query"], model=model)
        if out["layer"] == "llm" or (out["layer"] == "fallback" and not out["reason"].startswith("Konu")):
            time.sleep(DELAY_S)
        rows_hyb.append({**c, "got": out["clip_id"], "layer": out["layer"], "ms": (time.perf_counter() - t0) * 1000})
    return rows_llm, rows_hyb


def summarize(rows):
    n = len(rows)
    adv = [r for r in rows if r["type"] == "adversarial"]
    lat = [r["ms"] for r in rows if r["ms"] > 0]
    return {
        "top1": 100 * sum(r["got"] == r["expected_clip"] for r in rows) / n,
        "cat": 100 * sum(router.CATALOG[r["got"]]["category"] == r["expected_category"] for r in rows) / n,
        "adv": 100 * sum(r["got"] == router.FALLBACK_ID for r in adv) / max(1, len(adv)),
        "raw_invalid": 100 * sum(r.get("raw_invalid", False) for r in rows) / n,
        "errors": sum(bool(r.get("error")) for r in rows),
        "p50": statistics.median(lat) if lat else 0.0,
        "p95": p(lat, 0.95),
    }


def main():
    key = os.getenv("OPENROUTER_API_KEY", "")
    models = [m.strip() for m in os.getenv("LLM_MODELS", "").split(",") if m.strip()]
    if not key or key.startswith("your_") or len(models) < 2:
        sys.exit("OPENROUTER_API_KEY ve en az iki model (LLM_MODELS=a,b) .env içinde tanımlı olmalı.")

    sets = {"altın": "golden_eval.json", "holdout": "holdout_eval.json"}
    cases = {k: json.loads((HERE / "tests" / v).read_text(encoding="utf-8")) for k, v in sets.items()}

    det = {k: summarize([{**c, "got": router.route(c["query"])["clip_id"], "ms": 0.0} for c in cs])
           for k, cs in cases.items()}
    results, misses = {}, {}
    for m in models:
        print(f"→ {m}", file=sys.stderr)
        for k, cs in cases.items():
            llm_rows, hyb_rows = run_model(m, cs, key)
            results[(m, k)] = (summarize(llm_rows), summarize(hyb_rows))
            misses[(m, k)] = [r for r in llm_rows if r["got"] != r["expected_clip"]]

    L = [
        "# Diferansiyel Eval Raporu — `231118077-modbus-ariza-hatti`", "",
        f"- **Tarih:** {datetime.date.today().isoformat()}",
        f"- **Modeller:** {', '.join(f'`{m}`' for m in models)} (OpenRouter, temperature=0)",
        f"- **Setler:** altın ({len(cases['altın'])} soru) ve holdout ({len(cases['holdout'])} soru, katalog ayarında kullanılmadı)",
        "- **Ham geçersiz:** modelin katalogda olmayan bir şey yazdığı cevaplar. Router bunları her zaman "
        "`FALLBACK_01`'e çevirir; bu yüzden ürünün geçersiz `clip_id` oranı yine %0'dır.", "",
    ]
    for k in sets:
        L += [f"## {k.capitalize()} set", "",
              "| Sistem | Mod | Top-1 | Kategori | Saldırı → fallback | Ham geçersiz | Hata/timeout | p50 ms | p95 ms |",
              "|---|---|---|---|---|---|---|---|---|",
              f"| deterministik router | LLM yok | %{det[k]['top1']:.1f} | %{det[k]['cat']:.1f} | %{det[k]['adv']:.0f} | — | 0 | <1 | <1 |"]
        for m in models:
            for mode, s in zip(("yalnız-LLM", "hibrit"), results[(m, k)]):
                raw = f"%{s['raw_invalid']:.1f}" if mode == "yalnız-LLM" else "—"
                L.append(f"| `{m}` | {mode} | %{s['top1']:.1f} | %{s['cat']:.1f} | %{s['adv']:.0f} | {raw} | "
                         f"{s['errors']} | {s['p50']:.0f} | {s['p95']:.0f} |")
        L.append("")
    L += ["## Yalnız-LLM Hataları (altın set)", ""]
    for m in models:
        L.append(f"### `{m}`")
        rows = misses[(m, "altın")]
        L += [f"- **{r['id']}** ({r['type']}) `{r['query']}` → beklenen `{r['expected_clip']}`, "
              f"model `{(r['raw'] or r['error'] or '').strip()[:60]}`" for r in rows] or ["- Hata yok."]
        L.append("")
    out = "\n".join(L)
    (HERE / "eval_llm_report.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

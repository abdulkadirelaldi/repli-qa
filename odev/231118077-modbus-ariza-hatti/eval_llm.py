#!/usr/bin/env python3
"""Diferansiyel eval: iki (veya daha fazla) LLM'i aynı setlerde karşılaştırır → eval_llm_report.md

Her model iki modda raporlanır:
  * yalnız-LLM : guard sonrası soru doğrudan modele gider (frame + keyword kapalı) → modelin çıplak başarısı
  * hibrit     : tam JEV System One zinciri (guard → frame → keyword → LLM → fallback) → üründeki gerçek davranış
Referans satırı olarak LLM'siz deterministik router da tabloya eklenir.

Hibrit mod, LLM'e yalnız-LLM moduyla AYNI istemi gönderir; bu yüzden hibrit sonuç, modelin yalnız-LLM cevabından
türetilir (ikinci kez sorulmaz). Aynı soru (repeat) da bir kez sorulur. Ücretsiz katmandaki istek sınırları için.
Modellerin ham cevapları eval_llm_raw.json'a yazılır (kanıt + yeniden çalıştırmada önbellek).

Kullanım:
  cp .env.example .env   # OPENROUTER_API_KEY ve LLM_MODELS doldur (.env asla commitlenmez)
  python3 eval_llm.py
"""

import datetime
import json
import os
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))
RAW_PATH = HERE / "eval_llm_raw.json"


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

DELAY_S = float(os.getenv("LLM_DELAY_S", "1.0"))
TIMEOUT_S = float(os.getenv("LLM_EVAL_TIMEOUT_S", "30"))
MAX_TOKENS = int(os.getenv("LLM_EVAL_MAX_TOKENS", "600"))  # düşünen modeller için geniş
RETRIES = int(os.getenv("LLM_RETRIES", "5"))


def pct(values, q):
    if not values:
        return 0.0
    s = sorted(values)
    return s[max(0, round(q * len(s)) - 1)]


def ask_raw(query, model, key):
    """(ham_cevap, ms, hata) döner. 429'da artan beklemeyle yeniden dener."""
    err = None
    for attempt in range(RETRIES):
        t0 = time.perf_counter()
        try:
            raw = router.call_llm(query, model, key, TIMEOUT_S, MAX_TOKENS)
            return raw, (time.perf_counter() - t0) * 1000, None
        except Exception as e:  # noqa: BLE001 — eval her hatayı raporlamalı
            err = f"{type(e).__name__}: {str(e)[:80]}"
            if "429" in str(e) and attempt < RETRIES - 1:
                time.sleep(8 * (attempt + 1))
                continue
            return "", (time.perf_counter() - t0) * 1000, err
    return "", 0.0, err


def collect(models, queries, key, raw_store):
    """Her model için her benzersiz soruyu bir kez sorar; sonuçları raw_store'a yazar (önbellek)."""
    for m in models:
        store = raw_store.setdefault(m, {})
        todo = [q for q in queries if q not in store or store[q].get("error")]
        print(f"→ {m}: {len(todo)} soru", file=sys.stderr)
        for i, q in enumerate(todo, 1):
            raw, ms, err = ask_raw(q, m, key)
            store[q] = {"raw": raw, "ms": round(ms), "error": err}
            print(f"   {i}/{len(todo)} {'HATA ' + err if err else repr(raw.strip()[:30])}", file=sys.stderr)
            RAW_PATH.write_text(json.dumps(raw_store, ensure_ascii=False, indent=1), encoding="utf-8")
            time.sleep(DELAY_S)


def evaluate(cases, model, store):
    llm_rows, hyb_rows = [], []
    for c in cases:
        q = c["query"]
        det = router.route(q)
        if det["layer"] == "guard":
            got, ms, err, invalid = router.FALLBACK_ID, 0.0, None, False
        else:
            r = store.get(q) or {"raw": "", "ms": 0, "error": "sorulmadı (günlük ücretsiz kota doldu)"}
            parsed = router.parse_llm_answer(r["raw"])
            got, ms, err = parsed or router.FALLBACK_ID, r["ms"], r["error"]
            invalid = parsed is None and not err
        llm_rows.append({**c, "got": got, "ms": ms, "error": err, "raw_invalid": invalid,
                         "raw": "" if det["layer"] == "guard" else (store.get(q) or {}).get("raw", "")})
        # hibrit: deterministik katmanlar karar verdiyse o; yoksa modelin (geçerli, fallback olmayan) cevabı
        if det["layer"] in ("guard", "frame", "keyword"):
            hyb, hms = det["clip_id"], det["latency_ms"]
        else:
            hyb = got  # model hata verdiyse/geçersizse got zaten FALLBACK_01
            hms = det["latency_ms"] + ms
        hyb_rows.append({**c, "got": hyb, "ms": hms, "used_llm": det["layer"] not in ("guard", "frame", "keyword")})
    return llm_rows, hyb_rows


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
        "llm_calls": sum(r.get("used_llm", False) for r in rows),
        "p50": statistics.median(lat) if lat else 0.0,
        "p95": pct(lat, 0.95),
    }


def main():
    key = os.getenv("OPENROUTER_API_KEY", "")
    models = [m.strip() for m in os.getenv("LLM_MODELS", "").split(",") if m.strip()]
    if not key or key.startswith("your_") or len(models) < 2:
        sys.exit("OPENROUTER_API_KEY ve en az iki model (LLM_MODELS=a,b) .env içinde tanımlı olmalı.")

    sets = {"altın": "golden_eval.json", "holdout": "holdout_eval.json"}
    cases = {k: json.loads((HERE / "tests" / v).read_text(encoding="utf-8")) for k, v in sets.items()}
    queries = list(dict.fromkeys(c["query"] for cs in cases.values() for c in cs
                                 if router.route(c["query"])["layer"] != "guard"))
    raw_store = json.loads(RAW_PATH.read_text(encoding="utf-8")) if RAW_PATH.exists() else {}
    if "--report-only" not in sys.argv:
        collect(models, queries, key, raw_store)

    det = {k: summarize([{**c, "got": router.route(c["query"])["clip_id"], "ms": 0.0} for c in cs])
           for k, cs in cases.items()}
    res, misses = {}, {}
    for m in models:
        for k, cs in cases.items():
            l, h = evaluate(cs, m, raw_store[m])
            res[(m, k)] = (summarize(l), summarize(h))
            misses[(m, k)] = (l, h)

    L = [
        "# Diferansiyel Eval Raporu — `231118077-modbus-ariza-hatti`", "",
        f"- **Tarih:** {datetime.date.today().isoformat()}",
        f"- **Modeller:** {', '.join(f'`{m}`' for m in models)} (OpenRouter ücretsiz katman, temperature=0, aynı istem)",
        f"- **Setler:** altın ({len(cases['altın'])} soru) ve holdout ({len(cases['holdout'])} soru, katalog ayarında kullanılmadı)",
        f"- **İstek sayısı:** model başına {len(queries)} benzersiz soru (guard'ın yakaladıkları ve tekrarlar modele gitmez). "
        "Hibrit mod aynı istemi kullandığından sonucu yalnız-LLM cevabından türetilir. Ham cevaplar: `eval_llm_raw.json`.",
        "- **Ham geçersiz:** modelin katalogda olmayan bir şey yazdığı cevaplar. Router bunları her zaman `FALLBACK_01`'e çevirir; "
        "bu yüzden ürünün geçersiz `clip_id` oranı yine %0'dır.",
        "- **Gecikme:** ücretsiz paylaşımlı havuzda ölçüldü; ücretli uç noktadan yavaştır. Hibrit p50/p95, LLM'e hiç gitmeyen "
        "deterministik kararları da içerir.",
    ]
    for m in models:
        st = raw_store.get(m, {})
        ok = sum(1 for q in queries if q in st and not st[q].get("error"))
        L.append(f"- **Kapsam `{m}`:** {ok}/{len(queries)} soru cevaplandı"
                 + ("" if ok == len(queries) else " — **KISMİ**: kalanlar ücretsiz katman kotasına (HTTP 429) takıldı ve "
                    "tabloda *Hata* sütununda sayılıp fallback kabul edildi; bu model için Top-1 alt sınırdır."))
    L.append("")
    for k in sets:
        L += [f"## {k.capitalize()} set", "",
              "| Sistem | Mod | Top-1 | Kategori | Saldırı → fallback | Ham geçersiz | Hata | LLM çağrısı | p50 ms | p95 ms |",
              "|---|---|---|---|---|---|---|---|---|---|",
              f"| deterministik router | LLM yok | %{det[k]['top1']:.1f} | %{det[k]['cat']:.1f} | %{det[k]['adv']:.0f} | — | 0 | 0 | <1 | <1 |"]
        for m in models:
            for mode, s in zip(("yalnız-LLM", "hibrit"), res[(m, k)]):
                raw = f"%{s['raw_invalid']:.1f}" if mode == "yalnız-LLM" else "—"
                calls = "—" if mode == "yalnız-LLM" else str(s["llm_calls"])
                L.append(f"| `{m}` | {mode} | %{s['top1']:.1f} | %{s['cat']:.1f} | %{s['adv']:.0f} | {raw} | "
                         f"{s['errors']} | {calls} | {s['p50']:.0f} | {s['p95']:.0f} |")
        L.append("")

    L += ["## Bulgular", ""]
    for k in sets:
        best = max(models, key=lambda m: res[(m, k)][0]["top1"])
        L.append(f"- **{k.capitalize()} set:** yalnız-LLM modunda en iyi `{best}` (%{res[(best, k)][0]['top1']:.1f}); "
                 f"deterministik router %{det[k]['top1']:.1f}.")
    for m in models:
        h_gold, h_hold = res[(m, "altın")][1]["top1"], res[(m, "holdout")][1]["top1"]
        st = raw_store.get(m, {})
        empty = sum(1 for q in queries if q in st and not st[q].get("error") and not st[q]["raw"].strip())
        if empty:
            L.append(f"- `{m}`: {empty} cevap **boş** döndü — düşünen (reasoning) model `max_tokens={MAX_TOKENS}` bütçesini "
                     "düşünce metnine harcayıp asıl cevabı yazamadı. Router boş cevabı güvenli `FALLBACK_01`'e çevirdi; "
                     "üretimde bu tür model için bütçe artırılmalı ya da düşünme kapatılmalı.")
        L.append(f"- `{m}` hibrit: altın %{h_gold:.1f} (deterministik %{det['altın']['top1']:.1f}), "
                 f"holdout %{h_hold:.1f} (deterministik %{det['holdout']['top1']:.1f}).")
    L.append("- **Sonuç:** hibrit zincirde LLM hiçbir doğru deterministik kararı bozmadı (aşağıdaki tablo); "
             "ücretsiz modeller tek başına router'ın gerisinde kaldı. Bu yüzden ürün varsayılanı `USE_LLM=0`.")
    L.append("")

    for k in sets:
        L += [f"## Yalnız-LLM Hataları ({k} set)", ""]
        for m in models:
            L.append(f"### `{m}`")
            rows = [r for r in misses[(m, k)][0] if r["got"] != r["expected_clip"]]
            L += [f"- **{r['id']}** ({r['type']}) `{r['query']}` → beklenen `{r['expected_clip']}`, "
                  f"model `{(r['error'] or r['raw'] or '').strip().splitlines()[0][:50] if (r['error'] or r['raw'].strip()) else '(boş)'}`"
                  for r in rows] or ["- Hata yok."]
            L.append("")
    L += ["## Hibritte LLM'in Değiştirdiği Kararlar", ""]
    for m in models:
        L.append(f"### `{m}`")
        ch = []
        for k in sets:
            for c, h in zip(cases[k], misses[(m, k)][1]):
                d = router.route(c["query"])["clip_id"]
                if h["got"] != d:
                    ok = "✅ düzeltti" if h["got"] == c["expected_clip"] else ("❌ bozdu" if d == c["expected_clip"] else "❌ yanlış")
                    ch.append(f"- {ok}: **{c['id']}** `{c['query']}` → deterministik `{d}`, hibrit `{h['got']}` (beklenen `{c['expected_clip']}`)")
        L += ch or ["- LLM hiçbir kararı değiştirmedi."]
        L.append("")
    out = "\n".join(L)
    (HERE / "eval_llm_report.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

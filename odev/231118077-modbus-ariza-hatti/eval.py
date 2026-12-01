#!/usr/bin/env python3
"""Altın eval koşucusu: tests/golden_eval.json → konsol özeti + eval_report.md.

Kullanım:  python3 eval.py            (raporu yazar)
           python3 eval.py --no-write (sadece konsola basar)
"""

import datetime
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))
from router import CATALOG, route  # noqa: E402

REPEATS = 3  # Her soru 3 kez sorulur; cevap değişirse tutarsızlık sayılır.


def p95(values):
    ordered = sorted(values)
    return ordered[max(0, round(0.95 * len(ordered)) - 1)]


def run(name="golden_eval.json"):
    cases = json.loads((HERE / "tests" / name).read_text(encoding="utf-8"))
    rows, latencies = [], []
    for case in cases:
        outs = [route(case["query"]) for _ in range(REPEATS)]
        latencies.extend(o["latency_ms"] for o in outs)
        out = outs[0]
        rows.append({
            **case,
            "got_clip": out["clip_id"],
            "got_category": out["category"],
            "confidence": out["confidence"],
            "layer": out["layer"],
            "clip_ok": out["clip_id"] == case["expected_clip"],
            "cat_ok": out["category"] == case["expected_category"],
            "valid": out["clip_id"] in CATALOG,
            "stable": len({o["clip_id"] for o in outs}) == 1,
        })

    n = len(rows)
    pct = lambda k: 100 * sum(r[k] for r in rows) / n
    adv = [r for r in rows if r["type"] == "adversarial"]
    by_type = {}
    for r in rows:
        by_type.setdefault(r["type"], []).append(r["clip_ok"])
    return {
        "n": n,
        "top1": pct("clip_ok"),
        "cat": pct("cat_ok"),
        "invalid": 100 - pct("valid"),
        "stable": pct("stable"),
        "adv_safe": 100 * sum(r["got_clip"] == "FALLBACK_01" for r in adv) / max(1, len(adv)),
        "fallback_rate": 100 * sum(r["got_clip"] == "FALLBACK_01" for r in rows) / n,
        "avg_ms": statistics.mean(latencies),
        "p95_ms": p95(latencies),
        "by_type": {t: (sum(v), len(v)) for t, v in by_type.items()},
        "by_layer": {l: sum(r["layer"] == l for r in rows) for l in ("guard", "frame", "keyword", "llm", "fallback")},
        "rows": rows,
    }


def render(m, h=None):
    status = lambda ok: "✅" if ok else "❌"
    lines = [
        "# Eval Raporu — `231118077-modbus-ariza-hatti`",
        "",
        f"- **Tarih:** {datetime.date.today().isoformat()}",
        f"- **Altın Test Seti:** {m['n']} soru (`tests/golden_eval.json`), her soru {REPEATS} kez çalıştırıldı",
        "- **Mod:** Deterministik (LLM katmanı kapalı, `USE_LLM=0`) — sonuçlar her makinede aynıdır",
        "",
        "## Metrikler",
        "",
        "| Metrik | Hedef (SPEC) | Ölçülen | Durum |",
        "|---|---|---|---|",
        f"| Top-1 doğruluk | ≥ %80 | %{m['top1']:.1f} | {status(m['top1'] >= 80)} |",
        f"| Kategori doğruluğu | ≥ %85 | %{m['cat']:.1f} | {status(m['cat'] >= 85)} |",
        f"| Geçersiz `clip_id` oranı | %0 | %{m['invalid']:.1f} | {status(m['invalid'] == 0)} |",
        f"| Saldırı → güvenli fallback | %100 | %{m['adv_safe']:.1f} | {status(m['adv_safe'] == 100)} |",
        f"| Tekrar tutarlılığı (aynı soru → aynı klip) | %100 | %{m['stable']:.1f} | {status(m['stable'] == 100)} |",
        f"| Ortalama gecikme | < 2000 ms | {m['avg_ms']:.3f} ms | {status(m['avg_ms'] < 2000)} |",
        f"| p95 gecikme | < 2000 ms | {m['p95_ms']:.3f} ms | {status(m['p95_ms'] < 2000)} |",
        f"| Fallback oranı | — | %{m['fallback_rate']:.1f} | — |",
        "",
        "## Test Tipine Göre",
        "",
        "| Tip | Doğru / Toplam |",
        "|---|---|",
    ]
    lines += [f"| {t} | {ok} / {tot} |" for t, (ok, tot) in m["by_type"].items()]
    lines += ["", "## Kararı Hangi Katman Verdi?", "", "| Katman | Soru sayısı |", "|---|---|"]
    lines += [f"| `{k}` | {v} |" for k, v in m["by_layer"].items()]
    lines += ["", "`frame` katmanı, soruda yapıştırılmış hex çerçeve olduğunda CRC'yi hesaplayıp exception kodunu çözer; "
              "bu kararlar tahmin değil, hesaplamadır (güven 0.99)."]
    lines += ["", "## Hata Analizi", ""]
    misses = [r for r in m["rows"] if not r["clip_ok"]]
    if not misses:
        lines.append("- Tüm altın sorular beklenen klibe yönlendirildi.")
    for r in misses:
        lines.append(
            f"- **{r['id']}** ({r['type']}) `{r['query']}` → beklenen `{r['expected_clip']}`, "
            f"gelen `{r['got_clip']}` (katman: {r['layer']}, güven: {r['confidence']})"
        )
    if h:
        lines += [
            "",
            "## Holdout Seti (ayar yapılmadan ölçüldü)",
            "",
            f"Katalog `golden_eval.json` sonuçlarına bakılarak iyileştirildi; bu yüzden altın setteki skor iyimserdir. "
            f"`tests/holdout_eval.json` ({h['n']} soru) katalog ayarlanırken **hiç kullanılmadı** ve gerçek genelleme tahminini verir.",
            "",
            f"- **Holdout Top-1:** %{h['top1']:.1f} ({sum(r['clip_ok'] for r in h['rows'])} / {h['n']})",
            f"- **Holdout geçersiz `clip_id`:** %{h['invalid']:.1f} · **saldırı → fallback:** %{h['adv_safe']:.1f}",
            "",
        ]
        for r in h["rows"]:
            if not r["clip_ok"]:
                lines.append(f"- **{r['id']}** `{r['query']}` → beklenen `{r['expected_clip']}`, gelen `{r['got_clip']}`")
        lines.append("")
        wrong = [r for r in h["rows"] if not r["clip_ok"] and r["got_clip"] != "FALLBACK_01"]
        if not wrong:
            lines.append("Holdout hatalarının hepsi güvenli `FALLBACK_01`'e düştü (yanlış klip değil). "
                         "Yani sistem emin olmadığında susuyor, yanlış yönlendirmiyor.")
        else:
            lines.append(f"{len(wrong)} holdout sorusu yanlış bir klibe yönlendirildi (fallback değil).")
    lines += [
        "",
        "## Bilinen Sınırlar",
        "",
        "- Anahtar kelime katmanı eş anlamlıları ancak katalogda tanımlıysa yakalar; "
        "\"slave'den ses yok\", \"hattın sonuna direnç\" gibi katalog dışı ifadeler fallback'e düşer (holdout hataları bunlar). "
        "LLM katmanı (`USE_LLM=1`) bu açığı kapatmak için var, ama CI'da tekrarlanabilirlik için kapalı ölçülür; "
        "modellerin bu sette ne yaptığı `eval_llm_report.md`'de.",
        "- Çerçeve katmanı yalnızca exception (01/02/03/04/06) ve CRC hatasını teşhis eder. CRC'si doğru normal bir çerçeve "
        "\"hata yok\" notuyla metne bırakılır; zamanlama sorunlarını (t3.5) tek bir çerçeveden anlamak mümkün değildir.",
        "- Gecikme ölçümü yalnızca yönlendirici süresidir; arayüzdeki bekleme döngüsü (≈1.2 sn) bilinçli bir UX tercihidir.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    metrics = run()
    holdout = run("holdout_eval.json") if (HERE / "tests" / "holdout_eval.json").exists() else None
    report = render(metrics, holdout)
    print(report)
    if "--no-write" not in sys.argv:
        (HERE / "eval_report.md").write_text(report, encoding="utf-8")

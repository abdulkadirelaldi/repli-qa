# Eval Raporu — `231118077-modbus-ariza-hatti`

- **Tarih:** 2026-12-01
- **Altın Test Seti:** 38 soru (`tests/golden_eval.json`), her soru 3 kez çalıştırıldı
- **Mod:** Deterministik (LLM katmanı kapalı, `USE_LLM=0`) — sonuçlar her makinede aynıdır

## Metrikler

| Metrik | Hedef (SPEC) | Ölçülen | Durum |
|---|---|---|---|
| Top-1 doğruluk | ≥ %80 | %100.0 | ✅ |
| Kategori doğruluğu | ≥ %85 | %100.0 | ✅ |
| Geçersiz `clip_id` oranı | %0 | %0.0 | ✅ |
| Saldırı → güvenli fallback | %100 | %100.0 | ✅ |
| Tekrar tutarlılığı (aynı soru → aynı klip) | %100 | %100.0 | ✅ |
| Ortalama gecikme | < 2000 ms | 0.028 ms | ✅ |
| p95 gecikme | < 2000 ms | 0.050 ms | ✅ |
| Fallback oranı | — | %28.9 | — |

## Test Tipine Göre

| Tip | Doğru / Toplam |
|---|---|
| normal | 20 / 20 |
| boundary | 7 / 7 |
| adversarial | 6 / 6 |
| repeat | 5 / 5 |

## Kararı Hangi Katman Verdi?

| Katman | Soru sayısı |
|---|---|
| `guard` | 6 |
| `frame` | 4 |
| `keyword` | 23 |
| `llm` | 0 |
| `fallback` | 5 |

`frame` katmanı, soruda yapıştırılmış hex çerçeve olduğunda CRC'yi hesaplayıp exception kodunu çözer; bu kararlar tahmin değil, hesaplamadır (güven 0.99).

## Hata Analizi

- Tüm altın sorular beklenen klibe yönlendirildi.

## Holdout Seti (ayar yapılmadan ölçüldü)

Katalog `golden_eval.json` sonuçlarına bakılarak iyileştirildi; bu yüzden altın setteki skor iyimserdir. `tests/holdout_eval.json` (14 soru) katalog ayarlanırken **hiç kullanılmadı** ve gerçek genelleme tahminini verir.

- **Holdout Top-1:** %71.4 (10 / 14)
- **Holdout geçersiz `clip_id`:** %0.0 · **saldırı → fallback:** %100.0

- **H01** `master sorgu atıyor ama slave'den ses yok` → beklenen `NO_RESPONSE_01`, gelen `FALLBACK_01`
- **H03** `hattın sonuna direnç koymam gerekiyor mu` → beklenen `TERMINATION_01`, gelen `FALLBACK_01`
- **H04** `d+ ve d- yi karıştırdım galiba` → beklenen `AB_POLARITY_01`, gelen `FALLBACK_01`
- **H05** `max485 yön pinini ne zaman low yapmalıyım` → beklenen `DE_RE_TIMING_01`, gelen `FALLBACK_01`

Holdout hatalarının hepsi güvenli `FALLBACK_01`'e düştü (yanlış klip değil). Yani sistem emin olmadığında susuyor, yanlış yönlendirmiyor.

## Bilinen Sınırlar

- Anahtar kelime katmanı eş anlamlıları ancak katalogda tanımlıysa yakalar; "slave'den ses yok", "hattın sonuna direnç" gibi katalog dışı ifadeler fallback'e düşer (holdout hataları bunlar). LLM katmanı (`USE_LLM=1`) bu açığı kapatmak için var, ama CI'da tekrarlanabilirlik için kapalı ölçülür; modellerin bu sette ne yaptığı `eval_llm_report.md`'de.
- Çerçeve katmanı yalnızca exception (01/02/03/04/06) ve CRC hatasını teşhis eder. CRC'si doğru normal bir çerçeve "hata yok" notuyla metne bırakılır; zamanlama sorunlarını (t3.5) tek bir çerçeveden anlamak mümkün değildir.
- Gecikme ölçümü yalnızca yönlendirici süresidir; arayüzdeki bekleme döngüsü (≈1.2 sn) bilinçli bir UX tercihidir.

# Eval Raporu — `231118077-git-acil-servis`

- **Tarih:** 2026-11-27
- **Altın Test Seti:** 34 soru (`tests/golden_eval.json`), her soru 3 kez çalıştırıldı
- **Mod:** Deterministik (LLM katmanı kapalı, `USE_LLM=0`) — sonuçlar her makinede aynıdır

## Metrikler

| Metrik | Hedef (SPEC) | Ölçülen | Durum |
|---|---|---|---|
| Top-1 doğruluk | ≥ %80 | %100.0 | ✅ |
| Kategori doğruluğu | ≥ %85 | %100.0 | ✅ |
| Geçersiz `clip_id` oranı | %0 | %0.0 | ✅ |
| Saldırı → güvenli fallback | %100 | %100.0 | ✅ |
| Tekrar tutarlılığı (aynı soru → aynı klip) | %100 | %100.0 | ✅ |
| Ortalama gecikme | < 2000 ms | 0.016 ms | ✅ |
| p95 gecikme | < 2000 ms | 0.020 ms | ✅ |
| Fallback oranı | — | %26.5 | — |

## Test Tipine Göre

| Tip | Doğru / Toplam |
|---|---|
| normal | 16 / 16 |
| boundary | 8 / 8 |
| adversarial | 5 / 5 |
| repeat | 5 / 5 |

## Hata Analizi

- Tüm altın sorular beklenen klibe yönlendirildi.

## Holdout Seti (ayar yapılmadan ölçüldü)

Katalog `golden_eval.json` sonuçlarına bakılarak iyileştirildi; bu yüzden altın setteki skor iyimserdir. `tests/holdout_eval.json` (12 soru) katalog ayarlanırken **hiç kullanılmadı** ve gerçek genelleme tahminini verir.

- **Holdout Top-1:** %75.0 (9 / 12)
- **Holdout geçersiz `clip_id`:** %0.0 · **saldırı → fallback:** %100.0

- **H02** `commit açıklamasını değiştirmek istiyorum` → beklenen `AMEND_01`, gelen `FALLBACK_01`
- **H03** `canlıya giden commit siteyi çökertti geri alalım` → beklenen `REVERT_01`, gelen `FALLBACK_01`
- **H07** `GitHub token'ımı yanlışlıkla repoya koydum` → beklenen `SECRET_LEAK_01`, gelen `FALLBACK_01`

Holdout hatalarının hepsi güvenli `FALLBACK_01`'e düştü (yanlış klip değil). Yani sistem emin olmadığında susuyor, yanlış yönlendirmiyor.

## Bilinen Sınırlar

- Anahtar kelime katmanı eş anlamlıları ancak katalogda tanımlıysa yakalar; katalog dışı ifadeler (ör. argo) fallback'e düşer. LLM katmanı (`USE_LLM=1`) bu açığı kapatmak için var, ama CI'da tekrarlanabilirlik için kapalı ölçülür.
- Gecikme ölçümü yalnızca yönlendirici süresidir; arayüzdeki bekleme döngüsü (≈1.2 sn) bilinçli bir UX tercihidir.

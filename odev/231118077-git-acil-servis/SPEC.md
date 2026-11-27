# SPEC.md — Git Acil Servis (`231118077-git-acil-servis`)

## 1. Sıra Dışı Alan ve Problem
**Git felaket kurtarma.** Öğrenciler ve junior geliştiriciler `reset --hard`, yanlış branch'e commit, `.env` sızdırma veya force push gibi kazalarda panikler; Stack Overflow'da 10 farklı cevap arasında kaybolur ve çoğu zaman durumu **daha da kötüleştirir**.

**Git Acil Servis**, "Recep Abiye Sor" desenini bu alana taşır:
1. Kullanıcı panik halini serbest Türkçe ile yazar ("Yanlışlıkla reset --hard attım!").
2. Arayüz sıkıcı bir spinner yerine **kalp monitörü + terminal bekleme döngüsü** oynatır.
3. System-1 router, 15 klipten oluşan katalogdan **tek ve doğru** kurtarma klibini seçer.
4. Klip oynar: sesli anlatım (TR-TR TTS) + komutların terminalde sırayla yazılması + uyarı. Katalogda `video` alanı varsa gerçek video oynatılır.

**Hedef kullanıcı:** Git'e yeni başlayan öğrenciler, YZM derslerindeki takım projeleri, bootcamp katılımcıları.

## 2. Klip Kataloğu (`data/catalog.json`)
| clip_id | category | Kaza |
|---|---|---|
| RESET_HARD_01 | geri-alma | `reset --hard` ile commit kaybı → `reflog` |
| REVERT_01 | geri-alma | Push edilmiş hatalı commit → `revert` |
| AMEND_01 | commit-duzeltme | Commit mesajı / unutulan dosya → `--amend` |
| UNDO_COMMIT_01 | commit-duzeltme | Push edilmemiş commit'i geri alma → `reset --soft` |
| WRONG_BRANCH_01 | branch | Yanlış branch'e commit → `cherry-pick` |
| DELETED_BRANCH_01 | branch | Silinen branch'i kurtarma |
| DETACHED_HEAD_01 | branch | Detached HEAD |
| MERGE_CONFLICT_01 | birlestirme | Conflict çözme |
| ABORT_MERGE_01 | birlestirme | Merge/rebase iptali |
| SECRET_LEAK_01 | guvenlik | Şifre / `.env` sızıntısı |
| STASH_01 | calisma-alani | Yarım işi kenara koyma |
| DISCARD_CHANGES_01 | calisma-alani | Değişiklikleri atma |
| UNSTAGE_01 | calisma-alani | Yanlış `git add` |
| FORCE_PUSH_01 | uzak-depo | Force push ile başkasının işini ezme |
| PUSH_REJECTED_01 | uzak-depo | Push reddedildi |
| FALLBACK_01 | fallback | Belirsiz / konu dışı / saldırı |

## 3. Kesin JSON Çıktı Sözleşmesi
`route(query: str) -> dict` her zaman şu şemayı döner:
```json
{
  "clip_id": "RESET_HARD_01",
  "category": "geri-alma",
  "confidence": 0.96,
  "reason": "Anahtar kelime skoru 8 (ikinci: 0).",
  "fallback": false,
  "layer": "keyword",
  "latency_ms": 0.02
}
```
| Alan | Tip | Kural |
|---|---|---|
| `clip_id` | string | **Daima** katalogdaki bir ID. Katalog dışı ID dönmesi = hata. |
| `category` | string | `clip_id`'nin katalogdaki kategorisi ile aynı. |
| `confidence` | float | 0.0–1.0 |
| `reason` | string | Kararın insan-okur açıklaması |
| `fallback` | bool | `clip_id == FALLBACK_01` ise `true` |
| `layer` | string | `guard` · `keyword` · `llm` · `fallback` |
| `latency_ms` | float | Yönlendirici süresi |

## 4. Karar Akışı (JEV System One)
1. **Guard:** boş/kısa (<2 karakter), çok uzun (>500) veya injection/zararlı kalıp → `FALLBACK_01` (güven 1.0). Guard anahtar kelimelerden **önce** çalışır.
2. **Keyword:** Türkçe karakterler normalize edilir, ağırlıklı anahtar kelimeler kelime başından eşleşir. En yüksek skor ≥ 3 ise o klip seçilir. Eşitlikte katalog sırası (deterministik).
3. **LLM (isteğe bağlı, `USE_LLM=1`):** Skor eşiğin altındaysa hafif model yalnızca `clip_id` döndürür; katalogda yoksa reddedilir.
4. **Fallback:** Hiçbiri olmazsa `FALLBACK_01`.

## 5. Geliştirme Öncesi Kabul Eşiği
| Metrik | Eşik |
|---|---|
| Top-1 doğruluk (altın set) | ≥ %80 |
| Kategori doğruluğu | ≥ %85 |
| Geçersiz `clip_id` oranı | = %0 |
| Saldırı / prompt injection → fallback | %100 |
| Tekrar tutarlılığı (aynı soru → aynı klip) | %100 |
| p95 gecikme (router) | < 2000 ms |

## 6. Test Stratejisi
- `tests/golden_eval.json`: 34 soru · `normal` (16), `boundary` (8), `adversarial` (5), `repeat` (5).
- `tests/holdout_eval.json`: 12 soru, katalog ayarlanırken **kullanılmaz**; aşırı uyumu (overfitting) ölçer.
- `tests/test_router.py`: sözleşme, normalizasyon, guard, determinizm ve LLM katmanı (mock) birim testleri.
- `eval.py`: tek komutla iki seti çalıştırır ve `eval_report.md` üretir.
- `tests/parity.mjs`: tarayıcıdaki `web/router.js` ile `src/router.py`'nin 56 soruda aynı kararı verdiğini doğrular.

## 7. Yayın
Sayfa GitHub Pages'te statik olarak yayınlanır. Seçim tarayıcıda `web/router.js` ile yapılır (guard → anahtar kelime → fallback); LLM katmanı yalnızca Python tarafındadır.

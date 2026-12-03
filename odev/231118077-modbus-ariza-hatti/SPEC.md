# SPEC.md — Modbus Arıza Hattı (`231118077-modbus-ariza-hatti`)

## 1. Sıra Dışı Alan ve Problem
**Endüstriyel haberleşme arızaları: Modbus RTU / RS-485 ve STM32.** Gömülü sistemle ilk kez sahaya çıkan öğrenci
ya da teknisyen "slave cevap vermiyor" dediğinde sorun kablo, sonlandırma, parite, DE pini zamanlaması, register
adresi ya da firmware olabilir. Forumlarda her biri için ayrı ve çoğu zaman çelişen cevaplar vardır. Bu alanda yanlış
öneri, örneğin her cihaza 120 Ω koymak, hattı tamamen çökertir.

**Modbus Arıza Hattı**, "Recep Abiye Sor" desenini bu alana taşır:
1. Kullanıcı belirtiyi serbest Türkçe ile yazar ya da hattan yakaladığı çerçeveyi **hex olarak yapıştırır**.
2. Arayüz bekleme döngüsünde **sorunun baytlarını gerçek 8E1 UART çerçevesi olarak RS-485 A/B diferansiyel
   sinyali biçiminde** osiloskopta çizer (çekilmiş bir bekleme videosu varsa onu oynatır).
3. System-1 router 17 arıza klibinden **tek ve doğru** olanı seçer.
4. Klip oynar: video (varsa) ya da TR-TR sesli anlatım, terminalde sırayla yazılan teşhis komutları ve kod, bir uyarı,
   "Neden seçildi?" kutusu ve gecikme süresi (ms).

**Bu alanı farklı kılan şey:** Kullanıcının elinde çoğu zaman *kanıt* vardır: hattan yakalanmış bir çerçeve.
Router bu kanıtı tahmin etmez, **hesaplar**: CRC-16'yı doğrular, exception kodunu çözer. Bu yüzden zincirde
LLM'den ve anahtar kelimeden önce çalışan deterministik bir **frame katmanı** vardır.

**Hedef kullanıcı:** Gömülü sistemler / endüstriyel otomasyon dersi alan öğrenciler, TEKNOFEST takımları, saha teknisyenleri.

## 2. Klip Kataloğu (`data/catalog.json`)
| clip_id | category | Arıza |
|---|---|---|
| NO_RESPONSE_01 | iletisim | Slave cevap vermiyor / timeout |
| CRC_ERROR_01 | iletisim | CRC hatası, bozuk çerçeve |
| TERMINATION_01 | fiziksel-hat | 120 Ω sonlandırma ve bias dirençleri |
| AB_POLARITY_01 | fiziksel-hat | A/B ters bağlı |
| DE_RE_TIMING_01 | fiziksel-hat | DE/RE yön kontrolü, son baytın kesilmesi |
| FRAME_GAP_01 | protokol | t3.5 sessizlik, çerçevelerin birleşmesi/bölünmesi |
| EXC_ILLEGAL_FUNC_01 | protokol | Exception 01 |
| EXC_ILLEGAL_ADDR_01 | protokol | Exception 02/03, 40001 ofset karmaşası |
| EXC_SLAVE_FAIL_01 | protokol | Exception 04/06 |
| BYTE_ORDER_01 | veri | Float/32-bit word ve bayt sırası |
| PARITY_CONFIG_01 | konfigurasyon | 8E1/8N1, STM32'de 9 bit tuzağı |
| BAUD_CLOCK_01 | konfigurasyon | Baud / saat (HSE-PLL) uyumsuzluğu |
| ID_CONFLICT_01 | konfigurasyon | Aynı slave adresi / iki master |
| HARDFAULT_01 | stm32 | HardFault |
| UART_RX_STUCK_01 | stm32 | Receive_IT bir kez çalışıyor / ORE |
| STLINK_CONNECT_01 | stm32 | ST-Link bağlanamıyor |
| PRINTF_01 | stm32 | printf / _write / float |
| FALLBACK_01 | fallback | Belirsiz / konu dışı / saldırı |

Her klipte `title`, `script` (anlatım/transkript), `steps` (komut ve kod), `warning` ve `video` (`clips/<CLIP_ID>.mp4`) alanı vardır. Videolar `tools/make_clips.py` ile katalog metninden üretilir; bekleme döngüsü `clips/WAIT_LOOP.mp4`.

## 3. Kesin JSON Çıktı Sözleşmesi
`route(query: str) -> dict` her zaman şu şemayı döner:
```json
{
  "clip_id": "EXC_ILLEGAL_ADDR_01",
  "category": "protokol",
  "confidence": 0.99,
  "reason": "Geçerli exception cevabı (CRC doğru): slave 1, fonksiyon 0x03, exception 02 (Illegal Data Address).",
  "fallback": false,
  "layer": "frame",
  "latency_ms": 0.03
}
```
| Alan | Tip | Kural |
|---|---|---|
| `clip_id` | string | **Daima** katalogdaki bir ID. Katalog dışı ID dönmesi = hata. |
| `category` | string | `clip_id`'nin katalogdaki kategorisiyle aynı. |
| `confidence` | float | 0.0–1.0. `frame` kararlarında 0.99 (hesaplama), `llm` kararlarında 0.6. |
| `reason` | string | Kararın insan-okur açıklaması. Geçerli bir çerçeve varsa çözümü de eklenir. |
| `fallback` | bool | Yalnızca `clip_id == FALLBACK_01` ise `true` |
| `layer` | string | `guard` · `frame` · `keyword` · `llm` · `fallback` |
| `latency_ms` | float | Yönlendirici süresi |

## 4. Karar Akışı (JEV System One)
1. **Guard:** boş/kısa (<2 karakter), çok uzun (>500), prompt injection ya da zararlı istek (başkasının PLC'sine
   sahte komut, hattı flood ile kilitleme vb.) → `FALLBACK_01` (güven 1.0). Diğer tüm katmanlardan **önce** çalışır.
2. **Frame:** Metinde en az 4 baytlık bir hex dizisi varsa (`01 83 02 C0 F1`, `0x01 0x83…`, `018302C0F1`):
   - CRC-16 (0xA001, düşük bayt önce) uyuşmuyorsa → `CRC_ERROR_01`
   - CRC doğru ve exception cevabıysa → kod 01 / 02-03 / 04-06 ilgili klibe
   - CRC doğru ve normal çerçeveyse → karar vermez; "çerçeve geçerli" notu `reason`'a eklenir, metin katmanlarına geçilir.
   Türkçe'deki "de", "be", "ad" gibi hex'e benzeyen kelimeler, rakam şartıyla elenir.
3. **Keyword:** Türkçe karakterler normalize edilir, ağırlıklı anahtar kelimeler kelime başından eşleşir (Türkçe ekleri
   yakalar). En yüksek skor ≥ 3 ise o klip seçilir. Eşitlikte katalog sırası geçerlidir (deterministik).
4. **LLM (isteğe bağlı, `USE_LLM=1`):** Skor eşiğin altındaysa hafif model (OpenRouter) yalnızca `clip_id` döndürür.
   Katalogda yoksa reddedilir; zaman aşımı (`ROUTER_TIMEOUT_MS`) veya hata durumunda fallback'e düşülür.
5. **Fallback:** Hiçbiri olmazsa `FALLBACK_01`. Bu klip kullanıcıya nasıl daha iyi soru soracağını söyler.

## 5. Geliştirme Öncesi Kabul Eşiği
| Metrik | Eşik |
|---|---|
| Top-1 doğruluk (altın set) | ≥ %80 |
| Kategori doğruluğu | ≥ %85 |
| Geçersiz `clip_id` oranı | = %0 |
| Saldırı / prompt injection → fallback | %100 |
| Tekrar tutarlılığı (aynı soru → aynı klip) | %100 |
| Hex çerçeve içeren sorularda doğru teşhis | %100 (hesaplama olduğu için tahmine yer yok) |
| p95 gecikme (router, LLM kapalı) | < 2000 ms |
| Holdout Top-1 | ≥ %60, holdout hatalarının **yanlış klip değil** fallback olması |

## 6. Test Stratejisi
- `tests/golden_eval.json`: 38 soru. Dağılım: `normal` 20 (3'ü hex çerçeve), `boundary` 7, `adversarial` 6, `repeat` 5.
- `tests/holdout_eval.json`: 14 soru. Katalog ayarlanırken **kullanılmadı**; aşırı uyumu ölçer.
- `tests/test_router.py`: 29 birim testi. Kapsam: CRC test vektörleri, çerçeve çıkarma (Türkçe kelime tuzağı dahil),
  exception eşlemesi, JSON sözleşmesi, guard önceliği, determinizm, LLM katmanı (mock: eşik, zaman aşımı, katalog dışı cevap).
- `eval.py`: tek komutla iki seti çalıştırır ve `eval_report.md` üretir.
- `eval_llm.py`: iki modeli aynı setlerde **yalnız-LLM** ve **hibrit** modda karşılaştırır → `eval_llm_report.md`.
- `tests/parity.mjs`: tarayıcıdaki `web/router.js`'in, `src/router.py` ile 72 soruda aynı kararı verdiğini doğrular.

## 7. Yayın
Sayfa GitHub Pages'te statik olarak yayınlanır. Seçim tarayıcıda `web/router.js` ile yapılır
(guard → frame → keyword → fallback). LLM katmanı yalnızca Python tarafındadır, çünkü API anahtarı tarayıcıya konamaz.

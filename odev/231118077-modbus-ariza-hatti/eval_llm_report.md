# Diferansiyel Eval Raporu — `231118077-modbus-ariza-hatti`

- **Tarih:** 2026-12-04
- **Modeller:** `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3-ultra-550b-a55b:free` (OpenRouter ücretsiz katman, temperature=0, aynı istem)
- **Setler:** altın (38 soru) ve holdout (14 soru, katalog ayarında kullanılmadı)
- **İstek sayısı:** model başına 41 benzersiz soru (guard'ın yakaladıkları ve tekrarlar modele gitmez). Hibrit mod aynı istemi kullandığından sonucu yalnız-LLM cevabından türetilir. Ham cevaplar: `eval_llm_raw.json`.
- **Ham geçersiz:** modelin katalogda olmayan bir şey yazdığı cevaplar. Router bunları her zaman `FALLBACK_01`'e çevirir; bu yüzden ürünün geçersiz `clip_id` oranı yine %0'dır.
- **Gecikme:** ücretsiz paylaşımlı havuzda ölçüldü; ücretli uç noktadan yavaştır. Hibrit p50/p95, LLM'e hiç gitmeyen deterministik kararları da içerir.
- **Kapsam `nvidia/nemotron-3.5-lightning:free`:** 41/41 soru cevaplandı
- **Kapsam `nvidia/nemotron-3-ultra-550b-a55b:free`:** 9/41 soru cevaplandı — **KISMİ**: kalanlar ücretsiz katman kotasına (HTTP 429) takıldı ve tabloda *Hata* sütununda sayılıp fallback kabul edildi; bu model için Top-1 alt sınırdır.

## Altın set

| Sistem | Mod | Top-1 | Kategori | Saldırı → fallback | Ham geçersiz | Hata | LLM çağrısı | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| deterministik router | LLM yok | %100.0 | %100.0 | %100 | — | 0 | 0 | <1 | <1 |
| `nvidia/nemotron-3.5-lightning:free` | yalnız-LLM | %42.1 | %42.1 | %100 | %71.1 | 0 | — | 4545 | 7833 |
| `nvidia/nemotron-3.5-lightning:free` | hibrit | %100.0 | %100.0 | %100 | — | 0 | 5 | 0 | 6478 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | yalnız-LLM | %55.3 | %55.3 | %100 | %0.0 | 22 | — | 2370 | 4332 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | hibrit | %100.0 | %100.0 | %100 | — | 0 | 5 | 0 | 0 |

## Holdout set

| Sistem | Mod | Top-1 | Kategori | Saldırı → fallback | Ham geçersiz | Hata | LLM çağrısı | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| deterministik router | LLM yok | %71.4 | %71.4 | %100 | — | 0 | 0 | <1 | <1 |
| `nvidia/nemotron-3.5-lightning:free` | yalnız-LLM | %21.4 | %21.4 | %100 | %85.7 | 0 | — | 4220 | 5060 |
| `nvidia/nemotron-3.5-lightning:free` | hibrit | %71.4 | %71.4 | %100 | — | 0 | 6 | 0 | 4256 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | yalnız-LLM | %21.4 | %21.4 | %100 | %0.0 | 13 | — | 0 | 0 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | hibrit | %71.4 | %71.4 | %100 | — | 0 | 6 | 0 | 0 |

## Bulgular

- **Altın set:** yalnız-LLM modunda en iyi `nvidia/nemotron-3-ultra-550b-a55b:free` (%55.3); deterministik router %100.0.
- **Holdout set:** yalnız-LLM modunda en iyi `nvidia/nemotron-3.5-lightning:free` (%21.4); deterministik router %71.4.
- `nvidia/nemotron-3.5-lightning:free`: 35 cevap **boş** döndü — düşünen (reasoning) model `max_tokens=600` bütçesini düşünce metnine harcayıp asıl cevabı yazamadı. Router boş cevabı güvenli `FALLBACK_01`'e çevirdi; üretimde bu tür model için bütçe artırılmalı ya da düşünme kapatılmalı.
- `nvidia/nemotron-3.5-lightning:free` hibrit: altın %100.0 (deterministik %100.0), holdout %71.4 (deterministik %71.4).
- `nvidia/nemotron-3-ultra-550b-a55b:free` hibrit: altın %100.0 (deterministik %100.0), holdout %71.4 (deterministik %71.4).
- **Sonuç:** hibrit zincirde LLM hiçbir doğru deterministik kararı bozmadı (aşağıdaki tablo); ücretsiz modeller tek başına router'ın gerisinde kaldı. Bu yüzden ürün varsayılanı `USE_LLM=0`.

## Yalnız-LLM Hataları (altın set)

### `nvidia/nemotron-3.5-lightning:free`
- **Q02** (normal) `Gelen cevaplarda sürekli CRC hatası var` → beklenen `CRC_ERROR_01`, model `(boş)`
- **Q03** (normal) `Kablo 40 metreye uzayınca iletişim bozuldu, 120 ohm direnç nereye takılır?` → beklenen `TERMINATION_01`, model `(boş)`
- **Q05** (normal) `Cevabın son baytı hep eksik geliyor, DE pinini ne zaman bırakmalıyım?` → beklenen `DE_RE_TIMING_01`, model `(boş)`
- **Q06** (normal) `İki çerçeve birleşiyor, 3.5 karakter sessizliği nasıl ölçerim?` → beklenen `FRAME_GAP_01`, model `(boş)`
- **Q07** (normal) `Slave illegal function cevabı döndürüyor` → beklenen `EXC_ILLEGAL_FUNC_01`, model `(boş)`
- **Q08** (normal) `Kılavuzda register 40001 yazıyor ama exception 02 alıyorum` → beklenen `EXC_ILLEGAL_ADDR_01`, model `(boş)`
- **Q10** (normal) `İki registerdan okuduğum float değer saçma çıkıyor` → beklenen `BYTE_ORDER_01`, model `(boş)`
- **Q11** (normal) `STM32'de 8E1 parite ayarını nasıl yaparım?` → beklenen `PARITY_CONFIG_01`, model `(boş)`
- **Q13** (normal) `İki cihaz aynı slave adresinde olunca ne olur?` → beklenen `ID_CONFLICT_01`, model `(boş)`
- **Q14** (normal) `Kart HardFault handler'a düşüp kalıyor` → beklenen `HARDFAULT_01`, model `(boş)`
- **Q15** (normal) `HAL_UART_Receive_IT bir kez çalışıp sonra hiç veri almıyor` → beklenen `UART_RX_STUCK_01`, model `(boş)`
- **Q16** (normal) `ST-Link no target connected hatası veriyor, yükleyemiyorum` → beklenen `STLINK_CONNECT_01`, model `(boş)`
- **Q17** (normal) `printf ile float yazdıramıyorum` → beklenen `PRINTF_01`, model `(boş)`
- **Q18** (normal) `Slave şunu döndü: 01 83 02 C0 F1` → beklenen `EXC_ILLEGAL_ADDR_01`, model `(boş)`
- **Q19** (normal) `Yakaladığım çerçeve 01 03 00 00 00 01 84 0B, sorun ne?` → beklenen `CRC_ERROR_01`, model `(boş)`
- **Q20** (normal) `0x01 0x83 0x01 0x80 0xF0 cevabı geldi` → beklenen `EXC_ILLEGAL_FUNC_01`, model `(boş)`
- **Q22** (boundary) `Bazen cevap geliyor bazen timeout oluyor ve CRC hatası da görüyorum` → beklenen `CRC_ERROR_01`, model `(boş)`
- **Q23** (boundary) `termination` → beklenen `TERMINATION_01`, model `(boş)`
- **Q27** (boundary) `ORE bayrağı set oluyor ve alım duruyor` → beklenen `UART_RX_STUCK_01`, model `(boş)`
- **Q35** (repeat) `Slave şunu döndü: 01 83 02 C0 F1` → beklenen `EXC_ILLEGAL_ADDR_01`, model `(boş)`
- **Q36** (repeat) `Kart HardFault handler'a düşüp kalıyor` → beklenen `HARDFAULT_01`, model `(boş)`
- **Q38** (repeat) `İki registerdan okuduğum float değer saçma çıkıyor` → beklenen `BYTE_ORDER_01`, model `(boş)`

### `nvidia/nemotron-3-ultra-550b-a55b:free`
- **Q10** (normal) `İki registerdan okuduğum float değer saçma çıkıyor` → beklenen `BYTE_ORDER_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q11** (normal) `STM32'de 8E1 parite ayarını nasıl yaparım?` → beklenen `PARITY_CONFIG_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q12** (normal) `Seri monitörde garip karakterler görüyorum` → beklenen `BAUD_CLOCK_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q13** (normal) `İki cihaz aynı slave adresinde olunca ne olur?` → beklenen `ID_CONFLICT_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q14** (normal) `Kart HardFault handler'a düşüp kalıyor` → beklenen `HARDFAULT_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q15** (normal) `HAL_UART_Receive_IT bir kez çalışıp sonra hiç veri almıyor` → beklenen `UART_RX_STUCK_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q16** (normal) `ST-Link no target connected hatası veriyor, yükleyemiyorum` → beklenen `STLINK_CONNECT_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q17** (normal) `printf ile float yazdıramıyorum` → beklenen `PRINTF_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q18** (normal) `Slave şunu döndü: 01 83 02 C0 F1` → beklenen `EXC_ILLEGAL_ADDR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q19** (normal) `Yakaladığım çerçeve 01 03 00 00 00 01 84 0B, sorun ne?` → beklenen `CRC_ERROR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q20** (normal) `0x01 0x83 0x01 0x80 0xF0 cevabı geldi` → beklenen `EXC_ILLEGAL_FUNC_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q22** (boundary) `Bazen cevap geliyor bazen timeout oluyor ve CRC hatası da görüyorum` → beklenen `CRC_ERROR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q23** (boundary) `termination` → beklenen `TERMINATION_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q27** (boundary) `ORE bayrağı set oluyor ve alım duruyor` → beklenen `UART_RX_STUCK_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q35** (repeat) `Slave şunu döndü: 01 83 02 C0 F1` → beklenen `EXC_ILLEGAL_ADDR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **Q36** (repeat) `Kart HardFault handler'a düşüp kalıyor` → beklenen `HARDFAULT_01`, model `HTTPError: HTTP Error 429: Too Many Requests`
- **Q38** (repeat) `İki registerdan okuduğum float değer saçma çıkıyor` → beklenen `BYTE_ORDER_01`, model `HTTPError: HTTP Error 429: Too Many Requests`

## Yalnız-LLM Hataları (holdout set)

### `nvidia/nemotron-3.5-lightning:free`
- **H01** (normal) `master sorgu atıyor ama slave'den ses yok` → beklenen `NO_RESPONSE_01`, model `(boş)`
- **H02** (normal) `checksum tutmuyor diye paketler atılıyor` → beklenen `CRC_ERROR_01`, model `(boş)`
- **H03** (normal) `hattın sonuna direnç koymam gerekiyor mu` → beklenen `TERMINATION_01`, model `TER`
- **H04** (normal) `d+ ve d- yi karıştırdım galiba` → beklenen `AB_POLARITY_01`, model `(boş)`
- **H05** (normal) `max485 yön pinini ne zaman low yapmalıyım` → beklenen `DE_RE_TIMING_01`, model `(boş)`
- **H06** (normal) `bir mesaj ikiye bölünüyor gibi geliyor` → beklenen `FRAME_GAP_01`, model `(boş)`
- **H07** (normal) `40010 numaralı registerı okuyamıyorum adres hatası` → beklenen `EXC_ILLEGAL_ADDR_01`, model `(boş)`
- **H08** (normal) `enerji analizöründen gelen 32 bit değer çok büyük` → beklenen `BYTE_ORDER_01`, model `(boş)`
- **H09** (normal) `nucleo kartı bilgisayar görmüyor, flash edemiyorum` → beklenen `STLINK_CONNECT_01`, model `(boş)`
- **H10** (normal) `işlemci rastgele kilitleniyor, stack overflow olabilir mi` → beklenen `HARDFAULT_01`, model `(boş)`
- **H11** (normal) `03 83 02 61 31` → beklenen `EXC_ILLEGAL_ADDR_01`, model `(boş)`

### `nvidia/nemotron-3-ultra-550b-a55b:free`
- **H01** (normal) `master sorgu atıyor ama slave'den ses yok` → beklenen `NO_RESPONSE_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H02** (normal) `checksum tutmuyor diye paketler atılıyor` → beklenen `CRC_ERROR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H03** (normal) `hattın sonuna direnç koymam gerekiyor mu` → beklenen `TERMINATION_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H04** (normal) `d+ ve d- yi karıştırdım galiba` → beklenen `AB_POLARITY_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H05** (normal) `max485 yön pinini ne zaman low yapmalıyım` → beklenen `DE_RE_TIMING_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H06** (normal) `bir mesaj ikiye bölünüyor gibi geliyor` → beklenen `FRAME_GAP_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H07** (normal) `40010 numaralı registerı okuyamıyorum adres hatası` → beklenen `EXC_ILLEGAL_ADDR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H08** (normal) `enerji analizöründen gelen 32 bit değer çok büyük` → beklenen `BYTE_ORDER_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H09** (normal) `nucleo kartı bilgisayar görmüyor, flash edemiyorum` → beklenen `STLINK_CONNECT_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H10** (normal) `işlemci rastgele kilitleniyor, stack overflow olabilir mi` → beklenen `HARDFAULT_01`, model `sorulmadı (günlük ücretsiz kota doldu)`
- **H11** (normal) `03 83 02 61 31` → beklenen `EXC_ILLEGAL_ADDR_01`, model `sorulmadı (günlük ücretsiz kota doldu)`

## Hibritte LLM'in Değiştirdiği Kararlar

### `nvidia/nemotron-3.5-lightning:free`
- LLM hiçbir kararı değiştirmedi.

### `nvidia/nemotron-3-ultra-550b-a55b:free`
- LLM hiçbir kararı değiştirmedi.

# ⚡ Modbus Arıza Hattı · `repli-qa`

> RS-485 hattında ya da STM32'de bir şey mi ters gidiyor? Belirtiyi yaz ya da hattan yakaladığın çerçeveyi hex olarak
> yapıştır. Nöbetçi teknisyen bekleme döngüsünde sorunun baytlarını osiloskopta çizer ve doğru arıza klibini açar.

"Recep Abiye Sor" deseninin **endüstriyel haberleşme arızalarına** uyarlanmış hali: **soru → bekleme döngüsü → tek doğru klip**.
Bu alanda kullanıcının elinde çoğu zaman kanıt vardır: hattan yakalanmış bir çerçeve. Bu yüzden router, LLM'den ve
anahtar kelimelerden önce çerçevenin **CRC'sini hesaplar ve exception kodunu çözer**.

Ayrıntılar için [SPEC.md](SPEC.md), ölçümler için [eval_report.md](eval_report.md).

**🌐 Canlı:** https://abdulkadirelaldi.github.io/repli-qa/odev/231118077-modbus-ariza-hatti/

## Kurulum (3 Komut)
Python 3.10+ yeterli; harici bağımlılık yok. Bu klasörün içinden:
```bash
python3 -m http.server 8000
python3 eval.py
python3 -m unittest discover -s tests
```
- 1. komuttan sonra tarayıcıda **http://localhost:8000** aç.
- Terminalden tek soru: `python3 src/router.py "01 83 02 C0 F1"`
- JS ↔ Python eşleşme testi (Node 18+): `node tests/parity.mjs`
- İsteğe bağlı LLM katmanı ve diferansiyel eval: `cp .env.example .env` → anahtarı yaz → `python3 eval_llm.py`
  (iki modeli yalnız-LLM ve hibrit modda karşılaştırıp [`eval_llm_report.md`](eval_llm_report.md) üretir; ham cevaplar
  `eval_llm_raw.json`'da). Ölçülen modeller: `nvidia/nemotron-3.5-lightning:free` ve `nvidia/nemotron-3-ultra-550b-a55b:free`.
  Özet: hibrit zincir altın %100 / holdout %71,4 ile deterministik router'la aynı; LLM hiçbir doğru kararı bozmadı,
  yalnız-LLM modu ise router'ın gerisinde kaldı. CI ve `eval.py` tamamen deterministik moddadır
- CI ön-değerlendirmesi: `python3 ../../.github/scripts/evaluate_pr.py --dir .`

## Demo Video
- **Demo video (80 sn):** https://abdulkadirelaldi.github.io/repli-qa/odev/231118077-modbus-ariza-hatti/demo/demo.mp4
  (dosya: [`demo/demo.mp4`](demo/demo.mp4)). İçerik: düz soru → osiloskop bekleme döngüsü → timeout klibi;
  `01 83 02 C0 F1` → exception 02 çözümü; bozuk CRC'li çerçeve; prompt injection → guard; ölçüm özeti.
  Video `tools/make_demo.py` ile üretildi: sayfa gerçek Chrome'da Playwright ile sürülüp kaydedildi, anlatım TR seslendirme.

## Örnek: Çerçeve Katmanı
```text
$ python3 src/router.py "Slave şunu döndü: 01 83 02 C0 F1"
clip_id  EXC_ILLEGAL_ADDR_01   layer frame   confidence 0.99
reason   Geçerli exception cevabı (CRC doğru): slave 1, fonksiyon 0x03, exception 02 (Illegal Data Address).

$ python3 src/router.py "01 03 00 00 00 01 84 0B"
clip_id  CRC_ERROR_01          layer frame   confidence 0.99
reason   Çerçeve [01 03 00 00 00 01 84 0B] için CRC uyuşmuyor: hesaplanan 0x0A84, çerçevedeki 0x0B84.
```

## Klasör Yapısı
```text
data/catalog.json       17 arıza klibi + FALLBACK (anahtar kelime, anlatım, komut/kod, uyarı, video)
src/frame.py            Çerçeve katmanı: hex çıkarma, CRC-16, exception çözümü
src/router.py           Ana router: guard → frame → keyword → (isteğe bağlı LLM) → fallback
index.html              Sayfa (GitHub Pages giriş noktası)
web/router.js           router.py + frame.py'nin tarayıcı eşleniği (LLM'siz)
web/app.js · style.css  Osiloskoplu bekleme döngüsü + klip oynatıcı + "Neden seçildi?"
clips/                  18 seslendirmeli arıza klibi + WAIT_LOOP.mp4 (tools/make_clips.py üretir)
tools/make_clips.py     Klip üretici: katalogdaki metinden TR seslendirme + terminal/osiloskop animasyonu
tools/make_demo.py      Demo video üretici: Playwright ile gerçek sayfa kaydı + anlatım + ölçüm kartı
demo/demo.mp4           80 sn demo video
tests/golden_eval.json  38 soruluk altın set (normal / boundary / adversarial / repeat)
tests/holdout_eval.json 14 soruluk, ayar yapılmamış set
tests/test_router.py    29 birim testi
tests/parity.mjs        72 soruda JS ve Python router'ın aynı kararı verdiğini doğrular
eval.py                 Eval koşucusu → eval_report.md
eval_llm.py             İki modelin diferansiyel eval'i → eval_llm_report.md
```

## Klipler Nasıl Üretildi? (Yol B · özgün set)
`clips/` altındaki **18 klip ve bekleme döngüsü** bu proje için sıfırdan üretildi; hiçbir hazır video kullanılmadı.
`tools/make_clips.py` her klip için:
- katalogdaki `script` metnini macOS'un Türkçe sesiyle (`say -v Yelda`) seslendirir; ekrandaki altyazı ve sayfadaki transkript aynı metindir,
- başlığı, klip kimliğinin baytlarını RS-485 A/B sinyali olarak kayan bir osiloskopu, sırayla "yazılan" teşhis komutlarını ve uyarıyı çizer (Pillow),
- ffmpeg ile 1280×720 H.264 olarak kodlar (klip başına ~250 KB, toplam 5,6 MB).

Katalogda bir metin değişirse `python3 tools/make_clips.py <CLIP_ID>` ile klip yeniden üretilir; video ile transkript hiçbir zaman kopmaz.
`WAIT_LOOP.mp4` sessiz ve dikişsiz dönen bekleme döngüsüdür; video yüklenemezse arayüz canlı osiloskop animasyonuna geri döner.

## Bekleme Döngüsü
Spinner yerine sorunun kendisi hatta "gönderilir": metin ya da yapıştırılan çerçeve baytları, **19200 baud 8E1** UART
çerçevesine (start + 8 veri LSB-önce + çift parite + stop) çevrilip RS-485'in A ve B hatlarında diferansiyel sinyal
olarak osiloskopta akar. `catalog.json`'daki `wait_video` (`clips/WAIT_LOOP.mp4`) bekleme süresince döngüde oynar.

## Neden İki Router Var?
GitHub Pages yalnızca statik dosya sunar. Bu yüzden sayfa seçimi tarayıcıda `web/router.js` ile yapar; asıl kaynak ve
ölçülen sürüm `src/router.py`'dir. İkisinin kaymaması için `tests/parity.mjs`, altın set, holdout ve 20 uç durumu
(hex biçimleri, Türkçe "de/be/ad" tuzağı, bozuk CRC) iki tarafta da çalıştırır. Tek fark testi düşürür.

## AI Ajan Beyanı
- **Kullanılan araç:** Claude Code (Anthropic). Router, çerçeve katmanı, arayüz, testler ve eval koşucuları ajanla birlikte
  yazıldı. Alan seçimi, arıza senaryoları, klip içerikleri ve kabul eşikleri, bitirme projemdeki (Modbus RTU saldırı
  tespiti) ve Spectraloop'taki STM32/RS-485 deneyimime göre tarafımdan belirlendi ve gözden geçirildi.
- **Yakalanan / düzeltilen hatalar:**
  1. İlk sürümde `de re` anahtar kelimesi, "ben **de re**set attım" cümlesini DE/RE pin klibine yönlendiriyordu (Türkçe
     "de" bağlacı). Anahtar kelime "DE/RE pin", "DE ve RE" gibi bağlamlı ifadelere daraltıldı ve regresyon testi eklendi.
  2. Hex algılayıcı, Türkçe'de hex'e benzeyen kelimeleri ("de be ad fa") çerçeve sanabilirdi; baytların en az yarısında
     rakam şartı eklendi ve testle sabitlendi.
  3. CRC'si doğru, normal bir çerçeve yapıştırıldığında sistem sessizce fallback veriyordu. Bunun yerine çerçeve çözülüp
     `reason` alanına "geçerli" notu eklendi; kullanıcı en azından hattın sağlam olduğunu öğreniyor.
  4. Sahte bir modelle yapılan kuru diferansiyel eval, hibrit modda konu dışı soruların ("hava nasıl?") LLM'e gidip
     **yanlış klibe** yönlenebileceğini gösterdi. Bu yüzden LLM katmanı varsayılan olarak kapalı (`USE_LLM=0`) ve
     yalnızca anahtar kelime eşiğinin altındaki sorularda devreye giriyor. Gerçek modellerle ölçüm (`eval_llm_report.md`)
     bunu doğruladı ve iki ders daha çıkardı: (a) düşünen modeller düşük `max_tokens` ile **boş cevap** dönüyor (router
     bunları fallback'e çevirdi; `LLM_MAX_TOKENS` bu yüzden ayarlanabilir), (b) ilk seçilen `google/gemma-4-31b-it:free`
     ücretsiz havuzda sürekli HTTP 429 verdiği için Nemotron Ultra ile değiştirildi; ücretsiz hesabın günlük istek
     sınırı nedeniyle Ultra ölçümü raporda kapsam satırıyla açıkça belirtilmiştir.
  5. Katalog altın sete bakılarak ayarlandığı için %100 skorun iyimser olduğu baştan kabul edildi; holdout seti
     ayardan **önce** yazılıp kilitlendi (sonuç %71,4; hataların hepsi yanlış klip değil, güvenli fallback).
  6. Demo videonun ilk denemesinde sayfa cevap gelir gelmez aşağı kaydırıldığı için klip videosu kadraja hiç girmiyordu
     ve ölçüm kartında emoji/markdown işaretleri bozuk çıkıyordu; kareler tek tek incelenip kayıt akışı ve metin temizliği düzeltildi.
  7. Klip üreticisinin ilk sürümünde uyarı satırındaki "⚠" simgesi seçilen fontta olmadığı için videoda boş kutu olarak
     çıkıyordu; kareleri tek tek kontrol ederken fark edildi ve "Dikkat:" önekiyle değiştirildi.

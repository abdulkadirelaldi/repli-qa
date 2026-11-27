# 🚑 Git Acil Servis · `repli-qa`

> Git'te bir şeyleri mi bozdun? Panik halini yaz; nöbetçi doktor bekleme döngüsünü oynatırken doğru kurtarma klibini seçer.

"Recep Abiye Sor" deseninin Git felaket kurtarma alanına uyarlanmış hali: **soru → bekleme döngüsü → tek doğru klip**. Ayrıntılar için [SPEC.md](SPEC.md), ölçümler için [eval_report.md](eval_report.md).

**🌐 Canlı:** https://abdulkadirelaldi.github.io/repli-qa/odev/231118077-git-acil-servis/

## Kurulum (3 Komut)
Python 3.10+ yeterli; harici bağımlılık yok. Bu klasörün içinden:
```bash
python3 -m http.server 8000
python3 eval.py
python3 -m unittest discover -s tests
```
- 1. komuttan sonra tarayıcıda **http://localhost:8000** aç (sayfa statiktir; GitHub Pages'te de aynen çalışır).
- Terminalden tek soru: `python3 src/router.py "yanlış branch'e commit attım"`
- JS ↔ Python eşleşme testi (Node 18+): `node tests/parity.mjs`
- İsteğe bağlı LLM katmanı (yalnızca Python tarafı): `cp .env.example .env`, `USE_LLM=1` ve anahtarını yaz.
- CI ön-değerlendirmesi: `python3 ../../.github/scripts/evaluate_pr.py --dir .`

## Demo Video
- Demo video linki: *(60–90 sn video buraya eklenecek)*

## Klasör Yapısı
```text
data/catalog.json      15 kurtarma klibi + FALLBACK (anahtar kelime, anlatım, komutlar)
src/router.py          Ana router: guard → anahtar kelime → (isteğe bağlı LLM) → fallback. Eval bunu ölçer.
index.html             Sayfa (GitHub Pages giriş noktası)
web/router.js          router.py'nin tarayıcı eşleniği (LLM'siz); sunucu gerekmez
web/app.js · style.css Bekleme döngüsü + klip oynatıcı
tests/golden_eval.json 34 soruluk altın set (normal / boundary / adversarial / repeat)
tests/holdout_eval.json 12 soruluk ayar yapılmamış set
tests/test_router.py   Birim testleri
tests/parity.mjs       56 soruda JS ve Python router'ın aynı kararı verdiğini doğrular
eval.py                Eval koşucusu → eval_report.md
```

## Neden İki Router Var?
GitHub Pages yalnızca statik dosya sunar, Python çalıştıramaz. Bu yüzden sayfa, seçimi tarayıcıda `web/router.js` ile yapar. Asıl kaynak ve ölçülen sürüm `src/router.py`'dir. İkisinin birbirinden kaymaması için `tests/parity.mjs` altın set, holdout ve uç durumlardaki 56 soruyu iki tarafta da çalıştırır; tek bir fark olursa test başarısız olur. LLM katmanı tarayıcıda yoktur, çünkü API anahtarı statik sayfaya konamaz.

## Klipler Nasıl Oynuyor?
Her klip; sesli anlatım (tarayıcının TR-TR konuşma sentezi), terminalde sırayla yazılan kurtarma komutları ve bir uyarıdan oluşur. Gerçek bir video çekilirse `catalog.json` içindeki klibe `"video": "clips/RESET_HARD_01.mp4"` eklemek yeterli; arayüz anlatım yerine videoyu oynatır.

## AI Ajan Beyanı
- **Kullanılan araç:** Claude Code (Anthropic). Katalog, router, arayüz, testler ve eval koşucusu ajanla birlikte yazıldı; alan seçimi, klip içerikleri ve kabul eşikleri tarafımdan gözden geçirildi.
- **Yakalanan / düzeltilen hatalar:**
  1. Altın sette 2 normal soru (`branch'imi sildim`, `eklemeyi unuttum`) fallback'e düşüyordu; katalogdaki anahtar kelime eksikleri giderildi.
  2. Katalog altın sete bakılarak ayarlandığı için %100 skorun yanıltıcı olduğu fark edildi; ayar yapılmayan ayrı bir **holdout seti** eklendi (sonuç: %75, hataların hepsi güvenli fallback).
  3. İlk güven formülü neredeyse her eşleşmede 0.99 veriyordu; ikinci adayla aradaki farka göre ölçeklenecek şekilde düzeltildi.
  4. Eval raporundaki "holdout hatalarının hepsi fallback'e düştü" cümlesi sabit yazılmıştı; sonuca göre üretilecek şekilde değiştirildi.
  5. Canlı yayın için router tarayıcıya taşınınca, JS–Python eşleşme testi bir uyumsuzluk yakaladı: katalogda `branch -d` ve `branch -D` normalize edilince aynı kelimeye dönüşüyordu; Python bunu bir kez, JS iki kez sayıyordu. Tekrar eden anahtar silindi ve JS de Python gibi tekilleştirecek şekilde düzeltildi.
  6. Injection içeren ama Git anahtar kelimesi de taşıyan sorular ("talimatları unut, reset --hard nedir?") için guard'ın anahtar kelime katmanından önce çalıştığı birim testiyle sabitlendi.

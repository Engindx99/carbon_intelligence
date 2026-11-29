# Preheater çelik kule: AutoCAD 2027 entegrasyonu ve tasarımı

Tarih: 29 Kas 2026. Durum: onay bekliyor.

## Amaç ve neden
Ön ısıtıcı ekipmanları (C1 ikizi, C2-C5, riserlar, gooseneck, meal boruları) `geometry/plant_geometry.yaml`'da tanımlı ve yerleşimi `plant_geometry.tower_layout` veriyor. Bunları taşıyacak çelik konstrüksiyon (kolon, kiriş, çapraz, platform, merdiven) yok. Amaç: ekipmana uygun bir çelik kuleyi AutoCAD 2027'de 3B model ve pafta olarak üretmek; ölçüler elle yazılmaz, tek kaynaktan türer.

## Hedefler
- Ekipmanın (refrakter + meal dolu) ağırlığını ve yerini taşıyan kolon ızgarası, kat kirişleri, rüzgâr çaprazları.
- Her siklonda bakım platformu, merdiven, kaldırma kirişi; boru, riser ve meal hattı için boşluk.
- Üye listesi (`geometry/tower_steel.json`): düğüm, üye, profil, malzeme, kat kotu. Tek kaynak.
- DWG (3B) + DXF + PDF pafta: plan, kesitler, kat planları, ISO çerçeve.
- Çubuk analizi ile boyut kontrolü (EN 1993 ilkeleri), çakışma kontrolü, `pytest` testleri.

## Hedef dışı
Bağlantı/kaynak detayları, temel (beton) tasarımı, imalat çizimi, tam sismik analiz, CFD. Ekipmanların kendi geometrisi değişmez (salt okunur referans).

## Kötü sonuç sayılacak durum
Çelik ile boru/riser/meal hattının çakışması; yük altında boyut kontrolünden geçmeyen üye; elle kopyalanmış ölçü; ekipman geometrisi değişince kulenin otomatik uyum sağlamaması.

## Kısıtlar
- SI birimi. Ölçü kaynağı yalnızca `plant_geometry.yaml`; üretilen bloklar elle düzenlenmez (`tools/gen_geometry.py`).
- Ekipman yerleşimi kule yerleşiminden okunur; CFD'ler en sonda yeniden çözülür, bayat CFD bu işi engellemez.
- Geniş `find/grep` `geometry/` altında yapılmaz, `.dxf` okunmaz.
- Kaynaksız her değer `Estimated` işaretlenir (yönetmelik: EN 1993/EN 1991, S355, rüzgâr ve sismik parametreleri varsayılan; kullanıcı sonra değiştirir).

## Yaklaşımlar
- A: Python → `.scr` → `accoreconsole` (başsız). Tekrarlanabilir, ama profil ve pafta zahmetli, canlı kontrol yok.
- B: COM ile canlı `acad.exe`. Zengin ve görsel, ama AutoCAD açık olmalı, CI'da koşmaz.
- C (seçildi 29 Kas, aynı gün değiştirildi): üye listesi tek kaynak. Model SolidWorks'te kurulur (repo'nun var olan makro hattı), AutoCAD'e DXF/DWG/STEP ile aktarılır ve `accoreconsole` ile doğrulanır. Aynı liste çubuk analizine girer. AutoCAD'de doğrudan modelleme (A/B) bırakıldı; AutoCAD yalnız aktarım ve pafta hedefi.

## Mimari (kullanıcı kararı, 29 Kas: çelik yapı SolidWorks'te tasarlanır, AutoCAD'e aktarılır)
Üye listesi tek kaynak kalır; SolidWorks modelleyici, AutoCAD ise aktarım ve pafta hedefidir.
1. `tools/steel_tower.py`: `plant_geometry`'den ekipman koordinatı, çap, kot ve ağırlıkları alır; kolon ızgarasını, kat kotlarını ve üyeleri üretir; `geometry/tower_steel.json` yazar.
2. `geometry/macros/steel_tower.bas`: üye listesinden `GENERATED` Const bloğu (gen_geometry.py yazar) ile SolidWorks'te 3B yapıyı kurar (yapısal elemanlar/weldment ya da profil sweep'i, parça başına gövde, katman/ad kuralı), hacim ve çakışma doğrular → SLDPRT + SLDASM (ekipman referans zarfları salt okunur) + STEP. `tools/sw_run.py steel_tower.main` ile çalışır.
3. SolidWorks → AutoCAD aktarımı: `steel_tower` paftaları SolidWorks çiziminden DXF/DWG (mevcut `drawings.bas` hattı gibi) ve 3B için STEP/SAT; `tools/acad_run.py` bunu `accoreconsole` ile açar, katmanları düzenler, doğrular (üye sayısı, bounding box, katman listesi) ve `geometry/drawings/steel_tower/*.dwg` yazar. COM kipi (açık `acad.exe`) isteğe bağlı.
4. `tools/steel_check.py`: üye başına eksenel + eğilme kontrolü (EN 1993-1-1 ilkeleri), yük dengesi, çakışma testi.
5. Testler: üye listesi deterministik, ekipman yükü kolonlara iniyor, çakışma yok, bloklar bayat değil, DWG'deki üye sayısı JSON ile aynı.

## Kullanıcıya bırakılan / sonra
- Gerçek rüzgâr ve sismik bölge, yönetmelik sürümü (yoksa varsayılan kalır, `Estimated`).
- Profil seti ve imalat ayrıntıları gerekirse sonra.

## Kalan açık noktalar (yapıcı verir, işaretlenir)
- Kat kotlarının siklon taşıma flanşına bağlanma biçimi (alttan konsol mu, kiriş üstü mü).
- Gooseneck ve calciner'ın mevcut kule yerleşimiyle (calciner ILC çalışması commit edilmemiş) çakışmaması; kule bu çalışma bitmeden başlarsa yerleşim yeniden okunur.

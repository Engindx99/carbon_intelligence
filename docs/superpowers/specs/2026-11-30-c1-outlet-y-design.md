# C1 çıkışları: string başına Y birleşim, değirmenlere atık ısı hattı

Tarih: 30 Kas 2026. Durum: onaylandı (kullanıcı, 30 Kas).

## Amaç ve neden
Her string'in iki C1 siklonu çıkış gazını ayrı ayrı 180° kemerle aşağı veriyor ("to ID fan"). Bu gaz değirmenlere atık ısı taşıyacak: string 1'in çıkışı petrokok VRM'ye, string 2'nin çıkışı hammadde VRM'ye gidecek. Bunun için her C1 çiftinin çıkışları Y biçiminde tek hatta birleşmeli. Sonuçta iki Y çıkış olur, her biri bir değirmene.

## Hedefler
- Her C1 çiftinin iki çıkış borusu tek boruda birleşir (Y: iki kol, tek boyun). Mevcut iki 180° kemer kalkar.
- Birleşik boru kuleden dışarı yatay çıkar ve etiketli bir ağızla biter: string 1 "Petrokok VRM", string 2 "Hammadde VRM".
- Ölçüler `geometry/plant_geometry.yaml`'dan türer, elle kopyalanmaz. Y'nin kol açısı, kol/boyun uzunlukları, birleşik çap kaynakta.
- Birleşik boru çapı, hızı koruyacak şekilde `D_x × √2` (kalsinatör gooseneck boynundaki kural).
- Hacim ve yüzey alanı kapalı formülle verilir (iki kol, boyun, mitre ortak parçaları düşülür), gooseneck için yapılan gibi.
- Kule yeni gövdelere uyar (çakışma kontrolü, SolidWorks girişim 0).

## Hedef dışı
- Değirmenler ve onlara giden güzergâh modellenmez (yer bilgisi yok).
- ID fan, değirmenlerin ardında kalır; bu geometriye girmez. Fan kararı (donuk görev noktası) değişmez.
- Twin'e (fizik modeline) değişiklik yok. Hatlar yalnız geometri.
- Kule dışındaki ekipmanın boyutları (siklon, riser, yaml'daki diğer değerler) değişmez.
- Kaçınılacak: kulenin ekipmana uyması için ekipmanı oynatmak ("ekipmanlar aynı kalsın, kule ayak uydursun").

## Kısıtlar
- CLAUDE.md: SI birimleri, tek kaynak (yaml), üretilen bloklar elle değiştirilmez, `gen_geometry.py` ile yazılır.
- Geometri CFD'ye uygun kalır: akış yönü, genişleme/daralma, birleşim korunur. C1 ikizinin CFD katısı bu değişiklikle eskir; tüm CFD'ler geometri bitince yeniden çözülür (hafıza: "CFD re-solved at the end").
- `.claude/rules/geometry.md`: yeni SolidWorks gövdesi için istisna satırı eklenir ve CFD girdisi olmadığı belirtilir.

## Yaklaşımlar
1. **Y, kemerlerin yerine (seçilen).** Çıkış boruları yükselir, kollar birbirine yatar, tek boyunda birleşir, boyun yatay dışarı çıkar. Gooseneck Y'sinin kol, mitre ve hacim kodu yeniden kullanılır.
2. Kemerleri koruyup bacakların altında birleştirmek. Elendi: bacakları siklon katının üstüne sıkıştırır, kule kirişleriyle çakışır.
3. Kemerlerin üstünde ayrı bir toplayıcı kolektör. Elendi: iki ek mitre ve daha çok boru, kazanç yok.

## Kararlar (kullanıcı)
- Y birleşim, 1. yaklaşım. Birleşik hatlar kuleden dışarı yatay gider ve etiketli ağızda biter.
- String 1 → Petrokok VRM, string 2 → Hammadde VRM.
- Birleşik boru D = D_x × √2.

## Benim kararlarım (yazarken düzeltilebilir)
- Kol açısı gooseneck'tekine yakın bir değer (kaynakta parametre), birleşim noktası kemerlerin yaklaşık yüksekliğinde.
- Boyun yatay çıkış yönü: kuleden dışarı, kalsinatörden ve meal borularından uzağa (kule dışına doğru).
- Y bir SolidWorks gövdesi olarak `c1_twin` yanına ayrı bir makroyla (`c1_outlet_y.bas`) kurulur, montaja eklenir, CFD girdisi değildir.
- Kule çakışma kontrolüne yeni segmentler eklenir; çevre ve kat halkaları yeni borulara göre yeniden çıkar.
- 2D topoloji çiziminde "to ID fan (behind)" okları yeni ağızlara göre değişir.

## Builder'a bırakılanlar
- Tam kol açısı, boyun uzunluğu, ağız yüksekliği ve dışa çıkış uzunluğu (yaml'a girer, sayıları kaynak yorumlarıyla açıklanır).
- Mitre birleşiminin ortak hacim ayrıntısı.
- Kule yeniden üretilince oluşan kat düzenlemeleri (kullanıcı işaretlemeleriyle uyumlu kalmalı; `MANUAL_EDITS` eşleşmezse yeniden işaretleme gerekir).

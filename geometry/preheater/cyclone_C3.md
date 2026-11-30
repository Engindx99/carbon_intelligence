# Cyclone C3

Kaynak doküman: `geometry/CFD_VIEW.pdf` (§1, §6, Ek). Referans hat: 2500 t/d. Tekli siklon.
Farin borusu: [meal_pipe_C3.md](meal_pipe_C3.md)
Tesiste iki özdeş 2500 t/d hattı var; her hatta bu siklondan bir tane, CFD ölçüsünde (kullanıcı kararı, 12 Ekim 2026; [plant_topology.md](../plant_topology.md)).

## Geometrik Ölçüler

**Ara kademe standardı (kullanıcı kararı, 27 Eylül 2026):** C2, C3 ve C4 özdeş siklonlar; ölçüler C4'ünkiler. Bu kademenin katalog değerleri (D 6.30, gövde 3.22, koni 7.26, vorteks bulucu 4.62 / 3.15, toz çıkışı 0.84, giriş 1.26 × 9.46 m) [catalog.md](../catalog.md)'de duruyor; sapmanın gerekçesi orada.

<!-- BEGIN GENERATED (tools/gen_geometry.py) -- elle düzenlenmez; kaynak geometry/plant_geometry.yaml -->
| Ölçü | Değer | Kaynak |
|---|---|---|
| Hat başına adet | 1 | yayınlanmış |
| Efektif iç çap D | 6.3 m | yayınlanmış; C4 ile özdeş |
| Silindirik gövde yüksekliği | 6.3 m | CFD kararı; C4 ile özdeş |
| Koni yüksekliği | 7.3 m | FLS oranıyla türetilmiş; C4 ile özdeş |
| Vorteks bulucu daldırması S | 3.9 m | CFD kararı; C4 ile özdeş |
| D_x / D (= riser çapı / D) | 0.5 | CFD kararı; C4 ile özdeş |
| Vorteks bulucu çapı D_x (= riser çapı) | 3.1500 m | 0.5 D |
| Toz çıkışı çapı | 0.81 m | FLS oranıyla türetilmiş; C4 ile özdeş |
| Giriş genişliği | 2.912 m | CFD kararı; C4 ile özdeş |
| Giriş yüksekliği | 3.4 m | CFD kararı; C4 ile özdeş |
| Giriş eğimi | 0 ° | CFD kararı; C4 ile özdeş |
| Volüt | var | CFD kararı; C4 ile özdeş |
| Çıkış dönüşü | 0 ° | CFD kararı; C4 ile özdeş |
| Çıkış borusu yükselişi (çatının üstünde) | 5.355 m | 1.7 D_x |
| Yatay giriş kanalı (teğet düzleminden) | 2.000 m | türetilmiş |
| Riserdan kanala eğik kanalın eğimi | 45 ° | şematik |
| Eğik kanalın yan duvarlarının daralma açısı (en çok) | 15 ° | CFD kararı |
| Eğik kanalın daralan boyu (D → W) | 0.681 m | 9.9° yan duvar |
| Riser ekseni, gövde ekseninden (kolon aralığı) | 6.803 m | türetilmiş |
| Riser ekseninden kanal ağzına yatay mesafe | 2.960 m | türetilmiş |
| CFD domenindeki dik riser (dönüşün altında) | 3.150 m | türetilmiş |
| Toplam yükseklik (gövde + koni) | 13.600 m | türetilmiş |
| **Ekipman hacmi (gövde + koni)** | 283.25 m³ | türetilmiş |
| **Islak alan (gövde + çatı halkası + koni)** | 235.17 m² | türetilmiş |
| Refrakter: castable (sıcak yüz) | 0.146 m | literatür; Höganäs; PDF doğrulanmadı |
| Refrakter: kalsiyum silikat levha | 0.076 m | modelleme |
| Çelik gövde sacı | 0.01 m | modelleme |
| Duvar kalınlığı (toplam) | 0.232 m | castable + levha + sac |
| Çelik gövde dış çapı | 6.764 m | D + 2 × duvar |
<!-- END GENERATED -->

## CFD Geometry

Katı `geometry/output/2500/C3.step` (ayrıca `.stl`) export komutuyla üretilir; C2 ile aynı yolla kurulabilir. CFD domen hacmi, koordinatlar ve sınır parametre etkileri CFD_VIEW.pdf'te C3 için verilmemiş: TBD.

## Boundary Faces

TBD (CFD_VIEW.pdf'te C3 için verilmemiş).

## Derived Properties

Ekipman hacmi (gövde + koni) ve ıslak alan Geometrik Ölçüler'deki tabloda — C4 ile özdeş, CFD gövdesiyle (h = D; kullanıcı kararı, 13 Ekim 2026: twin C2–C4'te C5 gibi CFD gövdesini kullanır). Katalog gövdesiyle 194.5 m³, bu kademenin kendi katalog ölçüleriyle 187.0 m³ idi.


## Refrakter (30 Kasım 2026)

Duvar, akış çapı D'nin dışına doğru eklenir (D sıcak yüzdür). Kalınlıklar yaml `cyclones.C3.lining_*` alanlarından gelir; her siklon kendi düğümünde taşır (C2 ve C3 şekilce C4'tür, astarca değil).

| Katman | Kalınlık | Malzeme |
|---|---|---|
| Sıcak yüz | 146 mm | yoğun şamot castable (k 1.2) |
| Kalsiyum silikat levha | 76 mm | k 0.13 W/(m K) |
| Çelik gövde sacı | 10 mm | k 45 W/(m K) |
| Toplam / çelik gövde dış çapı | 232 mm / 6.764 m | |
| Kabuk sıcaklığı (1D, gaz 960 K, iç film yok) | 94 °C | 822 W/m² |

- **Kaynak:** sıcak yüz kalınlıkları Höganäs Borgestad çimento broşürü (kademe 1–2: 114 mm, 3: 146 mm, 4: 180 mm, 5: 230 mm). Değerler yalnızca arama özetinden okundu; PDF 404 veriyor, **belgeden doğrulanmadı**. Levha kalınlıkları Höganäs'ın yalıtım aralığı içinden (38–76 mm üst kademeler, 40–150 mm kalın tasarımlar) seçilmiş model değerleridir: kabuğun 100 °C altında kalması hedefi (Vesuvius ön ısıtıcı vakası).
- **Malzeme:** üst kademelerde şamot, alt kademelerde alkaliye dayanıklı LCC (Calderys, HWI: alt kademelerde alkali/Cl/S yoğuşması ve birikme). Şamot iletkenliği (1.2) TAD'daki gibi tahminidir; veri sayfası bulunamadı.
- **Dahil:** gövde, koni, düz çatı, volüt ve seviye giriş kanalı. **Dışarıda:** vorteks bulucu (döküm çelik veya seramik segment; astarlanmaz, cidar 0.08 m kalır), ankrajlar, birikme, giriş dilinin ve koninin daha kalın aşınma astarı, riser ve eğik kanalın astarı.
- Bu siklon için ayrı bir duvar katısı üretilmez (gövde C4 ile aynı, astar kendisinin).
- Twin'de bu kademe kendi yığınıyla hesaplanır (`physics/shell.py` `preheater_C3`, kalınlıklar yaml'dan, `cyc:C3:` anahtarları); riser'ı aynı yığını alır.
- Plan görünümünde boşluklar astarla birlikte de en az 7.9 m (kalsinatörün astarlı dış çapı 7.22 m dahil); gooseneck ve farin borularının volütlere çarpma kontrolü astar payıyla (+0.29 m) 0 isabet verir. Çelik kule kolonları ve astarlı boruların kendi duvarları denetlenmedi.

# Cyclone C2

Kaynak doküman: `geometry/CFD_VIEW.pdf` (§2, §3, §4, §6). Referans hat: 2500 t/d.
Farin borusu: [meal_pipe_C2.md](meal_pipe_C2.md)
Tesiste iki özdeş 2500 t/d hattı var; her hatta bu siklondan bir tane, CFD ölçüsünde (kullanıcı kararı, 12 Ekim 2026; [plant_topology.md](../plant_topology.md)).
İlk CFD prototipi. Seçilme nedeni: C1'e özgü aktarım varsayımını (FLS'nin tek üst siklonundan çoklu C1'e) taşımaması.

## Geometrik Ölçüler

**Ara kademe standardı (kullanıcı kararı, 27 Eylül 2026):** C2, C3 ve C4 özdeş siklonlar; ölçüler C4'ünkiler. Bu kademenin katalog değerleri (D 6.10, gövde 3.67, koni 6.51, vorteks bulucu 4.35 / 3.05, toz çıkışı 0.80, giriş 1.23 × 8.71 m) [catalog.md](../catalog.md)'de duruyor; sapmanın gerekçesi orada.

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
| Refrakter: castable (sıcak yüz) | 0.114 m | literatür; Höganäs; PDF doğrulanmadı |
| Refrakter: kalsiyum silikat levha | 0.064 m | modelleme |
| Çelik gövde sacı | 0.01 m | modelleme |
| Duvar kalınlığı (toplam) | 0.188 m | castable + levha + sac |
| Çelik gövde dış çapı | 6.676 m | D + 2 × duvar |
<!-- END GENERATED -->

## CFD Geometry

Katı `geometry/macros/cyclone.bas` ile `CYCLONE_NAME = "C4"` seçilerek kurulur: C2, C4'ün CFD domeniyle özdeştir ([cyclone_C4.md](cyclone_C4.md)) — R3'ün dik riser'ı ve 45°'lik geçişi, 1.0 m yatay kanal, volütlü giriş, h = D gövde, daldırma 3.90 m, 1.70·D_x düz çıkış borusu. Tesiste çıkış borusu R1'in başıdır ([riser_R1.md](riser_R1.md)).

**Tesiste C2'nin çıkışı dönmez (kullanıcı kararı, 17 Kasım 2026).** R1, C2'nin ekseninde dik yükselir:
CFD'nin 7.871 m'lik çıkış borusu, ucunda 45°'lik bir daraltıcı (Ø4.63 → Ø3.07, 0.78 m) ve R1. İkiz
C1'ler bu yüzden C2'nin üstündedir.

Aynı gün C4'ün CFD domeninin de 90° dirseği kalktı (R2–R4 dik riser'lar; [cyclone_C4.md](cyclone_C4.md)).
C2 böylece hem girişinde (R3, kolon aralığı 5.838 m) hem çıkışında domenle birebirdir; önceki
sapma (C2'nin ΔP'si dirsekli domenin Eu'suyla taşınıyordu) kapandı. Domen henüz çözülmedi: Eu
11.54 eski domenin sonucudur. Yeni çözüm C2'nin Eu'sunu ve R1'e giren dönen akımın profilini
birlikte verecek; ikiz C1'in Y'li giriş domeninin giriş koşulu odur.
Önce (13 Ekim – 17 Kasım 2026) C2'nin CFD dirseği ve bacağı gazı kalsinatöre doğru 11.3 m taşıyor,
R1 orada bir dirsekle yükseliyordu.

Eski `geometry/output/2500/C2.step` (273.1 m³) eski katalog ölçülerine (D 6.10) aittir, kullanılmamalı. Eski `geometry.cfd_boundary` config bloğu 14 Ekim 2026'da silindi; sınır seçimleri `cyclone.bas`'tadır.

## Boundary Faces

Giriş ve çıkış yüzleri: C4'teki gibi ([cyclone_C4.md](cyclone_C4.md))
Toz çıkışı diski: toz çıkışı — z = 0
Diğer bütün yüzler: duvar

## Derived Properties

C4 ile özdeş (ara kademe standardı). Ekipman hacmi, ıslak alan ve toplam yükseklik Geometrik Ölçüler'deki tabloda; CFD gövdesiyle (h = D; kullanıcı kararı, 13 Ekim 2026: twin C2–C4'te C5 gibi CFD gövdesini kullanır). Katalog gövdesiyle 194.5 m³ ve 169.9 m²'ydi.

Koni duvarının yatayla açısı: 69.4° — farinin 40°'lik yığılma açısının üstünde
Volüt giriş kesiti: 9.90 m² (3.40 × 2.912)
Vorteks bulucu kesiti: 16.84 m²
Toz çıkışı kesiti: 0.515 m²


## Refrakter (30 Kasım 2026)

Duvar, akış çapı D'nin dışına doğru eklenir (D sıcak yüzdür). Kalınlıklar yaml `cyclones.C2.lining_*` alanlarından gelir; her siklon kendi düğümünde taşır (C2 ve C3 şekilce C4'tür, astarca değil).

| Katman | Kalınlık | Malzeme |
|---|---|---|
| Sıcak yüz | 114 mm | yoğun şamot castable (k 1.2) |
| Kalsiyum silikat levha | 64 mm | k 0.13 W/(m K) |
| Çelik gövde sacı | 10 mm | k 45 W/(m K) |
| Toplam / çelik gövde dış çapı | 188 mm / 6.676 m | |
| Kabuk sıcaklığı (1D, gaz 800 K, iç film yok) | 89 °C | 733 W/m² |

- **Kaynak:** sıcak yüz kalınlıkları Höganäs Borgestad çimento broşürü (kademe 1–2: 114 mm, 3: 146 mm, 4: 180 mm, 5: 230 mm). Değerler yalnızca arama özetinden okundu; PDF 404 veriyor, **belgeden doğrulanmadı**. Levha kalınlıkları Höganäs'ın yalıtım aralığı içinden (38–76 mm üst kademeler, 40–150 mm kalın tasarımlar) seçilmiş model değerleridir: kabuğun 100 °C altında kalması hedefi (Vesuvius ön ısıtıcı vakası).
- **Malzeme:** üst kademelerde şamot, alt kademelerde alkaliye dayanıklı LCC (Calderys, HWI: alt kademelerde alkali/Cl/S yoğuşması ve birikme). Şamot iletkenliği (1.2) TAD'daki gibi tahminidir; veri sayfası bulunamadı.
- **Dahil:** gövde, koni, düz çatı, volüt ve seviye giriş kanalı. **Dışarıda:** vorteks bulucu (döküm çelik veya seramik segment; astarlanmaz, cidar 0.08 m kalır), ankrajlar, birikme, giriş dilinin ve koninin daha kalın aşınma astarı, riser ve eğik kanalın astarı.
- Bu siklon için ayrı bir duvar katısı üretilmez (gövde C4 ile aynı, astar kendisinin).
- Twin'de bu kademe kendi yığınıyla hesaplanır (`physics/shell.py` `preheater_C2`, kalınlıklar yaml'dan, `cyc:C2:` anahtarları); riser'ı aynı yığını alır.
- Plan görünümünde boşluklar astarla birlikte de en az 7.9 m (kalsinatörün astarlı dış çapı 7.22 m dahil); gooseneck ve farin borularının volütlere çarpma kontrolü astar payıyla (+0.29 m) 0 isabet verir. Çelik kule kolonları ve astarlı boruların kendi duvarları denetlenmedi.

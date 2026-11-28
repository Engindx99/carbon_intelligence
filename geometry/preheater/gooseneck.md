# Gooseneck (kaz boynu)

Kaynak doküman: `geometry/CFD_VIEW.pdf` (§5, Ek). Tesis: 5000 t/d, iki özdeş 2500 t/d hattı ([plant_topology.md](../plant_topology.md)).
Bağlantı: kalsinatör tepesi → iki hattın C5'leri; her kol bir hattın C5'ine iner ([cyclone_C5.md](cyclone_C5.md)).

## Geometrik Ölçüler

Kolun çapı yayınlanmıştır: bir 2500 t/d hattının boynu. Tesiste **her kol** bu çaptadır; her kol bir hattın bütün gazını taşır. Boylar yayınlanmamıştır.

<!-- BEGIN GENERATED (tools/gen_geometry.py) -- elle düzenlenmez; kaynak geometry/plant_geometry.yaml -->
| Ölçü | Değer | Kaynak |
|---|---|---|
| Kol iç çapı | 3.5 m | yayınlanmış |
| Ortak boyun çapı (kol × √2) | 4.950 m | türetilmiş |
| Çatı konisi duvar açısı (yataya) | 50 ° | modelleme; model; görsel |
| Boyun (düz): boy | 2.475 m | 0.5 × boyun çapı; modelleme (görsel) |
| Boyun tabanı (çatı konisinin tepesi), z | 33.533 m | türetilmiş |
| Kolların kesiştiği kot (boyun tepesi), z | 36.007 m | türetilmiş |
| Kolun boyuna açısı (düşeyden) | 30 ° | modelleme; model; görsel |
| Kolun ekseni boyun tepesinden geriye başlar | 0.525 m | 0.15 × kol çapı; modelleme |
| Kolun ekseni: başlangıçtan dirsek düğümüne | 6.525 m | C5 ekseninden türetilir |
| Kol → yatay parça düğümü A, z | 41.204 m | türetilmiş |
| Yatay parça eksen boyu (A → B) | 2.500 m | model; kullanıcı 29 Kas |
| Aşağı eğimli parça eksen boyu (B → C) | 2.998 m | yataydan 45° aşağı; bacak x'ine kadar |
| Bacağın üstü C, z | 39.083 m | türetilmiş |
| Kemerin tepesi (boru dış kenarı), z | 42.954 m | türetilmiş |
| Bacak ekseni (C5 ekseni), x | 7.620 m | çatı ve C5 yarıçapı + tower_calciner_gap; C4 de dahil |
| Bacak: düğümden ucun eksen noktasına boy | 2.864 m | türetilmiş |
| Dirsek eğimi (düşeyden, kalsinatörden uzağa) | 45 ° | modelleme; model; görsel (Elbow) |
| Dirsek eksen boyu (bacağın mitresinden ağız merkezine) | 2.4 m | modelleme; model; görsel (Elbow) |
| CFD: ağzın merkezi (C5 çatı düzlemi, yatay kesim), z | 34.522 m | türetilmiş |
| CFD: ağzın merkezi, x | 9.317 m | türetilmiş |
| CFD: çıkış yüzü alanı (eğik düzlem) | 13.606 m² | π r² / cos(kesim açısı) |
| Boyun ile bir kolun ortak hacmi | 5.420 m³ | türetilmiş |
| İki kolun ortak hacmi | 17.949 m³ | türetilmiş |
| Boyun ile iki kolun ortak hacmi | 2.165 m³ | türetilmiş |
| CFD: hacim | 353.65 m³ | türetilmiş |
| CFD: duvar alanı | 418.65 m² | türetilmiş |
| **Tesis: hacim (iki kol)** | 353.65 m³ | türetilmiş |
| **Tesis: duvar alanı (iki kol)** | 418.65 m² | türetilmiş |
<!-- END GENERATED -->

**Tesis ve CFD** (kullanıcı kararı, 14 Ekim 2026). Tesiste kollar C5 girişlerine kadar iner: iniş, 45°'lik bir parça ve C5 gövdesine yatay bir bacak (çizim, [plant_topology.md](../plant_topology.md)). Twin bu hacmi kullanır. Kalsinatör CFD'si kolları yatay kolların uç yüzünde, C5'in giriş ekseninde keser; "CFD" satırları o domenindir.

## CFD Geometry

CFD'de kaz boynu üç parçalı bir boyun, düşey bir kanal ve bir Y'dir (kullanıcı kararları, 12 Ekim ve 15 Kasım 2026):
- **Boyun.** Kesiti iki kolun toplamıdır (kol çapı × √2, Ø4.950), hız korunur. Gerekçe: iki kol kalsinatör tavanına yan yana sığmaz (2 × 3.50 = 7.0 > 6.74 m). Boyun üç düz parçadır, birleşimleri mitre: tavanı 45° yukarı-öne delen eğik parça, yatay parça, 45° aşağı-öne inen parça; her biri 1 × boyun çapı. İlk parçanın kapağı gövdenin içinde kalacak kadar önden çıkar (`y_off`).
- **Düşey kanal.** Boyunun inen ucundan aşağı, 1.5 × boyun çapı (7.425 m).
- **Kollar.** Kanalın alt ucunda iki kol ayrılır (kot 25.705 m). Her kol x–z düzleminde düşeyden 60° dışa gider, mitre ile yatay kola döner. Yatay kol 2 kol çapı (7.000 m) uzunluğundadır, ekseni C5'in giriş eksenindedir (z 23.522 m). Kollar ayna simetriktir.

Boylar yayınlanmamıştır; hepsi boyun ve kol çapının katı olan modelleme oranlarıdır, yalnız kol çapı yayınlanmıştır. Kollar C5'in giriş eksenine kadar iner, gövdenin yarı yüksekliğine değil (kullanıcı kararı, 15 Kasım 2026). Değerleri Geometrik Ölçüler'deki tabloda; konumları ve adım hacimleri [calciner.md](../calciner/calciner.md)'deki CFD tablosunda.

## Boundary Faces

`gas_outlet_1` (+x) ve `gas_outlet_2` (−x): yatay kolların dikey uç yüzleri (x = ±10.781 m), her biri bir kol kesiti (9.621 m²).

## Derived Properties

CFD domeninin ve tesisin hacimleri Geometrik Ölçüler'deki tabloda; parça parça hacimler [calciner.md](../calciner/calciner.md)'deki CFD tablosunda.

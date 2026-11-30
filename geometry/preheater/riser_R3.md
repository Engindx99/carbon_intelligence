# Riser R3

Kaynak doküman: `geometry/CFD_VIEW.pdf` (§1, §5, Ek). Referans hat: 2500 t/d.
Bağlantı: C4 → C3 (CFD_VIEW.pdf: "Riserler R1–R4 (C2→C1 … C5→C4)").

## Geometrik Ölçüler

R3, C4'ün çıkış borusunun dik devamıdır (kullanıcı kararı, 17 Kasım 2026): C4'ün ekseninde, vorteks bulucu çapında dik yükselir; üstü düzdür, oradan düz yüzeyli (ruled) bir geçişle C3'ün volüt kanalına girer. Geçişin dış duvarı 45° ile kanalın üst kenarına, iç duvarı daha dik kanal tabanına iner; kanal volütün 1.0 m önünde yataydır. Riser ekseni C3'ün ekseninden kolon aralığı kadar uzaktadır (`layout.column_offset`, en geniş riser'a, R4'e göre). İlk 1.70·D_x'i C4'ün CFD çıkış borusudur. Yayınlanmış HFC2500 riser'ı (Ø3.45 m, [catalog.md](../catalog.md)) ve FLS'nin `h_tot`'u (20.37 m) bu tesisin değildir; twin 13–14 Ekim 2026 arasında onlarla, düz silindir olarak çalıştı. 14 Ekim – 17 Kasım 2026 arasında R3, C4'ün CFD çıkış borusu, 90° dirseği ve C3'ün gövdesine giden yatay bacağıydı.

<!-- BEGIN GENERATED (tools/gen_geometry.py) -- elle düzenlenmez; kaynak geometry/plant_geometry.yaml -->
| Ölçü | Değer | Kaynak |
|---|---|---|
| Çap (C4'in vorteks bulucusu D_x) | 3.150 m | türetilmiş |
| Dik riser, C4'in çatısından dönüşe (ilk 5.355 m CFD çıkış borusu) | 7.036 m | türetilmiş |
| Riserdan kanala eğik kanalın eğimi | 45 ° | şematik |
| Riserın üst ucu + eğik kanal, merkez çizgisi boyu (→ C3 girişi) | 6.590 m | türetilmiş |
| Yatay kanal, C3'ün volütüne | 2.000 m | türetilmiş |
| Riser ekseni, C3'ün ekseninden | 6.803 m | türetilmiş |
| Toplam boy | 15.626 m | türetilmiş |
| **Ekipman hacmi (hat başına)** | 137.01 m³ | türetilmiş |
| **Duvar alanı (hat başına)** | 172.90 m² | türetilmiş |
<!-- END GENERATED -->

## CFD Geometry

Ayrı katı yok. R3'ün CFD'deki karşılığı C4 domeninin girişidir ([cyclone_C4.md](cyclone_C4.md)): dik riser'ın 1.0·D'si, geçiş ve yatay kanal; R3 onunla birebirdir (aynı çap, aynı kolon aralığı). Dik kısmın kalanı ve C4'ün çıkış borusu ile birleşimi domende yok.

## Boundary Faces

TBD (riser katısı yok).

## Derived Properties

Ekipman hacmi ve duvar alanı Geometrik Ölçüler'deki tabloda (hat başına bir riser). Twin'in ön ısıtıcı kademesi bunları kullanır ([fluid_volumes.md](../fluid_volumes.md)).


## Refrakter (30 Kasım 2026)

R3, beslediği siklonun (C3) duvar yığınını taşır (kullanıcı kararı, 30 Kasım 2026; yaml `risers.R3.lining_of`, `plant_geometry.riser_lining`). Duvar, riser akış çapının (Ø3.150 m, sıcak yüz) dışına eklenir; kalınlıklar yaml `cyclones.C3.lining_*` alanlarından gelir.

| Katman | Kalınlık | Malzeme |
|---|---|---|
| Sıcak yüz | 146 mm | şamot castable (k 1.2) |
| Kalsiyum silikat levha | 76 mm | k 0.13 W/(m K) |
| Çelik gövde sacı | 10 mm | k 45 W/(m K) |
| Toplam / çelik gövde dış çapı | 232 mm / 3.614 m | |

- **Kaynak:** riser için kaynaklı kalınlık bulunamadı (`source: model`). RHI Magnesita çimento astar konsepti (EMEA 2019) riser kanalını castable + yalıtım levhası + keçe, ankrajlı (duvar 16/m², tavan 25/m²) gösterir, kalınlık vermez; katmanlar siklonunkiyle aynıdır. Riser'ın gazı C3'e giren gazdır; twin kademesi (riser + siklon) tek yığın kullanır.
- **Açıklık:** C3 çelik gövdesi ile riser çelik gövdesi arası 1.614 m (kolon aralığı 6.803 m değişmedi; yalnızca rapor).
- **Katı:** `riser_wall.bas` (`python3 tools/sw_run.py riser_wall_solid.r3`) → `geometry/output/2500/riser_wall_R3.SLDPRT/.step`, C3'in kendi çerçevesinde (C3 yuvasına oturur). Katman hacimleri (farin kutusu deliği çıkmış) castable 21.862, levha 12.198, çelik 1.647 m³ (SolidWorks'te doğrulandı). Alt uç C4'in çatı dış yüzü (z -0.210 m, C3 çerçevesi), üst uç seviye kanalın yüzü x = -2.000 m (C3'in cyclone_wall'u oradan başlar); seviye tabanın altında riser yüzün önüne, tabanların köşesine (x = -1.200 m) kadar sürer.
- **Kama (30 Kasım 2026):** eğik tabanın yüzün önündeki gönye kaması astarlı: seviye tabanın altı, yüzden köşeye kadar riser'ındır; C3'in cyclone_wall'unun tabanı orada kesilir (`C<k>_RCUT`; katı yalnız C4 için var, katmanlardan 0.374 / 0.222 / 0.031 m³).
- **Farin kutusu:** derinlik riser çeliğinin dış yüzünden (`wall_t` = bu yığın), kutunun orta yüksekliği alttaki çatının dış yüzünden `entry_up` üstte (30 Kasım 2026); boru iç kenarı çeliğin 0.106 m dışında; kutu katmanlardan delindi.
- **Dışarıda:** ankrajlar, birikme, genleşme derzleri, geçişin ve eğik kanalın aşınma astarı.

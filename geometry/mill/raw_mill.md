# Ham madde VRM (dikey merdaneli değirmen), mekanik zarf

Kullanıcı isteği, 29 Kasım 2026: prosese uygun bir ham madde VRM'si, çok detaya girmeden mekanik zarf. CFD girdisi değildir, imalat çizimi değildir. Ölçüler `plant_geometry.yaml`'daki `raw_mill:` bloğundadır, gövdeler `plant_geometry.raw_mill()` ile türetilir.

## Seçilen mill

Üç merdaneli (kullanıcı kararı), tek tablalı, üstte kafes rotorlu dinamik separatör. Besleme yan şuttan, sıcak gaz tablanın çevresindeki nozul halkasından girer, ince ürün gazla üstteki eğik kanaldan çıkar, iri parça ters koniden tablaya döner (kullanıcının `Raw Meal VRM/` görselleri).

## Tasarım esası

| Girdi | Değer | Kaynak |
|---|---|---|
| Tabla çapı | 5.0 m | Satıcı tablosu, LM50.5 sınıfı, 5000 t/d (cementl.com) |
| Ana motor | 4.0 MW | Aynı tablo, 3.8–4.2 MW |
| Tasarım debisi | 94.42 kg/s (340 t/h) | 5000 t/d klinker × 1.55 / 0.95 kullanılabilirlik |
| Gaz | hat 2 egzozu: 57.526 kg/s, 579.41 K | `id_fan`, `plant_geometry.yaml`'daki hat-mill ataması |
| Mill çıkış sıcaklığı | 363 K | Literatür (Pfeiffer, Loesche uygulaması) |
| Diğer ölçüler | tabla çapının oranları | Görsellerden okundu (schematic) |

## Neler modellendi, neler değil

Modellenen: taban, tabla, nozul halkası, alt ve üst gövde, separatör gövdesi, kafes rotor, ters koni, çatı, üç merdane ve kolları, ana motor, separatör tahriki, sıcak gaz kanalı, çıkış kanalı, besleme şutu. Modellenmeyen: hidrolik silindirler, tabla altı dişli kutusu içi, yatak ve conta ayrıntıları, merdane eğimi (merdane yatay silindir olarak alındı), kafes kanatları, korkuluk ve platformlar. Bunlar akış ve kütle-enerji denge sonuçlarını etkilemez; zarf boyutunu birkaç yüz mm değiştirebilir.

## Kurutma sınırı (hesaplanan)

Hat 2 gazı tek başına (363 K çıkışta) 13.7 MW verir; ham unu ısıtmak 5.9 MW, kaçak hava 0.4 MW alır; kalan 7.3 MW yaklaşık 2.9 kg/s suyu buharlaştırır. Bu, ıslak bazda yaklaşık **%2.9 besleme nemi** demektir. Daha nemli besleme için ek ısı (sıcak hava jeneratörü ya da soğutucu havası) gerekir. Kanal boyutu %5 nem varsayımıyla alınmıştır (`moisture_ref`, yalnız kanalı boyutlar).

## Yerleşim

Henüz yapılmadı. Sıcak gaz girişi zeminden yaklaşık 4.7 m yüksekte; `c1_outlet_y.drop_end_z = 0` iken iniş borusu ona yetişmez. Yerleşim ve AutoCAD birleştirmesi bir sonraki adımdır.

## Doğrulama

`tests/test_raw_mill.py`: gövdelerin iç içe oturması, merdanelerin tabla içinde ve birbirine değmemesi, kanal hızları, drying dengesinin kapanması. Satıcı verisi OEM veri sayfası değil, pazarlama tablosudur: merdane çapı, rotor ölçüsü ve gövde oranları OEM bilgisiyle doğrulanmalıdır.

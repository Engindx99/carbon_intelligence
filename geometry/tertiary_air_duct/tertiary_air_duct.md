# Tersiyer hava kanalı (TAD): astar, katı model ve twin ısı kaybı

30 Kasım 2026. Kaynak değerler `geometry/plant_geometry.yaml` içinde `tertiary_air_duct:`; bu belge yalnızca ne yapıldığını,
neyin dışarıda bırakıldığını ve nedenini söyler (CLAUDE.md madde 10). Rakamlar yaml'dan gelir, burada elle kopyalanmaz.

## Ne var

| Parça | Dosya | CFD girdisi mi |
|---|---|---|
| Akış hacmi: hood ağzı + yan koy | `macros/kiln_flame.bas` | evet |
| Akış çapı D (sweep, tek katı) | `macros/ta_duct.bas`, `ta_duct_1` | hayır (yol ve çap, CFD'nin sınırı değil) |
| Duvar: astar + levha, çelik sac | `ta_lining_*`, `ta_shell_*` | hayır |
| Genleşme bantları, iki kafes kule | `ta_band_*`, `ta_tower_*` | hayır (zarf, statik analiz yok) |
| Isı kaybı (twin) | `pyroprocess/tertiary_duct.py` | twin girdisi |

Yol: hood ağzından kiln'e paralel düz kısım, kiln'in yanındaki yan hat, kalsinatör girişinin eksenine dönüş, stub'a 3 D
yatay giriş; köşeler `bend_R_over_D` yarıçaplı teğet yaylar (`plant_geometry._ta_line`, `_fillet_path`).

## Katmanlar (akış çapından dışa)

| Bölge | Katman | Kalınlık | k [W/m·K] | Kaynak / durum |
|---|---|---|---|---|
| Düz | alkaliye dayanıklı şamot tuğla | 140 mm | 1.2 | kalınlık: Greenergy TAD onarım vakası; k: **tahmin** |
| Düz | kalsiyum silikat levha | 60 mm | 0.13 | kalınlık: Greenergy; k: Promasil (0.105 @400 °C, 0.145 @600 °C), Nichias SUPERTEMP |
| Kavisler | boksit bazlı aşınmaya dayanıklı döküm | 180 mm | 1.6 | kalınlık: model; k: **tahmin** |
| Kavisler | yalıtım dökümü | 20 mm (kalan) | 0.35 | k: **tahmin** |
| Her yerde | çelik sac | 10 mm | 45 | kalınlık: model; k: kiln kabuğuyla aynı |

Sac her yerde tek dış çap (kiln'deki "tek tüp, bölge = model ayrımı" kararı gibi): kavislerde astar kalınlığı artar, yalıtım
kalan kalınlıktır. Kavisler, hood ağzı ve stub ucu gaz yön değiştirme bölgeleri olduğu için aşınmanın en çok olduğu yerler
(Refra, SIAM, Calderys); düz kısımlarda tuğla + levha tipik çözüm (Höganäs Borgestad, Refra).

## Katı model

Düz kısımlar boş silindir halkası (`tring`), kavisler boş torus dilimi (`twb`); yol zaten düz parça + tam dairesel yaylardan
oluştuğu için katman yüzeyleri tam. Akış gövdesi `ta_duct_1` tek sweep olarak kalır. Aynı yoldan farklı yarıçaplı iki
sweep'in çıkarılması denendi, SolidWorks'te gövde boyutu yarıçapla tutarsız çıktığı için bırakıldı.
Açık uçlarda (hood ağzı, stub) astar kesiti görünür: gerçek bir astarlı kanalda da böyle.

## Twin'de ısı kaybı

Soğutucudan kalsinatöre giden tersiyer havanın entalpisi artık kanalda düşer (`pyroprocess/tertiary_duct.py`,
`raw_meal_inlet.resolve_inlet_conditions` çağırır). Kanal iki bölgeye ayrılır (düz, kavis), her bölge 24 hücrede yürütülür;
hücre başına iletim ve dış yüzey doğal taşınım + ışınım `physics/shell.py`'nin kiln'le aynı çözücüsüyle çözülür; gaz
soğudukça entalpisi düşer. Kayıp global enerji dengesinde duvar kaybıdır (`Wall_loss_tertiary_duct`).
Kapatmak: `configs/twin_cfg.yaml` `tertiary_duct.enabled: false`.

Referans durum (30 Kasım 2026): kayıp 0.905 MW, tersiyer hava cooler çıkışı 1120.0 K, kalsinatör girişi 1103.9 K, en sıcak
sac yüzeyi 490 K. Global enerji kalıntısı 1.5 W / 177 MW.

## Dahil / hariç

| Fiziksel olay | Durum | Neden | Etkilenen çıktı |
|---|---|---|---|
| Duvar iletimi, dış taşınım ve ışınım | dahil | kaybın ana yolu | kalsinatör giriş entalpisi, T |
| Gazın soğuması (entalpi) | dahil | kayıp gazdan karşılanır | kalsinatör giriş T |
| Gaz tarafı film direnci | hariç | duvar direncinin birkaç yüzdesi | kayıp birkaç yüzde yüksek |
| Kanalın ısıl kapasitesi | hariç (yarı kararlı) | duvarın zaman sabiti saat mertebesinde, twin'in adımı saniye | hızlı geçişlerde kayıp gecikmesi |
| Toz birikmesi, astar aşınması | hariç | veri yok | kayıp (birikme yalıtır) |
| Ankraj, genleşme derzleri | hariç | ısıl etkisi küçük; derzler katıda yok | yok denecek kadar |
| Tersiyer kütle debisinin kanalda değişmesi | hariç | kaçak ve toz ayrışması yok | kütle dengesi aynı |
| Hood ağzı ve stub'ın astarı | hariç | bu parçalar CFD hacmi | kayıp biraz düşük |

## Doğrulama

- `tests/test_tertiary_duct.py`: yığın = geometrideki astar; yürütmenin entalpi dengesi tam; tek hücre elle hesapla;
  akışsız/soğuk gaz kayıpsız; sıcak gaz daha çok kaybeder, büyük debi daha az soğur.
- Twin tam koşusu kanal açık/kapalı: tüm enerji dengeleri kapalı (global kalıntı 1.5 W).
- Geometri: `tools/gen_geometry.py --check`, `ta_duct_build.log` (her gövdenin hacim ve kutu kontrolü).

## Açık

- Şamot, boksit döküm ve yalıtım dökümü iletkenlikleri tahmin: tedarikçi veri sayfası ile değiştirilmeli.
- Kavis döküm kalınlığı (180 mm) ve sac kalınlığı (10 mm) kaynaksız (model).
- Hood ağzı ve stub'ın astarı yok; CFD hacimlerinin dışı.

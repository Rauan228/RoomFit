# Appliances («Техника») — RoomFit catalog v2

    python3 asset_factory/catalog_v2/appliances/build.py [--only id,id] [--skip-gen] [--skip-render]

32 models of real best-selling appliances in Kazakhstan/CIS. **Deliberate exception to the
contract's originality rule (owner's decision):** each model follows a concrete reference product's
published dimensions and design language: door split, handle type, display and control placement,
glass vs metal front, finish colours, stand shape. People choose appliances by their look.
Still: **no logos, brand names, model numbers, copied UI or photo textures on the models.** Displays show
generic segment digits and icons. TV screens are off: dark glossy, no emission. The Frame TV shows a
procedurally generated abstract landscape. Every texture is procedural (lib.py: brushed steel, perforation,
powder-coat grain). The reference is internal metadata only: `spec.reference` plus a brand tag.
Catalogue names are generic and in Russian.

## Files
- `catalog.py`: model list, reference product, variants (real finishes of that model, first = original), builder params (`geo`).
- `gen.py`: Blender entry point (placement, export). Builders are in `b_fridge.py`, `b_tv.py`, `b_cook.py`, `b_laundry.py` and `b_small.py`; helpers are in `lib.py`.
- `render.py`: QA preview and top view (a copy of the bathroom renderer).
- `build.py`: the pipeline (gen, then `landing_optimize_v2.mjs` with `--keep-nodes` when there are moving parts, then render, spec, and `_sheet.jpg`).

## Conventions specific to this category
- Front = +Z. Pivot = bottom centre. Wall items (AC, Frame TV, hoods) pivot at the bottom centre of the back face.
- **Moving parts are separate nodes, origin on the hinge axis:**
  - Fridge doors `door_*` pivot on a vertical axis at the outer front corner.
  - Oven and dishwasher `door` pivot on the bottom edge (rotate about X).
  - Microwave `door` hinges on the left.
  - Washer `door` hinges on the left; the dryer `door` hinges on the right.
  - The top-loader `lid` and the gas-cooker glass `lid` hinge at their back edges.
  - Cooker `drawer`s slide along Z.
  - TVs have a separate `screen` mesh.
- Material `primary` (slot `primary`) is the front/body finish: brushed inox (neutral streak texture), enamel, painted metal, glass or bezel. `material_variants` recolour it.
- **Built-in items** (`mounting: built-in`, plus `cutout_mm`):
  - Hobs: `elevation_mm` puts the glass on a 900 mm worktop.
  - Oven: elevation 260 (under the worktop).
  - Built-in microwave: elevation 1400 (tall column).
  - Countertop microwave and coffee machine: elevation 900.
  - Hoods: elevation 1550 (650 mm above the hob).
  - AC: elevation 2150.
  - Previews render these items standing on the floor.
- **Depth and the GLB bounding box (spec dimensions):**
  - The bounding box includes handles, knobs and the washer porthole.
  - It matches the published W×D×H to within a few mm.
  - **Exception: the freestanding cookers.** Their bounding-box depth is about 45 mm more than the published carcass depth (594 or 600 mm), because the knobs and oven handle are included.
  - Three small items (coffee machine and both microwaves) get a small non-uniform `fit` so the bounding box equals the published size exactly.
- Hood chimneys are modelled at one height inside the telescopic range: 90 cm for the inclined hood, 80 cm for the T-shaped hoods.

## Models (W×D×H mm = GLB bounding box)

| id | name | reference (internal) | W×D×H | install | nodes | tris | GLB |
|---|---|---|---|---|---|---|---|
| `fridge-bottom-60-185` | Холодильник двухкамерный 60 см, 185 см, No Frost, серебристый | Samsung RB33A3240SA | 595×675×1850 | floor | door_freezer, door_fridge | 2448 | 62 KB |
| `fridge-bottom-60-203` | Холодильник двухкамерный 60 см, 203 см, Total No Frost, дисплей | LG GA-B509CQSL / GC-B509SMUM | 595×684×2030 | floor | door_freezer, door_fridge | 2784 | 68 KB |
| `fridge-side-by-side-91` | Холодильник Side-by-Side 91 см с диспенсером, чёрный матовый | Samsung RS64R5331B4 | 912×716×1780 | floor | door_freezer, door_fridge | 3776 | 287 KB |
| `fridge-cross-door-91` | Холодильник четырёхдверный Cross Door 91 см, нерж. | Haier HTF-610DM7RU | 908×738×1900 | floor | door_bottom_left, door_bottom_right, door_top_left, door_top_right | 5414 | 108 KB |
| `fridge-compact-85` | Холодильник компактный под столешницу 85 см | Bosch KTR15NWFA | 560×582×850 | floor | door | 1616 | 47 KB |
| `cooker-electric-50` | Плита электрическая 50 см, стеклокерамика, белая | Gorenje GEC5B41WG | 500×641×850 | floor | door, drawer | 4688 | 61 KB |
| `cooker-electric-60` | Плита электрическая 60 см, стеклокерамика, нерж., с таймером | Beko FSE67310GX | 600×647×850 | floor | door, drawer | 4690 | 87 KB |
| `cooker-gas-50` | Плита газовая 50 см, чугунные решётки, стеклянная крышка | Gefest ПГ 5100-02 0010 | 500×632×850 | floor | door, drawer, lid | 12376 | 181 KB |
| `hob-induction-60` | Варочная панель индукционная 60 см, чёрное стекло | Bosch PUE611BB5E | 592×522×51 | floor/built-in | — | 788 | 8 KB |
| `hob-gas-60` | Варочная панель газовая 60 см, газ на стекле | Bosch PPP6A6B20 | 590×520×57 | floor/built-in | — | 9592 | 116 KB |
| `oven-builtin-60` | Духовой шкаф встраиваемый 60 см, чёрное стекло | Bosch HBF534EB0R | 595×553×594 | floor/built-in | door | 1370 | 53 KB |
| `microwave-countertop` | Микроволновая печь соло 23 л, белая | Samsung MS23K3513AW | 489×374×275 | floor/countertop | door | 1670 | 34 KB |
| `microwave-builtin` | Микроволновая печь встраиваемая 60 см, чёрное стекло | Bosch BFL524MB0 | 594×317×382 | floor/built-in | door | 1282 | 28 KB |
| `hood-inclined-60` | Вытяжка наклонная 60 см, чёрное стекло | Bosch DWK065G60R | 596×390×902 | wall | — | 1214 | 242 KB |
| `hood-chimney-60` | Вытяжка купольная Т-образная 60 см, нерж. | Bosch DWB66DM50 | 600×504×802 | wall | — | 968 | 247 KB |
| `hood-chimney-90` | Вытяжка купольная Т-образная 90 см, нерж. | Bosch DWB96DM50 | 900×504×802 | wall | — | 1012 | 248 KB |
| `washer-front-60` | Стиральная машина фронтальная 60×60, 9 кг | Samsung WW90T4041CE | 600×600×850 | floor | door | 5778 | 181 KB |
| `washer-slim-45` | Стиральная машина узкая 45 см, 7 кг | LG F2V5HS0W | 600×480×850 | floor | door | 5184 | 175 KB |
| `dryer-heatpump-60` | Сушильная машина с тепловым насосом 9 кг | Samsung DV90T5240AW | 600×650×850 | floor | door | 4850 | 173 KB |
| `washer-top-40` | Стиральная машина с вертикальной загрузкой 40 см, 6 кг | Electrolux EW6TN4261 | 400×601×896 | floor | lid | 1440 | 32 KB |
| `dishwasher-45` | Посудомоечная машина отдельностоящая 45 см | Bosch SPS2HKW1DR | 450×603×845 | floor | door | 1210 | 40 KB |
| `dishwasher-60` | Посудомоечная машина отдельностоящая 60 см, нерж. | Bosch SMS2HVI66 (G/E) | 600×603×845 | floor | door | 1210 | 58 KB |
| `tv-43-feet` | Телевизор 43" 4K, на ножках | Samsung UE43DU7100UXCE | 967×189×610 | floor | screen | 1910 | 38 KB |
| `tv-55-feet` | Телевизор 55" 4K, на ножках-полумесяцах | LG 55UT80006LA | 1235×231×776 | floor | screen | 1708 | 36 KB |
| `tv-65-oled` | Телевизор OLED 65" на центральной подставке | LG OLED65C4RLA | 1441×230×880 | floor | screen | 1874 | 41 KB |
| `tv-75-feet` | Телевизор QLED 75" ультратонкий, на ножках | Samsung QE75Q60DAUXCE | 1677×324×1000 | floor | screen | 1568 | 17 KB |
| `tv-frame-55` | Телевизор-картина 55" настенный, рама | Samsung The Frame QE55LS03D | 1238×25×709 | wall | screen | 576 | 56 KB |
| `soundbar` | Саундбар 3.1 с металлической решёткой | Samsung HW-Q600C | 1030×106×59 | floor | — | 1936 | 218 KB |
| `ac-split-wall` | Кондиционер настенный, внутренний блок 9000 BTU | Samsung AR09TXHQASINUA (AR35) | 805×198×285 | wall | — | 3466 | 24 KB |
| `air-purifier` | Очиститель воздуха напольный, круговой забор воздуха | Xiaomi Smart Air Purifier 4 (AC-M16-SC) | 250×250×555 | floor | — | 6574 | 180 KB |
| `robot-vacuum` | Робот-пылесос с лидаром | Xiaomi Robot Vacuum S10 (B106GL) | 351×352×95 | floor | — | 3180 | 29 KB |
| `coffee-machine` | Кофемашина автоматическая с капучинатором | De'Longhi Magnifica S ECAM22.110.B | 238×430×351 | floor/countertop | — | 4560 | 170 KB |

Total GLB size: 3.44 MB (32 models).

## Research notes (dimension sources)
- **Fridges:**
  - Samsung RB33A: 595×675×1850 (675 includes the doors), samsung.com/kz.
  - LG GA-B509/GC-B509SMUM: 595×682×2030, lg.com/kz.
  - Samsung RS64R5331B4: 912×716×1780 (716 includes the handles, 1780 includes the hinges).
  - Haier HTF-610DM7: 908×738×1900.
  - Bosch KTR15NWFA: 560×580×850.
- **TVs (manufacturer spec / dimension PDFs):**
  - Samsung UE43DU7100: 967.5×561.4×59.7; 609.7 high and 191 deep on the stand.
  - LG 55UT80: 1235×715×57.5; 776/231 on the stand.
  - LG OLED65C4: 1441×826×45.1; 880/230 on the stand, pedestal 470×230.
  - Samsung QE75Q60D: 1676.7×959.8×26.6; 997.3/320 on the stand.
  - The Frame LS03D 55: 1237.9×708.8×24.9.
  - HW-Q600C bar: 1030×105×57.
- **Cooking:**
  - Gorenje GEC5B41WG: 500×594×850 (the EC5241WG is no longer listed).
  - Beko FSE67310GX: 600×600×850.
  - Gefest ПГ 5100-02: 500×585×850, cast-iron grates. The glass lid is not confirmed for every sub-variant; the 3200-08 has steel grates, so it was rejected.
  - Bosch PUE611BB5E: 592×522×51.
  - Bosch PPP6A6B20: 590×520. Its height (~58) comes from the sibling PPH6A6B20.
  - Bosch HBF534EB0R: 595×548×594.
  - Samsung MS23K3513AW: 489×374×275.
  - Bosch BFL524MB0: 594×317×382.
  - Bosch DWK065G60: 596×386, body 354, total 750–1080.
  - Bosch DWB66DM50: 600×500, total 635–965, canopy 53. The DWB96DM50 (90 cm) heights are assumed equal.
- **Laundry:**
  - Samsung WW90T4041CE: 600×550 (body), about 600 with the door.
  - LG F2V5HS0W: 600×455/480×850.
  - Electrolux EW6TN4261: 400×600×890.
  - Samsung DV90T5240AW: 600×600(650 with the door)×850.
  - Bosch SPS2HKW1DR: 450×600×845.
  - Bosch SMS2HVI66: 600×600×845.
- **Climate and small appliances:**
  - Samsung AR09TXHQASINUA: 805×194×285.
  - Xiaomi Air Purifier 4: 250×250×555.
  - Xiaomi Robot Vacuum S10: Ø350×94.5.
  - De'Longhi ECAM22.110.B: 238×430×351.
- **Weakest data:**
  - Haier design details (retailer only).
  - WW90T4041CE depth (taken from a sibling model).
  - Height of the PPP6A6B20.
  - Gefest lid.
  - DWB96DM50 heights.

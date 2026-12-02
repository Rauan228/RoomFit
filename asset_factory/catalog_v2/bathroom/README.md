# Catalog v2 — Ванная (`bathroom`)

Generator for the bathroom category of RoomFit catalog v2 (see `../CONTRACT.md`).

```
python3 asset_factory/catalog_v2/bathroom/build.py [--only id,id] [--skip-gen] [--skip-render]
```

| file | role |
| --- | --- |
| `catalog.py` | model list, catalogue names / types / tags / variants (plain Python, shared by build and Blender) |
| `gen.py` | Blender generator (reuses `asset_factory/landing_build_v2.py` helpers: `rbox`, `lathe`, `tube`, Poly Haven PBR) |
| `render.py` | preview.png (3/4 front, warm studio + CC0 studio HDRI for reflections) and top.png (ortho, transparent, image top = back) |
| `build.py` | fetch → gen → `landing_optimize_v2.mjs` (WebP + meshopt, `--keep-nodes` when there are doors/drawers) → render → spec.json → `_sheet.jpg` |

Outputs: `assets/catalog-v2/bathroom/<id>/{source.glb,spec.json,preview.png,top.png}`, `assets/catalog-v2/bathroom/_sheet.jpg`.
Intermediates: `.local/catalog-v2/bathroom/{raw,mid,tools,hdri}`.

## Market research (CIS / RU, Dec 2026)

Sources: retail catalogues (Leroy Merlin, Vseinstrumenti, Yandex Market, Ozon, 21vek.by, Onliner, Rozetka), IKEA bathroom series, Planner 5D / Homestyler bathroom catalogues (for which archetypes planners expect). Used for archetypes and sizes only — no branded designs reproduced.

- **Baths.** Rectangular steel/acrylic baths are the default in panel-house bathrooms: 150×70, 160×70, 170×70, 170×75 (cast iron/steel 70, acrylic often 75–80); 120–140 for compact "sitting" bathrooms. Height to rim ≈ 55–65 cm (on legs/frame). Built-in acrylic baths are sold with a frame and front screen (экран) — the screen is a separate product so the model has `panel_front` as a node. Corner baths: symmetric 140×140/150×150, asymmetric 150×90, 160×100, 170×100/110 in **left and right** versions. Freestanding (отдельностоящие) acrylic/cast-marble baths 150–180 × 70–85 are a growing segment.
- **Showers.** Quadrant enclosures (полукруглый уголок, четверть круга) 80×80, 90×90 (most common), 100×100, radius 55 cm, height 185–200 cm, 6 mm tempered glass, low trays 4–15 cm. Rectangular trays 100×80, 120×80, 120×90, 140×90 for walk-in with a fixed screen (стеклянная перегородка) 70–120 cm and a stabiliser bar. Showers with rain heads (тропический душ) on exposed thermostatic columns are standard.
- **Toilets.** Floor close-coupled (компакт): ≈ 36 × 63–67 × 78–80 cm. Wall-hung (подвесной) bowls ≈ 36 × 49–56 cm, rim at 40–43 cm, mounted on a 50 × 112 cm frame (инсталляция, 8–20 cm deep) usually boxed in (короб) 60 cm wide to 120 cm high; flush plate ≈ 25 × 16 cm. SNiP / ergonomics: ≥ 60 cm free in front of the toilet, 70 cm in front of bath / sink.
- **Vanities (тумба с раковиной).** Widths 40/45 (compact), **50, 60, 70, 80, 100, 120** (double); depth 45–48 cm; basin top at 80–85 cm. Floor-standing on legs or wall-hung (подвесная, carcass 45–55 cm high). Double vanities 120 are often a stone/compact top with two vessel basins. Fronts: oak/walnut décors, white, graphite, sage/green trend.
- **Mirror cabinets (зеркальный шкаф).** 50/60/70/80 × 70–80 × 12–15 cm, mostly two doors, LED strip; hung with the bottom ≈ 110–120 cm above the floor.
- **Towel rails (полотенцесушитель).** Ladder 50×60, 50×80 (most common), 50×100; the "50" is the axial distance; 10–12 cm off the wall; water or electric; chrome / black / brushed gold.
- **Laundry.** Washers 60×60×85 (also narrow 40–45 deep), dryers same footprint, stacked in a column with a stacking kit (pull-out shelf) → 172–174 cm. Laundry baskets 35–45 × 30–35 × 50–65 cm (textile, rattan, plastic).
- **Compact bathrooms.** In typical apartments the bathroom is 1.7 × 1.5 – 2.2 × 1.7 m; so the 170×75 built-in bath + 60 cm vanity + washer under/next to the sink is the most-used combo, the corner shower 90×90 replaces the bath in very small rooms, and wall-hung toilets with boxed frames are the usual premium choice.

## Model list

| id | name | W×D×H mm (measured GLB) | notes |
| --- | --- | --- | --- |
| bath-builtin-170x75 | Ванна встраиваемая 170×75 с экраном | 1700×750×600 | acrylic shell, `panel_front` node (`primary`) |
| bath-freestanding-oval | Ванна отдельностоящая овальная 170×80 | 1700×800×600 | outer skin `primary`, inner glossy white |
| bath-corner-asym-160x100 | Ванна угловая асимметричная 160×100 (левая) | 1600×1000×642 (rim 600 + grab handles) | left-hand; mirror for right in the planner |
| shower-quadrant-90 | Душевой уголок 90×90, четверть круга | 898×898×1997 | walls back + left; `door_right`/`door_left` slide on the arc (origin = arc centre) |
| shower-walkin-120x80 | Душ walk-in 120×80 со стеклянной перегородкой | 1198×799×1995 | tray `primary`, glass on the front, column on the back wall |
| toilet-floor-compact | Унитаз-компакт напольный | 370×657×808 | ceramic `primary` |
| toilet-wall-hung | Унитаз подвесной с инсталляцией в коробе | 600×740×1200 | box `primary` |
| vanity-60-floor | Тумба с раковиной 60, напольная | 610×474×1018 | `door_left`/`door_right` |
| vanity-80-wall | Тумба с раковиной 80, подвесная | 810×471×668, elevation 350 | `drawer_top`/`drawer_bottom` |
| vanity-double-120 | Тумба двойная 120 с накладными раковинами | 1210×489×1119 | 4 drawers, marble top, 2 vessel basins |
| mirror-cabinet-60 | Зеркальный шкаф 60 с подсветкой | 600×171×700, elevation 1100 | `door_left`/`door_right`, LED |
| towel-rail-ladder | Полотенцесушитель-лесенка 50×80 | 552×122×800, elevation 900 | metal `primary` (chrome / black / gold variants) |
| washer-front-60 | Стиральная машина фронтальная 60×60 | 600×614×850 (incl. door) | `door` |
| washer-dryer-stack | Стиральная и сушильная машины в колонну | 600×616×1725 | `door_washer`/`door_dryer` |
| laundry-basket | Корзина для белья тканевая | 461×342×609 | jute `primary` |

Exact measured sizes, triangles and bytes are in each `spec.json` and on `_sheet.jpg`.

## Materials

- Ceramic / acrylic: white, roughness 0.07 + clear coat (KHR_materials_clearcoat) → glossy glaze.
- Chrome: metallic 1, roughness 0.06. Mirror: metallic 1, roughness 0.015.
- Glass: alpha BLEND (`glass`, `#d9e8e5`, alpha 0.14) — slightly green-tinted clear 6–8 mm.
- Wood: Poly Haven `oak_veneer_01` detail albedo (colour in `baseColorFactor`, so variants recolour it); stone top `marble_01`; textiles `hessian_380`, `rough_linen`, `waffle_pique_cotton`, `cotton_jersey`, leather `fabric_leather_02`. All CC0.
- Wall items: pivot = bottom centre of the back face (model in glTF z ∈ [0, depth]); `elevation_mm` = recommended height of the model bottom.

## Not done / known limits

- No right-hand corner bath (mirror the left one in the planner); no 150/160 rectangular sizes — scale the 170 along X or add ids in `catalog.py` (the generator is parametric).
- Freestanding bath has no floor-standing mixer (would enlarge its footprint); built-in bath mixer is wall-mounted and not part of the model.
- Washer / dryer drums are not modelled (smoked door glass is opaque).

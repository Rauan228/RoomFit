# Кухня (`kitchen`) — RoomFit catalog v2

Generator: `python3 asset_factory/catalog_v2/kitchen/build.py [--only id,id] [--skip-build] [--skip-render]`
(`--sheet` only rebuilds the contact sheet). Files:

| file | role |
|---|---|
| `catalog.py` | module grid constants, model list, names/tags/variants (pure Python) |
| `gen_kitchen.py` | Blender generator (reuses helpers from `asset_factory/landing_build_v2.py` by import) |
| `render_kitchen.py` | `preview.png` (3/4 front, warm studio, 64 spp + denoise) and `top.png` (ortho, transparent) |
| `build.py` | orchestration: Blender via `catalog_v2/run_blender.sh` → `landing_optimize_v2.mjs --keep-nodes` → renders → `spec.json` → `_sheet.jpg` |

Output: `assets/catalog-v2/kitchen/<id>/{source.glb, spec.json, preview.png, top.png}` + `_sheet.jpg`.
Intermediates: `.local/catalog-v2/kitchen/` (raw / mid GLBs, node tools symlink).

## Research: how kitchens are sold and planned

Kitchens are sold as a **modular system**, and every planner works the same way: the user puts
modules along the walls, and the worktop, plinth and wall units line up because every module uses the same grid.

* **IKEA (METOD-type system).** Carcass frames are 80 cm high on legs (about 8–10 cm, hidden by a plinth), and base depth is 60 cm (37 cm shallow version).
  Widths are 20/30/40/60/80 cm, with 60 cm as the default. Wall and high cabinets come in several heights, high cabinets up to about 200–240 cm.
  Doors, drawers, worktop, plinth and cover panels are sold separately. The online planner snaps modules to the wall and to each other.
* **Leroy Merlin (Delinia iD).** Base carcass is 76.8 cm high and 58 cm deep. Widths go 15 to 90 cm, plus corner bases of 97 and 106 cm.
  Wall units are 35 cm deep. Columns are 214.4 cm, half-columns 137.6 cm, and there is a sink base. The planner works from the same modules.
* **Mass market in Russia (Hoff and Zetta-style ready sets, Ozon and Yandex.Market modules).**
  * Widths 30/40/45/50/60/80/100 cm, with ready 2.4 m sets. A typical set is wall 40/60/80, a 40 base with a drawer, a 60 sink base, a 60 base for a built-in oven and an 80 base.
  * Base carcasses are 72–82 cm high and 47–56 cm deep, with a 38 mm worktop (26 mm in the cheapest sets).
  * Wall units are 72 cm high (sometimes 92) and about 30–32 cm deep, with corner units 60×60 (wall) and 90×90 (base, L-shaped).
  * Pantry columns are 210–220 cm.
* **Planner 5D / Homestyler-type planners** offer the same base/wall/tall modules, appliance modules and ready-made straight and L-shaped sets.
  Users mostly start from a set and then swap individual modules.
* **Ergonomic norms.**
  * Worktop height is 85–91 cm and depth 60 cm.
  * The gap between worktop and wall units is 55–65 cm, so the bottom of the wall units sits at about 140–150 cm.
  * The hood goes 65–75 cm above an electric or induction hob.
  * Leave about 100–120 cm of clear floor in front of the run (dishwasher and oven doors open about 60 cm).

### RoomFit module grid (all models share it, so modules line up flush)

| element | value |
|---|---|
| plinth (recessed 50 mm) | 112 mm |
| base carcass | 720 mm |
| worktop | **38 mm**, depth 600 mm, front overhang about 27 mm |
| work surface height | **870 mm** |
| base fronts | 18 mm, 3 mm gaps, carcass depth 555 mm, bar handle stands 22 mm → depth ≤ 600 mm |
| wall units | 720 mm high, 318 mm deep (+ handle about 24 mm), **bottom at 1450 mm** (580 mm above the worktop) → top 2170 mm |
| tall units | **2170 mm** = top of the wall units, depth 597 mm |
| hood | bottom at 1550 mm (680 mm above the hob), chimney to 2400 mm |
| widths | 40 / 60 / 80 base, 40 / 60 / 80 wall, 30 open end shelf, 90×90 corner base, 60×60 corner wall |

**Style family.** All fronts come from the same generator:

* `bar`: slab fronts with slim bar handles. This is the default line.
* `shaker`: frame-and-panel fronts with brass handles.
* `gola`: handle-less. Fronts drop by 30 mm and leave a recessed aluminium channel under the worktop and between drawers. Wall fronts overhang the carcass bottom by 20 mm to give a finger grip.

The primary material (`primary`, extras `slot: "primary"`) uses a low-contrast ash-grain detail map, so colour comes from `baseColorFactor`.
Every cabinet model gets 6 variants: белый матовый, графит, дуб, шалфей, тёмно-синий, кашемир.

### Conventions specific to this category

* Front = +Z, metres, +Y up.
* **Floor pivot:** bottom centre of the bounding box.
* **Wall pivot:** bottom centre of the back face. The model spans z ∈ [0, depth], and `elevation_mm` gives the height of the carcass bottom. On `gola` wall units the bbox bottom is the finger-grip overhang, 20 mm below the carcass.
* **Corner units** (`kitchen-corner-base-90`, `kitchen-wall-corner-60`) are built for the **left** corner: the back wall is on −Z, the left wall on −X, and the bi-fold fronts face the inside corner. Mirror them (scale x = −1) for a right corner.
* **Named nodes.** Doors are `door_*`, with the node origin on the hinge line. Drawers are `drawer_*`, with the origin at the centre of the front face. Opening a drawer is a translation along +Z, and each drawer has a box behind its front. Sets also have a `wall_cabinets` node, which holds the wall units, hood, open shelves and LED strip, with their doors as children. Hide that node to see only the base run.
* **Island:** the seating side (300 mm worktop overhang, two counter stools at 650 mm) faces +Z. The drawers and doors face −Z, toward the kitchen run, and the ends are quartz waterfall panels.
* Sets: straight 240 = sink 60 · dishwasher 60 · cooker 60 · drawers 60 + wall 60 · 60 · hood · 60.
  L 270×210 (gola) = corner 90 · sink 80 · dishwasher 60 · base 40 along the back, cooker 60 · drawers 60 along the left wall.
  Its wall run is corner 60 · 60 · 80 · 40 · open 30 on the back wall, then open 30 · hood · 60 on the left wall.
  The 30 cm open shelves take up the 30 cm offset between the 90 base corner and the 60 wall corner, which is a common real-life solution.

## Model list

Dimensions are the actual bounds of the optimised GLB (handles, tap and the hood chimney included).

| id | name | W×D×H mm | install | tris | bytes |
|---|---|---|---|---|---|
| `kitchen-base-40` | Нижний шкаф 40 см, одна дверца | 400×600×870 | floor | 760 | 230776 |
| `kitchen-base-60-shaker` | Нижний шкаф 60 см, шейкер | 600×600×870 | floor | 1980 | 285072 |
| `kitchen-base-60` | Нижний шкаф 60 см, ящик + дверца | 600×600×870 | floor | 1116 | 237824 |
| `kitchen-base-80` | Нижний шкаф 80 см, две дверцы | 800×600×870 | floor | 1072 | 235684 |
| `kitchen-cooker-base-60` | Модуль под плиту 60 см: варочная панель + духовой шкаф | 600×600×876 | floor | 4244 | 267560 |
| `kitchen-corner-base-90` | Угловой нижний шкаф 90×90 (Г-образный) | 900×900×870 | floor | 1284 | 240648 |
| `kitchen-dishwasher-60` | Посудомоечная машина 60 см, частично встраиваемая | 600×600×870 | floor | 1836 | 237744 |
| `kitchen-drawers-60` | Нижний шкаф 60 см, три ящика | 600×600×870 | floor | 1516 | 244744 |
| `kitchen-fridge-60` | Холодильник 60 см с нижней морозилкой | 595×669×2005 | floor | 1472 | 24496 |
| `kitchen-fridge-french-90` | Холодильник French Door 90 см | 910×713×1760 | floor | 2508 | 37224 |
| `kitchen-hood-60` | Вытяжка купольная 60 см | 600×502×854 | wall @ 1550 | 1528 | 23696 |
| `kitchen-island-180` | Кухонный остров 180 см с барной зоной и стульями | 1880×1020×871 | floor | 6328 | 371080 |
| `kitchen-oven-tall-60` | Пенал 60 см под духовку и микроволновку | 600×601×2170 | floor | 3620 | 93616 |
| `kitchen-pantry-tall-60` | Пенал-кладовая 60 см | 600×600×2170 | floor | 1160 | 63136 |
| `kitchen-set-l-270x210` | Кухня угловая 270×210 см (гарнитур) | 2700×2100×2400 | floor | 21118 | 558400 |
| `kitchen-set-straight-240` | Кухня прямая 240 см (гарнитур) | 2400×600×2400 | floor | 14030 | 436568 |
| `kitchen-sink-base-60` | Шкаф под мойку 60 см с мойкой и смесителем | 600×600×1266 | floor | 2324 | 247236 |
| `kitchen-sink-base-80` | Шкаф под мойку 80 см, мойка с крылом | 800×600×1266 | floor | 2946 | 257236 |
| `kitchen-wall-40` | Навесной шкаф 40 см | 400×345×720 | wall @ 1450 | 716 | 55032 |
| `kitchen-wall-60-shaker` | Навесной шкаф 60 см, шейкер | 600×345×720 | wall @ 1450 | 1148 | 60508 |
| `kitchen-wall-60` | Навесной шкаф 60 см | 600×345×720 | wall @ 1450 | 716 | 54984 |
| `kitchen-wall-80` | Навесной шкаф 80 см, две дверцы | 800×345×720 | wall @ 1450 | 1028 | 59924 |
| `kitchen-wall-corner-60` | Угловой навесной шкаф 60×60 | 600×600×720 | wall @ 1450 | 1420 | 67600 |
| `kitchen-wall-open-30` | Открытая полка навесная 30 см | 300×300×720 | wall @ 1450 | 2452 | 280588 |

## Originality

All geometry is procedural and generic. Brand systems were used only for standard dimensions and module ranges. No product names, logos or photo textures were copied.
Textures are Poly Haven CC0 scans (`ash_veneer` as a low-contrast detail on the painted fronts, `oak_veneer_01` for the oak worktop, shelves and stools). The quartz worktop is a procedural albedo (cloudy base + mineral speckles) generated in `gen_kitchen.py`, and the metals, glass and appliances are procedural PBR.

Worktops: the bar line uses light quartz, the shaker line and both sets use oak, and the island uses quartz.

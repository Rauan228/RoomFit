# Storage («Шкафы») — RoomFit catalog v2

Generator: `python3 asset_factory/catalog_v2/storage/build.py [--only id,id] [--open] [--skip-build] [--skip-render]`

| file | role |
|---|---|
| `models.py` | catalog metadata (names, types, variants, tags, descriptions) |
| `gen.py` | Blender builder (reuses `asset_factory/landing_build_v2.py` helpers + Poly Haven CC0 veneers) |
| `render.py` | `preview.png` (3/4 front, warm studio, 1024 px) + `top.png` (transparent ortho, 1024 px, image top = back) |
| `build.py` | driver: gen → `landing_optimize_v2.mjs --keep-nodes` → render → `spec.json` → `_sheet.jpg` |

Output: `assets/catalog-v2/storage/<id>/{source.glb,spec.json,preview.png,top.png}` and `assets/catalog-v2/storage/_sheet.jpg`.
Intermediates: `.local/catalog-v2/storage/{raw,mid,qa}` (`--open` renders QA images with every door/drawer opened about its pivot into `qa/`).

## Research notes (market archetypes and sizes)

Sources browsed: IKEA, Hoff, Zetta, Ozon/Yandex Market listings of Russian wardrobe makers, Planner 5D / Homestyler
catalogs (what archetypes exist), RBC Realty / fb.ru articles on шкаф-купе standards, Wayfair / Pickawood size guides.
Only archetypes and dimensions were used — no product designs, names or textures were copied.

- **Hinged wardrobes (распашной)**: depth 52–60 cm (58–60 cm = a coat hanger across the depth), height 200–240 cm;
  widths are multiples of a 40–50 cm door: 2 doors ≈ 80–100 cm, 3 doors ≈ 120–150 cm (a mirror door in the middle is
  the most common Russian-market option), 4 doors 180–200 cm. Internals: hanging rail ~ 40 cm under the hat shelf.
- **Sliding wardrobes (шкаф-купе)**: depth 60 cm (doors and tracks take ~8–10 cm of it, usable 50 cm), height 220–250 cm,
  often up to the ceiling; widths 120–300 cm, doors ≤ 100–120 cm each and overlapping by ~3 cm on two tracks.
  Typical infills: mirror, wood/chipboard, horizontal dividers; matte black / silver / champagne profiles.
- **Corner wardrobes**: either a pentagonal corner unit (~80–100 cm per side with a diagonal door) or an L-shaped
  combination of two straight runs plus the corner unit (Г-образный).
- **Open walk-in systems**: steel uprights or ladder frames, 30–50 cm deep wooden shelves, rails at ~160–170 cm for shirts,
  lower rails for coats; shoe shelves slanted near the floor.
- **Chests of drawers**: 80 cm (3 deep drawers) and 120–160 cm wide (2 × 3 drawers), depth 45–50 cm, height 75–100 cm.
- **Nightstands**: 40–55 cm wide, 35–45 cm deep, 45–60 cm high (top roughly at mattress level).
- **Bookcases**: 80–90 × 30–35 × 180–220 cm; cube shelving with ~33 × 33 cm cells (4 × 4 ≈ 145 × 39 × 145 cm).
- **Wall shelves**: 60–120 cm wide, 20–25 cm deep, mounted at 110–160 cm.
- **Sideboards**: 140–180 × 40–50 × 75–85 cm; fluted (рифлёные) fronts and black steel bases are current trends.
- **TV units / стенки**: low bench 150–200 × 40–45 × 40–50 cm + tall cabinet (пенал) 40–60 cm wide, ~190–200 cm high + wall shelf.
- **Shoe cabinets (обувница)**: slim 17–30 cm deep with tip-out compartments, 60–90 cm wide, 80–120 cm high.
- **Hallway units (прихожая)**: 80–120 cm wide, 35–40 cm deep, ~190 cm high: bench at 45 cm, shoe racks, hooks, hat shelf.

## Model list

| id | name | W×D×H (cm) | movable nodes |
|---|---|---|---|
| wardrobe-2door-100 | Шкаф распашной двухдверный | 100×58(+handles)×210 | door_1–2 |
| wardrobe-3door-mirror-150 | Шкаф трёхдверный с зеркалом | 150×58×220 | door_1–3 |
| wardrobe-sliding-180 | Шкаф-купе двухдверный | 180×60×240 | door_1–2 (sliding) |
| wardrobe-sliding-240 | Шкаф-купе трёхдверный | 240×60×240 | door_1–3 (sliding) |
| wardrobe-corner-l | Шкаф угловой Г-образный | 170×150×220 | door_1 (diagonal), door_2–4 |
| shelving-walkin-open | Открытая гардеробная система | 180×45×200 | — |
| dresser-3-drawer | Комод с тремя ящиками | 80×45×80 | drawer_1–3 |
| dresser-6-drawer | Комод с шестью ящиками | 120×48×82 | drawer_1–6 |
| nightstand-classic | Тумба прикроватная на ножках | 48×40×58 | drawer_1–2 |
| nightstand-niche | Тумба прикроватная с нишей | 50×40×46 | drawer_1 |
| bookcase-tall | Стеллаж высокий с дверцами | 90×33×200 | door_1–2 |
| shelving-cube-4x4 | Стеллаж с ячейками 4×4 | 145×39×145 | drawer_1–4 (fabric bins) |
| wall-shelf-2tier | Полка настенная двухъярусная (wall, 120 cm) | 100×25×38 | — |
| sideboard-fluted | Буфет с рифлёными фасадами | 160×45×78 | door_1–4 |
| tv-wall-unit | Стенка под ТВ с пеналом | 240×42×190 | door_1–3 (flaps), door_4 |
| shoe-cabinet | Обувница с откидными секциями | 80×24×105 | door_1–2 (tip-out), drawer_1 |
| hallway-unit | Прихожая с крючками и скамьёй | 100×38×190 | — |

Exact bounding boxes, tris and bytes are in each `spec.json` (measured from the shipped GLB).

## Conventions used here

- Pivot = bottom centre of the bbox (wall shelf: bottom centre of the back face, `installation: "wall"`).
- Node pivots (glTF axes, +Z = front):
  - `door_N` hinged: origin on the hinge line (bottom of the door, back face) → rotate about local +Y
    (left-hinged doors open with a negative angle, right-hinged with a positive one).
  - `door_N` on `wardrobe-sliding-*`: origin bottom-centre on its track → translate along X (doors alternate back/front track).
  - `door_N` flaps (`tv-wall-unit` door_1–3, `shoe-cabinet` door_1–2): origin on the bottom edge → rotate about local X.
  - `drawer_N`: origin bottom-centre of the front's back face → translate along +Z. Drawers have real boxes inside.
  - Numbering: drawers top → bottom, left → right; doors left → right.
- `primary` = main body / front finish (wood veneer detail map or near-flat lacquer detail map; colour = `baseColorFactor`).
  Secondary materials: `interior`, `drawer_box`, `top_oak`/`wood_oak`, metals (`handle_black`, `brass`, `steel_black`,
  `profile_*`, `rail_chrome`), `mirror`, `glass`, decor (books, ceramics, cloth).
- Shadow gaps 3 mm between fronts, recessed plinths (kick boards 45–110 mm back), handles: bar rails, turned knobs,
  clip-on edge pulls, routed finger grooves, push-to-open (fluted sideboard).
- Originality: everything is generic and procedurally built; no branded system (e.g. a tall frame wardrobe with an
  open interior of a specific brand) is reproduced.

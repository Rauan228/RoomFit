# Catalog v2 — Столы (`tables`)

Generator: `python3 asset_factory/catalog_v2/tables/build.py [--only id,id] [--skip-fetch] [--skip-build] [--skip-render]`

| file | role |
|---|---|
| `build.py` | orchestrator (stdlib): fetch CC0 scans → Blender build → gltf-transform optimise → GPU renders → `spec.json` → `_sheet.jpg` |
| `tables_blender.py` | Blender geometry + materials (imports helpers from `asset_factory/landing_build_v2.py` without modifying it) |
| `render_views.py` | `preview.png` (3/4 front, warm neutral studio, 1024 px, Cycles 64 spp + denoise) and `top.png` (orthographic, transparent, 1024 px longest side, image top = back) |

Output: `assets/catalog-v2/tables/<asset_id>/{source.glb, spec.json, preview.png, top.png}` and `assets/catalog-v2/tables/_sheet.jpg`.
Intermediates: `.local/catalog-v2/tables/{raw,mid,tools}` (git-ignored).

## Research (market archetypes and standard sizes)

Sources browsed for configurations and dimensions only (no designs, names, prints or photos reused): IKEA (desks, sit/stand desks,
bar tables), Hoff / Zetta / Ozon / Yandex Market listings (dining, coffee, dressing tables), Planner 5D / Homestyler catalog
categories (what a planner user expects under "Tables").

* **Dining, rectangular:** 4 seats 110–120 × 70–80 cm; 6 seats 160–180 × 80–90 cm; height 74–76 cm; top 25–40 mm. Users need a
  leg-free perimeter: legs inset 4–15 cm, apron height 8–9 cm (≥ 60 cm knee clearance).
* **Dining, round:** Ø90–100 cm for 4 seats, single pedestal so chairs fit anywhere.
* **Extendable:** the most common family-kitchen table in RU retail: 120→160 or 140→180 cm, centre-leaf (sliding halves on runners).
  The plan shows the closed size; the open length goes into tags/description.
* **Bar / counter:** counter height 90 cm (continues a kitchen worktop) or bar height 105 cm (IKEA bar tables are 105 cm);
  footrest at ~30 cm; depth 50–60 cm.
* **Coffee:** 90–120 × 50–60 cm, height 40–45 cm; round Ø70–90 cm; lift-top "transformer" tables (very popular on Ozon/Hoff,
  ~100 × 50–60 cm) with storage; nesting pairs Ø50/Ø70 cm.
* **Side / sofa table:** Ø40–50 cm, height 50–60 cm (arm height of a sofa).
* **Console:** 100–120 × 30–40 cm, height 75–80 cm, 1–2 drawers — hallway or behind-sofa.
* **TV stand / media console:** 120–180 × 35–45 cm, low (45–55 cm), drawers + open niche for devices.
* **Desk:** 120 × 60 cm is the default home-office size (IKEA 120×60); 140 × 70 for a full workstation; height 72–76 cm.
* **Corner (L) desk:** 140–160 × 110–130 cm, left / right versions; 60 cm wings.
* **Sit/stand desk:** 120–160 × 60–80 cm; electric range ≈ 62–127 cm (IKEA guidance: sit 65–80, stand 100–130 cm).
* **Dressing table:** top height 72–80 cm, width 60–100 cm, depth 35–47 cm; with mirror the total height is 120–145 cm.

## Models (16)

| asset_id | name | W×D×H mm | type / type_proposed | primary |
|---|---|---|---|---|
| table-dining-120x80 | Стол обеденный 120×80, дуб | 1200×800×750 | table | oak |
| table-dining-180x90 | Стол обеденный 180×90, орех | 1800×900×760 | table | walnut |
| table-dining-round-100 | Стол обеденный круглый Ø100, на опоре | 1000×1000×750 | table | light oak (black tulip base) |
| table-dining-extendable-140 | Стол обеденный раздвижной 140(180)×85 | 1400×850×760 | table | oak, visible centre seam |
| table-bar-120x60 | Стол барный 120×60, h 105 | 1200×600×1050 | table / bar-table | oak, black sled frames |
| coffee-table-rect-oak | Стол журнальный 110×60, с полкой | 1100×600×420 | coffee | oak |
| coffee-table-round-marble | Стол журнальный круглый Ø80, мрамор | 800×800×400 | coffee | procedural marble, brass frame |
| coffee-table-nesting-set | Столики вкладные, набор 2 шт. | 1000×700×450 | coffee / nesting-tables | figured walnut; nodes `table_large`, `table_small` |
| coffee-table-lift-top | Стол журнальный с подъёмной столешницей | 1000×550×450 | coffee / lift-top-coffee-table | oak lid (node `lift_top`) + white case |
| side-table-round-45 | Стол приставной круглый Ø45 | 450×450×550 | coffee / side-table | light oak |
| table-console-120 | Стол-консоль 120×35, 2 ящика | 1200×~360×780 | table / console | walnut; `drawer_left/right` |
| table-tv-stand-160 | Тумба под ТВ 160×40, 4 ящика | 1600×~427×~500 | table / tv-stand | oak; `drawer_left_0/1`, `drawer_right_0/1` |
| table-dressing-mirror-100 | Туалетный столик с зеркалом 100×45 | 1000×~460×1450 | desk / dressing-table | painted top & fronts, oak frame; 3 drawers |
| desk-120x60 | Стол письменный 120×60 | 1200×600×750 | desk | oak, black steel frames; `drawer` |
| desk-corner-l-140x120 | Стол угловой 140×120, левый | 1400×1200×750 | desk / corner-desk | oak; right version = mirror X |
| desk-standing-140x70 | Стол с регулировкой высоты 140×70 | 1400×700×740 | desk / standing-desk | oak; shown at sitting height |

Depths marked `~` include drawer fronts / knobs / pulls (spec = true GLB bounding box).
Exact tris / bytes per model are in each `spec.json` and on `_sheet.jpg`.

## Construction notes

* Tops are lofted through real edge profiles (`slab()`): *knife* (undercut underside + rounded arris, makes thick tops read thin),
  *ease* (2–6 mm radius both edges). No flat boxes with normal-map bevels.
* Classic leg-and-apron frames: square legs whose outer faces stay vertical and inner faces taper, aprons set back 6 mm from the
  leg faces and tenoned 1 mm into the legs; legs sink 1 mm into the top (no coplanar faces / z-fighting).
* Trestle table: splayed legs cut parallel to the floor (sheared, not rotated, so feet sit flat), end cleats, stretchers and a
  through-tenoned centre beam.
* Wood grain runs along the long side of every part (box projection with the grain axis per part; the Poly Haven veneers used have
  their grain along image U, so UVs are swapped for them).
* `primary` = main wood / marble / paint, a *detail* albedo (scan ÷ mean colour) so `baseColorFactor` carries the colour; 5 variants
  each (oak, walnut, white matt, black, bleached / grey …; marble: white, grey, black, travertine, green).
* Movable parts are separate named nodes (`drawer_*`, `lift_top`, `table_large/small`) and optimised with `--keep-nodes`.

## Sources / licence

All CC0: Poly Haven veneers `oak_veneer_05`, `oak_veneer_03`, `oak_veneer_01`, `walnut_veneer`, `smoked_walnut_veneer`
(fetched with `asset_factory/polyhaven_fetch.py` helpers); marble is procedural (numpy fBm veins); everything else is plain PBR.
The Poly Haven table scans (round_wooden_table_01/02, modern_coffee_table_01/02, coffee_table_round_01, side_table_01/_tall_01)
were not used: they are rustic / dated or would need re-topology to meet the edge-quality and recolouring requirements.

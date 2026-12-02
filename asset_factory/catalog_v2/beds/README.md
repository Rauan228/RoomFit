# Кровати (`beds`) — RoomFit catalog v2

Generator: `python3 asset_factory/catalog_v2/beds/build.py [--only id,id] [--skip-build] [--skip-render] [--qa]`

| file | role |
|---|---|
| `blender_beds.py` | Blender geometry: one builder per model (`MODELS`), reuses `asset_factory/landing_build_v2.py` helpers (Poly Haven CC0 scan materials, rounded boxes, pillows, cloth sim) |
| `render.py` | `preview.png` (3/4 front, warm studio, 1024 px, Cycles 64 spp + denoise) and `top.png` (orthographic, transparent, 1024 px longest side, image top = back) from the optimised geometry |
| `build.py` | orchestration: Blender build → `landing_optimize_v2.mjs` (WebP, meshopt, ≤ 58k tris, ≤ 1.2 MB loop) → renders → `spec.json` → `_sheet.jpg` |

Output: `assets/catalog-v2/beds/<id>/{source.glb, spec.json, preview.png, top.png}` + `assets/catalog-v2/beds/_sheet.jpg`.
Intermediates: `.local/catalog-v2/beds/{raw,mid,qa}`.

## Market research (CIS / RU, Dec 2026)

Sources looked at: IKEA (RU/KZ archive catalogue), Hoff, Askona, Zetta, Divan.ru, Ozon / Yandex Market listings (Askona, Homart, Sonum, Anrex …), Onliner (BY), Planner 5D and Homestyler bed catalogues.

**Mattress (sleeping place) sizes, cm** — standard length is 200 (190 and 195 still exist in budget lines, 160/180 for kids):

| class | RU name | widths × 200 |
|---|---|---|
| single | односпальная | 80, **90** (most common), 100 |
| “one-and-a-half” | полутороспальная | **120**, 140 (sometimes) |
| double | двуспальная | **140**, **160** (most common), 180 |
| king | «кинг сайз» / евро-макси | **180**, **200** (200×200 is a common square size) |
| kids | детская | 70×140/160, **80×160**, 80×180, 90×190 |
| baby cot | кроватка для новорождённых | **120×60** (GOST standard), 125×65, 140×70 (transformer) |

**Outer frame vs mattress** (catalogue cards): width +4…+20 cm (wood frames +6–8, upholstered +8–16, wingbacks +20+), length +6…+30 cm (headboard thickness 5–15 cm, footboard 3–5 cm). Example cards: Askona upholstered 160×200 → 167×210×81 cm; Homart lift-up 160×200 → 167×209×79; solid-wood 90×200 → 94×206×85. Headboard heights: 80–110 cm typical, “hotel” tall headboards 120–140 cm, Japanese low beds 55–70 cm.

**Archetypes that dominate the RU market** (what a planner catalogue needs):
1. Upholstered bed with a soft headboard (velour / рогожка / букле) — by far the largest group; vertical channels, horizontal quilting, capitonné (каретная стяжка), wings.
2. Bed with storage: lift-up base (подъёмный механизм) or drawers — very popular in small flats.
3. Solid-wood / veneer frame beds (pine, oak, walnut) — scandinavian or minimal “floating”.
4. Low platform / japandi beds.
5. Metal loft beds (black tube).
6. Kids: house-frame Montessori bed (кровать-домик), beds with safety rails (бортики), bunk beds (двухъярусные, ~200–210 × 95–105 × 150–170 cm), loft beds with a desk (кровать-чердак, ~200–210 × 95–110 × 175–190 cm).
7. Baby cot 120×60 with slatted sides (gap ≤ 6 cm), base height adjustable, outer ≈ 126×66×90–100 cm.

Competitor planners (Planner 5D, Homestyler) mostly ship beds as one generic box + a flat sheet; their bedding is rigid. RoomFit's edge: real market sizes, cloth-simulated bedding, recolourable frame (`primary`), named drawers.

## Model list

All dimensions are the GLB bounding box (outer frame incl. headboard; draped bedding may add 1–5 cm at the sides / foot where the duvet hangs over the frame). `primary` = frame material (wood, upholstery or metal).

| id | name | mattress | type |
|---|---|---|---|
| bed-single-90-oak | Кровать односпальная 90×200, массив дуба | 90×200 | spindle head- & footboard, four posts |
| bed-120-arched-boucle | Кровать полутороспальная 120×200, мягкая | 120×200 | arched headboard, piped base, wooden legs |
| bed-140-capitone | Кровать двуспальная 140×200, каретная стяжка | 140×200 | diamond-buttoned headboard, brass legs |
| bed-140-metal-loft | Кровать металлическая 140×200, лофт | 140×200 | black tube frame, bar head- & footboard |
| bed-160-channel-tall | Кровать 160×200, высокое изголовье | 160×200 | 1.3 m vertical channel headboard, recessed plinth |
| bed-160-storage-drawers | Кровать 160×200 с ящиками | 160×200 | 4 side drawers (`drawer_left_1` …, animatable) |
| bed-160-platform-japandi | Кровать-платформа 160×200 | 160×200 | low oak deck, mattress tray, low headboard |
| bed-180-king-wingback | Кровать 180×200 «кинг» с крыльями | 180×200 | wingback, horizontal channels |
| bed-200-walnut-slatted | Кровать 200×200, орех | 200×200 | floating frame, fluted slat headboard with ledge |
| bed-bunk-90 | Кровать двухъярусная 90×200 | 2 × 90×200 | pine, vertical ladder, guard rails (`type_proposed: bunk-bed`) |
| bed-kids-house-80 | Кровать детская «домик» 80×160 | 80×160 | house frame, safety rails |
| bed-crib-120x60 | Кроватка детская 120×60 | 120×60 | slatted cot, long side to the front (`type_proposed: crib`) |
| bed-loft-90-desk | Кровать-чердак 90×200 со столом | 90×200 | desk + open shelving underneath (`type_proposed: loft-bed`) |

### Measured (GLB bounding box, W×D×H mm)

| id | size | tris | GLB | variants |
|---|---|---|---|---|
| bed-120-arched-boucle | 1405×2150×980 | 55232 | 581 KB | original, sand, graphite, sage, terracotta, navy |
| bed-140-capitone | 1657×2158×1080 | 57994 | 903 KB | original, graphite, sand, emerald, blush, navy |
| bed-140-metal-loft | 1574×2093×998 | 57994 | 448 KB | original, white, bronze, gold, graphite, sage |
| bed-160-channel-tall | 1879×2212×1300 | 57992 | 768 KB | original, graphite, sage, terracotta, navy |
| bed-160-platform-japandi | 2020×2300×626 | 49112 | 531 KB | original, whitewash, walnut, black, honey |
| bed-160-storage-drawers | 1834×2196×1099 | 33266 | 780 KB | original, sand, graphite, sage, terracotta, navy |
| bed-180-king-wingback | 2168×2258×1372 | 57996 | 881 KB | original, graphite, sand, emerald, mustard, ivory |
| bed-200-walnut-slatted | 2217×2180×980 | 57996 | 539 KB | original, oak, whitewash, black, ash, cherry |
| bed-bunk-90 | 2080×1040×1620 | 57996 | 710 KB | original, whitewash, walnut, black, honey, white |
| bed-crib-120x60 | 1260×660×920 | 21976 | 532 KB | original, white, grey, walnut, ivory, sage |
| bed-kids-house-80 | 969×1700×1501 | 32864 | 556 KB | original, natural, grey, sage, pink, walnut |
| bed-loft-90-desk | 2080×1051×1860 | 35584 | 529 KB | original, oak, grey, black, sage, walnut |
| bed-single-90-oak | 1077×2068×849 | 40576 | 524 KB | original, whitewash, walnut, black, honey, white |

Width/depth above the frame size come from bedding draping over the frame (duvet / turn-down roll, 2–6 cm per side; clamped to the frame footprint in the generator) and from drawer pulls / wings.

## Known limits

- Bedding is part of the joined mesh (not a separate node), so it cannot be hidden at runtime.
- Cloth simulation is deterministic per seed but sensitive to collider changes; after editing a frame, check the preview for duvet dog-ears.
- Textures are 1k Poly Haven scans (WebP ≤ 1024 / 512); fine fabric weave is only visible close up.

Orientation: front = glTF +Z. Ordinary beds: headboard at the back (−Z), foot toward +Z. Bunk, loft and crib stand with their long side to the wall: the ladder / open long side faces +Z.

## Originality

All designs are generic archetypes assembled procedurally; no branded product shape, name, fabric print or photo is reproduced. Textures: Poly Haven CC0 scans (fabric, wood veneer) used as neutral *detail* albedo so `baseColorFactor` carries the colour.

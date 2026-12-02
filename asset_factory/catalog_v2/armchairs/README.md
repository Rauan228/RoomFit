# Catalog v2 — `armchairs` (Кресла и стулья)

Armchairs, chairs, stools and poufs for the RoomFit planner. Contract: `../CONTRACT.md`.

```
python3 asset_factory/catalog_v2/armchairs/build.py [--only id,id] [--skip-fetch] [--skip-gen] [--skip-render] [--qa side,back]
```

| file | role |
|---|---|
| `models.py` | catalogue data (names, types, variants, tags, descriptions) — shared by build.py and gen.py |
| `gen.py` | Blender builders (via `../run_blender.sh`), reuses `asset_factory/landing_build_v2.py` helpers + Poly Haven CC0 scans |
| `render.py` | preview.png (3/4 front, warm studio, 1024 px, 64 spp + denoise, GPU) and top.png (ortho, transparent, image top = back) |
| `build.py` | fetch textures → gen → `landing_optimize_v2.mjs` (WebP, meshopt, quantise, ≤ 1.2 MB / ≤ 60k tris) → render → spec.json → `_sheet.jpg` |

Intermediates: `.local/catalog-v2/armchairs/{raw,mid,qa}`. Output: `assets/catalog-v2/armchairs/<id>/`.

## Research (Dec 2026)

What retailers and planners list in this category, and what we took from it (archetypes + standard sizes only; no branded designs, names or prints):

- **IKEA** (armchairs category): splits the range into wing chairs, swivel chairs, recliners (incl. swivel/rocking recliners), rocking chairs, chaise longues, chair-beds and accent chairs; typical living-room lounge chairs ≈ 70–85 cm wide, 75–90 cm deep, seat ≈ 40–45 cm; wing chairs with a high back ≈ 100–105 cm.
- **Hoff / Zetta / Russian marketplaces** (Ozon, Yandex Market): the biggest "chairs" sub-ranges are bar and semi-bar stools (counter "полубарный" 65 cm vs bar 75 cm seat), kitchen/dining chairs (upholstered velvet, wooden, plastic shell on wooden legs), office/computer chairs, recliners (≈ 95–105 × 95–105 × 100 cm, need ≈ 1 m in front when opened), swivel/"кокон" chairs and frameless bean bags ("бескаркасное кресло"); poufs/ottomans are sold alongside.
- **Planner 5D / Homestyler** libraries: armchairs as their own section (classic leather, modern fabric, mid-century wooden frame, high-back), a separate dining/other chairs group; Planner 5D lists 7000+ items, mostly third-party product models — breadth over consistency, uneven quality and scale. Our gap to fill: one consistent, correctly scaled, recolourable set covering the everyday archetypes.
- **Standard dimensions used** (Wayfair / Lowe's / Webstaurant buying guides + retail listings): dining seat 45–47 cm, counter stool seat 61–69 cm for 90 cm counters, bar stool seat 74–81 cm for 105–110 cm bars, 25–30 cm between seat and counter underside; office task chair seat ≈ 45–55 cm adjustable on a 5-star base Ø ≈ 64–70 cm; kids chair (3–6 y) seat ≈ 30 cm.

Sources: ikea.com armchairs categories (nl/us/ca), market.yandex.ru / ozon.ru Hoff and recliner listings, klerk.ru overview of armchair types, planner5d.com blog + shop catalogue, wayfair.com / lowes.com / webstaurantstore.com bar-stool height guides.

Poly Haven CC0 seating scans were reviewed (`modern_arm_chair_01`, `mid_century_lounge_chair`, `Ottoman_01`, `bar_chair_round_01`, `Rockingchair_01`, `painted_wooden_chair_01/02`, `WoodenChair_01`, `wooden_stool_01/02`, `ArmChair_01`, `GreenChair_01`, `gallinera_chair`, `metal_stool_*`): most are vintage, worn or ornate, `modern_arm_chair_01` / `dining_chair_02` already ship in the landing pack, and `mid_century_lounge_chair` is close to one famous design — so every model here is procedural (CC0 Poly Haven *textures* only), which also keeps one consistent look, scale and material slot layout.

## Models

| id | name | type (proposed) | W×D×H mm | tris | bytes | nodes |
|---|---|---|---|---|---|---|
| `armchair-boucle-round` | Кресло круглое букле | armchair | 832×834×744 | 51998 | 545972 | body, cushion_seat, plinth |
| `armchair-egg-swivel` | Кресло-кокон поворотное | armchair (swivel-chair) | 819×756×1068 | 51998 | 801292 | base, cushion_back, cushion_seat, shell |
| `armchair-lounge-oak` | Кресло лаунж на дубовом каркасе | armchair | 754×862×814 | 51998 | 977056 | cushion_back, cushion_seat, frame |
| `armchair-recliner` | Кресло-реклайнер | armchair (recliner) | 939×1042×1040 | 51998 | 899388 | body, cushion_back, cushion_seat, plinth |
| `armchair-rocking` | Кресло-качалка | armchair (rocking-chair) | 622×998×974 | 51998 | 861500 | cushion_back, cushion_seat, frame |
| `armchair-wingback` | Кресло с ушами (вингбэк) | armchair | 817×987×1056 | 51998 | 911084 | body, cushion_seat, legs |
| `chair-dining-upholstered` | Стул обеденный мягкий | chair | 480×616×904 | 51996 | 875800 | cushion_back, cushion_seat, frame |
| `chair-dining-wood` | Стул обеденный деревянный | chair | 440×477×805 | 6636 | 283172 | chair |
| `chair-kids` | Стульчик детский | chair (kids-chair) | 300×330×562 | 17963 | 616020 | legs, seat |
| `chair-office-task` | Офисное кресло | chair (office-chair) | 658×626×1067 | 51994 | 796624 | arms, back, base, cushion_seat |
| `chair-shell` | Стул пластиковый на деревянных ножках | chair | 462×526×809 | 51998 | 415568 | legs, shell |
| `pouf-beanbag` | Кресло-мешок | armchair (beanbag) | 938×952×646 | 20480 | 511740 | body |
| `pouf-ottoman-tufted` | Пуф-оттоманка прямоугольная | armchair (ottoman) | 917×517×464 | 52000 | 870660 | body, legs |
| `pouf-round-knit` | Пуф круглый вязаный | armchair (pouf) | 550×550×420 | 52000 | 345056 | pouf |
| `stool-bar-75` | Барный стул поворотный 75 см | chair (bar-stool) | 458×474×971 | 51998 | 878700 | base, seat |
| `stool-counter-65` | Полубарный стул 65 см | chair (bar-stool) | 438×439×874 | 50468 | 925628 | cushion_seat, frame |

All: front = +Z, pivot = bottom centre, meters. Main recolourable material `primary` (`extras.slot = "primary"`, neutral detail texture, colour from `baseColorFactor`): upholstery for soft pieces, the plastic shell / painted plywood / solid oak for hard chairs. Variants: 5–6 per model (`spec.json`).

## Techniques

- Wood frames are swept members (`sweep()`: rounded-rectangle or round sections along Catmull-Rom paths, parallel-transport frames, rounded/flat bevelled caps), grain UV along the member.
- Soft shells (boucle tub, wingback body, egg shell, bar-stool bucket) = union of primitives → voxel remesh → smooth → creases; button tufting with diamond creases (`tuft()`), welt piping on box cushions, sitting sag.
- Bean bag = pressure cloth simulation (sack + filling volume, an animated "sitter" collider presses the seat), corduroy panel seams.
- Knit pouf = procedural stockinette height field: geometric relief + baked normal/detail maps (cylindrical UVs, seam-fixed).
- Triangle budget enforced in Blender (collapse decimate of heavy meshes to ≤ 52k) before gltf-transform so the optimiser never has to simplify.

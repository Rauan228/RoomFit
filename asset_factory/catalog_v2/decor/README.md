# RoomFit catalog v2 — Декор (`decor`)

Plants, rugs, lighting, mirrors, curtains, TVs, wall art, pouf and a floor vase for the RoomFit planner.
Output: `assets/catalog-v2/decor/<asset_id>/{source.glb, spec.json, preview.png, top.png}` + `_sheet.jpg`.

```
python3 asset_factory/catalog_v2/decor/build.py [--only id,id] [--skip-fetch] [--skip-build] [--skip-render]
```

| file | role |
|---|---|
| `fetch.py` | downloads the CC0 Poly Haven models/scans used here (reuses `asset_factory/polyhaven_fetch.py`) into `.local/polyhaven` |
| `decor_blender.py` | all Blender builds (reuses helpers of `asset_factory/landing_build_v2.py`: scan materials, lathe/tube/rbox, thicken) + procedural leaf / rug / print textures (numpy) |
| `build.py` | orchestration: Blender build → `landing_optimize_v2.mjs` (WebP ≤ 1024, meshopt, budget loop ≤ 1.2 MB / ≤ 60k tris) → `render.py` → `spec.json` → `_sheet.jpg` |
| `render.py` | preview.png (3/4 front, warm studio, 1024 px, 64 spp + denoise) and top.png (ortho, transparent, image top = back) |

Intermediates: `.local/catalog-v2/decor/{raw,mid}` (raw = Blender export, mid = optimised without meshopt, used for renders).

## Conventions specific to this category

* Front = glTF +Z. Floor items: pivot = bottom centre of the bbox footprint.
* Wall items (`installation: "wall"`): pivot = bottom centre of the back face, back face on z = 0 of the glTF (touches the wall), `elevation_mm` = recommended height of the bottom edge (sconce 1500, round mirror 1150, art set 1200, TV 65" 900; curtains 0 — hem 10 mm above the floor is part of the model).
* Ceiling items (`installation: "ceiling"`, `pivot: "top_center"`): the ceiling attachment is at y = 0 and the model hangs below (all y ≤ 0); `elevation_mm` = 0 = distance from the ceiling. `dimensions.height_mm` = total drop.
* Lamps carry `light_mm` (bulb centre, glTF axes, mm, relative to the pivot) for a runtime point light; bulbs / opal glass are emissive materials.
* Leaves use alpha-MASK (cutoff 0.5), double-sided materials with procedural albedo + normal; everything else is opaque.
* `primary` (`extras.slot = "primary"`) = the recolourable part: planter / rug field / lamp shade or metal / mirror & art frame / curtain linen / TV body / pouf knit / vase ceramic. Variants recolour `primary` only.
* `type`: existing types where they exist (`plant`, `rug`, `lamp`); for new kinds `type_proposed` is set and `type` is the closest existing placement class: floor-standing → `shelf`, wall-mounted → `wall-shelf`, pouf → `chair`, floor vase → `plant`. Proposed: `mirror`, `tv`, `curtains`, `art`, `pouf`, `vase`.

## Research (Dec 2026)

What planners and retailers offer in decor / lighting (used for archetypes and standard sizes only — no branded designs, names or prints reproduced):

* **IKEA** — rugs are sold in a fixed size ladder: 80×150, 133×195/170×240, **160×230**, **200×300**, round Ø130–Ø200, runners **80×250** (flatweave), split into flatwoven / low pile / high pile (shaggy). Lighting groups: floor lamps (arc, tripod, uplighter), table lamps, pendants (single dome, multi-globe), wall lamps; mirrors: full-length 40–60 × 150–180, round Ø50–Ø80; curtains sold as a pair of panels 145×250/300 on rails/rods; frames/poster sets in 30×40 / 40×50 / 50×70 / 61×91.
* **Hoff / Zetta (RU)** — the same textile sizes (ковры 160×230, 200×300, дорожки 80×200/250), шторы 2×(150–200)×270 на ленте/люверсах, бра and floor lamps, напольные зеркала 50–80 × 160–180, вазы и искусственные растения — decor is a big part of the room-set imagery.
* **Planner 5D** — ~8.4k catalog items incl. decor, plants, lighting and TV stands (TV stands are called out as among the most popular items).
* **Homestyler** — 1M+ models; decor in room templates: woven rugs, ceramic vases, linen, green plants, wall lamps; tall corner plants (fiddle-leaf fig, olive).
* **Real dimensions used**: 55" TV ≈ 1231×708 mm panel, with stand ≈ 1231×780×240 mm; 65" ≈ 1446×830 mm, 25 mm panel + flat wall bracket; arc lamp ≈ 2.0 m high with 1.5 m reach; tripod lamp 1.5–1.6 m; table lamp 50–60 cm; dome pendant Ø40 cm; floor mirror 60×170; round mirror Ø80; floor vase 60–65 cm.

What competitors do badly (and what we do instead): rugs as flat textured boxes (ours: pile thickness, rounded/bound edges, fringe tassels, shaggy irregular edge); plants as low-poly blobs or heavy scans (ours: alpha-cut procedural leaves with veins + Poly Haven scan foliage, 3–17k tris); lamps without light data (ours: `light_mm` + emissive bulbs); curtains as flat planes (ours: wave-folded linen with thickness, rings, rod, exact mirror-symmetric pair).

## Model list (generated from spec.json)

| asset_id | name | W×D×H mm | type / proposed | installation | tris | GLB | variants |
|---|---|---|---|---|---|---|---|
| art-set-gallery | Набор постеров в рамах (3 шт.) | 1560×25×800 | wall-shelf / art | wall 1200 | 324 | 122 KB | 4 |
| curtains-linen-pair | Шторы льняные на карнизе (пара) | 3000×166×2652 | wall-shelf / curtains | wall 0 | 45816 | 368 KB | 6 |
| lamp-floor-arc | Торшер дуговой | 426×1828×1962 | lamp | floor | 3212 | 41 KB | 5 |
| lamp-floor-tripod | Торшер-тренога | 591×573×1565 | lamp | floor | 3388 | 136 KB | 5 |
| lamp-pendant-cluster | Подвесной светильник каскад | 380×375×1187 | lamp | ceiling | 12672 | 59 KB | 4 |
| lamp-pendant-dome | Подвесной светильник купол | 404×404×953 | lamp | ceiling | 6600 | 37 KB | 5 |
| lamp-table-ceramic | Лампа настольная керамическая | 384×384×570 | lamp | floor | 3624 | 138 KB | 5 |
| lamp-wall-sconce | Бра с опаловым шаром | 170×285×356 | lamp | wall 1500 | 2924 | 18 KB | 4 |
| mirror-floor-arch | Зеркало напольное арочное | 600×236×1690 | wall-shelf / mirror | floor | 676 | 70 KB | 4 |
| mirror-wall-round | Зеркало круглое настенное Ø80 | 800×28×800 | wall-shelf / mirror | wall 1150 | 2176 | 17 KB | 4 |
| plant-fiddle-leaf-floor | Фикус лировидный в бетонном кашпо | 733×744×1636 | plant | floor | 4466 | 283 KB | 4 |
| plant-hanging-pothos | Подвесное растение (сциндапсус) | 582×581×1581 | plant | ceiling | 5980 | 371 KB | 4 |
| plant-medium-stand | Растение среднее на подставке | 417×394×799 | plant | floor | 16958 | 503 KB | 5 |
| plant-monstera-floor | Монстера в напольном кашпо | 1484×1556×1438 | plant | floor | 4764 | 257 KB | 5 |
| plant-succulent-small | Суккулент в горшке | 171×187×215 | plant | floor | 5250 | 334 KB | 5 |
| pouf-knit-round | Пуф вязаный | 507×507×413 | chair / pouf | floor | 13120 | 136 KB | 6 |
| rug-berber-160x230 | Ковёр берберский 160×230 | 2449×1600×22 | rug | floor | 17314 | 259 KB | 4 |
| rug-jute-round-200 | Ковёр круглый джутовый Ø200 | 2000×2000×12 | rug | floor | 14560 | 516 KB | 4 |
| rug-runner-80x250 | Дорожка безворсовая 80×250 | 800×2604×6 | rug | floor | 11218 | 109 KB | 5 |
| rug-shaggy-160x230 | Ковёр шегги 160×230 | 2313×1611×50 | rug | floor | 22932 | 268 KB | 5 |
| rug-wool-200x300 | Ковёр шерстяной 200×300 | 3000×2000×13 | rug | floor | 16050 | 221 KB | 6 |
| tv-55-stand | Телевизор 55" на подставке | 1231×240×780 | shelf / tv | floor | 940 | 15 KB | 3 |
| tv-65-wall | Телевизор 65" настенный | 1446×84×830 | wall-shelf / tv | wall 900 | 752 | 12 KB | 3 |
| vase-floor-eucalyptus | Напольная ваза с ветками эвкалипта | 789×879×1399 | plant / vase | floor | 4176 | 101 KB | 5 |

Rug lengths include the fringe (berber 2300 + 2×75, runner 2500 + 2×50). Ceiling items: height = total drop from the ceiling.

## Known limitations

* Curtains are procedural wave folds (exactly mirror-symmetric, checked by `symmetry_check.mjs` in the build), not a cloth simulation — reads clean but slightly regular.
* TVs have 3 colour variants (black / silver / white) — more is not meaningful.
* Leaves are alpha-masked quads: the top.png silhouettes include the cut-outs; outlines for plan checks should use the bbox / a convex hull.

## Sources / licence

All CC0: Poly Haven scans (`rough_linen`, `knitted_fleece`, `poly_wool_herringbone`, `cotton_jersey`, `oak_veneer_01`, `marble_01`, `plaster_grey_04`, `concrete_floor_01`, `hessian_380` …) and models (`potted_plant_02`, `potted_plant_04` — foliage only, pots replaced). Leaf, rug, print and soil textures are generated procedurally in `decor_blender.py`.

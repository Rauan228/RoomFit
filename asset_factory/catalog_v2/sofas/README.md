# Catalog v2 — Диваны (`sofas`)

13 procedural, original sofa models for the RoomFit planner, built from Poly Haven CC0 fabric/leather/wood
scans and Blender geometry. Output: `assets/catalog-v2/sofas/<asset_id>/{source.glb, spec.json, preview.png, top.png}`
and the contact sheet `assets/catalog-v2/sofas/_sheet.jpg`.

## Rebuild

```bash
export PATH=/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin:$PATH   # optional, Node 20+ works too
python3 asset_factory/catalog_v2/sofas/build.py                     # everything (~10 min, 3 Blender in parallel)
python3 asset_factory/catalog_v2/sofas/build.py --only sofa-chesterfield --skip-fetch --qa
```

| file | role |
|---|---|
| `fetch.py` | downloads the CC0 scans to `.local/catalog-v2/sofas/polyhaven` (symlinks scans already in `.local/polyhaven`) |
| `sofas_blender.py` | Blender generator (run via `catalog_v2/run_blender.sh`); raw GLB + meta to `.local/catalog-v2/sofas/raw` |
| `build.py` | orchestration: fetch → Blender → `asset_factory/landing_optimize_v2.mjs` (WebP, meshopt, budget loop ≤ 1.2 MB / ≤ 60k tris) → `render.py` → `spec.json` → `_sheet.jpg` |
| `render.py` | `preview.png` (3/4 front, warm studio, 1024 px, 64 spp + denoise) and `top.png` (orthographic, transparent, 1024 px longest side, image top = back) |

`--qa` also writes front/back/side/low views to `.local/catalog-v2/sofas/qa/`.

### Geometry approach (what makes them read as soft furniture)

Reuses `asset_factory/landing_build_v2.py` (detail-albedo scan materials, box UVs, pillows, cloth sim) and adds:

* `soft_box` — rounded box on an adaptive grid (equal-angle rounding bands, so edges stay round after
  optimisation), crown/bulge per face, lived-in sag on seats, creases weighted toward the seams, welt **piping that
  follows the deformation**, and **diamond button tufting** (dimples + pleats between buttons + real buttons).
* `module()` — one sectional unit: deck, arms (round / slim / track with front welt / slope / chesterfield roll),
  **raked back frame** (front face leans with the cushions), back + side backs, loose seat and back cushions.
  Units are rotated/placed to build straight, L (left/right), U and modular layouts; modular sets have 8 mm gaps.
* `bend()` — curves a straight build around a vertical axis (curved boucle sofa).
* Cloth-simulated knit throw (corner sofas), lathe bolster, legs: tapered splayed wood, square block, wood cone with
  brass ferrule, turned bun foot, metal pin, bent-tube metal sled, recessed plinth.

### Conventions

glTF 2.0 binary, metres, +Y up, **front = +Z** (seat faces +Z), pivot = bottom centre of the bounding box.
Upholstery material is `primary` (`extras.slot = "primary"`, neutral detail albedo, colour in `baseColorFactor`,
so `material_variants[].color` recolours it). Other materials (legs, plinth, pillows, throw, bolster) keep their own
colours. Nodes: `frame`, `legs` | `plinth`, `cushion_seat_N`, `cushion_back_N`, `pillow_N`, `throw`, `bolster`.
Corner models: `spec.corner_side` = side of the chaise as seen standing in front of the sofa (left = −X), which is
how Russian retailers name «левый/правый угол».

## Market research (Dec 2026)

Sources: IKEA / Hoff / Divan.ru / Zetta catalogue structures, RU marketplaces (Ozon, Yandex Market, Onliner),
US/EU size guides (Wayfair, Raymour & Flanigan, Castlery), Planner 5D shop and Homestyler model library.

**What people buy / planners must offer**

* Straight sofas 2- and 3-seat dominate; RU retail sorts by **mechanism** first: еврокнижка (most common — Hoff's
  designer names книжка/клик-кляк, выкатные «пума»/«дельфин», «аккордеон»), so a sofa bed with a visible seat split
  and plinth is essential. Typical straight sofa-bed: 200–230 × 90–105 × 85–95 cm, sleeping area 140–160 × 190–200.
* **Corner sofas always come as left/right** (угол слева/справа, defined looking at the sofa); typical 240–290 ×
  150–200 cm. Only the section perpendicular to the corner transforms.
* **Modular** (модульные) and **U-shaped** (П-образные) are a growing category; marketplaces list them as sets of
  corner/armless/chaise/armed-end units (e.g. 230 × 200, 6-seat modular corner sets). Planner 5D's shop is full of
  "L-shaped modular sectional" listings; Homestyler groups by Living Room → Sofas / Loveseats.
* Compact sofas/loveseats 130–150 cm for studios and kitchens; daybeds/кушетки for hallways and bedrooms.
* Style niches with strong search demand: chesterfield (каретная стяжка), mid-century on tall tapered legs,
  curved boucle "cloud" sofas.

**Standard dimensions used** (seat height 42–46 cm, seat depth 50–65 cm, back height 78–90 cm, arm height 55–65 cm):

| archetype | width | depth | height |
|---|---|---|---|
| loveseat / compact | 130–150 | 80–90 | 78–85 |
| 2-seat | 160–190 | 85–95 | 80–90 |
| 3-seat | 200–240 | 88–100 | 80–90 |
| sofa bed (eurobook) | 200–230 | 95–105 | 88–95 |
| corner with chaise | 240–290 | 150–180 | 80–90 |
| U / modular | 300–380 | 180–220 | 75–90 |
| daybed | 180–200 | 75–85 | 70–85 |

Originality: archetypes only. No brand names, product shapes, prints or photo textures were copied; all textures
are Poly Haven CC0 material scans (plain weaves, velour, teddy, leather, veneers), recolourable.

## Model list

| asset_id | name | W×D×H mm (final GLB) | upholstery (scan) | legs / base |
|---|---|---|---|---|
| sofa-2-seat-classic | Диван двухместный, классический | 1733×925×867 | linen (`rough_linen`) | walnut blocks |
| sofa-3-seat-slim | Диван трёхместный, тонкие подлокотники | 2154×944×863 | woven melange (`jersey_melange`) | black metal sleds |
| sofa-3-seat-track | Диван трёхместный, широкие подлокотники | 2313×1006×882 | micro-velour (`scuba_suede`), welted | recessed plinth |
| sofa-loveseat-compact | Диванчик компактный (лавсит) | 1433×867×831 | corduroy (`ribbed_corduroy`) | walnut cones + brass ferrules |
| sofa-bed-eurobook | Диван-кровать «еврокнижка» | 2254×1004×927 | velour (`velour_velvet`) | plinth, split seat |
| sofa-corner-left | Диван угловой левый с оттоманкой | 2755×1686×886 | wool herringbone | oak blocks, knit throw |
| sofa-corner-right | Диван угловой правый с оттоманкой | 2757×1686×886 | wool herringbone | oak blocks, knit throw |
| sofa-u-modular | Диван П-образный модульный | 3701×2053×877 | jersey knit (`cotton_jersey`) | plinth, 6 modules |
| sofa-modular-chaise | Диван модульный с углом и оттоманкой | 3403×1914×866 | linen | black metal pins, 5 modules |
| sofa-chesterfield | Диван «честерфилд», кожа | 2226×944×781 | leather (`brown_leather`), tufted | turned bun feet |
| sofa-mid-century | Диван в стиле mid-century | 2013×883×865 | wool felt (`caban`), buttoned backs | tall splayed walnut legs |
| sofa-curved-boucle | Диван полукруглый, букле | 2802×1196×842 | teddy boucle (`curly_teddy_natural`) | hidden plinth |
| sofa-daybed | Кушетка (дейбед) | 2010×803×848 | velvet | oak apron + splayed legs, bolster |

Exact final dimensions, triangles and bytes are in each `spec.json` (dimensions = optimised GLB bounds).

## Not done / notes for integration

* No unfolded (sleeping) state for the sofa bed — one static mesh; `type_proposed: "sofa-bed"`.
* Daybed proposes `type_proposed: "daybed"` (closest existing `sofa`).
* Large sectionals hit the 60k-triangle cap and are simplified by the optimiser (meshopt, error-bounded);
  the U sofa ends up at ~23k triangles because its many identical soft modules simplify well.
* Scatter pillows/throws are part of the model (separate nodes `pillow_N` / `throw`), so they can be hidden at runtime.

# RoomFit catalog v2 — contract for category agents

Goal: a large catalog of high-quality, clean 3D furniture models for the RoomFit planner (2D plan + 3D view), better than competitors (Planner 5D, Homestyler, Roomle, IKEA Kreativ, Remplanner). Each category is built by one agent into its own folder; a later integration step (not yours) turns them into platform assets (per-material top views, contours, validation, catalog entries).

## Where you write (only here)

```
asset_factory/catalog_v2/<category>/            # your generator code + README.md (research notes, model list)
assets/catalog-v2/<category>/<asset_id>/
  source.glb        # final optimized model
  spec.json         # see schema below
  preview.png       # 3/4 front QA render, 1024 px, warm neutral studio
  top.png           # orthographic top view, transparent, 1024 px longest side (image top = back of model)
assets/catalog-v2/<category>/_sheet.jpg          # contact sheet of all previews with id + size
```

Categories (folder name → Russian catalog name): `sofas` Диваны · `beds` Кровати · `armchairs` Кресла (и стулья) · `tables` Столы · `storage` Шкафы · `kitchen` Кухня · `bathroom` Ванная · `decor` Декор.

Do NOT edit: platform/, landing/, packages/, api/, assets/furniture/, existing asset_factory/*.py (read and reuse them freely; copy helpers into your own module if you need changes), other categories' folders. Do NOT run git commands.

## Model conventions (must)

- glTF 2.0 binary. Meters. +Y up. **Front = +Z** (a sofa's seat faces +Z, a wardrobe's doors face +Z). Pivot = bottom centre of the footprint (wall-mounted items: bottom centre of the back face, `installation: "wall"` + `elevation_mm`).
- Real, standard market dimensions (research them). Dimensions in spec = actual GLB bounding box (±2 mm).
- PBR materials; textures ≤ 1024 px (WebP via EXT_texture_webp), CC0 sources only (Poly Haven textures/models via `asset_factory/polyhaven_fetch.py`, or procedural). The main recolorable material (upholstery / main wood / main body) is named `primary` with `extras.slot = "primary"` and a neutral texture (colour comes from `baseColorFactor`) so runtime variants can recolor it.
- Budget per model: GLB ≤ 1.2 MB, ≤ 60k triangles (simple items much less). Use the optimizer in `asset_factory/landing_optimize_v2.mjs` (Node 22: `export PATH=/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin:$PATH`) — keep named nodes that you want animatable (doors, drawers) with its keep-nodes mode.
- Named parts where meaningful: `door_*`, `drawer_*`, `cushion_*`, `wall_cabinets`, etc.
- Clean geometry: no z-fighting, no floating parts, no inverted normals, bevels on hard edges, soft furniture looks soft (cloth sim / sculpted cushions, seams/piping), wood has grain direction along the long side, metal is metal. Quality bar = `/tmp/claude-1000/rf/props-v2/_sheet.jpg` (current landing pack) — aim higher.

## spec.json

```json
{
  "asset_id": "sofa-3-seat-scandi",        // kebab-case, unique, category-prefixed meaningfully
  "name": "Диван трёхместный, скандинавский",
  "catalog_category": "Диваны",
  "type": "sofa",                           // existing types: sofa armchair chair bed table coffee desk wardrobe dresser nightstand shelf wall-shelf kitchen sink bath toilet fridge stove washer lamp plant rug; otherwise propose one in "type_proposed" and pick the closest existing in "type"
  "type_proposed": null,
  "dimensions": { "width_mm": 2140, "depth_mm": 930, "height_mm": 840 },
  "installation": "floor",                  // floor | wall | ceiling
  "elevation_mm": 0,
  "clearance_mm": 600,                      // recommended free space in front (for plan checks)
  "material_variants": [                    // 4–6, first = "original"; colours realistic for the item
    { "id": "original", "name": "Оригинальный", "color": "#c9bfae", "roughness": 0.85 },
    { "id": "graphite", "name": "Графит", "color": "#4a4c50", "roughness": 0.8 }
  ],
  "tags": ["трёхместный", "скандинавский"],
  "style": "scandinavian",
  "description_ru": "Короткое описание для каталога",
  "license": "CC0-1.0",
  "sources": ["polyhaven:fabric_pattern_07", "procedural"],
  "inspiration": "generic description of the market archetype (NO brand or product names)",
  "tris": 18420,
  "bytes": 512330,
  "nodes": ["cushion_seat_left", "..."]
}
```

## Research & originality

Study the category on competitor/retail sites (IKEA, Zetta, Hoff, Divan.ru, Planner 5D / Homestyler catalogs …) for **which archetypes, sizes and configurations people need** (e.g. corner sofas left/right, sofa beds, 160/180 beds, modular kitchen cabinets 40/60/80 cm). Use them for ideas and standard dimensions only: **do not reproduce a specific branded product's design, name, logo, fabric print or photo texture**. Designs must be generic/original. Write findings + the final model list with sizes into `asset_factory/catalog_v2/<category>/README.md`.

## Machine etiquette (shared PC: 16 threads, 15 GB RAM, one 8 GB GPU, 8 agents in parallel)

- Always launch Blender through `asset_factory/catalog_v2/run_blender.sh` (max 3 concurrent Blender, 4 threads each). Prefix `GPU=1` for Cycles/OPTIX renders. Keep renders cheap (≤ 64 samples + denoise, 1024 px).
- Cloth sims: modest resolution; bake once, apply, keep the result.
- Put caches/intermediates in `.local/catalog-v2/<category>/` (git-ignored).

## Done = 

Every model: source.glb + spec.json + preview.png + top.png; contact sheet; README; a re-runnable generator (`python3 asset_factory/catalog_v2/<category>/build.py [--only id]`). You visually checked every preview (open the images) and fixed anything boxy, wrongly oriented, floating, or cheap-looking.

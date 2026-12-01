# Landing 3D model pack

Web-optimised GLBs, top views and blueprint outlines for the landing scenes
("Чертёж оживает"). Everything here is generated — do not edit by hand.

## Regenerate (pack v2)

```bash
# needs: blender (5.x, on PATH), node >= 22 + npm, ImageMagick `magick`; internet for the first fetch
python3 asset_factory/landing_pack_v2.py --device OPTIX --qa-dir /tmp/props-v2     # everything
python3 asset_factory/landing_pack_v2.py --only sofa,rug --skip-fetch              # a subset (manifest entries are merged)
```

Pipeline (scripts in `asset_factory/`; v1 `landing_pack.py` / `landing_props.py` are kept and reused):

1. `polyhaven_fetch.py` downloads the CC0 Poly Haven models (glTF 1k) and PBR scans (diffuse / normal / roughness 1k)
   into `.local/polyhaven/` (git-ignored, md5-checked).
2. `landing_build_v2.py` (Blender) normalises the scans to the landing conventions and builds the rest procedurally
   (bevels, subdivided soft cushions with piping, cloth-simulated duvets / throws, scan materials) →
   `.local/landing-pack-v2/raw/<id>.glb` + `<id>.meta.json` (source, licence, variants, notes). Window, door,
   wall-art, phone, pendant and the armchair wire keep the `landing_props.py` geometry (scan materials swapped in).
3. `landing_optimize_v2.mjs` (gltf-transform 4): as v1, plus tiling UVs remapped to 0..1 with `KHR_texture_transform`
   (so UVs quantise), no UVs on untextured materials; WebP albedo ≤ 1024 px, other maps ≤ 512 px; meshopt.
   Models with animated named nodes are written with `--keep-nodes` (positions not quantised, so node
   translation/scale stay exactly as authored). Budget loop: smaller textures first, then meshopt simplification.
4. `landing_render.py` → `top/<id>.webp`, `outline/<id>.svg`, `outline_mm`; `landing_qa_render.py` → warm-studio
   3/4 front renders of the shipped geometry + `_sheet.jpg` contact sheet (in `--qa-dir`).

Primary (re-colourable) materials use a *detail* albedo (scan ÷ its mean colour), so `baseColorFactor` is the
colour and `material_variants[].color` multiplies a neutral texture (`original` = the model's own colour).

## Sources and licences

Everything is CC0-1.0: Poly Haven models / textures (https://polyhaven.com, CC0) and original procedural work.
`manifest.json → source` lists the Poly Haven ids + URLs for every model and the scans used by its materials.

| id | geometry source | scan textures | size | tris |
| --- | --- | --- | --- | --- |
| `sofa` | Blender (`landing_build_v2.py`) | curly_teddy_natural, poly_wool_herringbone, velour_velvet, walnut_veneer | 324 KB | 20952 |
| `sofa-corner` | Blender (`landing_build_v2.py`) | curly_teddy_natural, knitted_fleece, poly_wool_herringbone, velour_velvet, walnut_veneer | 595 KB | 59712 |
| `armchair` | [modern_arm_chair_01](https://polyhaven.com/a/modern_arm_chair_01) | — | 322 KB | 7130 |
| `armchair-velvet` | Blender (`landing_build_v2.py`) | velour_velvet, walnut_veneer | 232 KB | 15392 |
| `armchair-wire` | Blender (`landing_props.py` geometry) | — | 29 KB | 2660 |
| `coffee` | Blender (`landing_build_v2.py`) | walnut_veneer | 157 KB | 2424 |
| `table` | Blender (`landing_build_v2.py`) | oak_veneer_01 | 253 KB | 2204 |
| `chair` | [dining_chair_02](https://polyhaven.com/a/dining_chair_02) | — | 248 KB | 22013 |
| `bed-double` | Blender (`landing_build_v2.py`) | cotton_jersey, knitted_fleece, poly_wool_herringbone, rough_linen, velour_velvet, walnut_veneer | 579 KB | 70560 |
| `bed-kids` | Blender (`landing_build_v2.py`) | cotton_jersey, waffle_pique_cotton, white_oak_veneer | 352 KB | 35360 |
| `nightstand` | Blender (`landing_build_v2.py`) | walnut_veneer | 52 KB | 1988 |
| `wardrobe` | Blender (`landing_build_v2.py`) | oak_veneer_01 | 252 KB | 1836 |
| `dresser` | Blender (`landing_build_v2.py`) | walnut_veneer | 161 KB | 2868 |
| `desk` | Blender (`landing_build_v2.py`) | oak_veneer_01 | 253 KB | 2104 |
| `shelf` | Blender (`landing_build_v2.py`) | walnut_veneer | 109 KB | 10000 |
| `wall-shelf` | Blender (`landing_build_v2.py`) | walnut_veneer | 60 KB | 2924 |
| `lamp` | Blender (`landing_build_v2.py`) | marble_01 | 39 KB | 3140 |
| `plant` | [potted_plant_02](https://polyhaven.com/a/potted_plant_02) | — | 312 KB | 6873 |
| `plant-small` | [potted_plant_04](https://polyhaven.com/a/potted_plant_04) | — | 240 KB | 8929 |
| `rug` | Blender (`landing_build_v2.py`) | — | 221 KB | 5932 |
| `kitchen` | Blender (`landing_build_v2.py`) | marble_01, oak_veneer_01 | 208 KB | 5824 |
| `bath` | Blender (`landing_build_v2.py`) | — | 91 KB | 24444 |
| `washer` | Blender (`landing_build_v2.py`) | — | 21 KB | 2348 |
| `fridge` | Blender (`landing_build_v2.py`) | — | 10 KB | 1196 |
| `stove` | Blender (`landing_build_v2.py`) | — | 24 KB | 2984 |
| `sink` | Blender (`landing_build_v2.py`) | oak_veneer_01 | 79 KB | 2732 |
| `toilet` | Blender (`landing_build_v2.py`) | — | 43 KB | 10188 |
| `tape-measure` | [measuring_tape_01](https://polyhaven.com/a/measuring_tape_01) | — | 159 KB | 8100 |
| `phone` | Blender (`landing_props.py` geometry) | — | 62 KB | 5904 |
| `window` | Blender (`landing_props.py` geometry, Poly Haven scan materials) | marble_01, rough_linen | 303 KB | 27996 |
| `door` | Blender (`landing_props.py` geometry, Poly Haven scan materials) | oak_veneer_01 | 93 KB | 2984 |
| `wall-art` | Blender (`landing_props.py` geometry, Poly Haven scan materials) | oak_veneer_01 | 92 KB | 384 |
| `decor-set` | [ceramic_vase_01](https://polyhaven.com/a/ceramic_vase_01) | — | 229 KB | 12780 |
| `pendant-lamp` | Blender (`landing_props.py` geometry, Poly Haven scan materials) | — | 53 KB | 6408 |

## Loading (three.js)

```js
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder); // three/examples/jsm/libs/meshopt_decoder.module.js
```
EXT_texture_webp and KHR_mesh_quantization are handled by GLTFLoader. Materials with
`material.userData.slot === "primary"` take the variant colour/roughness from
`manifest.json → material_variants` (same rule as the platform).

## Budgets

≤ 600 KB per model, hero-scene set (rug, sofa, coffee, decor-set, armchair, plant, lamp, shelf, wall-art, window, door) ≤ 3.5 MB (hero models aim at ≤ 330 KB), whole folder ≤ 12 MB. `landing_pack_v2.py` fails if a model cannot be brought under 600 KB and warns on the set budgets.

## Conventions

Metres, +Y up, front = +Z, pivot = bottom centre, unless listed below.
`manifest.json` gives `width_mm/depth_mm/height_mm` (bounding box), `bounds_mm`
(min/max relative to the pivot, glTF axes), `outline_mm` (rings of `[x_mm, z_mm]`,
x right, z toward the front; same coordinates as the SVG `viewBox`), `bytes`, `tris`.

| id | pivot / placement | named nodes |
| --- | --- | --- |
| `tape-measure` | bottom centre of the **case** (Poly Haven scan); the slot is at the bottom front, facing +X | `case`, `tape` (origin at the slot x = 0.0385, y = 0.0045; 25 mm cupped blade 0…0.30 m along +X → animate `scale.x` 0…1, node scale is 1 in the file), `hook` (origin at the blade end, x = tape.x + 0.30) |
| `phone` | bottom centre, upright, screen faces +Z (71 × 147 × 8 mm, camera bump to ~10 mm) | `body`, `screen` (own mesh + material `screen`, UV 0…1 over the display, u → right, v → up; emissive default wallpaper — replace `emissiveMap`/`map`) |
| `window` | bottom centre of the 1.40 × 1.50 m opening; z = 0 on the wall centre plane (0.12 m wall), room side +Z; curtains reach the floor for a 0.85 m sill (y = −0.84) | `frame` (frame, sashes, glass `glass` = alpha blend), `sill`, `rod`, `curtain_left`, `curtain_right` (origin at the outer top corner: `scale.x` gathers toward the side, `scale.y` shortens) |
| `door` | bottom centre, 0.90 × 2.10 m incl. casings; z = 0 on the wall centre (0.12 m wall) | `frame`, `leaf` (origin on the hinge axis at the left/−X edge; `rotation.y` **negative** swings into the room/+Z, ~−1.6 rad fully open) |
| `wall-art` | bottom centre, back face at z = −0.015 (hang with z = wall face + 0.015) | `frame`, `print` (material `print`) |
| `decor-set` | bottom centre-ish of the group (books + vase, ~0.36 × 0.26 m) | `books`, `vase`, `branches` |
| `pendant-lamp` | **top centre = ceiling attachment**; hangs to y = −0.80 | `canopy`, `cable`, `shade`, `bulb` (emissive material `bulb_warm`) |
| `armchair-velvet` | soft lounge armchair (same family as `sofa`), emerald velvet (`primary`), walnut legs | joined single node |
| `armchair-wire` | same bounds as `armchair-velvet`, ≤ 3k tris | `wire` (triangles), `wire_lines` (glTF LINES of the quad edges → `THREE.LineSegments`; material `wire`, gold) |
| `lamp` | bottom centre of the **bounding box**; the arc puts the shade toward +Z | single node; `manifest.lamp.light_mm` = bulb position (mm, glTF axes, relative to the pivot) for a point light |
| `kitchen` | bottom centre; base run 2.4 × 0.62 × 0.9 m | node `wall_cabinets` (z 1.47–2.2 m, emissive LED strip `led_warm`) — hide it for low cut-away walls |
| `plant`, `plant-small` | bottom centre of the pot (Poly Haven scans, 1.0 m / 0.42 m) | joined single node |

"""Put catalog v2 models into the landing pack under the landing's existing model ids.

    .local/af-venv/bin/python asset_factory/catalog_v2/landing_swap.py

Reads the published platform assets (asset_factory/catalog_v2/published.json): the served GLB
(meshopt, bottom-centre pivot), the original-finish top view and the collision/visual footprint.
Writes landing/public/models/<id>.glb, top/<id>.webp, top/<id>-<variant>.webp, outline/<id>.svg and
updates manifest.json in place. Ids not listed in SWAP (tape measure, phone, window, door, wall art,
decor set, the velvet/wire armchair pair of the photo scene, pendant lamp) keep their landing models.
"""
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODELS = ROOT / "landing/public/models"
ASSETS = ROOT / "assets/furniture"

# landing id -> catalog v2 asset id (similar footprint: the landing stretches models to plan sizes)
SWAP = {
    "sofa": "sofa-3-seat-track",
    "sofa-corner": "sofa-corner-right",
    "armchair": "armchair-lounge-oak",
    "coffee": "coffee-table-rect-oak",
    "table": "table-dining-extendable-140",
    "chair": "chair-dining-upholstered",
    "bed-double": "bed-160-channel-tall",
    "bed-kids": "bed-kids-house-80",
    "nightstand": "nightstand-classic",
    "wardrobe": "wardrobe-sliding-180",
    "dresser": "dresser-6-drawer",
    "desk": "desk-120x60",
    "shelf": "bookcase-tall",
    "wall-shelf": "wall-shelf-2tier",
    "lamp": "lamp-floor-arc",
    "plant": "plant-fiddle-leaf-floor",
    "plant-small": "plant-succulent-small",
    "rug": "rug-wool-200x300",
    "kitchen": "kitchen-set-straight-240",
    "bath": "bath-freestanding-oval",
    "washer": "washer-front-60",
    "fridge": "fridge-bottom-60-203",
    "stove": "cooker-electric-60",
    "sink": "vanity-60-floor",
    "toilet": "toilet-floor-compact",
}


def outline_mm(meta):
    """Visual footprint rings (normalised, y = toward the front) -> mm around the pivot."""
    d = meta["dimensions"]
    return [
        [[round((p["x"] - 0.5) * d["width_mm"], 1), round((p["y"] - 0.5) * d["depth_mm"], 1)] for p in ring["outer"]]
        for ring in meta["footprints"]["visual"]
    ]


def outline_svg(landing_id, rings, w, d):
    paths = "".join('<path d="M' + " L".join(f"{x} {z}" for x, z in ring) + ' Z"/>' for ring in rings)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-w / 2} {-d / 2} {w} {d}" width="{w}" height="{d}" '
        f'data-id="{landing_id}" fill="none" stroke="#d4af7c" stroke-width="6">{paths}</svg>'
    )


def main():
    published = json.loads((HERE / "published.json").read_text(encoding="utf-8"))
    manifest_path = MODELS / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for landing_id, asset_id in SWAP.items():
        folder = ASSETS / published[asset_id]
        meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        d = meta["dimensions"]
        shutil.copy(folder / "3d/model.glb", MODELS / f"{landing_id}.glb")
        shutil.copy(folder / "2d/original/top_view_512.webp", MODELS / f"top/{landing_id}.webp")
        variants = []
        for v in meta["material_variants"]:
            top = f"top/{landing_id}-{v['id']}.webp"
            shutil.copy(folder / v["top_2d"], MODELS / top)
            variants.append({"id": v["id"], "name": v["name"], "color": v["color"], "roughness": v["roughness"], "top": f"/models/{top}"})
        rings = outline_mm(meta)
        (MODELS / f"outline/{landing_id}.svg").write_text(outline_svg(landing_id, rings, d["width_mm"], d["depth_mm"]), encoding="utf-8")
        entry = {
            "file": f"/models/{landing_id}.glb",
            "outline": f"/models/outline/{landing_id}.svg",
            "top": f"/models/top/{landing_id}.webp",
            "width_mm": round(d["width_mm"]),
            "depth_mm": round(d["depth_mm"]),
            "height_mm": round(d["height_mm"]),
            "bytes": (MODELS / f"{landing_id}.glb").stat().st_size,
            "tris": meta["triangles"],
            "bounds_mm": {"min": [-d["width_mm"] / 2, 0, -d["depth_mm"] / 2], "max": [d["width_mm"] / 2, d["height_mm"], d["depth_mm"] / 2]},
            "pivot": "bottom_center",
            "outline_mm": rings,
            "source": f"RoomFit catalog v2: {asset_id} ({meta['generation_version']})",
            "license": meta["license"],
            "nodes": meta.get("nodes", []),
            "notes": meta.get("description_ru", meta["name"]),
            "material_variants": variants,
        }
        if meta.get("light_mm"):
            entry["light_mm"] = meta["light_mm"]
        manifest[landing_id] = entry
        print(f"{landing_id:12} <- {asset_id}  {entry['bytes'] // 1024} KB")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

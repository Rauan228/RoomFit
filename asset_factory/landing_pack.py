"""Build the landing 3D asset pack (landing/public/models). Standard library only.

    python3 asset_factory/landing_pack.py [--only id,id] [--device OPTIX] [--preview-dir DIR]

Steps: Blender props (landing_props.py) -> gltf-transform web optimisation
(landing_optimize.mjs: WebP textures, meshopt, material extras kept) -> Blender top
views / outlines / review renders (landing_render.py) -> WebP + SVG + manifest.json
+ _preview.jpg. Needs `blender`, `node`/`npm` (Node >= 22) and ImageMagick `magick`
on PATH. Node packages are installed once into .local/landing-tools (git-ignored).
See landing/public/models/README.md.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTORY = ROOT / "asset_factory"
OUT = ROOT / "landing" / "public" / "models"
WORK = ROOT / ".local" / "landing-pack"
TOOLS = ROOT / ".local" / "landing-tools"
LIBRARY = ROOT / "platform" / "public" / "assets" / "furniture"
TOOL_DEPS = ["@gltf-transform/core@4.5.1", "@gltf-transform/extensions@4.5.1", "@gltf-transform/functions@4.5.1", "meshoptimizer@1.3.0", "sharp@0.35.6"]

FURNITURE = ["sofa", "sofa-corner", "armchair", "coffee", "table", "chair", "bed-double", "nightstand", "wardrobe", "dresser",
             "desk", "shelf", "lamp", "plant", "rug", "kitchen", "bath", "washer", "fridge", "stove", "sink", "toilet",
             "bed-kids", "wall-shelf"]
PROPS = ["tape-measure", "phone", "window", "door", "wall-art", "decor-set", "pendant-lamp", "armchair-velvet", "armchair-wire"]
LARGE = {"sofa", "sofa-corner", "bed-double", "bed-kids"}
PIVOT = {"pendant-lamp": "top_center", "tape-measure": "bottom_center_of_case", "window": "bottom_center_of_opening",
         "door": "bottom_center_wall_centre", "wall-art": "bottom_center"}
NOTES = {
    "tape-measure": "Blade along +X from node `tape` (origin at the case slot; scale.x 0..1 = 0..0.30 m). Move `hook` to x = tape.x + 0.30*scale.x. Pivot = bottom centre of the case.",
    "phone": "Upright, screen faces +Z. `screen` mesh/material `screen` has UV 0..1 over the display (u right, v up) and an emissive default wallpaper.",
    "window": "Opening 1.40 x 1.50 m, pivot = bottom centre of the opening, Z = 0 on the wall centre plane (wall 0.12 m), room side = +Z. Curtains reach the floor for a 0.85 m sill; `curtain_*` origins are at the outer top corner (scale.x gathers, scale.y shortens).",
    "door": "Overall 0.90 x 2.10 m incl. casings, Z = 0 on the wall centre (wall 0.12 m). `leaf` origin is on the hinge axis (left, -X); rotation.y < 0 swings the leaf into the room (+Z).",
    "wall-art": "Back face at z = -0.015 against the wall; print is a separate mesh/material `print`.",
    "pendant-lamp": "Pivot = ceiling attachment (top centre); geometry hangs to y = -0.80. `bulb` material is emissive.",
    "armchair-velvet": "Catalogue armchair geometry, deep emerald velvet upholstery (material `primary`, extras.slot = primary), dark walnut legs (material `walnut`), scatter cushion removed.",
    "armchair-wire": "Low-poly quad twin of the catalogue armchair (same bounds, <= 3k tris). `wire` = triangle mesh (depth/fill), `wire_lines` = glTF LINES of the quad edges only (THREE.LineSegments, no diagonals); both use material `wire` (gold, emissive).",
    "decor-set": "Three stacked books, ceramic vase with dry branches; for the coffee table.",
}


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def tools():
    TOOLS.mkdir(parents=True, exist_ok=True)
    if not (TOOLS / "node_modules" / "@gltf-transform" / "functions").exists():
        (TOOLS / "package.json").write_text('{"name":"landing-tools","private":true,"type":"module"}')
        run(["npm", "install", "--no-audit", "--no-fund", "--silent", *TOOL_DEPS], cwd=TOOLS)
    shutil.copy(FACTORY / "landing_optimize.mjs", TOOLS / "landing_optimize.mjs")


def optimize(src, dst, mid, extra):
    out = subprocess.run(["node", str(TOOLS / "landing_optimize.mjs"), str(src), str(dst), str(mid), *map(str, extra)], check=True, capture_output=True, text=True)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else FURNITURE + PROPS
    device = args[args.index("--device") + 1] if "--device" in args else os.environ.get("ROOMFIT_CYCLES_DEVICE", "CPU")
    preview_dir = Path(args[args.index("--preview-dir") + 1]) if "--preview-dir" in args else WORK / "props-preview"
    library = json.loads((LIBRARY / "manifest.json").read_text(encoding="utf-8"))
    for d in (WORK / "raw", WORK / "mid", WORK / "png", preview_dir, OUT / "top", OUT / "outline"):
        d.mkdir(parents=True, exist_ok=True)
    tools()
    armchair_src = LIBRARY / library["armchair"]["base_url"].strip("/").split("assets/furniture/", 1)[1] / "3d" / "model.glb"
    props = [p for p in only if p in PROPS]
    if props:
        run(["blender", "-b", "--python-exit-code", "1", "-P", FACTORY / "landing_props.py", "--", WORK / "raw", "--only", ",".join(props), "--armchair", armchair_src])

    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    stats, jobs = {}, []
    for asset_id in only:
        if asset_id in FURNITURE:
            entry = library[asset_id]
            src = LIBRARY / entry["base_url"].strip("/").split("assets/furniture/", 1)[1] / "3d" / "model.glb"
            budget = (350 if asset_id in LARGE else 250) * 1024
            extra = ["--join"]
        else:
            src = WORK / "raw" / f"{asset_id}.glb"
            budget = 250 * 1024
            extra = ["--join"] if asset_id in ("armchair-velvet", "armchair-wire") else []
            if asset_id == "armchair-wire":
                extra += ["--add-lines", WORK / "raw" / "armchair-wire.lines.json"]
            if asset_id == "tape-measure":
                extra += ["--albedo", "2048"]
        dst, mid = OUT / f"{asset_id}.glb", WORK / "mid" / f"{asset_id}.glb"
        info = optimize(src, dst, mid, extra)
        cap = info["tris"]
        while dst.stat().st_size > budget and cap > 2000:
            cap = int(cap * .75)
            info = optimize(src, dst, mid, extra + ["--max-tris", cap])
        if dst.stat().st_size > budget:
            raise SystemExit(f"{asset_id}: {dst.stat().st_size} bytes exceeds the {budget} byte budget")
        if asset_id == "armchair-wire" and info["tris"] > 3000:
            raise SystemExit("armchair-wire exceeds 3k triangles")
        stats[asset_id] = info
        print(f"{asset_id}: {dst.stat().st_size} bytes, {info['tris']} tris", flush=True)
        jobs.append({"id": asset_id, "glb": str(mid), "top_png": str(WORK / "png" / f"{asset_id}_top.png"), "outline_json": str(WORK / "png" / f"{asset_id}_outline.json"),
                     "iso_png": str(WORK / "png" / f"{asset_id}_iso.png"), "wire": asset_id == "armchair-wire",
                     **({"preview_dir": str(preview_dir)} if asset_id in PROPS else {})})
    (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
    run(["blender", "-b", "--python-exit-code", "1", "-P", FACTORY / "landing_render.py", "--", WORK / "jobs.json"], env={**os.environ, "ROOMFIT_CYCLES_DEVICE": device})

    for job in jobs:
        asset_id = job["id"]
        info, geo = stats[asset_id], json.loads(Path(job["outline_json"]).read_text())
        run(["magick", job["top_png"], "-resize", "256x256", "-define", "webp:alpha-quality=90", "-quality", "86", OUT / "top" / f"{asset_id}.webp"])
        lo, hi = info["min"], info["max"]
        mm = lambda v: round(v * 1000, 1)
        x0, z0, w, d = mm(lo[0]), mm(lo[2]), mm(hi[0] - lo[0]), mm(hi[2] - lo[2])
        paths = " ".join("M" + " L".join(f"{x:g} {z:g}" for x, z in ring) + " Z" for ring in geo["rings_mm"])
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:g} {z0:g} {w:g} {d:g}" width="{w:g}" height="{d:g}" data-id="{asset_id}">'
               f'<path d="{paths}" fill="none" stroke="#d4af7c" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>\n')
        (OUT / "outline" / f"{asset_id}.svg").write_text(svg)
        item = {
            "file": f"/models/{asset_id}.glb", "outline": f"/models/outline/{asset_id}.svg", "top": f"/models/top/{asset_id}.webp",
            "width_mm": round(w), "depth_mm": round(d), "height_mm": round(mm(hi[1] - lo[1])),
            "bytes": (OUT / f"{asset_id}.glb").stat().st_size, "tris": int(info["tris"]),
            "bounds_mm": {"min": [mm(v) for v in lo], "max": [mm(v) for v in hi]},
            "pivot": PIVOT.get(asset_id, "bottom_center"),
            "outline_mm": geo["rings_mm"],
        }
        if asset_id in FURNITURE:
            entry = library[asset_id]
            item["source"] = {"asset_id": asset_id, "base_url": entry["base_url"], "license": entry.get("license", "CC0-1.0")}
            item["material_variants"] = [{k: v[k] for k in ("id", "name", "color", "roughness")} for v in entry["material_variants"]]
        else:
            item["nodes"] = [n for n in info["nodes"] if n != asset_id]
            item["materials"] = [m["name"] for m in info["materials"]]
            item["notes"] = NOTES.get(asset_id, "")
            item["source"] = {"generator": "asset_factory/landing_props.py", "license": "CC0-1.0"}
            if asset_id == "armchair-velvet":
                item["material_variants"] = [{"id": "emerald", "name": "Изумрудный бархат", "color": "#1f3d28", "roughness": .8}] + \
                    [{k: v[k] for k in ("id", "name", "color", "roughness")} for v in library["armchair"]["material_variants"]]
        manifest[asset_id] = item
        if job.get("preview_dir"):
            p = Path(job["preview_dir"])
            run(["magick", "montage", *[p / f"{asset_id}_{k}.png" for k in "abcd"], "-tile", "2x2", "-geometry", "+6+6", "-background", "#2a2928", p / f"{asset_id}.png"])
            for k in "abcd":
                (p / f"{asset_id}_{k}.png").unlink()
    order = [k for k in FURNITURE + PROPS if k in manifest]
    manifest = {k: manifest[k] for k in order}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    isos = [WORK / "png" / f"{k}_iso.png" for k in order if (WORK / "png" / f"{k}_iso.png").exists()]
    labelled = []
    for k, png in zip([k for k in order if (WORK / "png" / f"{k}_iso.png").exists()], isos):
        labelled += ["-label", f"{k}  {manifest[k]['bytes'] // 1024} KB", str(png)]
    run(["magick", "montage", "-background", "#151717", "-font", "DejaVu-Sans", "-fill", "#d4af7c", "-pointsize", "13", *labelled, "-tile", "8x", "-geometry", "200x200+6+6", "-quality", "82", OUT / "_preview.jpg"])
    total = sum(v["bytes"] for v in manifest.values())
    print(f"LANDING_PACK models={len(manifest)} total_bytes={total}")


if __name__ == "__main__":
    main()

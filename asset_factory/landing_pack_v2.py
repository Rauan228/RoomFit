"""Build the landing 3D asset pack v2 (landing/public/models). Standard library only.

    python3 asset_factory/landing_pack_v2.py [--only id,id] [--device OPTIX] [--qa-dir DIR] [--skip-fetch] [--skip-build]

1. polyhaven_fetch.py   CC0 Poly Haven models + PBR scans -> .local/polyhaven (git-ignored)
2. landing_build_v2.py  Blender: scans normalised to the landing conventions + detailed
                        procedural builds with scan materials -> .local/landing-pack-v2/raw
3. landing_optimize.mjs gltf-transform: WebP (albedo <= 1024, other maps <= 512), meshopt,
                        material extras (`slot: "primary"`) kept; budget loop per model
4. landing_render.py    top view (WebP), footprint outline (SVG + outline_mm)
5. landing_qa_render.py warm-studio 3/4 front renders of the shipped geometry -> --qa-dir
                        (+ _sheet.jpg contact sheet)
Writes landing/public/models/<id>.glb, top/<id>.webp, outline/<id>.svg, manifest.json,
_preview.jpg. Budgets: <= 600 KB per model, hero set <= 3.5 MB, folder <= 12 MB.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTORY = ROOT / "asset_factory"
sys.path.insert(0, str(FACTORY))
import landing_pack as V1  # noqa: E402  (tools() / optimize() / paths)

OUT = V1.OUT
WORK = ROOT / ".local" / "landing-pack-v2"
IDS = ["sofa", "sofa-corner", "armchair", "armchair-velvet", "armchair-wire", "coffee", "table", "chair", "bed-double", "bed-kids",
       "nightstand", "wardrobe", "dresser", "desk", "shelf", "wall-shelf", "lamp", "plant", "plant-small", "rug", "kitchen", "bath",
       "washer", "fridge", "stove", "sink", "toilet", "tape-measure", "phone", "window", "door", "wall-art", "decor-set", "pendant-lamp"]
HERO = ["rug", "sofa", "coffee", "decor-set", "armchair", "plant", "lamp", "shelf", "wall-art", "window", "door"]
NAMED = {"tape-measure", "phone", "window", "door", "wall-art", "decor-set", "pendant-lamp", "kitchen", "armchair-wire"}
BUDGET = 600 * 1024
HERO_BUDGET = int(3.5 * 1024 * 1024)
TOTAL_BUDGET = 12 * 1024 * 1024
PIVOT = dict(V1.PIVOT)
PIVOT.update({"lamp": "bottom_center_bbox"})
# texture sizes (albedo, other maps) tried in order, each with a geometry cap loop
TEX_STEPS = [(1024, 512), (1024, 256), (512, 256)]
TARGET = {k: 330 * 1024 for k in HERO}


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:260], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def fit(asset_id, src, dst, mid, extra):
    """Texture steps first at full geometry, then a geometry cap loop at the smallest textures."""
    budget = min(BUDGET, TARGET.get(asset_id, BUDGET))
    for albedo, detail in TEX_STEPS:
        ex = extra + ["--albedo", 2048 if asset_id == "tape-measure" else albedo, "--detail", detail]
        info = optimize(src, dst, mid, ex)
        if dst.stat().st_size <= budget:
            return info
    cap = info["tris"]
    while dst.stat().st_size > budget and cap > 6000:
        cap = int(cap * .8)
        info = optimize(src, dst, mid, ex + ["--max-tris", cap, "--max-drift", .008])
    if dst.stat().st_size > BUDGET:
        raise SystemExit(f"{asset_id}: {dst.stat().st_size} bytes exceeds the {BUDGET} byte budget")
    return info


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else IDS
    device = args[args.index("--device") + 1] if "--device" in args else os.environ.get("ROOMFIT_CYCLES_DEVICE", "CPU")
    qa_dir = Path(args[args.index("--qa-dir") + 1]) if "--qa-dir" in args else WORK / "qa"
    for d in (WORK / "raw", WORK / "mid", WORK / "png", qa_dir, OUT / "top", OUT / "outline"):
        d.mkdir(parents=True, exist_ok=True)
    if "--skip-fetch" not in args:
        run([sys.executable, FACTORY / "polyhaven_fetch.py"])
    V1.tools()
    shutil.copy(FACTORY / "landing_optimize_v2.mjs", V1.TOOLS / "landing_optimize_v2.mjs")
    if "--skip-build" not in args:
        build = [i for i in only if i != "armchair-wire"]
        if "armchair-wire" in only:
            build.append("armchair-wire")   # refitted to armchair-velvet -> last
        run(["blender", "-b", "--python-exit-code", "1", "-P", FACTORY / "landing_build_v2.py", "--", WORK / "raw", "--only", ",".join(build)])

    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    stats, jobs = {}, []
    for asset_id in only:
        src = WORK / "raw" / f"{asset_id}.glb"
        dst, mid = OUT / f"{asset_id}.glb", WORK / "mid" / f"{asset_id}.glb"
        extra = ["--keep-nodes"] if asset_id in NAMED else ["--join"]
        if asset_id == "armchair-wire":
            extra = ["--join", "--add-lines", WORK / "raw" / "armchair-wire.lines.json"]
        info = fit(asset_id, src, dst, mid, extra)
        stats[asset_id] = info
        print(f"{asset_id}: {dst.stat().st_size} bytes, {info['tris']} tris", flush=True)
        jobs.append({"id": asset_id, "glb": str(mid), "top_png": str(WORK / "png" / f"{asset_id}_top.png"),
                     "outline_json": str(WORK / "png" / f"{asset_id}_outline.json"), "iso_png": str(WORK / "png" / f"{asset_id}_iso.png"),
                     "wire": asset_id == "armchair-wire"})
    (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
    env = {**os.environ, "ROOMFIT_CYCLES_DEVICE": device}
    run(["blender", "-b", "--python-exit-code", "1", "-P", FACTORY / "landing_render.py", "--", WORK / "jobs.json"], env=env)
    run(["blender", "-b", "--python-exit-code", "1", "-P", FACTORY / "landing_qa_render.py", "--", qa_dir, "--res", 512,
         *[WORK / "mid" / f"{i}.glb" for i in only]], env=env)

    for job in jobs:
        asset_id = job["id"]
        info, geo = stats[asset_id], json.loads(Path(job["outline_json"]).read_text())
        meta = json.loads((WORK / "raw" / f"{asset_id}.meta.json").read_text())
        run(["magick", job["top_png"], "-resize", "256x256", "-define", "webp:alpha-quality=90", "-quality", "86", OUT / "top" / f"{asset_id}.webp"])
        lo, hi = info["min"], info["max"]
        mm = lambda v: round(v * 1000, 1)
        x0, z0, w, d = mm(lo[0]), mm(lo[2]), mm(hi[0] - lo[0]), mm(hi[2] - lo[2])
        paths = " ".join("M" + " L".join(f"{x:g} {z:g}" for x, z in ring) + " Z" for ring in geo["rings_mm"])
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:g} {z0:g} {w:g} {d:g}" width="{w:g}" height="{d:g}" data-id="{asset_id}">'
               f'<path d="{paths}" fill="none" stroke="#d4af7c" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>\n')
        (OUT / "outline" / f"{asset_id}.svg").write_text(svg)
        src = meta.get("source", {})
        item = {
            "file": f"/models/{asset_id}.glb", "outline": f"/models/outline/{asset_id}.svg", "top": f"/models/top/{asset_id}.webp",
            "width_mm": round(w), "depth_mm": round(d), "height_mm": round(mm(hi[1] - lo[1])),
            "bytes": dst_size(asset_id), "tris": int(info["tris"]),
            "bounds_mm": {"min": [mm(v) for v in lo], "max": [mm(v) for v in hi]},
            "pivot": PIVOT.get(asset_id, "bottom_center"),
            "outline_mm": geo["rings_mm"],
            "source": src,
            "license": src.get("license", "CC0-1.0"),
            "nodes": [n for n in info["nodes"] if n != asset_id],
            "materials": [m["name"] for m in info["materials"]],
            "notes": meta.get("notes", V1.NOTES.get(asset_id, "")),
        }
        if meta.get("variants"):
            item["material_variants"] = meta["variants"]
        if meta.get("light_mm"):
            item["light_mm"] = meta["light_mm"]
        manifest[asset_id] = item
    order = [k for k in IDS if k in manifest]
    manifest = {k: manifest[k] for k in order}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    labelled = []
    for k in order:
        png = WORK / "png" / f"{k}_iso.png"
        if png.exists():
            labelled += ["-label", f"{k}  {manifest[k]['bytes'] // 1024} KB", str(png)]
    run(["magick", "montage", "-background", "#151717", "-font", "DejaVu-Sans", "-fill", "#d4af7c", "-pointsize", "13", *labelled, "-tile", "8x", "-geometry", "200x200+6+6", "-quality", "82", OUT / "_preview.jpg"])
    qa = []
    for k in order:
        png = qa_dir / f"{k}.png"
        if png.exists():
            qa += ["-label", f"{k}  {manifest[k]['bytes'] // 1024} KB  {manifest[k]['tris']} tris", str(png)]
    run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "14", *qa, "-tile", "6x", "-geometry", "300x300+6+6", "-quality", "85", qa_dir / "_sheet.jpg"])

    total = sum(v["bytes"] for v in manifest.values())
    hero = sum(manifest[k]["bytes"] for k in HERO if k in manifest)
    folder = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"LANDING_PACK_V2 models={len(manifest)} glb_bytes={total} hero_bytes={hero} folder_bytes={folder}")
    if hero > HERO_BUDGET:
        print(f"WARNING hero set {hero} > {HERO_BUDGET}")
    if folder > TOTAL_BUDGET:
        print(f"WARNING folder {folder} > {TOTAL_BUDGET}")


def optimize(src, dst, mid, extra):
    out = subprocess.run(["node", str(V1.TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), *map(str, extra)], check=True, capture_output=True, text=True)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def dst_size(asset_id):
    return (OUT / f"{asset_id}.glb").stat().st_size


if __name__ == "__main__":
    main()

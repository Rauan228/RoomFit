"""Build the RoomFit catalog v2 KITCHEN category. Standard library only.

    python3 asset_factory/catalog_v2/kitchen/build.py [--only id,id] [--skip-build] [--skip-render]

1. gen_kitchen.py (Blender via catalog_v2/run_blender.sh) -> .local/catalog-v2/kitchen/raw/<id>.glb
2. landing_optimize_v2.mjs --keep-nodes (WebP <= 1024, meshopt; doors / drawers / wall_cabinets stay
   separate nodes) -> assets/catalog-v2/kitchen/<id>/source.glb (+ mid .glb without meshopt)
3. render_kitchen.py (GPU=1 run_blender.sh) -> preview.png (3/4 front) + top.png (ortho, transparent)
4. spec.json (dimensions = optimised GLB bounds) and assets/catalog-v2/kitchen/_sheet.jpg
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import catalog as CAT  # noqa: E402

RUN = ROOT / "asset_factory" / "catalog_v2" / "run_blender.sh"
WORK = ROOT / ".local" / "catalog-v2" / "kitchen"
OUT = ROOT / "assets" / "catalog-v2" / "kitchen"
TOOLS = WORK / "tools"
NODE_BIN = Path("/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin")
MAX_BYTES = int(1.2 * 1024 * 1024)
MAX_TRIS = 60000


def run(cmd, env=None, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, env=env, **kw)


def tools():
    TOOLS.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "asset_factory" / "landing_optimize_v2.mjs", TOOLS / "landing_optimize_v2.mjs")
    nm = TOOLS / "node_modules"
    if not nm.exists():
        nm.symlink_to(ROOT / ".local" / "landing-tools" / "node_modules")


def optimize(src, dst, mid, extra):
    env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ['PATH']}"}
    out = subprocess.run(["node", str(TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), *map(str, extra)],
                         check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(src, dst, mid):
    for albedo, detail in ((1024, 512), (1024, 256), (512, 256)):
        info = optimize(src, dst, mid, ["--keep-nodes", "--albedo", albedo, "--detail", detail])
        if dst.stat().st_size <= MAX_BYTES and info["tris"] <= MAX_TRIS:
            return info
    raise SystemExit(f"{src.stem}: over budget ({dst.stat().st_size} bytes, {info['tris']} tris)")


def walls_for(asset_id, spec):
    if asset_id == "kitchen-set-l-270x210":
        return ["back", "left"]
    if spec["installation"] == "wall" or asset_id.startswith("kitchen-set"):
        return ["back"]
    return []


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(CAT.MODELS)
    for d in (WORK / "raw", WORK / "mid"):
        d.mkdir(parents=True, exist_ok=True)
    tools()
    if "--skip-build" not in args:
        run([RUN, "-b", "-P", HERE / "gen_kitchen.py", "--", WORK / "raw", "--only", ",".join(only)])
    jobs, infos = [], {}
    only = [i for i in only if (WORK / "raw" / f"{i}.meta.json").exists()]
    for asset_id in only:
        spec = CAT.MODELS[asset_id]
        d = OUT / asset_id
        d.mkdir(parents=True, exist_ok=True)
        info = fit(WORK / "raw" / f"{asset_id}.glb", d / "source.glb", WORK / "mid" / f"{asset_id}.glb")
        infos[asset_id] = info
        print(f"{asset_id}: {(d / 'source.glb').stat().st_size} bytes, {info['tris']} tris", flush=True)
        view = (1.0, -2.3, 1.0)
        if asset_id == "kitchen-set-l-270x210":
            view = (1.6, -2.0, 1.15)
        elif asset_id == "kitchen-island-180":
            view = (1.0, -2.1, 1.25)
        elif spec["installation"] == "wall":
            view = (1.0, -2.3, .55)
        jobs.append({"id": asset_id, "glb": str(WORK / "mid" / f"{asset_id}.glb"), "preview": str(d / "preview.png"), "top": str(d / "top.png"),
                     "walls": walls_for(asset_id, spec), "elevation": spec["elevation_mm"] / 1000, "view": view})
    if "--skip-render" not in args:
        (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
        run([RUN, "-b", "-P", HERE / "render_kitchen.py", "--", WORK / "jobs.json"], env={**os.environ, "GPU": "1"})
    for asset_id in only:
        spec, info = CAT.MODELS[asset_id], infos[asset_id]
        d = OUT / asset_id
        meta = json.loads((WORK / "raw" / f"{asset_id}.meta.json").read_text())
        lo, hi = info["min"], info["max"]
        mm = lambda v: round(v * 1000)
        nodes = [n for n in info["nodes"] if n not in (asset_id, "body")]
        out = {
            "asset_id": asset_id, "name": spec["name"], "catalog_category": "Кухня", "type": spec["type"], "type_proposed": spec["type_proposed"],
            "dimensions": {"width_mm": mm(hi[0] - lo[0]), "depth_mm": mm(hi[2] - lo[2]), "height_mm": mm(hi[1] - lo[1])},
            "installation": spec["installation"], "elevation_mm": spec["elevation_mm"], "clearance_mm": spec["clearance_mm"],
            "material_variants": spec["material_variants"], "tags": spec["tags"], "style": spec["style"],
            "description_ru": spec["description_ru"], "license": "CC0-1.0",
            "sources": [f"polyhaven:{t}" for t in meta["textures"]] + ["procedural"],
            "inspiration": spec["inspiration"], "tris": int(info["tris"]), "bytes": (d / "source.glb").stat().st_size,
            "nodes": sorted(nodes),
        }
        (d / "spec.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sheet()


def sheet():
    items = []
    for asset_id in CAT.MODELS:
        d = OUT / asset_id
        if (d / "preview.png").exists() and (d / "spec.json").exists():
            s = json.loads((d / "spec.json").read_text())
            dm = s["dimensions"]
            items += ["-label", f"{asset_id}\n{dm['width_mm']}×{dm['depth_mm']}×{dm['height_mm']} mm  {s['bytes'] // 1024} KB  {s['tris']} tris", str(d / "preview.png")]
    run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "13", *items,
         "-tile", "6x", "-geometry", "320x320+6+6", "-quality", "86", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    if "--sheet" in sys.argv:
        sheet()
    else:
        main()

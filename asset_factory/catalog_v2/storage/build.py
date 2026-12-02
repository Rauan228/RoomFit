"""Build the storage category of the RoomFit catalog v2 (standard library only).

    python3 asset_factory/catalog_v2/storage/build.py [--only id,id] [--skip-build] [--skip-render] [--views front,side]

1. gen.py (Blender, via run_blender.sh)  procedural models -> .local/catalog-v2/storage/raw/<id>.glb
2. landing_optimize_v2.mjs                WebP textures, meshopt, named door_/drawer_ nodes kept (--keep-nodes)
3. render.py (Blender, GPU)                preview.png (3/4 front) + top.png (transparent ortho)
4. spec.json per model + _sheet.jpg contact sheet
Outputs: assets/catalog-v2/storage/<id>/{source.glb,spec.json,preview.png,top.png}
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FACTORY = ROOT / "asset_factory"
WORK = ROOT / ".local" / "catalog-v2" / "storage"
OUT = ROOT / "assets" / "catalog-v2" / "storage"
TOOLS = ROOT / ".local" / "landing-tools"
NODE_BIN = "/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin"
sys.path.insert(0, str(HERE))
from models import MODELS, CATEGORY  # noqa: E402

BUDGET = 1_200_000
MAX_TRIS = 60_000


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def blender(script, *args, gpu=False):
    env = dict(os.environ)
    if gpu:
        env["GPU"] = "1"
    run([FACTORY / "catalog_v2" / "run_blender.sh", "-b", "-P", script, "--", *args], env=env)


def optimize(src, dst, mid, extra=()):
    env = dict(os.environ, PATH=NODE_BIN + os.pathsep + os.environ.get("PATH", ""))
    shutil.copy(FACTORY / "landing_optimize_v2.mjs", TOOLS / "landing_optimize_v2.mjs")
    out = subprocess.run(["node", str(TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), "--keep-nodes",
                          "--albedo", "1024", "--detail", "512", *map(str, extra)], check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(src, dst, mid):
    info = None
    for albedo, detail in ((1024, 512), (1024, 256), (512, 256)):
        info = optimize(src, dst, mid, ["--albedo", albedo, "--detail", detail])
        if dst.stat().st_size <= BUDGET and info["tris"] <= MAX_TRIS:
            return info
    cap = min(info["tris"], MAX_TRIS)
    while dst.stat().st_size > BUDGET or info["tris"] > MAX_TRIS:
        cap = int(cap * .85)
        info = optimize(src, dst, mid, ["--albedo", 512, "--detail", 256, "--max-tris", cap, "--max-drift", .004])
    return info


def spec_for(asset_id, info, meta):
    m = MODELS[asset_id]
    lo, hi = info["min"], info["max"]
    mm = lambda v: int(round(v * 1000))  # noqa: E731
    variants = [dict(v) for v in m["variants"]]
    variants[0]["color"] = meta["orig_color"]
    sources = [f"polyhaven:{t}" for t in meta["textures"]] + ["procedural"]
    return {
        "asset_id": asset_id,
        "name": m["name"],
        "catalog_category": CATEGORY,
        "type": m["type"],
        "type_proposed": m.get("type_proposed"),
        "dimensions": {"width_mm": mm(hi[0] - lo[0]), "depth_mm": mm(hi[2] - lo[2]), "height_mm": mm(hi[1] - lo[1])},
        "installation": m.get("installation", "floor"),
        "elevation_mm": m.get("elevation_mm", 0),
        "clearance_mm": m["clearance_mm"],
        "material_variants": variants,
        "tags": m["tags"],
        "style": m["style"],
        "description_ru": m["description_ru"],
        "license": "CC0-1.0",
        "sources": sources,
        "inspiration": m["inspiration"],
        "tris": int(info["tris"]),
        "bytes": (OUT / asset_id / "source.glb").stat().st_size,
        "nodes": [n for n in info["nodes"] if n.startswith(("door_", "drawer_"))],
        "materials": [x["name"] for x in info["materials"]],
        "generator": "asset_factory/catalog_v2/storage/build.py",
    }


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(MODELS)
    views = args[args.index("--views") + 1].split(",") if "--views" in args else ["front"]
    for d in (WORK / "raw", WORK / "mid", OUT):
        d.mkdir(parents=True, exist_ok=True)
    if "--skip-build" not in args:
        blender(HERE / "gen.py", WORK / "raw", "--only", ",".join(only))
    jobs, infos = [], {}
    for asset_id in only:
        d = OUT / asset_id
        d.mkdir(parents=True, exist_ok=True)
        info = fit(WORK / "raw" / f"{asset_id}.glb", d / "source.glb", WORK / "mid" / f"{asset_id}.glb")
        infos[asset_id] = info
        print(f"{asset_id}: {(d / 'source.glb').stat().st_size} B, {info['tris']} tris", flush=True)
        jobs.append({"id": asset_id, "glb": str(WORK / "mid" / f"{asset_id}.glb"), "preview": str(d / "preview.png"), "top": str(d / "top.png"),
                     "wall": MODELS[asset_id].get("installation") == "wall", "views": views})
        if "--open" in args:   # QA: doors/drawers opened about their pivots
            jobs.append({"id": asset_id + "-open", "glb": jobs[-1]["glb"], "preview": str(WORK / "qa" / f"{asset_id}_open.png"), "open": True,
                         "wall": jobs[-1]["wall"], "res": 640})
    (WORK / "qa").mkdir(exist_ok=True)
    if "--skip-render" not in args:
        (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
        blender(HERE / "render.py", WORK / "jobs.json", gpu=True)
    for asset_id in only:
        meta = json.loads((WORK / "raw" / f"{asset_id}.meta.json").read_text())
        spec = spec_for(asset_id, infos[asset_id], meta)
        (OUT / asset_id / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sheet()


def sheet():
    labelled = []
    for asset_id in MODELS:
        d = OUT / asset_id
        if not (d / "preview.png").exists() or not (d / "spec.json").exists():
            continue
        s = json.loads((d / "spec.json").read_text())
        dm = s["dimensions"]
        labelled += ["-label", f"{asset_id}\n{dm['width_mm']}×{dm['depth_mm']}×{dm['height_mm']} mm  {s['bytes'] // 1024} KB  {s['tris']} tris", str(d / "preview.png")]
    run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "14", *labelled,
         "-tile", "6x", "-geometry", "320x320+6+6", "-quality", "86", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    main()

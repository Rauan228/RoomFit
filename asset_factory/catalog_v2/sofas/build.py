"""Build the SOFAS category of the RoomFit catalog v2 (standard library only).

    python3 asset_factory/catalog_v2/sofas/build.py [--only id,id] [--skip-fetch] [--skip-build] [--skip-render] [--jobs 2] [--qa]

1. fetch.py          CC0 Poly Haven fabric / leather / wood scans -> .local/catalog-v2/sofas/polyhaven
2. sofas_blender.py  Blender (via catalog_v2/run_blender.sh): procedural sofas -> .local/catalog-v2/sofas/raw/<id>.glb + meta
3. landing_optimize_v2.mjs  gltf-transform: WebP textures, meshopt, material extras kept; budget loop
                     (<= 1.2 MB, <= 60k triangles) -> assets/catalog-v2/sofas/<id>/source.glb
4. render.py         preview.png (3/4 front, warm studio, 1024 px) + top.png (ortho, transparent, 1024 px)
5. spec.json per model (dimensions = optimised GLB bounds) + assets/catalog-v2/sofas/_sheet.jpg
"""
import json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / ".local" / "catalog-v2" / "sofas"
OUT = ROOT / "assets" / "catalog-v2" / "sofas"
BLENDER = ROOT / "asset_factory" / "catalog_v2" / "run_blender.sh"
TOOLS = WORK / "tools"
NODE22 = Path("/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin")
IDS = ["sofa-2-seat-classic", "sofa-3-seat-slim", "sofa-3-seat-track", "sofa-loveseat-compact", "sofa-bed-eurobook",
       "sofa-corner-left", "sofa-corner-right", "sofa-u-modular", "sofa-modular-chaise", "sofa-chesterfield",
       "sofa-mid-century", "sofa-curved-boucle", "sofa-daybed"]
MAX_BYTES = int(1.2 * 1024 * 1024)
MAX_TRIS = 60000
TEX_STEPS = [(1024, 512), (1024, 256), (512, 256)]


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def env():
    e = dict(os.environ)
    if NODE22.exists():
        e["PATH"] = f"{NODE22}:{e['PATH']}"
    return e


def tools():
    TOOLS.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "asset_factory" / "landing_optimize_v2.mjs", TOOLS / "landing_optimize_v2.mjs")
    nm = TOOLS / "node_modules"
    src = ROOT / ".local" / "landing-tools" / "node_modules"
    if not nm.exists():
        if src.exists():
            nm.symlink_to(src, target_is_directory=True)
        else:
            (TOOLS / "package.json").write_text('{"name":"sofa-tools","private":true,"type":"module"}')
            run(["npm", "install", "--no-audit", "--no-fund", "--silent", "@gltf-transform/core@4", "@gltf-transform/extensions@4",
                 "@gltf-transform/functions@4", "meshoptimizer", "sharp"], cwd=TOOLS, env=env())


def optimize(src, dst, mid, extra):
    out = subprocess.run(["node", str(TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), *map(str, extra)],
                         check=True, capture_output=True, text=True, env=env())
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(src, dst, mid):
    cap = None
    for albedo, detail in TEX_STEPS:
        ex = ["--albedo", albedo, "--detail", detail]
        info = optimize(src, dst, mid, ex)
        if info["tris"] > MAX_TRIS:
            cap = MAX_TRIS - 1500
            info = optimize(src, dst, mid, ex + ["--max-tris", cap])
        if dst.stat().st_size <= MAX_BYTES and info["tris"] <= MAX_TRIS:
            return info
    cap = int((cap or info["tris"]) * .85)
    while dst.stat().st_size > MAX_BYTES and cap > 15000:
        info = optimize(src, dst, mid, ex + ["--max-tris", cap])
        cap = int(cap * .85)
    if dst.stat().st_size > MAX_BYTES or info["tris"] > MAX_TRIS:
        raise SystemExit(f"{src.stem}: over budget ({dst.stat().st_size} bytes, {info['tris']} tris)")
    return info


def build_blender(ids, jobs):
    groups = [ids[i::jobs] for i in range(jobs)]
    groups = [g for g in groups if g]

    def one(g):
        run([BLENDER, "-b", "-P", HERE / "sofas_blender.py", "--", WORK / "raw", "--only", ",".join(g)], stdout=subprocess.DEVNULL)
    with ThreadPoolExecutor(len(groups)) as ex:
        list(ex.map(one, groups))


def spec_for(asset_id, info, meta, size):
    lo, hi = info["min"], info["max"]
    mm = lambda v: round(v * 1000)
    src = [f"polyhaven:{t}" for t in meta.get("textures", [])] + ["procedural"]
    spec = {
        "asset_id": asset_id,
        "name": meta["name"],
        "catalog_category": "Диваны",
        "type": "sofa",
        "type_proposed": meta.get("type_proposed"),
        "dimensions": {"width_mm": mm(hi[0] - lo[0]), "depth_mm": mm(hi[2] - lo[2]), "height_mm": mm(hi[1] - lo[1])},
        "installation": "floor",
        "elevation_mm": 0,
        "clearance_mm": meta.get("clearance_mm", 600),
        "material_variants": meta["variants"],
        "tags": meta.get("tags", []),
        "style": meta.get("style", "modern"),
        "description_ru": meta.get("description_ru", ""),
        "license": "CC0-1.0",
        "sources": src,
        "inspiration": meta.get("inspiration", ""),
        "tris": int(info["tris"]),
        "bytes": size,
        "nodes": [n for n in info["nodes"] if n != asset_id],
    }
    if meta.get("corner_side"):
        spec["corner_side"] = meta["corner_side"]
        spec["corner_side_note"] = "side of the chaise/corner as seen from the front of the sofa (left = -X)"
    return spec


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else IDS
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else 2
    for d in (WORK / "raw", WORK / "mid", WORK / "qa"):
        d.mkdir(parents=True, exist_ok=True)
    if "--skip-fetch" not in args:
        run([sys.executable, HERE / "fetch.py"])
    tools()
    if "--skip-build" not in args:
        build_blender(only, jobs)
    infos = {}
    for asset_id in only:
        out = OUT / asset_id
        out.mkdir(parents=True, exist_ok=True)
        info = fit(WORK / "raw" / f"{asset_id}.glb", out / "source.glb", WORK / "mid" / f"{asset_id}.glb")
        infos[asset_id] = info
        print(f"{asset_id}: {(out / 'source.glb').stat().st_size} bytes, {info['tris']} tris", flush=True)
    if "--skip-render" not in args:
        rjobs = []
        for asset_id in only:
            j = {"id": asset_id, "glb": str(WORK / "mid" / f"{asset_id}.glb"), "preview": str(OUT / asset_id / "preview.png"),
                 "top": str(OUT / asset_id / "top.png")}
            if "--qa" in args:
                j["views"] = {str(WORK / "qa" / f"{asset_id}_{k}.png"): v for k, v in
                              {"front": (0, -2.6, .5), "back": (-1.2, 2.3, 1.1), "side": (2.6, -.3, .6), "low": (1.6, -2.2, .25)}.items()}
            rjobs.append(j)
        (WORK / "render_jobs.json").write_text(json.dumps(rjobs, indent=1))
        run([BLENDER, "-b", "-P", HERE / "render.py", "--", WORK / "render_jobs.json"], stdout=subprocess.DEVNULL,
            env={**os.environ, "GPU": "1"})
    for asset_id in only:
        meta = json.loads((WORK / "raw" / f"{asset_id}.meta.json").read_text())
        size = (OUT / asset_id / "source.glb").stat().st_size
        spec = spec_for(asset_id, infos[asset_id], meta, size)
        (OUT / asset_id / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sheet()


def sheet():
    items = []
    for asset_id in IDS:
        sp, pv = OUT / asset_id / "spec.json", OUT / asset_id / "preview.png"
        if sp.exists() and pv.exists():
            s = json.loads(sp.read_text())
            d = s["dimensions"]
            items += ["-label", f"{asset_id}\n{d['width_mm']}×{d['depth_mm']}×{d['height_mm']} мм  {s['bytes'] // 1024} KB  {s['tris']} tris", str(pv)]
    if items:
        run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "15", *items,
             "-tile", "4x", "-geometry", "440x440+6+6", "-quality", "86", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    main()

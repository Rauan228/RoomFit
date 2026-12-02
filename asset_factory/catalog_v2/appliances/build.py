"""Build the appliances category («Техника») of RoomFit catalog v2.

    python3 asset_factory/catalog_v2/appliances/build.py [--only id,id] [--skip-gen] [--skip-render]

1. sources: procedural textures only (brushed steel, perforation, grain - generated in lib.py);
   Poly Haven CC0 studio HDRI for the QA previews only
2. gen.py (Blender, via catalog_v2/run_blender.sh)  -> .local/catalog-v2/appliances/raw/<id>.glb + meta
3. landing_optimize_v2.mjs (gltf-transform: WebP, meshopt; --keep-nodes for doors/drawers)
   -> assets/catalog-v2/bathroom/<id>/source.glb (+ mid copy without meshopt for Blender)
4. render.py (GPU) -> preview.png (3/4 front) + top.png (ortho, transparent)
5. spec.json from catalog.py + measured bounds / tris / bytes; contact sheet _sheet.jpg
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
ROOT = FACTORY.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(FACTORY))
import catalog as CAT  # noqa: E402

WORK = ROOT / ".local" / "catalog-v2" / "appliances"
OUT = ROOT / "assets" / "catalog-v2" / "appliances"
PH = ROOT / ".local" / "polyhaven"
TOOLS = WORK / "tools"
NODE_BIN = Path("/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin")
BLENDER = [str(FACTORY / "catalog_v2" / "run_blender.sh"), "-b", "-P"]
BUDGET = 1_200_000
MAX_TRIS = 60_000
TEXTURES = []
HDRI = ("studio_small_08", WORK / "hdri" / "studio_small_08_1k.hdr")


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def fetch_sources():
    import polyhaven_fetch as PF
    for tid in TEXTURES:
        if all((PH / "tex" / tid / f"{tid}_{k}_1k.jpg").exists() for k in ("diff", "nor_gl", "rough")):
            continue
        files = json.loads(PF.get(PF.API + tid))
        for key, short in PF.MAPS.items():
            if key in files:
                f = files[key]["1k"]["jpg"]
                PF.fetch(f["url"], f.get("md5"), PH / "tex" / tid / f"{tid}_{short}_1k.jpg")
    hid, path = HDRI
    other = ROOT / ".local" / "catalog-v2" / "bathroom" / "hdri" / path.name
    if not path.exists() and other.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(other, path)
    if not path.exists():
        f = json.loads(PF.get(PF.API + hid))["hdri"]["1k"]["hdr"]
        PF.fetch(f["url"], f.get("md5"), path)


def tools():
    TOOLS.mkdir(parents=True, exist_ok=True)
    shutil.copy(FACTORY / "landing_optimize_v2.mjs", TOOLS / "landing_optimize_v2.mjs")
    nm = TOOLS / "node_modules"
    if not nm.exists():
        nm.symlink_to(ROOT / ".local" / "landing-tools" / "node_modules")


def optimize(src, dst, mid, extra):
    env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ['PATH']}"}
    out = subprocess.run(["node", str(TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), *map(str, extra)],
                         check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(src, dst, mid, extra):
    info = None
    for albedo, detail in ((1024, 512), (512, 512), (512, 256)):
        info = optimize(src, dst, mid, extra + ["--albedo", albedo, "--detail", detail])
        if dst.stat().st_size <= BUDGET and info["tris"] <= MAX_TRIS:
            return info
    cap = min(info["tris"], MAX_TRIS)
    while dst.stat().st_size > BUDGET or info["tris"] > MAX_TRIS:
        info = optimize(src, dst, mid, extra + ["--albedo", 512, "--detail", 256, "--max-tris", cap, "--max-drift", .004])
        cap = int(cap * .85)
    return info


def spec(asset_id, info, meta, nbytes):
    m = CAT.MODELS[asset_id]
    lo, hi = info["min"], info["max"]
    dims = {"width_mm": round((hi[0] - lo[0]) * 1000), "depth_mm": round((hi[2] - lo[2]) * 1000), "height_mm": round((hi[1] - lo[1]) * 1000)}
    variants = []
    for v in m["variants"]:
        v = dict(v)
        if v["color"] is None:
            v["color"] = meta.get("primary_orig") or "#c9cacb"
        variants.append(v)
    srcs = ["procedural"]
    return {
        "asset_id": asset_id, "name": m["name"], "catalog_category": CAT.CATALOG, "type": m["type"], "type_proposed": m.get("type_proposed"),
        "dimensions": dims, "installation": m["installation"], "elevation_mm": m.get("elevation", 0), "clearance_mm": m["clearance"],
        "material_variants": variants, "tags": m["tags"], "style": m["style"], "description_ru": m["description"], "license": "CC0-1.0",
        "sources": srcs, "inspiration": m["inspiration"], "tris": int(info["tris"]), "bytes": nbytes,
        "nodes": [n for n in info["nodes"] if n.startswith(CAT.NODE_PREFIXES)],
        "reference": m["reference"], "mounting": m.get("mounting", "freestanding"), **({"cutout_mm": m["cutout"]} if m.get("cutout") else {}),
        "materials": [mm["name"] for mm in info["materials"]], "notes": meta.get("notes", ""),
        "generator": "asset_factory/catalog_v2/appliances/build.py",
    }


def sheet(ids):
    tiles = []
    for i in ids:
        s = json.loads((OUT / i / "spec.json").read_text())
        d = s["dimensions"]
        label = f"{i}\n{d['width_mm']}x{d['depth_mm']}x{d['height_mm']} mm  {s['bytes'] // 1024} KB  {s['tris']} tris"
        tiles += ["-label", label, str(OUT / i / "preview.png")]
    run(["montage", "-font", "/usr/share/fonts/liberation/LiberationSans-Regular.ttf", "-pointsize", "15", "-fill", "#e8e1d6", "-background", "#1b1b1b", *tiles, "-tile", "5x", "-geometry", "400x400+6+6",
         "-quality", "88", str(OUT / "_sheet.jpg")])


def main():
    args = sys.argv[1:]
    ids = args[args.index("--only") + 1].split(",") if "--only" in args else list(CAT.MODELS)
    for d in (WORK / "raw", WORK / "mid", OUT):
        d.mkdir(parents=True, exist_ok=True)
    fetch_sources()
    tools()
    if "--skip-gen" not in args:
        run(BLENDER + [HERE / "gen.py", "--", WORK / "raw", "--only", ",".join(ids)])
    jobs, infos = [], {}
    for i in ids:
        meta = json.loads((WORK / "raw" / f"{i}.meta.json").read_text())
        d = OUT / i
        d.mkdir(parents=True, exist_ok=True)
        extra = ["--keep-nodes"] if meta.get("nodes") else ["--join"]
        info = fit(WORK / "raw" / f"{i}.glb", d / "source.glb", WORK / "mid" / f"{i}.glb", extra)
        infos[i] = (info, meta)
        m = CAT.MODELS[i]
        jobs.append({"id": i, "glb": str(WORK / "mid" / f"{i}.glb"), "preview": str(d / "preview.png"), "top": str(d / "top.png"),
                     "wall": m["installation"] == "wall", "elevation_m": m.get("render_elevation", m.get("elevation", 0)) / 1000, "hdri": str(HDRI[1])})
        nbytes = (d / "source.glb").stat().st_size
        (d / "spec.json").write_text(json.dumps(spec(i, info, meta, nbytes), ensure_ascii=False, indent=1))
        print(f"{i}: {nbytes} bytes, {info['tris']} tris, drift {info['bounds_drift_m']:.4f}", flush=True)
    (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
    if "--skip-render" not in args:
        run(BLENDER + [HERE / "render.py", "--", WORK / "jobs.json"], env={**os.environ, "GPU": "1"})
    sheet([i for i in CAT.MODELS if (OUT / i / "preview.png").exists()])


if __name__ == "__main__":
    main()

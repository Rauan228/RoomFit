"""Build the TABLES category (Столы) of RoomFit catalog v2. Standard library only.

    python3 asset_factory/catalog_v2/tables/build.py [--only id,id] [--skip-fetch] [--skip-build] [--skip-render]

1. Poly Haven CC0 veneer scans -> .local/polyhaven/tex (asset_factory/polyhaven_fetch.py helpers)
2. tables_blender.py (Blender via catalog_v2/run_blender.sh) -> .local/catalog-v2/tables/raw/<id>.glb + meta
3. landing_optimize_v2.mjs (gltf-transform: WebP <= 1024, meshopt; --keep-nodes when the model has named parts)
   -> assets/catalog-v2/tables/<id>/source.glb  (+ meshopt-free mid copy for Blender)
4. render_views.py (GPU) -> preview.png (3/4 front, 1024) + top.png (ortho, transparent, 1024 longest side)
5. spec.json per model, _sheet.jpg contact sheet.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FACTORY = ROOT / "asset_factory"
OUT = ROOT / "assets" / "catalog-v2" / "tables"
WORK = ROOT / ".local" / "catalog-v2" / "tables"
BLENDER = FACTORY / "catalog_v2" / "run_blender.sh"
NODE_BIN = Path("/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin")
NODE_MODULES = ROOT / ".local" / "landing-tools" / "node_modules"
TEXTURES = ["oak_veneer_05", "oak_veneer_03", "walnut_veneer", "smoked_walnut_veneer", "oak_veneer_01"]
BUDGET = 1_200_000
MAX_TRIS = 60_000
ORDER = ["table-dining-120x80", "table-dining-180x90", "table-dining-round-100", "table-dining-extendable-140", "table-bar-120x60",
         "coffee-table-rect-oak", "coffee-table-round-marble", "coffee-table-nesting-set", "coffee-table-lift-top", "side-table-round-45",
         "table-console-120", "table-tv-stand-160", "table-dressing-mirror-100", "desk-120x60", "desk-corner-l-140x120", "desk-standing-140x70"]
CATEGORY = "Столы"


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def fetch():
    sys.path.insert(0, str(FACTORY))
    import polyhaven_fetch as PF
    dest = ROOT / ".local" / "polyhaven"
    for tid in TEXTURES:
        files = json.loads(PF.get(PF.API + tid))
        for key, short in PF.MAPS.items():
            if key in files:
                f = files[key]["1k"]["jpg"]
                PF.fetch(f["url"], f.get("md5"), dest / "tex" / tid / f"{tid}_{short}_1k.jpg")


def optimizer():
    tools = WORK / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    shutil.copy(FACTORY / "landing_optimize_v2.mjs", tools / "landing_optimize_v2.mjs")
    link = tools / "node_modules"
    if not link.exists():
        link.symlink_to(NODE_MODULES)
    return tools / "landing_optimize_v2.mjs"


def optimize(opt, src, dst, mid, extra):
    env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ['PATH']}"}
    out = subprocess.run(["node", str(opt), str(src), str(dst), str(mid), *map(str, extra)], check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(opt, src, dst, mid, named):
    base = ["--keep-nodes"] if named else ["--join"]
    for albedo, detail in ((1024, 512), (1024, 256), (512, 256)):
        info = optimize(opt, src, dst, mid, base + ["--albedo", albedo, "--detail", detail, "--max-tris", MAX_TRIS])
        if dst.stat().st_size <= BUDGET:
            return info
    raise SystemExit(f"{dst}: {dst.stat().st_size} bytes > budget")


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else ORDER
    (WORK / "raw").mkdir(parents=True, exist_ok=True)
    (WORK / "mid").mkdir(parents=True, exist_ok=True)
    if "--skip-fetch" not in args:
        fetch()
    if "--skip-build" not in args:
        run([BLENDER, "-b", "-P", HERE / "tables_blender.py", "--", WORK / "raw", "--only", ",".join(only)])
    opt = optimizer()
    stats = {}
    for aid in only:
        meta = json.loads((WORK / "raw" / f"{aid}.meta.json").read_text())
        d = OUT / aid
        d.mkdir(parents=True, exist_ok=True)
        info = fit(opt, WORK / "raw" / f"{aid}.glb", d / "source.glb", WORK / "mid" / f"{aid}.glb", bool(meta.get("nodes")))
        stats[aid] = (meta, info)
        print(f"{aid}: {(d / 'source.glb').stat().st_size} B, {int(info['tris'])} tris", flush=True)
    if "--skip-render" not in args:
        jobs = [{"id": a, "glb": str(WORK / "mid" / f"{a}.glb"), "preview": str(OUT / a / "preview.png"), "top": str(OUT / a / "top.png")} for a in only]
        (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
        run([BLENDER, "-b", "-P", HERE / "render_views.py", "--", WORK / "jobs.json"], env={**os.environ, "GPU": "1"})
    for aid, (meta, info) in stats.items():
        lo, hi = info["min"], info["max"]
        dims = {"width_mm": round((hi[0] - lo[0]) * 1000), "depth_mm": round((hi[2] - lo[2]) * 1000), "height_mm": round((hi[1] - lo[1]) * 1000)}
        spec = {
            "asset_id": aid, "name": meta["name"], "catalog_category": CATEGORY, "type": meta["type"],
            "type_proposed": meta.get("type_proposed"), "dimensions": dims, "installation": "floor", "elevation_mm": 0,
            "clearance_mm": meta["clearance"], "material_variants": meta["variants"], "tags": meta["tags"], "style": meta["style"],
            "description_ru": meta["desc"], "license": "CC0-1.0", "sources": meta["sources"], "inspiration": meta["insp"],
            "tris": int(info["tris"]), "bytes": (OUT / aid / "source.glb").stat().st_size,
            "nodes": [n for n in info["nodes"] if n != aid] if meta.get("nodes") else [],
            "materials": [m["name"] for m in info["materials"]],
            "pivot": "bottom_center", "front": "+Z", "generator": "asset_factory/catalog_v2/tables/build.py",
        }
        (OUT / aid / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sheet()


def sheet():
    items = []
    for aid in ORDER:
        p = OUT / aid / "spec.json"
        if not p.exists() or not (OUT / aid / "preview.png").exists():
            continue
        s = json.loads(p.read_text())
        dm = s["dimensions"]
        items += ["-label", f"{aid}\n{dm['width_mm']}×{dm['depth_mm']}×{dm['height_mm']} mm  {s['bytes'] // 1024} KB  {s['tris']} tris", str(OUT / aid / "preview.png")]
    if not items:
        return
    run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "13", *items,
         "-tile", "4x", "-geometry", "420x420+6+6", "-quality", "86", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    main()

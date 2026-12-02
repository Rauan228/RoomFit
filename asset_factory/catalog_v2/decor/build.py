"""RoomFit catalog v2 — DECOR category build (standard library only).

    python3 asset_factory/catalog_v2/decor/build.py [--only id,id] [--skip-fetch] [--skip-build] [--skip-render]

1. fetch.py           CC0 Poly Haven scans/models -> .local/polyhaven (shared cache, md5-checked)
2. decor_blender.py   Blender builds -> .local/catalog-v2/decor/raw/<id>.glb + <id>.meta.json
3. landing_optimize_v2.mjs (gltf-transform: WebP <= 1024, meshopt, `primary` extras kept); texture/geometry
                      budget loop until GLB <= 1.2 MB and <= 60k tris
4. render.py          preview.png (3/4 front, 1024 px) + top.png (ortho, transparent) from the shipped geometry
5. spec.json per model, _sheet.jpg contact sheet
Output: assets/catalog-v2/decor/<id>/{source.glb, spec.json, preview.png, top.png}
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "assets" / "catalog-v2" / "decor"
WORK = ROOT / ".local" / "catalog-v2" / "decor"
TOOLS = ROOT / ".local" / "landing-tools"
NODE_BIN = "/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin"
BLENDER = ROOT / "asset_factory" / "catalog_v2" / "run_blender.sh"
BUDGET = int(1.2 * 1024 * 1024)
MAX_TRIS = 60000
TEX_STEPS = [(1024, 512), (1024, 256), (512, 256)]
# models whose parts stay separate nodes (animatable / swappable): curtains slide, TV screen, lamp bulbs/shades
KEEP_NODES = {"curtains-linen-pair", "tv-55-stand", "tv-65-wall"}
LEAN = {"mirror-floor-arch"}
SYMMETRIC = {"curtains-linen-pair": ("curtain_left", "curtain_right")}
VIEW = {"rug": (1.0, -1.7, 1.5)}


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def ids_all():
    import ast
    tree = ast.parse((HERE / "decor_blender.py").read_text())
    node = [n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "BUILDERS"][0]
    return [k.value for k in node.value.keys]


def optimize(src, dst, mid, extra):
    env = {**os.environ, "PATH": NODE_BIN + ":" + os.environ["PATH"]}
    out = subprocess.run(["node", str(TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), *map(str, extra)],
                         check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(asset_id, src, dst, mid):
    extra = ["--keep-nodes"] if asset_id in KEEP_NODES else ["--join"]
    info = None
    for albedo, detail in TEX_STEPS:
        info = optimize(src, dst, mid, extra + ["--albedo", albedo, "--detail", detail, "--max-tris", MAX_TRIS])
        if dst.stat().st_size <= BUDGET and info["tris"] <= MAX_TRIS:
            return info
    cap = min(info["tris"], MAX_TRIS)
    while dst.stat().st_size > BUDGET and cap > 4000:
        cap = int(cap * .8)
        info = optimize(src, dst, mid, extra + ["--albedo", 512, "--detail", 256, "--max-tris", cap, "--max-drift", .008])
    if dst.stat().st_size > BUDGET:
        raise SystemExit(f"{asset_id}: {dst.stat().st_size} bytes > budget")
    return info


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else ids_all()
    for d in (WORK / "raw", WORK / "mid", OUT):
        d.mkdir(parents=True, exist_ok=True)
    if "--skip-fetch" not in args:
        run([sys.executable, HERE / "fetch.py"])
    shutil.copy(ROOT / "asset_factory" / "landing_optimize_v2.mjs", TOOLS / "landing_optimize_v2.mjs")
    shutil.copy(HERE / "symmetry_check.mjs", TOOLS / "decor_symmetry_check.mjs")
    if "--skip-build" not in args:
        run([BLENDER, "-b", "-P", HERE / "decor_blender.py", "--", WORK / "raw", "--only", ",".join(only)])
    jobs, infos = [], {}
    for asset_id in only:
        d = OUT / asset_id
        d.mkdir(parents=True, exist_ok=True)
        src, dst, mid = WORK / "raw" / f"{asset_id}.glb", d / "source.glb", WORK / "mid" / f"{asset_id}.glb"
        info = fit(asset_id, src, dst, mid)
        infos[asset_id] = info
        if asset_id in SYMMETRIC:
            env = {**os.environ, "PATH": NODE_BIN + ":" + os.environ["PATH"]}
            out = subprocess.run(["node", str(TOOLS / "decor_symmetry_check.mjs"), str(mid), *SYMMETRIC[asset_id]], check=True,
                                 capture_output=True, text=True, env=env).stdout
            sym = json.loads(out.split("SYMMETRY ", 1)[1])
            print(asset_id, "symmetry", sym, flush=True)
            if sym["max_mm"] > 1.0:
                raise SystemExit(f"{asset_id}: left/right not mirror-symmetric ({sym['max_mm']} mm)")
        meta = json.loads((WORK / "raw" / f"{asset_id}.meta.json").read_text())
        print(f"{asset_id}: {dst.stat().st_size} B, {int(info['tris'])} tris", flush=True)
        jobs.append({"id": asset_id, "glb": str(mid), "preview": str(d / "preview.png"), "top": str(d / "top.png"),
                     "installation": meta.get("installation", "floor"), "elevation": meta.get("elevation_mm", 0) / 1000,
                     "lean": asset_id in LEAN, **({"view": VIEW[meta["type"]]} if meta.get("type") in VIEW else {})})
        lo, hi = info["min"], info["max"]
        mm = lambda v: int(round(v * 1000))
        spec = {
            "asset_id": asset_id,
            "name": meta["name"],
            "catalog_category": "Декор",
            "type": meta["type"],
            "type_proposed": meta.get("type_proposed"),
            "dimensions": {"width_mm": mm(hi[0] - lo[0]), "depth_mm": mm(hi[2] - lo[2]), "height_mm": mm(hi[1] - lo[1])},
            "installation": meta.get("installation", "floor"),
            "elevation_mm": meta.get("elevation_mm", 0),
            "clearance_mm": meta.get("clearance_mm", 0),
            "material_variants": meta["variants"],
            "tags": meta.get("tags", []),
            "style": meta.get("style", "modern"),
            "description_ru": meta.get("description_ru", ""),
            "license": "CC0-1.0",
            "sources": meta.get("sources", ["procedural"]),
            "inspiration": meta.get("inspiration", ""),
            "tris": int(info["tris"]),
            "bytes": dst.stat().st_size,
            "nodes": [n for n in info["nodes"] if n != asset_id],
            "pivot": meta.get("pivot", "bottom_center"),
            "bounds_mm": {"min": [mm(v) for v in lo], "max": [mm(v) for v in hi]},
            "materials": [m["name"] for m in info["materials"]],
        }
        if meta.get("light_mm"):
            spec["light_mm"] = meta["light_mm"]
        if meta.get("notes"):
            spec["notes"] = meta["notes"]
        (d / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if "--skip-render" not in args:
        (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
        run([BLENDER, "-b", "-P", HERE / "render.py", "--", WORK / "jobs.json"], env={**os.environ, "GPU": "1"})
    sheet()


def sheet():
    items = []
    for d in sorted(p for p in OUT.iterdir() if p.is_dir()):
        s = d / "spec.json"
        if not (s.exists() and (d / "preview.png").exists()):
            continue
        sp = json.loads(s.read_text())
        dm = sp["dimensions"]
        items += ["-label", f"{sp['asset_id']}\n{dm['width_mm']}x{dm['depth_mm']}x{dm['height_mm']} mm  {sp['bytes'] // 1024} KB  {sp['tris']} tris", str(d / "preview.png")]
    run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "13", *items,
         "-tile", "6x", "-geometry", "300x300+6+6", "-quality", "85", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    main()

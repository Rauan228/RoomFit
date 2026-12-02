"""Build the `armchairs` category of RoomFit catalog v2 (armchairs, chairs, stools, poufs). Standard library only.

    python3 asset_factory/catalog_v2/armchairs/build.py [--only id,id] [--skip-fetch] [--skip-gen] [--skip-render] [--qa view,view]

1. Poly Haven CC0 scans (textures) -> .local/polyhaven (asset_factory/polyhaven_fetch.py helpers, md5-checked)
2. gen.py (Blender, via catalog_v2/run_blender.sh)  -> .local/catalog-v2/armchairs/raw/<id>.glb + meta
3. landing_optimize_v2.mjs (gltf-transform: WebP, meshopt, quantise; `primary` extras kept); budget loop
   (<= 1.2 MB, <= 60k tris)                         -> assets/catalog-v2/armchairs/<id>/source.glb (+ mid copy)
4. render.py (Blender, GPU)                         -> preview.png (3/4 front, 1024) + top.png (ortho, transparent)
5. spec.json per model + _sheet.jpg contact sheet. --qa adds extra review views to .local/catalog-v2/armchairs/qa.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FACTORY = ROOT / "asset_factory"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(FACTORY))
from models import MODELS, CATALOG_NAME, CATEGORY  # noqa: E402

WORK = ROOT / ".local" / "catalog-v2" / CATEGORY
OUT = ROOT / "assets" / "catalog-v2" / CATEGORY
BLENDER = ROOT / "asset_factory" / "catalog_v2" / "run_blender.sh"
TOOLS = ROOT / ".local" / "landing-tools"
NODE_BIN = Path("/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin")
OPT = TOOLS / "catalog_v2_armchairs_optimize.mjs"
BUDGET = 1_200_000
MAX_TRIS = 60_000
TEX_STEPS = [(1024, 512), (1024, 256), (512, 256)]
TEXTURES = ["rough_linen", "velour_velvet", "curly_teddy_natural", "wool_boucle", "ribbed_corduroy", "scuba_suede", "brown_leather",
            "fabric_leather_02", "leather_white", "knitted_fleece", "waffle_pique_cotton", "jersey_melange", "caban",
            "oak_veneer_01", "walnut_veneer", "white_oak_veneer", "ash_veneer", "plywood"]
MAPS = {"Diffuse": "diff", "nor_gl": "nor_gl", "Rough": "rough"}


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def fetch():
    import polyhaven_fetch as PF
    dest = ROOT / ".local" / "polyhaven"
    for tid in TEXTURES:
        files = json.loads(PF.get(PF.API + tid))
        for key, short in MAPS.items():
            if key in files:
                f = files[key]["1k"]["jpg"]
                PF.fetch(f["url"], f.get("md5"), dest / "tex" / tid / f"{tid}_{short}_1k.jpg")


def optimize(src, dst, mid, extra):
    env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ['PATH']}"}
    out = subprocess.run(["node", str(OPT), str(src), str(dst), str(mid), *map(str, extra)], check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(src, dst, mid):
    for albedo, detail in TEX_STEPS:
        info = optimize(src, dst, mid, ["--max-tris", MAX_TRIS, "--albedo", albedo, "--detail", detail, "--max-drift", .003])
        if dst.stat().st_size <= BUDGET:
            return info
    cap = info["tris"]
    while dst.stat().st_size > BUDGET and cap > 4000:
        cap = int(cap * .8)
        info = optimize(src, dst, mid, ["--max-tris", cap, "--albedo", 512, "--detail", 256, "--max-drift", .006])
    if dst.stat().st_size > BUDGET:
        raise SystemExit(f"{dst}: over budget")
    return info


def spec(aid, info, meta):
    m = MODELS[aid]
    lo, hi = info["min"], info["max"]
    dims = {"width_mm": round((hi[0] - lo[0]) * 1000), "depth_mm": round((hi[2] - lo[2]) * 1000), "height_mm": round((hi[1] - lo[1]) * 1000)}
    sources = [f"polyhaven:{t}" for t in meta["textures"]] + [f"polyhaven-model:{s}" for s in meta["scans"]] + ["procedural"]
    return {
        "asset_id": aid, "name": m["name"], "catalog_category": CATALOG_NAME, "type": m["type"], "type_proposed": m["type_proposed"],
        "dimensions": dims, "installation": "floor", "elevation_mm": 0, "clearance_mm": m["clearance"],
        "material_variants": m["variants"], "tags": m["tags"], "style": m["style"], "description_ru": m["description"],
        "license": "CC0-1.0", "sources": sources, "inspiration": m["inspiration"],
        "tris": int(info["tris"]), "bytes": (OUT / aid / "source.glb").stat().st_size,
        "nodes": [n for n in info["nodes"] if n != aid and not n.startswith("btn_")],
    }


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(MODELS)
    qa = args[args.index("--qa") + 1].split(",") if "--qa" in args else []
    for d in (WORK / "raw", WORK / "mid", WORK / "qa", OUT):
        d.mkdir(parents=True, exist_ok=True)
    if "--skip-fetch" not in args:
        fetch()
    if "--skip-gen" not in args:
        run([BLENDER, "-b", "-P", HERE / "gen.py", "--", WORK / "raw", "--only", ",".join(only)])
    shutil.copy(FACTORY / "landing_optimize_v2.mjs", OPT)
    infos, jobs = {}, []
    for aid in only:
        (OUT / aid).mkdir(exist_ok=True)
        info = fit(WORK / "raw" / f"{aid}.glb", OUT / aid / "source.glb", WORK / "mid" / f"{aid}.glb")
        infos[aid] = info
        print(f"{aid}: {(OUT / aid / 'source.glb').stat().st_size} bytes, {info['tris']} tris", flush=True)
        jobs.append({"glb": str(WORK / "mid" / f"{aid}.glb"), "preview": str(OUT / aid / "preview.png"), "top": str(OUT / aid / "top.png"),
                     "views": qa, "extra_dir": str(WORK / "qa")})
    if "--skip-render" not in args:
        (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
        run([BLENDER, "-b", "-P", HERE / "render.py", "--", WORK / "jobs.json"], env={**os.environ, "GPU": "1"})
    for aid in only:
        meta = json.loads((WORK / "raw" / f"{aid}.meta.json").read_text())
        (OUT / aid / "spec.json").write_text(json.dumps(spec(aid, infos[aid], meta), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sheet()


def sheet():
    items = []
    for aid in MODELS:
        p, s = OUT / aid / "preview.png", OUT / aid / "spec.json"
        if p.exists() and s.exists():
            sp = json.loads(s.read_text())
            d = sp["dimensions"]
            items += ["-label", f"{aid}\n{d['width_mm']}×{d['depth_mm']}×{d['height_mm']} mm  {sp['bytes'] // 1024} KB  {sp['tris']} tris", str(p)]
    if items:
        run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "13", *items,
             "-tile", "4x", "-geometry", "400x400+6+6", "-quality", "86", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    main()

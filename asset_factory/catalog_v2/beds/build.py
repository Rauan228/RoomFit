"""RoomFit catalog v2 - BEDS (Кровати). Re-runnable generator. Standard library only.

    python3 asset_factory/catalog_v2/beds/build.py [--only id,id] [--skip-build] [--skip-render] [--qa]

1. Poly Haven CC0 scans (asset_factory/polyhaven_fetch.py -> .local/polyhaven), skipped when present
2. blender_beds.py   (Blender, via catalog_v2/run_blender.sh) -> .local/catalog-v2/beds/raw/<id>.glb + meta
3. landing_optimize_v2.mjs (gltf-transform: WebP, meshopt, material extras kept) -> assets/catalog-v2/beds/<id>/source.glb
   budget loop: <= 60k tris, <= 1.2 MB
4. render.py (Blender, GPU) -> preview.png (3/4 front, 1024) + top.png (ortho, transparent, 1024)
5. spec.json per model + assets/catalog-v2/beds/_sheet.jpg
--qa additionally renders side/back/low views into .local/catalog-v2/beds/qa/.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FACTORY = ROOT / "asset_factory"
WORK = ROOT / ".local" / "catalog-v2" / "beds"
OUT = ROOT / "assets" / "catalog-v2" / "beds"
TOOLS = ROOT / ".local" / "landing-tools"
NODE_BIN = "/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin"
BLENDER = [str(FACTORY / "catalog_v2" / "run_blender.sh"), "-b"]
MAX_BYTES = 1_200_000
MAX_TRIS = 58_000
TEX_STEPS = [(1024, 512), (1024, 256), (512, 256)]
SPEC_TYPE = "bed"


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:240], flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def model_ids():
    src = (HERE / "blender_beds.py").read_text()
    block = src.split("MODELS = {", 1)[1].split("}", 1)[0]
    return [l.split('"')[1] for l in block.splitlines() if l.strip().startswith('"')]


def optimize(src, dst, mid, extra):
    env = {**os.environ, "PATH": NODE_BIN + ":" + os.environ["PATH"]}
    out = subprocess.run(["node", str(TOOLS / "landing_optimize_v2.mjs"), str(src), str(dst), str(mid), *map(str, extra)],
                         check=True, capture_output=True, text=True, env=env)
    line = [l for l in out.stdout.splitlines() if l.startswith("LANDING_OPT ")][-1]
    return json.loads(line[len("LANDING_OPT "):])


def fit(src, dst, mid, extra):
    info = None
    for albedo, detail in TEX_STEPS:
        ex = extra + ["--albedo", albedo, "--detail", detail, "--max-tris", MAX_TRIS, "--max-drift", .004]
        info = optimize(src, dst, mid, ex)
        if dst.stat().st_size <= MAX_BYTES:
            return info
    cap = info["tris"]
    while dst.stat().st_size > MAX_BYTES and cap > 8000:
        cap = int(cap * .8)
        info = optimize(src, dst, mid, extra + ["--albedo", 512, "--detail", 256, "--max-tris", cap, "--max-drift", .008])
    if dst.stat().st_size > MAX_BYTES:
        raise SystemExit(f"{dst}: over budget")
    return info


def main():
    args = sys.argv[1:]
    ids = model_ids()
    only = args[args.index("--only") + 1].split(",") if "--only" in args else ids
    for d in (WORK / "raw", WORK / "mid", WORK / "qa", OUT):
        d.mkdir(parents=True, exist_ok=True)
    if not (ROOT / ".local" / "polyhaven" / "tex" / "velour_velvet").exists():
        run([sys.executable, FACTORY / "polyhaven_fetch.py"])
    if not (TOOLS / "node_modules" / "@gltf-transform" / "functions").exists():
        raise SystemExit("gltf-transform tools missing: run asset_factory/landing_pack_v2.py once (installs .local/landing-tools)")
    if not (TOOLS / "landing_optimize_v2.mjs").exists() or (TOOLS / "landing_optimize_v2.mjs").read_bytes() != (FACTORY / "landing_optimize_v2.mjs").read_bytes():
        shutil.copy(FACTORY / "landing_optimize_v2.mjs", TOOLS / "landing_optimize_v2.mjs")
    if "--skip-build" not in args:
        run(BLENDER + ["-P", HERE / "blender_beds.py", "--", WORK / "raw", "--only", ",".join(only)])

    jobs, stats = [], {}
    for aid in only:
        meta = json.loads((WORK / "raw" / f"{aid}.meta.json").read_text())
        d = OUT / aid
        d.mkdir(parents=True, exist_ok=True)
        extra = ["--keep-nodes"] if meta.get("named") else ["--join"]
        info = fit(WORK / "raw" / f"{aid}.glb", d / "source.glb", WORK / "mid" / f"{aid}.glb", extra)
        stats[aid] = info
        print(f"{aid}: {(d / 'source.glb').stat().st_size} bytes, {info['tris']} tris", flush=True)
        job = {"glb": str(WORK / "mid" / f"{aid}.glb"), "preview": str(d / "preview.png"), "top": str(d / "top.png")}
        if "--qa" in args:
            job["extra"] = [[str(WORK / "qa" / f"{aid}_{k}.png"), v] for k, v in
                            (("side", (2.6, 0, .9)), ("back", (-1.2, 2.3, 1.4)), ("low", (1.3, -2.4, .35)), ("top3", (.4, -1.0, 2.6)))]
        jobs.append(job)
        mn, mx = info["min"], info["max"]
        mm = lambda v: int(round(v * 1000))
        nodes = [n for n in info["nodes"] if n not in (aid,)]
        spec = {
            "asset_id": aid,
            "name": meta["name"],
            "catalog_category": "Кровати",
            "type": SPEC_TYPE,
            "type_proposed": meta.get("type_proposed"),
            "dimensions": {"width_mm": mm(mx[0] - mn[0]), "depth_mm": mm(mx[2] - mn[2]), "height_mm": mm(mx[1] - mn[1])},
            "installation": "floor",
            "elevation_mm": 0,
            "clearance_mm": meta.get("clearance", 600),
            "material_variants": meta["variants"],
            "tags": meta["tags"],
            "style": meta["style"],
            "description_ru": meta["description_ru"],
            "license": "CC0-1.0",
            "sources": [f"polyhaven:{t}" for t in meta.get("textures", [])] + ["procedural"],
            "inspiration": meta["inspiration"],
            "tris": int(info["tris"]),
            "bytes": (d / "source.glb").stat().st_size,
            "nodes": nodes,
            "materials": [m["name"] for m in info["materials"]],
        }
        (d / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if "--skip-render" not in args:
        (WORK / "jobs.json").write_text(json.dumps(jobs, indent=1))
        run(BLENDER + ["-P", HERE / "render.py", "--", WORK / "jobs.json"], env={**os.environ, "GPU": "1"})

    # contact sheet over every built model
    labelled = []
    for aid in ids:
        sp = OUT / aid / "spec.json"
        pv = OUT / aid / "preview.png"
        if sp.exists() and pv.exists():
            s = json.loads(sp.read_text())
            dm = s["dimensions"]
            labelled += ["-label", f"{aid}\n{dm['width_mm']}x{dm['depth_mm']}x{dm['height_mm']} mm  {s['bytes'] // 1024} KB  {s['tris']} tris", str(pv)]
    if labelled:
        run(["magick", "montage", "-background", "#1b1a19", "-font", "DejaVu-Sans", "-fill", "#e8d2b0", "-pointsize", "15", *labelled,
             "-tile", "4x", "-geometry", "440x440+6+6", "-quality", "86", OUT / "_sheet.jpg"])


if __name__ == "__main__":
    main()

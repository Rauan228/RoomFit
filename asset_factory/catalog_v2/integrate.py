"""Catalog v2 -> platform assets (same layout and checks as asset_factory/pipeline.py).

    .local/af-venv/bin/python asset_factory/catalog_v2/integrate.py build [--only id ...] [--force]
    .local/af-venv/bin/python asset_factory/catalog_v2/integrate.py publish

build:   assets/catalog-v2/<cat>/<id>/{source.glb,spec.json,preview.webp}
         -> assets/furniture/<cat>/<id>/<version>/ (3d/model.glb, 2d/<variant>/top_view_*, previews,
            validation.json, metadata.json, comparison.jpg, technical.svg)
         Geometry is re-centred on the platform pivot (bottom centre of the bounds); ceiling/wall
         items are lifted by `elevation`. MIRRORS adds right-hand copies of one-sided corner pieces.
publish: records the approved versions in catalog_v2/published.json, then runs pipeline.publish
         (manifests, public copies) and rewrites api/roomfit/catalog.json from the catalog v2 entries.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parent
ROOT = FACTORY.parent
sys.path.insert(0, str(FACTORY))
import validation  # noqa: E402
import pipeline  # noqa: E402

SOURCE = ROOT / "assets/catalog-v2"
OUTPUT = ROOT / "assets/furniture"
WORK = ROOT / ".local/catalog-v2/platform"
TOOLS = ROOT / ".local/landing-tools"
NODE = "/tmp/claude-1000/rf/node-v22.22.0-linux-x64/bin/node"
PUBLISHED = HERE / "published.json"
CEILING_MM = 2700
# one-sided corner pieces also offered in the other hand (mirrored in X): source id -> mirror id
MIRRORS = {
    "bath-corner-asym-160x100": "bath-corner-asym-160x100-r",
    "desk-corner-l-140x120": "desk-corner-l-140x120-r",
    "wardrobe-corner-l": "wardrobe-corner-r",
    "kitchen-set-l-270x210": "kitchen-set-l-270x210-r",
    "kitchen-corner-base-90": "kitchen-corner-base-90-r",
    "kitchen-wall-corner-60": "kitchen-wall-corner-60-r",
    "sofa-modular-chaise": "sofa-modular-chaise-r",
}
# metadata keys copied from spec.json as they are
CARRY = ("tags", "style", "description_ru", "type_proposed", "sources", "nodes", "reference", "corner_side", "notes", "mounting", "cutout_mm")
# superseded by the appliances category (same products, brand-accurate)
EXCLUDE = {
    ("decor", "tv-55-stand"), ("decor", "tv-65-wall"), ("kitchen", "kitchen-fridge-60"),
    ("kitchen", "kitchen-fridge-french-90"), ("kitchen", "kitchen-hood-60"), ("bathroom", "washer-front-60"),
}
# Checks waived by design, each with its reason. Foliage and cloth use alpha-masked cards, so the
# rendered top view is thinner than the triangle projection; wall cabinets, bulbs inside shades and
# curtain rings are deliberately separate from the part they hang near.
FOLIAGE = {"min_iou": 0.8}
WAIVED = {
    "plant-fiddle-leaf-floor": FOLIAGE, "plant-hanging-pothos": FOLIAGE, "plant-monstera-floor": FOLIAGE,
    "vase-floor-eucalyptus": FOLIAGE,
    "curtains-linen-pair": {"min_iou": 0.88, "loose_parts": True},
    "lamp-floor-tripod": {"min_iou": 0.95, "loose_parts": True},
    "lamp-table-ceramic": {"loose_parts": True},
    "kitchen-set-l-270x210": {"loose_parts": True}, "kitchen-set-l-270x210-r": {"loose_parts": True},
    "kitchen-set-straight-240": {"loose_parts": True},
    # thin feet/stand: a pixel of antialiasing is a large share of the area
    "tv-75-feet": {"min_iou": 0.9},
    # built-in oven: the door and handle are separate hinged parts with a real gap
    "oven-builtin-60": {"loose_parts": True},
}


def sources():
    for spec_path in sorted(SOURCE.glob("*/*/spec.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        if (spec_path.parent.parent.name, spec["asset_id"]) in EXCLUDE:
            continue
        yield spec_path.parent.parent.name, spec, spec_path.parent
        if spec["asset_id"] in MIRRORS:
            mirror_id = MIRRORS[spec["asset_id"]]
            name = spec["name"]
            for left, right in (("левый", "правый"), ("левая", "правая"), ("левое", "правое")):
                name = name.replace(left, right)
            if name == spec["name"]:
                name = f"{name}, зеркальный"
            yield spec_path.parent.parent.name, {**spec, "asset_id": mirror_id, "name": name, "mirror_of": spec["asset_id"]}, spec_path.parent


_projection = validation.projection


def _projection_with_flat_parts(meshes):
    """A vertical panel (canvas, mirror glass) projects to a line: give it its hull, 0.5 mm thick."""
    try:
        return _projection(meshes)
    except ValueError:
        from shapely.geometry import MultiPoint
        import numpy as np
        points = np.concatenate([m["vertices"][:, [0, 2]] for m in meshes])
        return MultiPoint([tuple(p) for p in points]).convex_hull.buffer(0.5)


validation.projection = _projection_with_flat_parts


def digest(*parts):
    h = hashlib.sha256()
    for part in parts:
        h.update(part if isinstance(part, bytes) else part.encode())
    return h.hexdigest()


def version(spec, folder):
    # geometry/render inputs only: bookkeeping changes in this file do not re-render the catalogue
    scripts = [HERE / "platform_decode.mjs", HERE / "platform_render.py", FACTORY / "validation.py"]
    return "v1-" + digest((folder / "source.glb").read_bytes(), json.dumps(spec, sort_keys=True), *[s.read_bytes() for s in scripts])[:12]


def simplify_rings(rings, dimensions, limit):
    """Fewer contour points (manifest size): grow the tolerance until each ring fits the limit."""
    w, d = dimensions["width_mm"], dimensions["depth_mm"]
    out = []
    for ring in rings:
        shape = Polygon([(p["x"] * w, p["y"] * d) for p in ring["outer"]], [[(p["x"] * w, p["y"] * d) for p in h] for h in ring["holes"]]).buffer(0)
        tolerance = 2.0
        candidate = shape
        while True:
            candidate = shape.simplify(tolerance, preserve_topology=True)
            parts = [candidate] if candidate.geom_type == "Polygon" else list(getattr(candidate, "geoms", []))
            if all(len(p.exterior.coords) - 1 <= limit for p in parts):
                break
            tolerance *= 1.5
        for part in parts:
            if part.is_empty or part.area < 1:
                continue
            coords = lambda c: [{"x": round(min(1, max(0, x / w)), 5), "y": round(min(1, max(0, y / d)), 5)} for x, y in list(c)[:-1]]
            out.append({"outer": coords(part.exterior.coords), "holes": [coords(h.coords) for h in part.interiors if Polygon(h).area > 25 and len(h.coords) - 1 <= limit][:4]})
    return out


def merged_collision(rings, dimensions):
    """The editor stores one contour per item: join separate parts (gallery frames, nesting tables)."""
    if len(rings) <= 1:
        return rings
    w, d = dimensions["width_mm"], dimensions["depth_mm"]
    shapes = [Polygon([(p["x"] * w, p["y"] * d) for p in r["outer"]]) for r in rings]
    joined = unary_union([s.buffer(40, join_style=2) for s in shapes]).buffer(-40, join_style=2)
    if joined.geom_type != "Polygon":
        joined = unary_union(shapes).convex_hull
    coords = [{"x": round(min(1, max(0, x / w)), 5), "y": round(min(1, max(0, y / d)), 5)} for x, y in list(joined.exterior.coords)[:-1]]
    return simplify_rings([{"outer": coords, "holes": []}], dimensions, 120)


def blender(jobs_path):
    command = [str(HERE / "run_blender.sh"), "-b", "--factory-startup", "-P", str(HERE / "platform_render.py"), "--", str(jobs_path)]
    log = jobs_path.with_suffix(".log")
    with log.open("w") as out:
        run = subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, env={**os.environ, "GPU": "1"})
    if run.returncode:
        raise RuntimeError(f"Blender failed, see {log}")


def prepare(category, spec, src):
    """Decode + re-centre; returns the job context, or None when an approved version exists."""
    ver = version(spec, src)
    dest = OUTPUT / category / spec["asset_id"] / ver
    report_path = dest / "validation.json"
    if report_path.exists() and json.loads(report_path.read_text())["status"] == "approved":
        return None
    if dest.exists():
        shutil.rmtree(dest)
    for name in ("3d", "2d", "previews", "source", "validation"):
        (dest / name).mkdir(parents=True, exist_ok=True)
    work = WORK / spec["asset_id"]
    work.mkdir(parents=True, exist_ok=True)
    TOOLS.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "platform_decode.mjs", TOOLS / "platform_decode.mjs")
    args = [NODE, str(TOOLS / "platform_decode.mjs"), str(src / "source.glb"), str(dest / "3d/model.glb"), str(work / "plain.glb"), str(work / "decode.json")]
    if spec.get("mirror_of"):
        args.append("--mirror")
    subprocess.run(args, check=True, cwd=TOOLS)
    return {"category": category, "spec": spec, "src": src, "dest": dest, "work": work, "version": ver}


def finish(ctx):
    spec, src, dest, work = ctx["spec"], ctx["src"], ctx["dest"], ctx["work"]
    decoded = json.loads((work / "decode.json").read_text())
    size = decoded["size_m"]
    dimensions = {"width_mm": round(size[0] * 1000, 1), "depth_mm": round(size[2] * 1000, 1), "height_mm": round(size[1] * 1000, 1)}
    installation = spec["installation"]
    elevation = spec.get("elevation_mm", 0) or 0
    if installation == "ceiling":
        elevation = max(0, CEILING_MM - dimensions["height_mm"])
    for variant in spec["material_variants"]:
        original = Image.open(dest / "2d" / variant["id"] / "top_view_1024.png").convert("RGBA")
        for px in (512, 256, 128):
            copy = original.copy()
            copy.thumbnail((px, px), Image.Resampling.LANCZOS)
            copy.save(dest / "2d" / variant["id"] / f"top_view_{px}.webp", quality=88, method=6)
    # generators render preview.png; the repository keeps the WebP copy
    preview = Image.open(next(p for p in (src / "preview.webp", src / "preview.png") if p.exists())).convert("RGBA")
    if spec.get("mirror_of"):
        preview = preview.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    preview.thumbnail((768, 768), Image.Resampling.LANCZOS)
    preview.save(dest / "previews/isometric.webp", quality=86, method=6)
    full = {
        "asset_id": spec["asset_id"],
        "name": spec["name"],
        "category": ctx["category"],
        "catalog_category": spec["catalog_category"],
        "type": spec["type"],
        "dimensions": dimensions,
        "orientation": {"front": "+Z", "back": "-Z", "left": "-X", "right": "+X", "up": "+Y", "pivot": "bottom_center", "units": "meters"},
        "resizing": "scalable",
        "installation": installation,
        "elevation_mm": elevation,
        "clearance_mm": spec.get("clearance_mm", 0),
        "license": spec.get("license", "CC0-1.0"),
        "author": "RoomFit Asset Factory",
        "material_variants": spec["material_variants"],
        "generator": "catalog-v2",
        "generation_version": ctx["version"],
        **{k: spec[k] for k in CARRY if spec.get(k) is not None},
    }
    if spec.get("mirror_of"):
        full["mirror_of"] = spec["mirror_of"]
    if spec.get("light_mm"):
        # light position follows the pivot move (mm, model space)
        off = decoded["offset_m"]
        lx, ly, lz = spec["light_mm"]
        full["light_mm"] = [round((-lx if spec.get("mirror_of") else lx) + off[0] * 1000, 1), round(ly + off[1] * 1000, 1), round(lz + off[2] * 1000, 1)]
    pipeline.write_json(dest / "source/specification.json", full)
    files = [dest / "3d/model.glb", dest / "validation/coordinates.png", *[dest / "2d" / v["id"] / "top_view_1024.png" for v in full["material_variants"]]]
    pipeline.write_json(dest / "source/render-provenance.json", {"asset_id": full["asset_id"], "generation_version": full["generation_version"], "files": {p.relative_to(dest).as_posix(): validation.sha(p) for p in files}})
    # validation.py parses raw float accessors: measure the plain copy, report the served file
    original_geometry = validation.geometry
    validation.geometry = lambda _path: original_geometry(work / "plain.glb")
    try:
        report, footprints = validation.validate(full, dest)
    finally:
        validation.geometry = original_geometry
    footprints["visual"] = simplify_rings(footprints["visual"], dimensions, 120)
    footprints["collision"] = merged_collision(simplify_rings(footprints["collision"], dimensions, 120), dimensions)
    footprints["technical_features"] = simplify_rings(footprints["technical_features"], dimensions, 48)
    footprints["volumes"] = [{**v, "footprints": simplify_rings(v["footprints"], dimensions, 48)} for v in footprints["volumes"]]
    footprints["volumes"] = [v for v in footprints["volumes"] if v["footprints"]]
    report["checks"]["valid_footprints"] = report["checks"]["valid_footprints"] and bool(footprints["collision"])
    waived = WAIVED.get(full["asset_id"])
    if waived:
        report["waived"] = waived
        if "min_iou" in waived:
            report["checks"]["silhouettes"] = all(v["silhouette_iou"] >= waived["min_iou"] and v["transparent_background"] for v in report["variants"])
        if waived.get("loose_parts"):
            report["checks"]["structural_parts_connected"] = True
    report["status"] = "approved" if all(report["checks"].values()) else "rejected"
    pipeline.write_json(dest / "validation.json", report)
    frames = json.loads((dest / "render-info.json").read_text())
    metadata = {
        **full,
        "assets": {"model_3d": "3d/model.glb", "top_2d": "2d/original/top_view_512.webp", "technical_2d": "2d/technical.svg", "preview": "previews/isometric.webp", "comparison": "comparison.jpg"},
        "top_frame_mm": frames["original"],
        "footprints": footprints,
        "validation_status": report["status"],
        "triangles": report["triangles"],
        "glb_bytes": report["glb_bytes"],
        "material_variants": [{**v, "top_2d": f'2d/{v["id"]}/top_view_512.webp', "top_128": f'2d/{v["id"]}/top_view_128.webp', "top_256": f'2d/{v["id"]}/top_view_256.webp'} for v in full["material_variants"]],
    }
    pipeline.technical(footprints, dest / "2d/technical.svg")
    from jsonschema import validate as validate_schema
    validate_schema(metadata, json.loads((FACTORY / "asset.schema.json").read_text()))
    pipeline.write_json(dest / "metadata.json", metadata)
    pipeline.comparison(full, dest, report)
    failed = [k for k, ok in report["checks"].items() if not ok]
    print(f'{full["asset_id"]}: {report["status"]} {failed or ""} IoU {min(v["silhouette_iou"] for v in report["variants"]):.4f} coord {report["coordinate_pass_max_error"]:.4f} dim {report["dimension_error_mm"]:.2f}', flush=True)
    if report["status"] == "approved":
        compact_top_views(dest)
    return report["status"]


def compact_top_views(dest):
    """After validation the 1024 px top views ship as WebP (~10x smaller than the PNG renders);
    provenance is rewritten to the files that remain, so the publish integrity check still holds."""
    metadata = json.loads((dest / "metadata.json").read_text(encoding="utf-8"))
    provenance = json.loads((dest / "source/render-provenance.json").read_text(encoding="utf-8"))
    for variant in metadata["material_variants"]:
        png = dest / "2d" / variant["id"] / "top_view_1024.png"
        webp = png.with_suffix(".webp")
        if png.exists():
            Image.open(png).convert("RGBA").save(webp, quality=90, method=6)
            png.unlink()
        provenance["files"].pop(png.relative_to(dest).as_posix(), None)
        provenance["files"][webp.relative_to(dest).as_posix()] = validation.sha(webp)
        variant["top_1024"] = f'2d/{variant["id"]}/top_view_1024.webp'
    pipeline.write_json(dest / "source/render-provenance.json", provenance)
    pipeline.write_json(dest / "metadata.json", metadata)
    pipeline.write_export_provenance(dest)


def build(only, force, batch=8):
    selected = [(c, s, p) for c, s, p in sources() if not only or s["asset_id"] in only]
    pending = []
    for category, spec, src in selected:
        if force:
            ver = version(spec, src)
            shutil.rmtree(OUTPUT / category / spec["asset_id"] / ver, ignore_errors=True)
        ctx = prepare(category, spec, src)
        if ctx is None:
            print(f'cached: {spec["asset_id"]}', flush=True)
        else:
            pending.append(ctx)
    rejected = []
    for start in range(0, len(pending), batch):
        chunk = pending[start:start + batch]
        jobs = [{"glb": str(c["work"] / "plain.glb"), "dest": str(c["dest"]), "variants": c["spec"]["material_variants"]} for c in chunk]
        jobs_path = WORK / f"jobs-{start}.json"
        jobs_path.write_text(json.dumps(jobs), encoding="utf-8")
        blender(jobs_path)
        for ctx in chunk:
            try:
                if finish(ctx) != "approved":
                    rejected.append(ctx["spec"]["asset_id"])
            except Exception as error:  # keep going; report at the end
                print(f'{ctx["spec"]["asset_id"]}: ERROR {error}', flush=True)
                rejected.append(ctx["spec"]["asset_id"])
    print(f"built {len(pending)}, rejected {len(rejected)}: {rejected}", flush=True)


def catalog_entry(meta):
    first = meta["material_variants"][0]
    return {
        "id": meta["asset_id"],
        "name": meta["name"],
        "category": meta["catalog_category"],
        "width": round(meta["dimensions"]["width_mm"]),
        "depth": round(meta["dimensions"]["depth_mm"]),
        "height": round(meta["dimensions"]["height_mm"]),
        "type": meta["type"],
        "color": first["color"],
        "clearance": meta["clearance_mm"],
        "tags": [meta["catalog_category"], *meta.get("tags", [])][:20],
        "assetId": meta["asset_id"],
        "assetVersion": meta["generation_version"],
        "materialVariant": first["id"],
        "elevation": meta["elevation_mm"],
        "contour": meta["footprints"]["collision"][0]["outer"],
    }


def publish():
    latest = {}
    for category, spec, src in sources():
        folder = OUTPUT / category / spec["asset_id"] / version(spec, src)
        report = folder / "validation.json"
        if report.exists() and json.loads(report.read_text())["status"] == "approved":
            latest[spec["asset_id"]] = (folder.relative_to(OUTPUT).as_posix())
        else:
            print(f'not approved, skipped: {spec["asset_id"]}', flush=True)
    pipeline.write_json(PUBLISHED, latest)
    pipeline.publish(pipeline.load_specs())
    entries = [catalog_entry(json.loads((OUTPUT / rel / "metadata.json").read_text(encoding="utf-8"))) for rel in latest.values()]
    pipeline.write_json(ROOT / "api/roomfit/catalog.json", entries)
    print(f"catalog.json: {len(entries)} items", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["build", "publish", "compact"])
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        build(set(args.only or []), args.force)
    elif args.command == "compact":
        for category, spec, src in sources():
            dest = OUTPUT / category / spec["asset_id"] / version(spec, src)
            if (dest / "metadata.json").exists():
                compact_top_views(dest)
    else:
        publish()


if __name__ == "__main__":
    main()

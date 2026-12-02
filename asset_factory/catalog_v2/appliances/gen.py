"""Appliance models for RoomFit catalog v2 (Blender generator).

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/appliances/gen.py -- <raw_dir> [--only id,id]

Normally run by build.py. Writes <raw_dir>/<id>.glb (unoptimised) + <id>.meta.json.
Authoring axes (Blender): X = right, -Y = FRONT (glTF +Z), Z = up, metres. Builders author the
model with its back plane at y = 0; place() moves the pivot to the bottom centre of the
footprint (wall items: bottom centre of the back face).

Builders live in b_*.py modules (fridges, TVs, cooking, laundry, small appliances); each returns
a list of root objects: the joined body plus separately named moving parts (`door*`, `lid`,
`drawer*`) whose object origin sits on the hinge / slide axis, and `screen` for TVs.
"""
import sys, json
from pathlib import Path
import bpy
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lib as L  # noqa: E402
import catalog as CAT  # noqa: E402
import b_fridge, b_tv, b_cook, b_laundry, b_small  # noqa: E402

LB = L.LB
BUILDERS = {}
for mod in (b_fridge, b_tv, b_cook, b_laundry, b_small):
    BUILDERS.update(mod.B)


def all_bounds():
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    return LB.bounds(meshes)


def place(roots, wall):
    lo, hi = all_bounds()
    if wall:
        shift = Vector((-(lo[0] + hi[0]) / 2, -hi[1], -lo[2]))
    else:
        shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in roots:
        if o.parent is None:
            o.location += shift
    return shift


def fit(roots, target):
    """Small non-uniform correction so the bounding box equals the published W x D x H (metres)."""
    lo, hi = all_bounds()
    sc = [t / (h - l) for t, h, l in zip(target, hi, lo)]
    assert all(.88 < k < 1.12 for k in sc), sc
    M = Matrix.Diagonal((*sc, 1))
    for o in roots:
        loc = o.location.copy()
        o.data.transform(Matrix.Translation(loc))
        o.data.transform(M)
        o.data.transform(Matrix.Translation(-Vector((loc.x * sc[0], loc.y * sc[1], loc.z * sc[2]))))
        o.data.update()
        o.location = Vector((loc.x * sc[0], loc.y * sc[1], loc.z * sc[2]))


def export(asset_id, roots, out):
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/appliances/gen.py"
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.data.objects:
        o.select_set(True)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92,
                              export_apply=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(CAT.MODELS)
    for asset_id in only:
        LB.reset()
        L.PROC.clear()
        meta = {}
        info = CAT.MODELS[asset_id]
        roots = BUILDERS[asset_id](info, meta)
        if info["geo"].get("fit"):
            fit(roots, info["geo"]["fit"])
        place(roots, info["installation"] == "wall")
        mats = sorted({m.name for o in bpy.data.objects if o.type == "MESH" for m in o.data.materials if m})
        prim = bpy.data.materials.get("primary")
        meta.update(materials=mats, primary_orig=(prim["orig"] if prim and "orig" in prim else None),
                    nodes=[o.name for o in roots if o.name.startswith(CAT.NODE_PREFIXES)])
        export(asset_id, roots, out / f"{asset_id}.glb")
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("APPL_GEN", asset_id, flush=True)


if __name__ == "__main__":
    main()

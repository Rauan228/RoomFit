"""Preview (3/4 front, warm neutral studio) + orthographic top view for catalog v2 sofas.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/sofas/render.py -- <jobs.json>

jobs.json: [{"id", "glb", "preview", "top", "views"?: {"name": [x, y, z]}}]. The GLB is the optimiser's
*mid* copy (same geometry and WebP textures, no meshopt wrapper, which Blender cannot read).
Lighting follows asset_factory/landing_qa_render.py (preview) and landing_render.py (top view).
Top view: transparent, 1024 px on the longest side, frame = exact width x depth, image top = back.
"""
import sys, json, math, os
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

DEVICE = os.environ.get("ROOMFIT_CYCLES_DEVICE", "OPTIX")


def setup():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = DEVICE
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == DEVICE
        sc.cycles.device = "GPU"
    except Exception:
        sc.cycles.device = "CPU"
    sc.cycles.use_denoising = True
    sc.cycles.seed = 3
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    return sc


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for L in list(bpy.data.lights):
        bpy.data.lights.remove(L)


def mesh_bounds():
    allp = []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        co = np.zeros(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        M = np.array(o.matrix_world)
        allp.append(co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(allp)
    return Vector(P.min(axis=0)), Vector(P.max(axis=0))


def area(loc, target, energy, size, color=(1, 1, 1), shape="RECTANGLE"):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.shape = shape
    L.data.size = size
    if shape == "RECTANGLE":
        L.data.size_y = size
    L.data.color = color
    L.rotation_euler = (target - L.location).to_track_quat("-Z", "Y").to_euler()
    return L


def preview(sc, lo, hi, path, view=(1.15, -2.3, 1.15), res=1024):
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    world = bpy.data.worlds.new("warm")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.95, .82, .66, 1)
    bg.inputs["Strength"].default_value = .35
    sc.world = world
    sc.render.film_transparent = False
    bpy.ops.mesh.primitive_plane_add(size=m * 40, location=(c.x, c.y, lo.z))
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.36, .27, .2, 1)
    b.inputs["Roughness"].default_value = .7
    floor.data.materials.append(fm)
    made = [floor]
    for loc, energy, sz, col in (((m * 1.6, -m * 1.4, m * 2.2), 140, m * 1.4, (1, .84, .66)),
                                 ((-m * 1.8, -m * .6, m * 1.1), 50, m * 1.8, (.93, .91, .89)),
                                 ((-m * .4, m * 1.8, m * 1.8), 70, m, (1, .86, .7))):
        made.append(area(c + Vector(loc), c, energy * m * m, sz, col))
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.lens = 70
    d = Vector(view).normalized()
    r = size.length / 2
    dist = r / math.sin(math.atan(18 / 70)) * 1.02
    cam.location = c + d * dist
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.clip_start, cd.clip_end = dist / 100, dist * 10
    sc.cycles.samples = 64
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    for o in made + [cam]:
        bpy.data.objects.remove(o, do_unlink=True)


def top(sc, lo, hi, path):
    size = hi - lo
    md = max(size)
    world = bpy.data.worlds.new("studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.74, .74, .74, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .3
    sc.world = world
    sc.render.film_transparent = True
    base = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    tgt = base + Vector((0, 0, size.z / 2))
    made = [area(base + Vector(p), tgt, e * md ** 2, s * md, shape="DISK") for p, e, s in
            (((md * 1.2, -md, md * 2), 75, 1.6), ((-md, -md * .2, md), 32, 1.0), ((0, md, md * 1.6), 46, 1.0), ((0, 0, md * 3), 40, 2.0))]
    cd = bpy.data.cameras.new("top")
    cam = bpy.data.objects.new("top", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.type = "ORTHO"
    longest = 1024
    sc.render.resolution_x = max(4, round(longest * size.x / max(size.x, size.y)))
    sc.render.resolution_y = max(4, round(longest * size.y / max(size.x, size.y)))
    cam.location = (base.x, base.y, hi.z + md * 2)
    cam.rotation_euler = (0, 0, 0)
    cd.ortho_scale = max(size.x, size.y)
    cd.clip_end = md * 10
    sc.cycles.samples = 32
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    for o in made + [cam]:
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    sc = setup()
    for job in jobs:
        clear()
        bpy.ops.import_scene.gltf(filepath=job["glb"])
        bpy.context.view_layer.update()
        lo, hi = mesh_bounds()
        if job.get("top"):
            top(sc, lo, hi, job["top"])
        if job.get("preview"):
            preview(sc, lo, hi, job["preview"])
        for name, v in (job.get("views") or {}).items():
            preview(sc, lo, hi, name, tuple(v), res=job.get("view_res", 768))
        print("SOFA_RENDERED", job["id"], [round((hi[i] - lo[i]) * 1000) for i in range(3)], flush=True)


if __name__ == "__main__":
    main()

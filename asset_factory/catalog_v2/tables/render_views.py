"""QA preview (3/4 front, warm neutral studio) + orthographic transparent top view for catalog v2 tables.

    [GPU=1] asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/tables/render_views.py -- <jobs.json>

jobs.json: [{"id", "glb" (meshopt-free *mid* copy of source.glb), "preview", "top"}]
Prints `TABLES_RENDERED {"id":..., "size_mm": [w, d, h]}` per job (measured on the imported mesh).
Camera convention: glTF +Z (front) = Blender -Y. Top view: image top = back of model (+Y), image right = +X.
"""
import sys, os, json, math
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
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 6
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    w = bpy.data.worlds.new("warm")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.95, .86, .74, 1)
    bg.inputs["Strength"].default_value = .35
    sc.world = w
    return sc


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)
    for l in list(bpy.data.lights):
        bpy.data.lights.remove(l)


def mesh_bounds(objs):
    P = []
    for o in objs:
        co = np.zeros(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        M = np.array(o.matrix_world)
        P.append(co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(P)
    return Vector(P.min(axis=0)), Vector(P.max(axis=0))


def area(loc, target, energy, size, col):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy, L.data.size, L.data.color = energy, size, col
    L.rotation_euler = (Vector(target) - L.location).to_track_quat("-Z", "Y").to_euler()
    return L


def render(sc, job):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = mesh_bounds(meshes)
    size = hi - lo
    c = (lo + hi) / 2
    m = max(size)
    # ---------------------------------------------------------------- preview
    sc.render.film_transparent = False
    bpy.ops.mesh.primitive_plane_add(size=max(m, 1.0) * 40, location=(c.x, c.y, lo.z))
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.4, .31, .24, 1)
    b.inputs["Roughness"].default_value = .75
    floor.data.materials.append(fm)
    s = max(m, .8)
    lights = [area(c + Vector((s * 1.6, -s * 1.5, s * 2.2)), c, 150 * s * s, s * 1.4, (1, .86, .7)),
              area(c + Vector((-s * 1.9, -s * .7, s * 1.2)), c, 50 * s * s, s * 1.8, (.93, .92, .9)),
              area(c + Vector((-s * .4, s * 1.9, s * 1.8)), c, 75 * s * s, s, (1, .88, .74))]
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.lens = 70
    sc.render.resolution_x = sc.render.resolution_y = 1024
    d = Vector((1.15, -2.3, 1.2)).normalized()
    r = size.length / 2
    dist = r / math.sin(math.atan(18 / 70)) * 1.04
    cam.location = c + d * dist
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.clip_start, cd.clip_end = dist / 100, dist * 10
    sc.render.filepath = job["preview"]
    bpy.ops.render.render(write_still=True)
    # ---------------------------------------------------------------- top (orthographic, transparent)
    bpy.data.objects.remove(floor, do_unlink=True)
    for L in lights:
        bpy.data.objects.remove(L, do_unlink=True)
    sc.render.film_transparent = True
    area(Vector((c.x - s * .3, c.y - s * .4, hi.z + s * 3)), c, 140 * s * s, s * 3, (1, .97, .93))
    cd.type = "ORTHO"
    w_, d_ = size.x, size.y
    long_ = max(w_, d_)
    cd.ortho_scale = long_
    sc.render.resolution_x = max(2, round(1024 * w_ / long_))
    sc.render.resolution_y = max(2, round(1024 * d_ / long_))
    cam.location = (c.x, c.y, hi.z + 2)
    cam.rotation_euler = (0, 0, 0)
    cd.clip_start, cd.clip_end = .01, size.z + 4
    sc.render.filepath = job["top"]
    bpy.ops.render.render(write_still=True)
    print("TABLES_RENDERED " + json.dumps({"id": job["id"], "size_mm": [round(size.x * 1000, 1), round(size.y * 1000, 1), round(size.z * 1000, 1)]}), flush=True)


def main():
    jobs = json.load(open(sys.argv[sys.argv.index("--") + 1]))
    sc = setup()
    for job in jobs:
        render(sc, job)


if __name__ == "__main__":
    main()

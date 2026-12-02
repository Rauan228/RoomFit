"""Preview (3/4 front, warm neutral studio) and top view (orthographic, transparent) renders.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/beds/render.py -- <jobs.json>

jobs.json: [{"glb": mid.glb (WebP, no meshopt), "preview": png, "top": png, "extra": [png ...] optional}]
Camera convention: glTF +Z (front) = Blender -Y. Top view spans exactly the model's
width x depth, 1024 px on the longest side, image top = back of the model.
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
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    return sc


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def mesh_bounds(objs):
    allp = []
    for o in objs:
        co = np.zeros(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        M = np.array(o.matrix_world)
        allp.append(co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(allp)
    return Vector(P.min(axis=0)), Vector(P.max(axis=0))


def world(sc, color, strength):
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength
    sc.world = w


def area(loc, target, energy, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.size = size
    L.data.color = color
    L.rotation_euler = (target - L.location).to_track_quat("-Z", "Y").to_euler()
    return L


def render_job(sc, job):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = mesh_bounds(meshes)
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam

    # ---- top view: orthographic, transparent, neutral light
    world(sc, (.72, .74, .76), .3)
    sc.render.film_transparent = True
    rig = [area(Vector((c.x + m * 1.2, c.y - m, hi.z + m * 2)), c, 50 * m * m, m * 1.6),
           area(Vector((c.x - m, c.y - m * .2, hi.z + m)), c, 22 * m * m, m),
           area(Vector((c.x, c.y + m, hi.z + m * 1.6)), c, 30 * m * m, m)]
    cd.type = "ORTHO"
    longest = 1024
    sc.render.resolution_x = max(4, round(longest * size.x / max(size.x, size.y)))
    sc.render.resolution_y = max(4, round(longest * size.y / max(size.x, size.y)))
    cam.location = (c.x, c.y, hi.z + m * 2)
    cam.rotation_euler = (0, 0, 0)
    cd.ortho_scale = max(size.x, size.y)
    cd.clip_start, cd.clip_end = .01, m * 10
    sc.cycles.samples = 32
    sc.render.filepath = job["top"]
    bpy.ops.render.render(write_still=True)
    for L in rig:
        bpy.data.objects.remove(L, do_unlink=True)

    # ---- preview: warm studio, floor with shadows
    sc.render.film_transparent = False
    world(sc, (.95, .84, .7), .35)
    bpy.ops.mesh.primitive_plane_add(size=m * 40, location=(c.x, c.y, lo.z))
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.42, .33, .26, 1)
    b.inputs["Roughness"].default_value = .75
    floor.data.materials.append(fm)
    for loc, energy, sz, col in (((m * 1.6, -m * 1.4, m * 2.2), 115, m * 1.4, (1, .86, .68)),
                                 ((-m * 1.8, -m * .6, m * 1.1), 50, m * 1.8, (.94, .93, .92)),
                                 ((-m * .4, m * 1.8, m * 1.8), 70, m, (1, .88, .74))):
        area(c + Vector(loc), c, energy * m * m, sz, col)
    cd.type = "PERSP"
    cd.lens = 70
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.cycles.samples = 64
    views = [("preview", (1.15, -2.3, 1.15))] + [(p, v) for p, v in job.get("extra", [])]
    for key, v in views:
        d = Vector(v).normalized()
        r = size.length / 2
        dist = r / math.sin(math.atan(18 / 70)) * .94
        cam.location = c + d * dist
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        cd.clip_start, cd.clip_end = dist / 100, dist * 10
        sc.render.filepath = job[key] if key == "preview" else key
        bpy.ops.render.render(write_still=True)
    print("BEDS_RENDERED", job["glb"], [round(x * 1000) for x in size], flush=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    sc = setup()
    for job in jobs:
        render_job(sc, job)


if __name__ == "__main__":
    main()

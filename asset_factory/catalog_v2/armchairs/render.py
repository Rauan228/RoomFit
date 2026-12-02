"""Preview (3/4 front, warm neutral studio) + orthographic top view for catalog v2 models.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/armchairs/render.py -- <jobs.json>

jobs.json: [{"glb": <mid glb (WebP, no meshopt)>, "preview": <png>, "top": <png>, "views": ["low", ...]?, "extra_dir": <dir>?}]
Preview lighting / camera follow asset_factory/landing_qa_render.py (glTF +Z front = Blender -Y), 1024 px, 64 samples
+ denoise. Top: transparent PNG, longest side 1024 px, frame = model width x depth, image top = back.
"""
import sys, json, math, os
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

DEVICE = os.environ.get("ROOMFIT_CYCLES_DEVICE", "OPTIX")
VIEWS = {"front": (1.15, -2.3, 1.0), "front0": (0.0, -2.6, .55), "side": (2.6, 0.0, .7), "back": (-1.2, 2.3, 1.1), "low": (1.3, -2.4, .35),
         "left": (-1.3, -2.2, .9)}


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
    sc.render.image_settings.file_format = "PNG"
    return sc


def clear():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for it in list(coll):
            coll.remove(it)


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


def area(loc, target, energy, size, color=(1, 1, 1), disk=False):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.size = size
    L.data.color = color
    if disk:
        L.data.shape = "DISK"
    L.rotation_euler = (target - L.location).to_track_quat("-Z", "Y").to_euler()
    return L


def preview(sc, job, lo, hi):
    sc.render.film_transparent = False
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.cycles.samples = 64
    world = bpy.data.worlds.new("warm")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.95, .84, .70, 1)
    bg.inputs["Strength"].default_value = .38
    sc.world = world
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    bpy.ops.mesh.primitive_plane_add(size=m * 40, location=(c.x, c.y, lo.z))
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.40, .31, .24, 1)
    b.inputs["Roughness"].default_value = .75
    floor.data.materials.append(fm)
    for loc, energy, sz, colr in (((m * 1.6, -m * 1.4, m * 2.2), 140, m * 1.4, (1, .86, .70)),
                                  ((-m * 1.8, -m * .8, m * 1.2), 55, m * 1.8, (.93, .92, .9)),
                                  ((-m * .4, m * 1.8, m * 1.8), 70, m, (1, .88, .74))):
        area(c + Vector(loc), c, energy * m * m, sz, colr)
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.lens = 70
    sc.render.resolution_x = sc.render.resolution_y = job.get("res", 1024)
    views = ["front"] + list(job.get("views", []))
    for i, v in enumerate(views):
        d = Vector(VIEWS[v]).normalized()
        r = size.length / 2
        dist = r / math.sin(math.atan(18 / 70)) * 1.02
        cam.location = c + d * dist
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        cd.clip_start, cd.clip_end = dist / 100, dist * 10
        sc.render.filepath = job["preview"] if i == 0 else str(Path(job["extra_dir"]) / f"{Path(job['glb']).stem}_{v}.png")
        bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(floor, do_unlink=True)
    for o in [o for o in bpy.data.objects if o.type in ("LIGHT", "CAMERA")]:
        bpy.data.objects.remove(o, do_unlink=True)


def top(sc, job, lo, hi):
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.look = "None"
    sc.cycles.samples = 32
    world = bpy.data.worlds.new("studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.7, .74, .78, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .25
    sc.world = world
    size = hi - lo
    md = max(size)
    base = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    for pos, energy, sz in (((md * 1.2, -md, md * 2), 75, md * 1.6), ((-md, -md * .2, md), 32, md), ((0, md, md * 1.6), 46, md)):
        area(base + Vector(pos), base + Vector((0, 0, size.z / 2)), energy * md * md, sz, disk=True)
    cd = bpy.data.cameras.new("top")
    cam = bpy.data.objects.new("top", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.type = "ORTHO"
    sc.render.resolution_x = max(4, round(1024 * size.x / max(size.x, size.y)))
    sc.render.resolution_y = max(4, round(1024 * size.y / max(size.x, size.y)))
    cam.location = (base.x, base.y, hi.z + md * 2)
    cam.rotation_euler = (0, 0, 0)
    cd.ortho_scale = max(size.x, size.y) * 1.002
    cd.clip_end = md * 10
    sc.render.filepath = job["top"]
    bpy.ops.render.render(write_still=True)
    for o in [o for o in bpy.data.objects if o.type in ("LIGHT", "CAMERA")]:
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    sc = setup()
    for job in jobs:
        clear()
        bpy.ops.import_scene.gltf(filepath=job["glb"])
        bpy.context.view_layer.update()
        lo, hi = mesh_bounds()
        if job.get("preview"):
            preview(sc, job, lo, hi)
        if job.get("top"):
            top(sc, job, lo, hi)
        print("RENDERED", job["glb"], [round(v * 1000) for v in hi - lo], flush=True)


if __name__ == "__main__":
    main()

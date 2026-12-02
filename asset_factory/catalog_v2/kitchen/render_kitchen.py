"""Preview (3/4 front, warm neutral studio) + orthographic top view for kitchen models.

    GPU=1 run_blender.sh -b -P asset_factory/catalog_v2/kitchen/render_kitchen.py -- <jobs.json>

jobs.json: [{"glb", "preview", "top", "walls": ["back", "left"], "elevation": m}]
The GLB (WebP textures, no meshopt) is the shipped geometry. glTF +Z (front) = Blender -Y.
Preview: 1024 px, Cycles <= 64 samples + denoise. Top: orthographic, transparent, longest side
1024 px, image top = back of the model.
"""
import sys, json, math, os
from pathlib import Path
import bpy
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
    sc.render.image_settings.file_format = "PNG"
    return sc


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for it in list(coll):
            if it.users == 0:
                coll.remove(it)


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def mat(name, rgb, rough=.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def plane(size, loc, rot, m):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc, rotation=rot)
    o = bpy.context.object
    o.data.materials.append(m)
    return o


def preview(sc, job, meshes, lo, hi):
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    sc.render.film_transparent = False
    sc.cycles.samples = 64
    sc.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("warm")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.95, .84, .7, 1)
    bg.inputs["Strength"].default_value = .4
    sc.world = world
    floor_z = lo.z - job.get("elevation", 0)
    fm = mat("floor", (.42, .33, .26), .7)
    plane(60, (c.x, c.y, floor_z), (0, 0, 0), fm)
    wm = mat("wall", (.62, .54, .46), .85)
    walls = job.get("walls", [])
    if "back" in walls:
        plane(60, (c.x, hi.y + .0005, floor_z + 30), (math.pi / 2, 0, 0), wm)
    if "left" in walls:
        plane(60, (lo.x - .0005, c.y, floor_z + 30), (0, math.pi / 2, 0), wm)
    for loc, energy, sz, col in (((m * 1.6, -m * 1.6, m * 1.9), 150, m * 1.3, (1, .86, .68)),
                                 ((-m * 1.9, -m * 1.0, m * 1.2), 55, m * 1.8, (.93, .92, .9)),
                                 ((-m * .3, -m * .2, m * 2.6), 60, m * 1.2, (1, .93, .84))):
        bpy.ops.object.light_add(type="AREA", location=c + Vector(loc))
        L = bpy.context.object
        L.data.energy = energy * m * m
        L.data.size = sz
        L.data.color = col
        L.rotation_euler = (c - L.location).to_track_quat("-Z", "Y").to_euler()
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.lens = 70
    sc.render.resolution_x = sc.render.resolution_y = 1024
    d = Vector(job.get("view", (1.0, -2.3, 1.0))).normalized()
    r = size.length / 2
    dist = r / math.sin(math.atan(18 / 70)) * 1.04
    cam.location = c + d * dist
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.clip_start, cd.clip_end = dist / 100, dist * 20
    sc.render.filepath = job["preview"]
    bpy.ops.render.render(write_still=True)


def top(sc, job, meshes, lo, hi):
    size = hi - lo
    c = (lo + hi) / 2
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.cycles.samples = 32
    sc.view_settings.look = "None"
    world = bpy.data.worlds.new("top")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.85, .85, .85, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .7
    sc.world = world
    bpy.ops.object.light_add(type="SUN", location=c + Vector((0, 0, 10)))
    sun = bpy.context.object
    sun.data.energy = 3.2
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(14), math.radians(-10), 0)
    cd = bpy.data.cameras.new("top")
    cd.type = "ORTHO"
    cam = bpy.data.objects.new("top", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    w, d = size.x, size.y
    cd.ortho_scale = max(w, d)
    if w >= d:
        sc.render.resolution_x, sc.render.resolution_y = 1024, max(2, round(1024 * d / w))
    else:
        sc.render.resolution_x, sc.render.resolution_y = max(2, round(1024 * w / d)), 1024
    cam.location = (c.x, c.y, hi.z + 2)
    cam.rotation_euler = (0, 0, 0)
    cd.clip_start, cd.clip_end = .01, size.z + 5
    sc.render.filepath = job["top"]
    bpy.ops.render.render(write_still=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    sc = setup()
    for job in jobs:
        for kind in ("preview", "top"):
            clear()
            bpy.ops.import_scene.gltf(filepath=job["glb"])
            meshes = [o for o in bpy.data.objects if o.type == "MESH"]
            bpy.context.view_layer.update()
            lo, hi = bounds(meshes)
            (preview if kind == "preview" else top)(sc, job, meshes, lo, hi)
        print("KITCHEN_RENDERED", Path(job["glb"]).stem, flush=True)


if __name__ == "__main__":
    main()

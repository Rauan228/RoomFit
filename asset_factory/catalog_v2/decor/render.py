"""Preview (3/4 front, warm neutral studio) and orthographic top view for decor models.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/decor/render.py -- <jobs.json>

jobs.json: [{"id", "glb" (mid copy: same geometry + WebP, no meshopt), "preview", "top", "installation", "type"}]
preview.png: 1024 px, 64 samples + denoise. Floor items stand on a warm floor; wall items hang on a warm wall
(back face on the wall); ceiling items hang from a ceiling plane. top.png: orthographic, transparent, longest
side 1024 px, exactly the model's width x depth, image top = back of the model (Blender +Y = glTF -Z).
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


def world(strength, color):
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength
    bpy.context.scene.world = w


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    for i in list(bpy.data.images):
        bpy.data.images.remove(i)


def bounds(objs):
    P = []
    for o in objs:
        co = np.zeros(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        M = np.array(o.matrix_world)
        P.append(co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(P)
    return Vector(P.min(axis=0)), Vector(P.max(axis=0))


def plane(name, size, loc, rot, color, rough=.8):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc, rotation=rot)
    p = bpy.context.object
    p.name = name
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    p.data.materials.append(m)
    return p


def area(loc, target, energy, size, color):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.size = size
    L.data.color = color
    L.rotation_euler = (Vector(target) - L.location).to_track_quat("-Z", "Y").to_euler()
    return L


def job(sc, j):
    clear()
    bpy.ops.import_scene.gltf(filepath=j["glb"])
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = bounds(meshes)
    size = hi - lo
    c = (lo + hi) / 2
    inst = j.get("installation", "floor")

    # ---------------- top view (transparent, no backdrop)
    world(.25, (.72, .74, .76))
    sc.render.film_transparent = True
    m = max(size.x, size.y)
    lights = [area(Vector((c.x + m, c.y - m, hi.z + 2 * m)), c, 75 * m * m, 1.6 * m, (1, .97, .93)),
              area(Vector((c.x - m, c.y - .2 * m, hi.z + m)), c, 32 * m * m, m, (1, 1, 1)),
              area(Vector((c.x, c.y + m, hi.z + 1.6 * m)), c, 46 * m * m, m, (1, 1, 1))]
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    cd.type = "ORTHO"
    cd.ortho_scale = m
    sc.render.resolution_x = max(4, round(1024 * size.x / m))
    sc.render.resolution_y = max(4, round(1024 * size.y / m))
    cam.location = (c.x, c.y, hi.z + 5)
    cam.rotation_euler = (0, 0, 0)
    cd.clip_end = 20
    sc.cycles.samples = 32
    sc.render.filepath = j["top"]
    bpy.ops.render.render(write_still=True)
    for L in lights:
        bpy.data.objects.remove(L, do_unlink=True)

    # ---------------- preview (warm neutral studio)
    sc.render.film_transparent = False
    world(.35, (.95, .86, .74))
    wall_col, floor_col = (.62, .52, .43), (.42, .33, .26)
    M = max(size)
    if inst == "wall":
        plane("wall", M * 30, (c.x, hi.y + .0005, c.z), (math.pi / 2, 0, 0), wall_col, .9)
        plane("floor", M * 30, (c.x, c.y, lo.z - min(.5, j.get("elevation", 0))), (0, 0, 0), floor_col)
    elif inst == "ceiling":
        plane("ceiling", M * 30, (c.x, c.y, hi.z + .0005), (0, 0, 0), (.8, .74, .66), .9)
        plane("wall", M * 30, (c.x, c.y + M * 1.5, c.z), (math.pi / 2, 0, 0), wall_col, .9)
    else:
        plane("floor", M * 40, (c.x, c.y, lo.z), (0, 0, 0), floor_col)
        if j.get("lean"):
            plane("wall", M * 30, (c.x, hi.y + .0005, c.z), (math.pi / 2, 0, 0), wall_col, .9)
    key = Vector((M * 1.6, -M * 1.6, M * 2.0))
    area(c + key, c, 150 * M * M, M * 1.4, (1, .86, .7))
    area(c + Vector((-M * 1.8, -M * .8, M * 1.0)), c, 50 * M * M, M * 1.8, (.92, .92, .92))
    area(c + Vector((-M * .3, M * 1.6, M * 1.8)), c, 55 * M * M, M, (1, .88, .74))
    cd.type = "PERSP"
    cd.lens = 70
    view = Vector(j.get("view", (1.0, -2.3, 1.0))).normalized()
    if inst == "ceiling":
        view = Vector((1.0, -2.6, -.25)).normalized()
    r = size.length / 2
    dist = r / math.sin(math.atan(18 / 70)) * 1.04
    cam.location = c + view * dist
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.clip_start, cd.clip_end = dist / 100, dist * 20
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.cycles.samples = 64
    sc.render.filepath = j["preview"]
    bpy.ops.render.render(write_still=True)
    print("DECOR_RENDERED", j["id"], [round(v * 1000) for v in size], flush=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    sc = setup()
    for j in jobs:
        job(sc, j)


if __name__ == "__main__":
    main()

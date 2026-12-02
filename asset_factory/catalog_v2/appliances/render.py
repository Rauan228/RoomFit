"""QA preview (3/4 front, warm neutral studio) + orthographic top view for catalog v2 models.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/appliances/render.py -- jobs.json

jobs.json: [{"id", "glb" (mid GLB without meshopt), "preview", "top", "wall": bool, "elevation_m", "hdri"?}]
preview.png: 1024 px, camera from the front-right corner above (glTF +Z = Blender -Y = front);
a warm floor (and, for wall items, a wall behind the back face) receives the shadows.
top.png: orthographic, transparent, 1024 px on the longest side, image top = back of the model.
"""
import sys, os, json, math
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
    sc.cycles.max_bounces = 8
    sc.cycles.transparent_max_bounces = 16
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    return sc


def world(sc, hdri, strength=.55, bg=(.93, .86, .76)):
    w = bpy.data.worlds.new("studio")
    w.use_nodes = True
    nt = w.node_tree
    out = nt.nodes["World Output"]
    bgn = nt.nodes["Background"]
    if hdri and Path(hdri).exists():
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri)
        nt.links.new(env.outputs["Color"], bgn.inputs["Color"])
        bgn.inputs["Strength"].default_value = strength
        # camera rays see a flat warm backdrop, everything else the HDRI (reflections on chrome / glaze)
        flat = nt.nodes.new("ShaderNodeBackground")
        flat.inputs["Color"].default_value = (*bg, 1)
        flat.inputs["Strength"].default_value = .9
        lp = nt.nodes.new("ShaderNodeLightPath")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
        nt.links.new(bgn.outputs[0], mix.inputs[1])
        nt.links.new(flat.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    else:
        bgn.inputs["Color"].default_value = (*bg, 1)
        bgn.inputs["Strength"].default_value = .4
    sc.world = w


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


def mat(name, color, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def area(loc, target, energy, size, color):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.size = size
    L.data.color = color
    L.data.shape = "DISK"
    L.rotation_euler = (target - L.location).to_track_quat("-Z", "Y").to_euler()
    return L


def render_job(sc, job, hdri):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = mesh_bounds(meshes)
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    helpers = []
    floor_z = lo.z - (job.get("elevation_m") or 0.0)
    bpy.ops.mesh.primitive_plane_add(size=max(m, 1) * 60, location=(c.x, c.y, floor_z))
    fl = bpy.context.object
    fl.data.materials.append(mat("floor", (.62, .52, .42), .75))
    helpers.append(fl)
    if job.get("wall"):
        bpy.ops.mesh.primitive_plane_add(size=max(m, 1) * 60, location=(c.x, hi.y + .0005, c.z), rotation=(math.pi / 2, 0, 0))
        wl = bpy.context.object
        wl.data.materials.append(mat("wall", (.78, .72, .64), .85))
        helpers.append(wl)
    tgt = c.copy()
    lights = [area(c + Vector((m * 1.5, -m * 1.6, m * 2.0)), tgt, 110 * m * m, m * 1.6, (1, .88, .74)),
              area(c + Vector((-m * 1.9, -m * .8, m * 1.0)), tgt, 38 * m * m, m * 2.0, (.95, .94, .92)),
              area(c + Vector((-m * .3, m * 1.6, m * 1.9)), tgt, 55 * m * m, m * 1.2, (1, .9, .78))]
    if job.get("wall"):
        lights[2].location = c + Vector((m * .2, -m * .6, m * 2.2))
        lights[2].rotation_euler = (tgt - lights[2].location).to_track_quat("-Z", "Y").to_euler()
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    # ---- preview
    world(sc, hdri)
    sc.render.film_transparent = False
    sc.cycles.samples = 64
    sc.render.resolution_x = sc.render.resolution_y = 1024
    cd.type = "PERSP"
    cd.lens = 70
    d = Vector((1.15, -2.3, 1.0 if not job.get("wall") else .55)).normalized()
    r = size.length / 2
    dist = r / math.sin(math.atan(18 / 70)) * 1.02
    cam.location = c + d * dist
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.clip_start, cd.clip_end = dist / 100, dist * 20
    sc.render.filepath = job["preview"]
    bpy.ops.render.render(write_still=True)
    # ---- top view (model only, transparent)
    for h in helpers:
        h.hide_render = True
    world(sc, hdri, strength=.35)
    sc.render.film_transparent = True
    sc.cycles.samples = 32
    cd.type = "ORTHO"
    sx, sy = size.x, size.y
    sc.render.resolution_x = max(4, round(1024 * sx / max(sx, sy)))
    sc.render.resolution_y = max(4, round(1024 * sy / max(sx, sy)))
    cam.location = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z + m * 2)
    cam.rotation_euler = (0, 0, 0)
    cd.ortho_scale = max(sx, sy) * 1.002
    cd.clip_start, cd.clip_end = .01, m * 10
    for L, p in zip(lights, ((m * 1.0, -m * .8, m * 2.2), (-m * 1.0, -m * .2, m * 1.5), (0, m * .9, m * 1.8))):
        L.location = c + Vector(p)
        L.rotation_euler = (c - L.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = job["top"]
    bpy.ops.render.render(write_still=True)
    print("APPL_RENDER", job["id"], [round(v * 1000) for v in size], flush=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    jobs = json.loads(Path(args[0]).read_text())
    sc = setup()
    for job in jobs:
        render_job(sc, job, job.get("hdri"))


if __name__ == "__main__":
    main()

"""QA preview (3/4 front, warm neutral studio, 1024 px) + transparent orthographic top view
(1024 px longest side, image top = back of the model) for the storage category.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/storage/render.py -- <jobs.json>

jobs.json: [{"id", "glb" (optimised GLB without meshopt = the *mid* copy), "preview", "top", "views"?}]
Lighting/framing follow asset_factory/landing_qa_render.py (preview) and landing_render.py (top).
"""
import sys, os, math, json
from pathlib import Path
import bpy
from mathutils import Vector

FACTORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(FACTORY))
import landing_render as LR  # noqa: E402

DEVICE = os.environ.get("ROOMFIT_CYCLES_DEVICE", "OPTIX")
VIEWS = {"front": (1.15, -2.3, 1.0), "front0": (0.0, -2.6, .45), "side": (2.6, -.3, .7), "back": (-1.2, 2.3, 1.1), "low": (1.3, -2.4, .35)}


def setup():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    if DEVICE != "CPU":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = DEVICE
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == DEVICE
            scene.cycles.device = "GPU"
        except Exception:
            scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    return scene


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for it in list(coll):
            if it.users == 0:
                coll.remove(it)


def camera(scene):
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    return cam, cd


def open_parts():
    """QA: swing hinged doors 70 deg about their origin, pull drawers 25 cm, slide sliding doors."""
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.startswith(("door_", "drawer_")):
            continue
        o.rotation_mode = "XYZ"
        co = [v.co for v in o.data.vertices]
        xs = [c.x for c in co]
        zs = [c.z for c in co]
        ys = [c.y for c in co]
        if o.name.startswith("drawer_"):
            o.location += o.matrix_world.to_3x3() @ Vector((0, -.25, 0))
        elif (max(zs) - min(zs)) < .7 and min(zs) > -.01 and abs(min(xs) + max(xs)) < .02 and (max(xs) - min(xs)) > .3 and "flip" in o.get("kind", "flip"):
            o.rotation_euler.rotate_axis("X", math.radians(70))   # flap: origin on the bottom edge
        elif abs(min(xs) + max(xs)) < .02:
            o.location += o.matrix_world.to_3x3() @ Vector((-.4, 0, 0))   # sliding door
        else:
            sgn = -1 if (min(xs) + max(xs)) > 0 else 1
            o.rotation_euler.rotate_axis("Z", sgn * math.radians(70))


def preview(scene, job):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    if job.get("open"):
        bpy.context.view_layer.update()
        open_parts()
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = LR.mesh_bounds(meshes)
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    world = bpy.data.worlds.new("warm")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.95, .84, .7, 1)
    bg.inputs["Strength"].default_value = .4
    scene.world = world
    scene.render.film_transparent = False
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.cycles.samples = 64
    # floor + backdrop cove (wall items get a wall behind them)
    bpy.ops.mesh.primitive_plane_add(size=m * 40, location=(c.x, c.y, lo.z))
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.42, .33, .25, 1)
    b.inputs["Roughness"].default_value = .75
    floor.data.materials.append(fm)
    if job.get("wall"):
        bpy.ops.mesh.primitive_plane_add(size=m * 40, location=(c.x, hi.y + .0005, c.z), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.materials.append(fm)
    for loc, energy, sz, col in (((m * 1.6, -m * 1.5, m * 2.2), 140, m * 1.4, (1, .85, .68)),
                                 ((-m * 1.8, -m * .9, m * 1.1), 50, m * 1.8, (.93, .92, .9)),
                                 ((-m * .4, m * 1.8, m * 1.8), 60, m, (1, .88, .74))):
        bpy.ops.object.light_add(type="AREA", location=c + Vector(loc))
        L = bpy.context.object
        L.data.energy = energy * m * m
        L.data.size = sz
        L.data.color = col
        L.rotation_euler = (c - L.location).to_track_quat("-Z", "Y").to_euler()
    cam, cd = camera(scene)
    cd.lens = 70
    scene.render.resolution_x = scene.render.resolution_y = job.get("res", 1024)
    for i, v in enumerate(job.get("views", ["front"])):
        d = Vector(VIEWS[v]).normalized()
        r = size.length / 2
        dist = r / math.sin(math.atan(18 / 70)) * 1.02
        cam.location = c + d * dist
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        cd.clip_start, cd.clip_end = dist / 100, dist * 10
        scene.render.filepath = job["preview"] if i == 0 else job["preview"].replace(".png", f"_{v}.png")
        bpy.ops.render.render(write_still=True)


def top(scene, job):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = LR.mesh_bounds(meshes)
    size = hi - lo
    world = bpy.data.worlds.new("studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.7, .74, .78, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .25
    scene.world = world
    scene.render.film_transparent = True
    scene.view_settings.look = "None"
    scene.cycles.samples = 32
    LR.lights(lo, hi)
    cam, cd = camera(scene)
    cd.type = "ORTHO"
    longest = 1024
    scene.render.resolution_x = max(4, round(longest * size.x / max(size.x, size.y)))
    scene.render.resolution_y = max(4, round(longest * size.y / max(size.x, size.y)))
    cam.location = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z + max(size) * 2)
    cam.rotation_euler = (0, 0, 0)
    cd.ortho_scale = max(size.x, size.y) * 1.002
    cd.clip_end = max(size) * 10
    scene.render.filepath = job["top"]
    bpy.ops.render.render(write_still=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    scene = setup()
    for job in jobs:
        if job.get("preview"):
            preview(scene, job)
        if job.get("top"):
            top(scene, job)
        print("STORAGE_RENDERED", job["id"], flush=True)


if __name__ == "__main__":
    main()

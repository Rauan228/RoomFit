"""Visual QA renders for the landing model pack (warm studio, 3/4 front view).

    blender -b --python-exit-code 1 -P asset_factory/landing_qa_render.py -- <out_dir> [--views front,top,back,side] [--res 640] <model.glb|.gltf> ...

Imports each shipped file as is (meshopt GLBs are read through the *mid* copy, i.e. the
same geometry and WebP textures without the meshopt wrapper, because Blender's importer
cannot decode EXT_meshopt_compression) and renders <out_dir>/<name>.png (first view) or
<name>_<view>.png. Camera convention: glTF +Z (front) = Blender -Y; the default view
looks at the front-right corner from above, so a correctly oriented model shows its
front. A warm floor receives shadows, so floating parts are visible.
"""
import sys, os, math
from pathlib import Path
import bpy
from mathutils import Vector

DEVICE = os.environ.get("ROOMFIT_CYCLES_DEVICE", "OPTIX")
VIEWS = {"front": (1.15, -2.3, 1.15), "front0": (0.0, -2.6, .55), "side": (2.6, 0.0, .7), "back": (-1.2, 2.3, 1.1), "top": (0.0, -0.001, 3.0), "low": (1.3, -2.4, .35)}


def setup():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = DEVICE
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == DEVICE
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("warm")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.95, .82, .66, 1)
    bg.inputs["Strength"].default_value = .35
    scene.world = world
    return scene


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def render(scene, path, out_dir, views, res):
    clear()
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = bounds(meshes)
    size = hi - lo
    m = max(size)
    c = (lo + hi) / 2
    # warm floor (shadow + bounce) at the model's lowest point, big backdrop
    bpy.ops.mesh.primitive_plane_add(size=m * 40, location=(c.x, c.y, lo.z))
    floor = bpy.context.object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.36, .27, .2, 1)
    b.inputs["Roughness"].default_value = .7
    floor.data.materials.append(fm)
    # key (warm, front-right), fill (cool-ish, left), rim (back)
    for loc, energy, size_l, col in (((m * 1.6, -m * 1.4, m * 2.2), 140, m * 1.4, (1, .82, .62)),
                                       ((-m * 1.8, -m * .6, m * 1.1), 45, m * 1.8, (.92, .9, .88)),
                                       ((-m * .4, m * 1.8, m * 1.8), 70, m, (1, .86, .7))):
        bpy.ops.object.light_add(type="AREA", location=c + Vector(loc))
        L = bpy.context.object
        L.data.energy = energy * m * m
        L.data.size = size_l
        L.data.color = col
        L.rotation_euler = (c - L.location).to_track_quat("-Z", "Y").to_euler()
    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    cd.lens = 70
    scene.render.resolution_x = scene.render.resolution_y = res
    name = Path(path).stem
    for i, v in enumerate(views):
        d = Vector(VIEWS[v]).normalized()
        # distance so the bounding sphere fits the 70 mm lens
        r = size.length / 2
        dist = r / math.sin(math.atan(18 / 70)) * 1.08
        cam.location = c + d * dist
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        cd.clip_start, cd.clip_end = dist / 100, dist * 10
        scene.render.filepath = str(Path(out_dir) / (f"{name}.png" if i == 0 else f"{name}_{v}.png"))
        bpy.ops.render.render(write_still=True)
    print("QA_RENDERED", name, [round(x * 1000) for x in size])


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out_dir = Path(args.pop(0))
    views, res = ["front"], 640
    if "--views" in args:
        i = args.index("--views"); views = args[i + 1].split(","); del args[i:i + 2]
    if "--res" in args:
        i = args.index("--res"); res = int(args[i + 1]); del args[i:i + 2]
    out_dir.mkdir(parents=True, exist_ok=True)
    scene = setup()
    for p in args:
        render(scene, p, out_dir, views, res)


if __name__ == "__main__":
    main()

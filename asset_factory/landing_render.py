"""Top views, footprint outlines and previews for the landing model pack.

    blender -b --python-exit-code 1 -P asset_factory/landing_render.py -- <jobs.json>

jobs.json: [{"id", "glb", "top_png", "outline_json", "iso_png", "preview_dir"?}]
The GLB (WebP textures, no meshopt) is imported as is, so every image is made from
the geometry that ships. Lighting, colour management and the orthographic frame
copy blender_generate.main() (the studio library): the top view spans exactly the
model's width x depth, image top = back (-Z), image right = +X.

Outlines: alpha of a 1024 px top render -> marching squares -> outer rings ->
Douglas-Peucker (<= 64 points per ring) -> millimetres relative to the pivot
(x right, z toward the front).
"""
import sys, json, math, os
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

DEVICE = os.environ.get("ROOMFIT_CYCLES_DEVICE", "CPU")


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def setup_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    if DEVICE != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = DEVICE
        prefs.get_devices()
        for item in prefs.devices:
            item.use = item.type == DEVICE
        scene.cycles.device = "GPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.seed = 17
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("RoomFit studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.7, .74, .78, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .25
    scene.world = world
    return scene


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    lo = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    return lo, hi


def mesh_bounds(objs):
    allp = []
    for o in objs:
        if o.type != "MESH":
            continue
        co = np.zeros(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        M = np.array(o.matrix_world)
        allp.append(co @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(allp)
    return Vector(P.min(axis=0)), Vector(P.max(axis=0))


def lights(lo, hi):
    """Studio rig of blender_generate.main(), placed around the model's own bounds."""
    size = hi - lo
    max_dim = max(size)
    base = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    made = []
    for n, (position, energy, sz) in enumerate([((max_dim * 1.2, -max_dim, max_dim * 2), 75 * max_dim ** 2, max_dim * 1.6), ((-max_dim, -max_dim * .2, max_dim), 32 * max_dim ** 2, max_dim), ((0, max_dim, max_dim * 1.6), 46 * max_dim ** 2, max_dim)]):
        bpy.ops.object.light_add(type="AREA", location=base + Vector(position))
        light = bpy.context.object
        light.data.energy = energy
        light.data.shape = "DISK"
        light.data.size = sz
        light.rotation_euler = (base + Vector((0, 0, size.z / 2)) - light.location).to_track_quat("-Z", "Y").to_euler()
        made.append(light)
    return made


def load_alpha(path):
    img = bpy.data.images.load(str(path))
    w, h = img.size
    px = np.zeros(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1, :, 3]  # row 0 = top of the image


def march(mask):
    """Closed contour loops (lists of (row, col) in pixel units) of a binary mask."""
    P = np.pad(mask.astype(np.uint8), 1)
    tl, tr, br, bl = P[:-1, :-1], P[:-1, 1:], P[1:, 1:], P[1:, :-1]
    case = tl * 8 + tr * 4 + br * 2 + bl
    I, J = np.nonzero((case > 0) & (case < 15))
    # edge midpoints in pixel-centre space of the unpadded image
    def T(i, j): return (i - .5, j)
    def R(i, j): return (i, j + .5)
    def B(i, j): return (i + .5, j)
    def L(i, j): return (i, j - .5)
    table = {1: [(L, B)], 2: [(B, R)], 3: [(L, R)], 4: [(T, R)], 5: [(L, T), (B, R)], 6: [(T, B)], 7: [(L, T)],
             8: [(L, T)], 9: [(T, B)], 10: [(T, R), (L, B)], 11: [(T, R)], 12: [(L, R)], 13: [(B, R)], 14: [(L, B)]}
    adj = {}
    for i, j in zip(I.tolist(), J.tolist()):
        for a, b in table[int(case[i, j])]:
            # cell (i, j) of the padded grid spans pixel centres (i-1 .. i, j-1 .. j)
            pa, pb = a(i, j - 0), b(i, j - 0)
            pa = (pa[0] - .0, pa[1] - .0)
            adj.setdefault(pa, []).append(pb)
            adj.setdefault(pb, []).append(pa)
    loops, seen = [], set()
    for start in adj:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [p for p in adj[cur] if p != prev and p not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) > 8:
            loops.append(np.array(loop))
    return loops


def area(r):
    x, y = r[:, 1], r[:, 0]
    return .5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def inside(pt, ring):
    x, y = pt
    xs, ys = ring[:, 0], ring[:, 1]
    xs2, ys2 = np.roll(xs, -1), np.roll(ys, -1)
    cond = (ys > y) != (ys2 > y)
    xint = xs + (y - ys) * (xs2 - xs) / np.where(ys2 - ys == 0, 1e-12, ys2 - ys)
    return bool(np.sum(cond & (x < xint)) % 2)


def dp(points, eps):
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    ab = b - a
    n = np.linalg.norm(ab)
    if n < 1e-12:
        d = np.linalg.norm(points - a, axis=1)
    else:
        d = np.abs(np.cross(ab, points - a)) / n
    k = int(np.argmax(d))
    if d[k] > eps:
        return np.vstack((dp(points[:k + 1], eps)[:-1], dp(points[k:], eps)))
    return np.vstack((a, b))


def simplify_ring(ring, eps, limit=64):
    # split the closed ring at its two farthest points so DP keeps both ends
    far = int(np.argmax(np.linalg.norm(ring - ring[0], axis=1)))
    while True:
        a = dp(ring[:far + 1], eps)
        b = dp(np.vstack((ring[far:], ring[:1])), eps)
        out = np.vstack((a[:-1], b[:-1]))
        if len(out) <= limit:
            return out
        eps *= 1.3


def outlines(alpha, frame):
    """frame = (x0, z0, w, d) metres; returns rings in mm [[x, z], ...] (outer only)."""
    h, w = alpha.shape
    loops = march(alpha > .5)
    x0, z0, fw, fd = frame
    rings = []
    for lp in loops:
        xy = np.column_stack(((x0 + lp[:, 1] / w * fw) * 1000, (z0 + lp[:, 0] / h * fd) * 1000))
        rings.append(xy)
    if not rings:
        return []
    areas = [abs(area(r[:, ::-1])) for r in rings]
    big = max(areas)
    keep = []
    for k, r in enumerate(rings):
        if areas[k] < big * .004:
            continue
        depth = sum(1 for m, o in enumerate(rings) if m != k and areas[m] > areas[k] and inside(r[0], o))
        if depth % 2 == 0:
            keep.append(r)
    eps = max(fw, fd) * 1000 * .0035
    out = []
    for r in keep:
        s = simplify_ring(r, eps)
        # counter-clockwise in (x right, z front) viewed from above = clockwise in image; normalise
        if area(s[:, ::-1]) < 0:
            s = s[::-1]
        out.append([[round(float(x), 1), round(float(z), 1)] for x, z in s])
    return out


def render_job(scene, job):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    objs = [o for o in bpy.data.objects if o.type in ("MESH", "EMPTY")]
    meshes = [o for o in objs if o.type == "MESH"]
    bpy.context.view_layer.update()
    lo, hi = mesh_bounds(meshes)
    size = hi - lo
    rig = lights(lo, hi)
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    cam_data.type = "ORTHO"
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    # top view, library framing
    longest = 1024
    scene.render.resolution_x = max(4, round(longest * size.x / max(size.x, size.y)))
    scene.render.resolution_y = max(4, round(longest * size.y / max(size.x, size.y)))
    cam.location = (cx, cy, hi.z + max(size) * 2)
    cam.rotation_euler = (0, 0, 0)
    cam_data.ortho_scale = max(size.x, size.y) * 1.002
    cam_data.clip_end = max(size) * 10
    scene.cycles.samples = 24
    scene.render.filepath = job["top_png"]
    bpy.ops.render.render(write_still=True)
    fw = cam_data.ortho_scale * scene.render.resolution_x / max(scene.render.resolution_x, scene.render.resolution_y)
    fd = cam_data.ortho_scale * scene.render.resolution_y / max(scene.render.resolution_x, scene.render.resolution_y)
    # Blender -Y = glTF +Z (front). Image top = Blender +Y = back.
    frame = (cx - fw / 2, -(cy + fd / 2), fw, fd)
    rings = outlines(load_alpha(job["top_png"]), frame)
    Path(job["outline_json"]).write_text(json.dumps({
        "rings_mm": rings,
        "bounds_mm": {"min": [round(lo.x * 1000, 1), round(lo.z * 1000, 1), round(-hi.y * 1000, 1)], "max": [round(hi.x * 1000, 1), round(hi.z * 1000, 1), round(-lo.y * 1000, 1)]},
        "frame_mm": [round(v * 1000, 2) for v in frame],
    }))
    if job.get("wire"):
        # review renders show the LINES node as thin gold tubes; the triangle twin is hidden
        for o in [o for o in bpy.data.objects if o.type == "MESH"]:
            if len(o.data.polygons):
                o.hide_render = True
                continue
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.convert(target="CURVE")
            o = bpy.context.view_layer.objects.active
            o.data.bevel_depth = .0016
            mat = bpy.data.materials.new("wire_preview")
            mat.use_nodes = True
            b = mat.node_tree.nodes.get("Principled BSDF")
            b.inputs["Base Color"].default_value = (.66, .43, .2, 1)
            b.inputs["Emission Color"].default_value = (.66, .43, .2, 1)
            b.inputs["Emission Strength"].default_value = 1.5
            o.data.materials.clear()
            o.data.materials.append(mat)
    # isometric review views (front-right, like the library previews) with a shadow catcher
    bpy.ops.mesh.primitive_plane_add(size=max(size) * 12, location=(cx, cy, lo.z))
    catcher = bpy.context.object
    catcher.is_shadow_catcher = True
    max_dim = max(size)
    centre = Vector((cx, cy, lo.z + size.z / 2))
    views = [("iso", (2.4, -2.8, 2.0), job["iso_png"], 384)]
    if job.get("preview_dir"):
        d = job["preview_dir"]
        views += [(f"{d}/{job['id']}_a", (2.4, -2.8, 1.6), None, 640), (f"{d}/{job['id']}_b", (-2.6, -2.2, 1.2), None, 640),
                  (f"{d}/{job['id']}_c", (0.0, -3.5, .55), None, 640), (f"{d}/{job['id']}_d", (2.0, 2.6, 2.2), None, 640)]
    scene.cycles.samples = 64
    for name, (a, b, c), path, res in views:
        cam.location = centre + Vector((a, b, c)) * max_dim
        cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam_data.ortho_scale = max_dim * 1.5
        scene.render.resolution_x = scene.render.resolution_y = res
        scene.render.filepath = path or (name + ".png")
        bpy.ops.render.render(write_still=True)
    print("LANDING_RENDERED", job["id"], len(rings), [len(r) for r in rings])


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    scene = setup_scene()
    for job in jobs:
        render_job(scene, job)


if __name__ == "__main__":
    main()

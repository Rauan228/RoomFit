"""RoomFit landing props: procedural Blender models for the landing page 3D scenes.

Run headless (see landing/public/models/README.md; normally via landing_pack.py):

    blender -b --python-exit-code 1 -P asset_factory/landing_props.py -- <out_dir> [--only id,id] [--armchair <armchair.glb>]

Writes raw (unoptimised) GLBs to <out_dir>/<id>.glb. Geometry helpers, PBR materials
and procedural textures are shared with the studio library (blender_studio.py,
textures/studio-v1), so the props light and read like the 26 catalogue models.

Authoring coordinates as in the studio library: X = width (right), Y = up,
Z = depth (+Z = front), metres; Blender receives (x, -z, y). Pivot = bottom centre,
except pendant-lamp (top centre = ceiling attachment). Wall-mounted items (window,
door, wall-art) have Z = 0 on the wall centre plane / back face as documented in
the README. Named nodes are listed in NODES below and checked after export.
"""
import sys, math, json
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector

FACTORY = Path(__file__).resolve().parent
sys.path.insert(0, str(FACTORY))
import blender_generate as C
import blender_studio as S

# Additional finishes in the same LIBRARY format as the studio materials.
S.LIBRARY.update({
    "case_gold": dict(color="#c8a067", rough=.32, metal=1, tex="brushed", tile=(.03, .03), normal=.15),
    "grip": dict(color="#1f2022", rough=.82, tex="powder", tile=(.02, .02), normal=.6),
    "steel": dict(color="#d6d6d3", rough=.22, metal=1, tex="brushed", tile=(.03, .03), normal=.15),
    "titanium": dict(color="#47443f", rough=.3, metal=1, tex="brushed", tile=(.02, .02), normal=.12),
    "back_glass": dict(color="#2b2a28", rough=.38, coat=(1, .05)),
    "lens": dict(color="#07080a", rough=.03, coat=(1, .01)),
    "frame_dark": dict(color="#2e2c2a", rough=.45, tex="powder", tile=(.05, .05), normal=.25),
    "gasket": dict(color="#151617", rough=.7),
    "linen_curtain": dict(color="#cdbb9f", rough=.95, tex="linen", tile=(.05, .05), normal=.7, sheen=.22),
    "velvet_emerald": dict(color="#1f3d28", rough=.8, tex="velvet", tile=(.16, .16), normal=.6, sheen=.55),
    "walnut": dict(color="#5e3d28", rough=.5, tex="oak", tile=(.9, .6), normal=.45),
    "walnut_end": dict(color="#5e3d28", rough=.6, tex="endgrain", tile=(.2, .2), normal=.5),
    "dry_stem": dict(color="#8a7155", rough=.85, tex="oak", tile=(.25, .1), normal=.6),
    "dry_bud": dict(color="#d9c7a6", rough=.95, tex="linen", tile=(.02, .02), normal=.4, sheen=.2),
    "pages": dict(color="#efe6d2", rough=.9),
    "bulb_warm": dict(color="#ffe2b0", rough=.2, emit=2.0),
})

OUT_DIR = Path(".")
NODES = {
    "tape-measure": ["case", "tape", "hook"],
    "phone": ["body", "screen"],
    "window": ["frame", "sill", "rod", "curtain_left", "curtain_right"],
    "door": ["frame", "leaf"],
    "wall-art": ["frame", "print"],
    "decor-set": ["books", "vase", "branches"],
    "pendant-lamp": ["canopy", "cable", "shade", "bulb"],
    "armchair-velvet": [],
    "armchair-wire": ["wire"],
}


# --------------------------------------------------------------------------- helpers
def to_blender(p):
    return Vector((p[0], -p[2], p[1]))


def image_material(name, rgba, rough=.5, metal=0.0, emission=None, coat=None, slot=None):
    """Material whose base colour (or emission) is a generated image. rgba: (H, W, 4)
    floats in sRGB, row 0 = bottom (Blender / UV v = 0)."""
    h, w, _ = rgba.shape
    img = bpy.data.images.new(name + "_albedo", width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).reshape(-1))
    img.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = slot or name
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Cubic"
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emission:
        bsdf.inputs["Base Color"].default_value = C.rgb("#050506")
        links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    else:
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if coat:
        bsdf.inputs["Coat Weight"].default_value = coat[0]
        bsdf.inputs["Coat Roughness"].default_value = coat[1]
    C.MATERIALS[name] = mat
    S.LIBRARY.setdefault(name, dict(color="#ffffff", rough=rough))
    return mat


def glass_material(name="glass", color="#dfe9e7", alpha=.16):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = name
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = C.rgb(color)
    bsdf.inputs["Roughness"].default_value = .03
    bsdf.inputs["Alpha"].default_value = alpha
    bsdf.inputs["Coat Weight"].default_value = 0
    try:
        mat.surface_render_method = "BLENDED"
    except AttributeError:
        mat.blend_method = "BLEND"
    C.MATERIALS[name] = mat
    S.LIBRARY.setdefault(name, dict(color=color, rough=.03))
    return mat


def fillet_poly(points, radii, n=8):
    """Closed polygon (u, v) with an individual fillet radius per corner (CCW)."""
    P = [np.asarray(p, float) for p in points]
    out = []
    m = len(P)
    for i in range(m):
        a, b, c = P[i - 1], P[i], P[(i + 1) % m]
        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        if r <= 0:
            out.append(tuple(b)); continue
        d1, d2 = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
        ang = math.acos(np.clip(np.dot(d1, d2), -1, 1))
        t = r / math.tan(ang / 2)
        p1, p2 = b + d1 * t, b + d2 * t
        bis = (d1 + d2) / np.linalg.norm(d1 + d2)
        centre = b + bis * (r / math.sin(ang / 2))
        a1, a2 = math.atan2(*(p1 - centre)[::-1]), math.atan2(*(p2 - centre)[::-1])
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        for k in range(n + 1):
            aa = a1 + da * k / n
            out.append((centre[0] + r * math.cos(aa), centre[1] + r * math.sin(aa)))
    return out


def rrect(w, h, r, n=8, cx=0.0, cy=0.0):
    return [(cx + x, cy + y) for x, y in fillet_poly([(w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, -h / 2)], r, n)]


def offset_poly(points, d):
    """Move a closed polygon's edges by d toward its interior (negative = outward)."""
    P = np.asarray(points, float)
    sgn = 1 if (np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1))) > 0 else -1
    out = []
    m = len(P)
    for i in range(m):
        a, b, c = P[i - 1], P[i], P[(i + 1) % m]
        e1, e2 = b - a, c - b
        n1 = np.array((-e1[1], e1[0])) / (np.linalg.norm(e1) + 1e-12) * sgn
        n2 = np.array((-e2[1], e2[0])) / (np.linalg.norm(e2) + 1e-12) * sgn
        n = n1 + n2
        n /= np.linalg.norm(n) + 1e-12
        out.append(tuple(b + n * d / max(.3, float(np.dot(n, n1)))))
    return out


def panel(name, outline, holes, thickness, offset, mat, plane="xy", bevel=.004, feature="frame"):
    """S.panel_curve with the outline kept exact: the curve bevel grows the 2D shape by
    `bevel`, so the outline is shrunk (and holes grown) by that amount first."""
    return S.panel_curve(name, offset_poly(outline, bevel), [offset_poly(h, -bevel) for h in holes], thickness, offset, mat, plane=plane, bevel=bevel, feature=feature)


def flat_fan(name, outline, z, mat, normal=1, uv_box=None):
    """Flat polygon in an XY plane at depth z (convex outline), UVs 0..1 over uv_box."""
    pts = np.asarray(outline, float)
    cx, cy = pts.mean(axis=0)
    x0, y0, x1, y1 = uv_box or (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())
    verts = [(cx, cy, z)] + [(x, y, z) for x, y in pts]
    uvs = [((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y, _ in verts]
    m = len(pts)
    faces = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)]
    norms = np.tile((0, 0, normal), (len(verts), 1))
    faces = S.orient_faces(np.array(verts), faces, norms)
    return S.emit(name, verts, faces, np.array(uvs), norms, (mat,), None, True, name)


def group(name, objs, origin=(0, 0, 0), parent=None):
    """Join objs into one mesh object `name` whose node origin is `origin` (authoring)."""
    objs = [o for o in objs if o is not None]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    obj.data.name = name
    o = to_blender(origin)
    obj.data.transform(Matrix.Translation(-o))
    obj.location = o
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.location = o - parent.location
    for k in list(obj.keys()):
        if k not in ("collision", "feature"):
            del obj[k]
    obj["feature"] = name
    return obj


def take(prefixes):
    """Objects created so far whose name starts with one of the prefixes."""
    return [o for o in list(bpy.context.scene.objects) if o.type == "MESH" and o.name.startswith(prefixes) and o.parent is None]


def reset():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.materials):
        for item in list(coll):
            coll.remove(item)
    C.OBJECTS[:] = []
    C.MATERIALS = {}
    S.SPEC = {"asset_id": "armchair", "material_variants": [{"color": "#4c5a3a", "roughness": .86}]}


# --------------------------------------------------------------------------- tape measure
DIGITS = {
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
}


def srgb_arr(hexc):
    return np.array([int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def tape_texture(length_cm=30, px_per_mm=8, height=152):
    """Yellow tape blade: mm/5 mm/cm ticks on both edges and cm numerals (red every 10).
    U = 0 at the case end ... 1 at the hook (0 cm), V = 1 on the back edge (-Z).
    Glyph 'up' points to -Z so the numbers read upright from the front (+Z)."""
    ss = 2  # supersampling for anti-aliased ticks and glyphs
    W, H = length_cm * 10 * px_per_mm * ss, height * ss
    ink = np.zeros((H, W))      # 1 = black
    red = np.zeros((H, W))
    ppm = px_per_mm * ss
    def col(mm):  # distance from hook (mm) -> column
        return int(round(W - mm * ppm))
    for mm in range(0, length_cm * 10 + 1):
        c = col(mm)
        L = .36 if mm % 10 == 0 else .24 if mm % 5 == 0 else .14
        wpx = max(2, int(ppm * (.2 if mm % 10 else .28)))
        c0, c1 = max(0, c - wpx // 2), min(W, c + wpx - wpx // 2)
        ink[int(H * (1 - L)):, c0:c1] = 1            # back edge (v near 1)
        ink[:int(H * L * .75), c0:c1] = 1 if mm % 5 == 0 else ink[:int(H * L * .75), c0:c1]
    scale = int(ppm * .62)
    gh = 7 * scale
    for cm in range(1, length_cm + 1):
        text = str(cm)
        gw = len(text) * 6 * scale - scale
        c_end = col(cm * 10) - int(ppm * .9)  # numerals sit just before the cm line (toward the hook)
        x0 = c_end - gw
        y_top = int(H * .5 + gh / 2) - int(H * .04)
        target = red if cm % 10 == 0 else ink
        for k, ch in enumerate(text):
            rows = DIGITS[ch].split()
            for r, row in enumerate(rows):
                for cc, bit in enumerate(row):
                    if bit == "1":
                        y1 = y_top - r * scale
                        xx = x0 + k * 6 * scale + cc * scale
                        target[y1 - scale:y1, xx:xx + scale] = 1
    # 10 cm boxes like real blades: a small red triangle marker on the back edge.
    for cm in range(10, length_cm + 1, 10):
        c = col(cm * 10)
        red[int(H * .66):int(H * .74), c - int(ppm * 3):c - int(ppm * .5)] = 1
    yellow, black, rd = srgb_arr("#f0c02c"), srgb_arr("#18181a"), srgb_arr("#c62b26")
    rng = np.random.default_rng(3)
    img = yellow[None, None, :] * np.ones((H, W, 1))
    img = img * (1 - ink[..., None]) + black[None, None, :] * ink[..., None]
    img = img * (1 - red[..., None]) + rd[None, None, :] * red[..., None]
    img = img.reshape(H // ss, ss, W // ss, ss, 3).mean(axis=(1, 3))
    return np.concatenate([img, np.ones(img.shape[:2] + (1,))], axis=-1)


def tape_measure():
    W, Hh, T = .070, .070, .035
    # case: outline in XY (front = +X where the blade exits low), thickness along Z
    core_t = .029
    outline = fillet_poly([(W / 2, 0), (W / 2, Hh), (-W / 2, Hh), (-W / 2, 0)], [.004, .012, .024, .006], 10)
    panel("case_core", outline, [], core_t, 0.0, "grip", plane="xy", bevel=.004, feature="case")
    inset = fillet_poly([(W / 2 - .006, .009), (W / 2 - .006, Hh - .006), (-W / 2 + .006, Hh - .006), (-W / 2 + .006, .006)], [.003, .008, .019, .004], 10)
    for s in (-1, 1):
        panel(f"case_plate_{s}", inset, [], .0032, s * (core_t / 2 + .0012), "case_gold", plane="xy", bevel=.0011, feature="case")
        # centre screw cap and a raised ring
        S.lathe(f"case_cap_{s}", [(0, 0), (.0085, 0), (.0095, .0008), (.0095, .0016), (.0085, .0021), (0, .0022)], (0, .033, s * (core_t / 2 + .0026)), "steel", 32, rot=(s * math.pi / 2, 0, 0), feature="case")
    # rubber feet / bottom and lock slider on top front
    S.rbox("case_lock", (.016, .006, .012), (W / 2 - .016, Hh + .0015, 0), .0025, "grip", feature="case")
    S.rbox("case_lock_rib", (.012, .0016, .0016), (W / 2 - .016, Hh + .0045, 0), .0007, "case_gold", feature="case")
    # blade mouth: steel guard around the exit slot on the front face
    S.rbox("case_mouth", (.004, .009, .024), (W / 2 + .0008, .0055, 0), .0014, "steel", feature="case")
    # belt clip on the back (-Z) face
    S.rbox("case_clip", (.016, .042, .0016), (-.004, .03, -(core_t / 2 + .0035)), .0007, "steel", feature="case")
    S.rbox("case_clip_mount", (.012, .008, .003), (-.004, .049, -(core_t / 2 + .0022)), .001, "steel", feature="case")
    case = group("case", take(("case_",)))

    # extended blade: node origin at the slot, blade along +X (scale.x animates the extension)
    L, bw, y0 = .30, .019, .0045
    nu, nv = 120, 9
    xs = np.linspace(0, L, nu)
    zs = np.linspace(-bw / 2, bw / 2, nv)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    cup = .0018 * (1 - (2 * Z / bw) ** 2)      # concave (cupped) cross-section
    Y = y0 - cup + .0009                        # edges a touch higher than the centre
    Sg = np.stack((X + W / 2 + .0028, Y, Z), axis=-1)
    uv = np.stack((X / L, (-Z + bw / 2) / bw), axis=-1)
    image_material("tape_blade", tape_texture(), rough=.34, coat=(.5, .08))
    S.cloth_slab("tape_blade", Sg, .0004, "tape_blade", uv, hem=2, feature="tape")
    tape = group("tape", take(("tape_",)), origin=(W / 2 + .0028, y0, 0))

    # hook: riveted plate on the blade end, bent down to the floor
    hx = W / 2 + .0028 + L
    S.rbox("hook_plate", (.012, .0007, .021), (hx - .006, y0 + .0012, 0), .0003, "steel", feature="hook")
    S.rbox("hook_lip", (.0009, y0 + .0012, .021), (hx + .00045, (y0 + .0012) / 2, 0), .0003, "steel", feature="hook")
    for zr in (-.005, .005):
        S.lathe(f"hook_rivet_{zr}", [(0, 0), (.0013, 0), (.0013, .0004), (.0008, .0008), (0, .0009)], (hx - .007, y0 + .0015, zr), "steel", 12, feature="hook")
    hook = group("hook", take(("hook_",)), origin=(hx, y0, 0))
    return [case, tape, hook]


# --------------------------------------------------------------------------- phone
def phone():
    W, H, T = .071, .147, .0078
    r = .0105
    body = rrect(W, H, r, 12, 0, H / 2)
    panel("body_frame", body, [], T - .0012, 0.0, "titanium", plane="xy", bevel=.0011, feature="body")
    glass = rrect(W - .0016, H - .0016, r - .0008, 12, 0, H / 2)
    panel("body_front_glass", glass, [], .0007, T / 2 - .00055, "glass_dark", plane="xy", bevel=.0003, feature="body")
    panel("body_back_glass", glass, [], .0007, -T / 2 + .00055, "back_glass", plane="xy", bevel=.0003, feature="body")
    # camera island (generic: two lenses + flash) at the back top-left
    isl = rrect(.026, .036, .007, 8, -W / 2 + .0055 + .013, H - .0055 - .018)
    panel("body_island", isl, [], .0012, -T / 2 - .0002, "back_glass", plane="xy", bevel=.0004, feature="body")
    for k, yy in enumerate((H - .0135, H - .0315)):
        c = (-W / 2 + .0185, yy, -T / 2 - .0008)
        S.lathe(f"body_lens_ring_{k}", [(0, 0), (.0062, 0), (.0066, .0004), (.0066, .0014), (.0058, .0016), (0, .0016)], c, "titanium", 32, rot=(-math.pi / 2, 0, 0), feature="body")
        S.lathe(f"body_lens_{k}", [(0, 0), (.0052, 0), (.0052, .0017), (.0035, .0019), (0, .0019)], c, "lens", 32, rot=(-math.pi / 2, 0, 0), feature="body")
    S.lathe("body_flash", [(0, 0), (.0022, 0), (.0022, .0013), (0, .0014)], (-W / 2 + .0275, H - .0225, -T / 2 - .0008), "plastic_white", 16, rot=(-math.pi / 2, 0, 0), feature="body")
    # buttons: power right, volume left; port and speaker grille at the bottom
    S.rbox("body_btn_power", (.0012, .016, .0028), (W / 2 + .0003, H - .045, 0), .0006, "titanium", feature="body")
    for k, yy in enumerate((H - .035, H - .052)):
        S.rbox(f"body_btn_vol_{k}", (.0012, .011, .0028), (-W / 2 - .0003, yy, 0), .0006, "titanium", feature="body")
    S.rbox("body_port", (.0088, .0012, .0032), (0, .00015, 0), .0012, "gasket", feature="body")
    for k in range(5):
        S.rbox(f"body_grille_{k}", (.0011, .0012, .0011), (.0095 + k * .0022, .0001, 0), .0005, "gasket", feature="body")
    # punch-hole selfie camera, slightly proud of the display
    S.lathe("body_punch", [(0, 0), (.0017, 0), (.0017, .00012), (0, .00012)], (0, H - .0105, T / 2 - .00016), "lens", 24, rot=(math.pi / 2, 0, 0), feature="body")
    body_obj = group("body", take(("body_",)))
    # screen: own mesh + own material 'screen', UV 0..1 over the display rectangle
    sw, sh = W - .0016 - .0034, H - .0016 - .0034
    scr = rrect(sw, sh, r - .0025, 12, 0, H / 2)
    ys = np.linspace(0, 1, 64)
    grad = np.zeros((256, 128, 4)); grad[..., 3] = 1
    v = np.linspace(0, 1, 256)[:, None]
    u = np.linspace(0, 1, 128)[None, :]
    glow = np.exp(-(((u - .5) / .55) ** 2 + ((v - .35) / .45) ** 2))
    for i, (lo, hi) in enumerate(zip(srgb_arr("#120f0c"), srgb_arr("#d4a36a"))):
        grad[..., i] = lo + (hi - lo) * glow ** 1.3 * .8
    image_material("screen", grad, rough=.06, emission=1.0, coat=(1, .02))
    flat_fan("screen", scr, T / 2 - .00017, "screen", uv_box=(-sw / 2, H / 2 - sh / 2, sw / 2, H / 2 + sh / 2))
    screen = [o for o in bpy.context.scene.objects if o.name == "screen"][0]
    screen.data.name = "screen"
    return [body_obj, screen]


# --------------------------------------------------------------------------- window
def window():
    glass_material()
    W, H, D = 1.40, 1.50, .07      # opening and frame depth (wall 0.12, Z = 0 on the wall centre)
    wall = .12
    f = .065
    outer = [(W / 2, 0), (W / 2, H), (-W / 2, H), (-W / 2, 0)]
    hole = [(W / 2 - f, f), (-W / 2 + f, f), (-W / 2 + f, H - f), (W / 2 - f, H - f)]
    panel("frame_outer", outer, [hole], D, 0.0, "frame_dark", plane="xy", bevel=.003, feature="frame")
    # two casement sashes with double glazing, gaskets and handles
    sw = (W - 2 * f) / 2
    sf = .062
    for k, sx in enumerate((-1, 1)):
        cx = sx * sw / 2
        so = rrect(sw - .002, H - 2 * f - .002, .002, 2, cx, H / 2)
        si = [(cx + sw / 2 - sf, f + sf), (cx - sw / 2 + sf, f + sf), (cx - sw / 2 + sf, H - f - sf), (cx + sw / 2 - sf, H - f - sf)]
        panel(f"frame_sash_{k}", so, [si], .056, .006, "frame_dark", plane="xy", bevel=.0025, feature="frame")
        gw, gh = sw - 2 * sf + .016, H - 2 * f - 2 * sf + .016
        panel(f"frame_gasket_{k}", rrect(gw + .006, gh + .006, .001, 1, cx, H / 2), [rrect(gw - .014, gh - .014, .001, 1, cx, H / 2)], .03, .006, "gasket", bevel=.002)
        S.rbox(f"frame_glass_{k}", (gw - .004, gh - .004, .026), (cx, H / 2, .006), .001, "glass", feature="glass")
        # lever handle on the meeting stiles
        hx = cx - sx * (sw / 2 - sf / 2)
        S.rbox(f"frame_handle_base_{k}", (.03, .075, .012), (hx, H * .5, .034 + .006), .006, "steel", feature="handle")
        S.sweep(f"frame_handle_{k}", [(hx, H * .5 + .02, .045), (hx, H * .5 + .02, .06), (hx, H * .5 - .1, .062)], S.rrect_profile(.016, .01, .004, 2), up=(1, 0, 0), mat="steel", feature="handle")
    frame = group("frame", take(("frame_",)))
    # interior sill (stone) and exterior drip sill
    sill_d = wall / 2 + .05 + .005
    S.slab("sill_board", W + .10, sill_d, .022, .004, .004, (0, -.022, D / 2 - .005 + sill_d / 2), "stone", grain="x")
    S.rbox("sill_drip", (W + .06, .008, .075), (0, -.004, -D / 2 - .036), .003, "steel_graphite", rot=(-.12, 0, 0), feature="sill")
    sill = group("sill", take(("sill_",)))
    # curtain rod with brackets and finials
    ry, rz, rlen = H + .17, wall / 2 + .10, 2.20
    S.lathe("rod_tube", [(0, -rlen / 2), (.0095, -rlen / 2), (.0095, rlen / 2), (0, rlen / 2)], (0, ry, rz), "brass", 24, rot=(0, 0, -math.pi / 2), feature="rod")
    for sx in (-1, 1):
        S.lathe(f"rod_finial_{sx}", [(0, 0), (.012, 0), (.014, .006), (.022, .024), (.02, .036), (.01, .046), (0, .048)], (sx * rlen / 2, ry, rz), "brass", 24, rot=(0, 0, -sx * math.pi / 2), feature="rod")
        bx = sx * (rlen / 2 - .09)
        S.lathe(f"rod_rose_{sx}", [(0, 0), (.028, 0), (.03, .004), (.028, .008), (0, .009)], (bx, ry, wall / 2), "brass", 24, rot=(math.pi / 2, 0, 0), feature="rod")
        S.sweep(f"rod_arm_{sx}", [(bx, ry, wall / 2 + .006), (bx, ry, rz - .012), (bx, ry - .012, rz)], S.circle_profile(.006, 10), mat="brass", feature="rod")
    rod = group("rod", take(("rod_",)))
    # curtains: pleated linen from the rings to the floor (sill height 0.85 m assumed)
    floor_y = -.85 + .012
    top_y = ry - .035
    curtains = []
    rng = np.random.default_rng(12)
    for side, sx in (("left", -1), ("right", 1)):
        x_out, x_in = sx * (rlen / 2 - .05), sx * (W / 2 - .10)
        width = abs(x_out - x_in)
        nu, nv = 96, 26
        u = np.linspace(0, 1, nu)
        v = np.linspace(0, 1, nv)          # 0 = top ... 1 = hem
        U, V = np.meshgrid(u, v, indexing="ij")
        pleats = width / .11
        ph0, ph1, ph2 = rng.uniform(0, 2 * math.pi, 3)
        # irregular pleat spacing that slowly drifts down the drop, folds soften at the hem
        phase = 2 * math.pi * pleats * U + .55 * np.sin(2 * math.pi * 1.3 * U + ph0) + V * .9 * np.sin(2 * math.pi * .7 * U + ph1)
        wave = np.sin(phase) + .22 * np.sin(2 * phase + .6)
        amp = (.024 + .022 * V ** 1.4) * (1 + .28 * np.sin(2 * math.pi * 2.1 * U + ph2))
        amp *= np.where(U < .03, U / .03, 1) * .4 + .6    # stitched leading edges stay flatter
        flare = .07 * V ** 2 * (U - .5) * 2      # hem spreads a little more than the heading
        Xc = x_out + (x_in - x_out) * U + sx * flare * .5
        Yc = top_y + (floor_y - top_y) * V + .006 * V ** 3 * np.sin(phase)   # wavy hem line
        Zc = rz - .005 + amp * wave + .018 * V ** 2 + .012 * np.sin(2 * math.pi * .45 * U + ph1) * V
        Sg = np.stack((Xc, Yc, Zc), axis=-1)
        arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Sg[:, 0, ::2], axis=0), axis=1))])
        uv = np.stack((arc[:, None] * np.ones((1, nv)) / .06, (top_y - Yc) / .06), axis=-1)
        S.cloth_slab(f"curtain_{side}_cloth", Sg, .0025, "linen_curtain", uv, up_hint=(0, 0, 1), hem=3, feature="curtain")
        # rings on the rod at each pleat crest
        n_rings = int(pleats) + 1
        for k in range(n_rings):
            t = (k + .25) / pleats
            if t > 1:
                break
            x = x_out + (x_in - x_out) * t
            S.sweep(f"curtain_{side}_ring_{k}", [(x, ry + .018 * math.cos(a), rz + .018 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 18, endpoint=False)], S.circle_profile(.0025, 8), up=(1, 0, 0), mat="brass", closed=True, feature="curtain")
        curtains.append(group(f"curtain_{side}", take((f"curtain_{side}_",)), origin=(x_out, top_y, rz)))
    return [frame, sill, rod] + curtains


# --------------------------------------------------------------------------- door
def door():
    OW, OH, wall = .90, 2.10, .12
    cw = .05                      # casing width
    ox, oy = OW / 2 - cw, OH - cw  # opening half-width 0.40, opening height 2.05
    jt = .022
    for s in (-1, 1):
        outline = [(OW / 2, 0), (OW / 2, OH), (-OW / 2, OH), (-OW / 2, 0), (-ox, 0), (-ox, oy), (ox, oy), (ox, 0)]
        panel(f"frame_casing_{s}", outline, [], .014, s * (wall / 2 + .007), "paint_white", plane="xy", bevel=.003, feature="frame")
    for sx in (-1, 1):
        S.box(f"frame_jamb_{sx}", (jt, oy, wall), (sx * (ox - jt / 2), 0, 0), .0015, "paint_white", feature="frame")
        S.box(f"frame_stop_{sx}", (.012, oy - jt, .034), (sx * (ox - jt - .006), 0, -.012), .0015, "paint_white", feature="frame")
    S.box("frame_head", (2 * ox, jt, wall), (0, oy - jt, 0), .0015, "paint_white", feature="frame")
    S.box("frame_head_stop", (2 * (ox - jt), .012, .034), (0, oy - jt - .012, -.012), .0015, "paint_white", feature="frame")
    # strike plate on the latch jamb
    S.rbox("frame_strike", (.002, .06, .022), (ox - jt - .0005, 1.0, .03), .0005, "brass", feature="frame")
    frame = group("frame", take(("frame_",)))

    lw, lh, lt = 2 * (ox - jt) - .006, oy - jt - .003 - .008, .04
    hinge_x = -(ox - jt) + .003
    lz0 = .005                     # leaf back face (closes against the stops)
    lz1 = lz0 + lt                 # leaf front face (room side, +Z)
    cx = hinge_x + lw / 2
    S.rbox("leaf_slab", (lw, lh, lt), (cx, .008 + lh / 2, lz0 + lt / 2), .002, "oak", grain="y", feature="leaf")
    # applied shaker mouldings on both faces
    for s, zf in ((1, lz1), (-1, lz0)):
        for k, (y0, y1) in enumerate(((.17, .98), (1.12, lh - .1))):
            m = .12
            path = [(cx - lw / 2 + m, .008 + y0, zf), (cx + lw / 2 - m, .008 + y0, zf), (cx + lw / 2 - m, .008 + y1, zf), (cx - lw / 2 + m, .008 + y1, zf)]
            S.sweep(f"leaf_moulding_{s}_{k}", path, S.rrect_profile(.016, .008, .0025, 2), up=(0, 0, 1), mat="oak", closed=True, feature="leaf")
    # lever handles and roses on both faces, latch side opposite the hinge
    hx, hy = hinge_x + lw - .065, 1.0
    for s, zf in ((1, lz1), (-1, lz0)):
        rot = (s * math.pi / 2, 0, 0)
        S.lathe(f"leaf_rose_{s}", [(0, 0), (.026, 0), (.027, .003), (.025, .008), (.012, .01), (0, .01)], (hx, hy, zf), "brass", 32, rot=rot, feature="handle")
        S.sweep(f"leaf_lever_{s}", [(hx, hy, zf + s * .008), (hx, hy, zf + s * .052), (hx - .13, hy - .004, zf + s * .06)], S.rrect_profile(.018, .011, .005, 2), up=(0, 1, 0), mat="brass", feature="handle")
        S.lathe(f"leaf_escutcheon_{s}", [(0, 0), (.016, 0), (.016, .005), (.01, .007), (0, .007)], (hx, hy - .1, zf), "brass", 24, rot=rot, feature="handle")
    for y in (.25, 1.0, lh - .2):
        S.lathe(f"leaf_hinge_{y}", [(0, 0), (.006, 0), (.0075, .003), (.0075, .097), (.006, .1), (.003, .103), (0, .104)], (hinge_x - .002, y, lz1 - .002), "brass", 16, feature="hinge")
    leaf = group("leaf", take(("leaf_",)), origin=(hinge_x - .002, 0, lz1 - .002))
    return [frame, leaf]


# --------------------------------------------------------------------------- wall art
def art_texture(w=720, h=1020, seed=4):
    """Original abstract print: warm paper, terracotta sun arch, layered dunes and a line."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    u, v = xx / w, yy / h      # v = 0 bottom (Blender row order)
    paper = srgb_arr("#efe4d2")
    img = np.ones((h, w, 3)) * paper
    noise = rng.standard_normal((h // 4 + 1, w // 4 + 1))
    noise = np.kron(noise, np.ones((4, 4)))[:h, :w]
    def paint(mask, color, alpha=1.0):
        nonlocal img
        m = np.clip(mask, 0, 1)[..., None] * alpha
        img = img * (1 - m) + srgb_arr(color) * m
    soft = lambda d, e=.004: np.clip(.5 - d / e, 0, 1)
    # arch (rounded-top rectangle)
    ax, aw, ab, at = .5, .52, .30, .80
    r = aw / 2
    inside = (np.abs(u - ax) < r) & (v > ab) & (v < at - r * w / h)
    d_cap = np.hypot((u - ax), (v - (at - r * w / h)) * h / w) - r
    arch = np.maximum(soft(np.abs(u - ax) - r) * soft(ab - v) * (v < at - r * w / h), soft(d_cap) * (v >= at - r * w / h))
    paint(arch, "#d9b48a")
    # sun
    sun = soft(np.hypot(u - .58, (v - .58) * h / w) - .13)
    paint(sun, "#b8643f")
    # dunes
    for k, (base, amp, freq, ph, colr) in enumerate(((.42, .05, 1.3, .4, "#c98a5c"), (.33, .06, 1.0, 2.0, "#8e5a3c"), (.22, .04, 1.7, 1.0, "#5d4a3a"))):
        crest = base + amp * np.sin(2 * math.pi * freq * u + ph) + .015 * np.sin(9 * u + k)
        paint(soft(v - crest, .003) * (v > .12), colr)
    # fine gold line
    line = soft(np.abs(v - (.7 - .25 * u)) - .0015, .002) * (u > .12) * (u < .88)
    paint(line, "#c7a26a", .9)
    # border margin and paper grain
    margin = (u < .06) | (u > .94) | (v < .05) | (v > .95)
    img[margin] = paper
    img *= (1 + .025 * noise)[..., None]
    img = np.clip(img, 0, 1)
    return np.concatenate([img, np.ones((h, w, 1))], axis=-1)


def wall_art():
    W, H, D = .60, .80, .03
    fw = .022
    outer = [(W / 2, 0), (W / 2, H), (-W / 2, H), (-W / 2, 0)]
    hole = [(W / 2 - fw, fw), (-W / 2 + fw, fw), (-W / 2 + fw, H - fw), (W / 2 - fw, H - fw)]
    panel("frame_oak", outer, [hole], D, 0.0, "oak", plane="xy", bevel=.003, feature="frame")
    # recessed white mount board and the print behind it
    S.rbox("frame_mount", (W - 2 * fw + .004, H - 2 * fw + .004, .003), (0, H / 2, .004), .0005, "paper", feature="frame")
    S.rbox("frame_back", (W - .004, H - .004, .004), (0, H / 2, -D / 2 + .003), .001, "felt", feature="frame")
    frame = group("frame", take(("frame_",)))
    pw, ph = W - 2 * fw - .08, H - 2 * fw - .08
    image_material("print", art_texture(), rough=.85)
    flat_fan("print", rrect(pw, ph, .0005, 1, 0, H / 2), .0058, "print")
    pr = [o for o in bpy.context.scene.objects if o.name == "print"][0]
    pr.data.name = "print"
    return [frame, pr]


# --------------------------------------------------------------------------- decor set
def decor_set():
    rng = np.random.default_rng(8)
    y = 0.0
    books_spec = [(.235, .032, .172, "book_ink", -.05), (.215, .026, .158, "book_clay", .07), (.19, .022, .14, "book_sand", -.12)]
    for k, (bw, bt, bd, cover, yaw) in enumerate(books_spec):
        cx, cz = -.045 + rng.uniform(-.006, .006), -.01 + rng.uniform(-.006, .006)
        rot = (0, yaw, 0)
        R = S.euler(rot)
        at = lambda lx, ly, lz: tuple(np.array((cx, y, cz)) + R @ np.array((lx, ly, lz)))
        b = .0028                       # hardcover board thickness, spine on -X
        for n, yy in (("bottom", b / 2), ("top", bt - b / 2)):
            S.rbox(f"books_{k}_{n}", (bw, b, bd), at(0, yy, 0), .0012, cover, rot=rot, feature="books")
        S.rbox(f"books_{k}_spine", (b * 1.6, bt, bd), at(-bw / 2 + b * .8, bt / 2, 0), .0016, cover, rot=rot, feature="books")
        S.rbox(f"books_{k}_pages", (bw - .006, bt - 2 * b + .0004, bd - .006), at(.0005, bt / 2, 0), .0008, "pages", rot=rot, feature="books")
        y += bt
    books = group("books", take(("books_",)))
    vx, vz, vh = .095, .03, .17
    ctrl = [(.034, 0), (.05, .03), (.058, .07), (.052, .11), (.034, .14), (.018, .156), (.016, .165), (.019, vh)]
    prof = [(0, 0)] + catmull(ctrl, 6) + [(.0165, vh), (.013, .16), (0, .152)]
    S.lathe("vase_body", prof, (vx, 0, vz), "stoneware", 56, feature="vase")
    vase = group("vase", take(("vase_",)))
    # dry branches: a few stems with forks, tiny seed heads
    neck = np.array((vx, vh - .01, vz))
    k = 0
    def branch(p0, d, length, r, depth):
        nonlocal k
        pts = [p0]
        p = np.array(p0, float)
        dd = np.array(d, float)
        for i in range(5):
            dd = dd + rng.normal(0, .08, 3) * np.array((1, .3, 1))
            dd /= np.linalg.norm(dd)
            p = p + dd * length / 5
            pts.append(p.copy())
        S.sweep(f"branches_stem_{k}", pts, S.circle_profile(r, 6), mat="dry_stem", feature="branches")
        k += 1
        tip = pts[-1]
        S.lathe(f"branches_bud_{k}", [(0, -.008), (.004, -.005), (.0045, .002), (.003, .008), (0, .011)], tuple(tip), "dry_bud", 10, feature="branches")
        if depth > 0:
            for j in (1, 3):
                nd = (pts[j + 1] - pts[j]) / np.linalg.norm(pts[j + 1] - pts[j])
                side = np.cross(nd, (0, 1, 0)); side /= np.linalg.norm(side) + 1e-9
                sgn = 1 if j == 1 else -1
                branch(pts[j], nd + side * .9 * sgn + rng.normal(0, .15, 3), length * .45, r * .7, depth - 1)
    for ang, lean, ln in ((.3, .22, .3), (2.4, .3, .26), (4.3, .18, .33)):
        d = np.array((math.cos(ang) * lean, 1, math.sin(ang) * lean * .6))
        branch(neck, d / np.linalg.norm(d), ln, .0017, 1)
    branches = group("branches", take(("branches_",)))
    return [books, vase, branches]


def catmull(points, n):
    """Catmull-Rom samples through (r, y) control points (ends clamped)."""
    P = [np.array(p, float) for p in points]
    P = [P[0]] + P + [P[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)))
    out.append(tuple(P[-2]))
    return out


# --------------------------------------------------------------------------- pendant
def pendant_lamp():
    # pivot = top centre (ceiling); geometry hangs along -Y
    S.lathe("canopy_cup", [(0, -.03), (.05, -.03), (.052, -.027), (.055, -.004), (.054, 0), (0, 0)], (0, 0, 0), "brass", 48, feature="canopy")
    S.lathe("canopy_grip", [(0, -.042), (.007, -.042), (.008, -.03), (0, -.03)], (0, 0, 0), "brass", 16, feature="canopy")
    canopy = group("canopy", take(("canopy_",)))
    drop = .62
    S.lathe("cable_cord", [(0, -drop), (.0025, -drop), (.0025, -.042), (0, -.042)], (0, 0, 0), "felt", 10, feature="cable")
    cable = group("cable", take(("cable_",)))
    R, sh = .20, .17
    top = -drop
    S.lathe("shade_cap", [(0, top - .04), (.018, top - .04), (.018, top - .004), (.016, top), (0, top)], (0, 0, 0), "brass", 32, feature="shade")
    n = 18
    outer = [(.018 + (R - .018) * math.sin(a), top - .03 - (sh - .03) * (1 - math.cos(a))) for a in np.linspace(0, math.pi / 2, n)]
    outer = [(max(.014, r_), y) for r_, y in outer]
    rim_y = outer[-1][1]
    inner = [(r_ - .0015, y - .0012) for r_, y in outer]
    prof_out = [(R - .0002, rim_y - .006), (R + .0015, rim_y - .002)] + outer[::-1] + [(0, top - .028)]
    S.lathe("shade_outer", prof_out, (0, 0, 0), "brass", 72, feature="shade")
    S.lathe("shade_inner", [(0, top - .0312)] + inner + [(R - .0016, rim_y - .006)], (0, 0, 0), "paint_white", 72, feature="shade")
    shade = group("shade", take(("shade_",)))
    S.lathe("bulb_globe", [(0, top - .133), (.026, top - .125), (.034, top - .1), (.03, top - .075), (.012, top - .056), (0, top - .055)], (0, 0, 0), "bulb_warm", 32, collision=False, feature="bulb")
    bulb = group("bulb", take(("bulb_",)))
    return [canopy, cable, shade, bulb]


# --------------------------------------------------------------------------- armchair variants
def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    return [o for o in bpy.data.objects if o not in before]


def armchair_velvet(src):
    objs = import_glb(src)
    for m in bpy.data.materials:
        if m.name == "primary":
            m.name = "primary_catalogue"  # imported original; replaced below
    velvet = S.create_material("velvet_emerald")
    velvet.name = "primary"
    velvet["slot"] = "primary"  # recolourable like the catalogue armchair
    bsdf = velvet.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Sheen Tint"].default_value = (.12, .2, .13, 1)  # green-tinted velvet sheen (glTF sheenColor)
    bsdf.inputs["Sheen Roughness"].default_value = .4
    walnut = S.create_material("walnut")
    for o in objs:
        if o.type != "MESH":
            continue
        if o.name.startswith("scatter_cushion"):
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        for slot in o.material_slots:
            if slot.material and slot.material.get("slot") == "primary":
                slot.material = velvet
            elif slot.material and slot.material.get("slot") == "velvet_sand":
                slot.material = velvet
            elif slot.material and slot.material.get("slot") in ("oak", "oak_end"):
                slot.material = walnut
    return [o for o in bpy.data.objects if o.type in ("MESH", "EMPTY")]


def armchair_wire(src):
    """Low-poly twin of the catalogue armchair (same parts and proportions as
    blender_studio.sofa_family('armchair'), coarse quad grids), refitted to the
    catalogue bounding box. Two nodes: `wire` (triangles, for depth / fills) and
    `wire_lines` (glTF LINES of the quad edges only -> THREE.LineSegments, no diagonals)."""
    ref = [o for o in import_glb(src) if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in ref if not o.name.startswith("scatter_cushion")])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    C.OBJECTS[:] = []
    w, d, h = .8, .8, .9
    arm, leg_h, back_d, arm_h = .15, .16, .17, .63
    seat_bottom, inner = leg_h + .2, w - 2 * arm
    gold = "wire_gold"
    S.LIBRARY[gold] = dict(color="#d4af7c", rough=.4)
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * (w / 2 - .08), sz * (d / 2 - .08)
            base = np.array((x + sx * .025, 0, z + sz * .025))
            top = np.array((x, leg_h + .002, z))
            v = top - base
            L = float(np.linalg.norm(v)); v /= L
            rx = math.asin(np.clip(v[2], -1, 1)); rz = math.asin(np.clip(-v[0] / math.cos(rx), -1, 1))
            S.lathe(f"wire_leg_{sx}_{sz}", [(0, 0), (.014, 0), (.022, L), (0, L)], tuple(base), gold, 8, rot=(rx, 0, rz))
    S.box("wire_plinth", (inner + .02, seat_bottom - leg_h, d - .02), (0, leg_h, 0), .03, gold, seg=(3, 1, 3), K=1)
    for sx in (-1, 1):
        S.box(f"wire_arm_{sx}", (arm, arm_h - leg_h, d), (sx * (w / 2 - arm / 2), leg_h, 0), .055, gold, seg=(1, 3, 3), K=2)
    S.box("wire_back", (inner + .02, h - leg_h, back_d), (0, leg_h, -d / 2 + back_d / 2), .05, gold, seg=(4, 6, 1), K=1)
    seat_t, seat_d = .16, d - back_d - .015
    def crown(P, t=seat_t, ww=inner - .004, dd=seat_d):
        P = P.copy()
        a = np.clip(1 - (P[:, 0] / (ww / 2)) ** 2, 0, 1); b = np.clip(1 - (P[:, 2] / (dd / 2)) ** 2, 0, 1)
        P[:, 1] += .016 * (a * b) ** .7 * np.clip((P[:, 1] + t / 2) / t, 0, 1) ** 2
        return P
    S.rbox("wire_seat", (inner - .004, seat_t, seat_d), (0, seat_bottom + seat_t / 2, -d / 2 + back_d + seat_d / 2), .045, gold, seg=(3, 1, 4), K=2, deform=crown)
    seat_top = seat_bottom + seat_t
    hgt, t, lean = h - seat_top - .03, .19, math.radians(9)
    def lean_fn(P):
        P = P.copy()
        P[:, 2] -= (P[:, 1] + hgt / 2) * math.tan(lean)
        return P
    S.rbox("wire_back_cushion", (inner - .006, hgt, t), (0, seat_top - .003 + hgt / 2, -d / 2 + back_d + t / 2 + hgt * math.tan(lean) + .002), .06, gold, seg=(3, 3, 1), K=2, deform=lean_fn)
    obj = group("wire", take(("wire_",)))
    # refit to the catalogue armchair's measured bounds (Blender axes)
    co = np.zeros(len(obj.data.vertices) * 3); obj.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    l2, h2 = co.min(axis=0), co.max(axis=0)
    co = lo + (co - l2) * (hi - lo) / (h2 - l2)
    obj.location = (0, 0, 0)
    obj.data.vertices.foreach_set("co", co.reshape(-1)); obj.data.update()
    # merge seams between the six patches of every rounded box
    import bmesh
    bm = bmesh.new(); bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(obj.data); bm.free(); obj.data.update()
    mat = obj.data.materials[0]
    mat.name = "wire"; mat["slot"] = "wire"
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Emission Color"].default_value = C.rgb("#d4af7c")
    bsdf.inputs["Emission Strength"].default_value = 1.0
    # Quad edges for the `wire_lines` LINES node. Blender's glTF exporter drops loose
    # edges, so landing_optimize.mjs adds the primitive from this side file (glTF axes).
    co = np.array([tuple(v.co) for v in obj.data.vertices])
    gl = np.column_stack((co[:, 0], co[:, 2], -co[:, 1]))
    Path(OUT_DIR, "armchair-wire.lines.json").write_text(json.dumps({"node": "wire_lines", "material": "wire", "positions": np.round(gl, 6).reshape(-1).tolist(), "edges": [i for e in obj.data.edges for i in e.vertices]}))
    print("WIRE_FACES", len(obj.data.polygons), "EDGES", len(obj.data.edges))
    return [obj]


# --------------------------------------------------------------------------- export
BUILDERS = {
    "tape-measure": tape_measure, "phone": phone, "window": window, "door": door,
    "wall-art": wall_art, "decor-set": decor_set, "pendant-lamp": pendant_lamp,
}


def export(asset_id, roots, out):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        if o.parent is None and o != root:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/landing_props.py"
    root["license"] = "CC0-1.0"
    for o in bpy.data.objects:
        o.select_set(True)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92)
    names = {o.name for o in bpy.data.objects}
    missing = [n for n in NODES.get(asset_id, []) if n not in names]
    if missing:
        raise RuntimeError(f"{asset_id}: missing named nodes {missing}")
    print("LANDING_PROP", asset_id, out)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    global OUT_DIR
    out = Path(args[0])
    OUT_DIR = out
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(BUILDERS) + ["armchair-velvet", "armchair-wire"]
    armchair = Path(args[args.index("--armchair") + 1]) if "--armchair" in args else None
    for asset_id in only:
        reset()
        if asset_id in BUILDERS:
            roots = BUILDERS[asset_id]()
        elif asset_id == "armchair-velvet":
            roots = armchair_velvet(armchair)
        elif asset_id == "armchair-wire":
            roots = armchair_wire(armchair)
        else:
            raise ValueError(asset_id)
        export(asset_id, roots, out / f"{asset_id}.glb")


if __name__ == "__main__":
    main()

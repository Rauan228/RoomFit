"""Storage category generator (Blender). Run through build.py, or directly:

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/storage/gen.py -- <raw_dir> [--only id,id]

Writes <raw_dir>/<id>.glb (unoptimised) + <id>.meta.json. Reuses the materials and
geometry helpers of asset_factory/landing_build_v2.py (Poly Haven CC0 scans, rounded
boxes, lathes, tubes). Blender axes while authoring: X right, -Y = FRONT (glTF +Z), Z up.

Movable parts are separate nodes whose origin sits on the motion axis:
  door_N   hinged door: origin on the hinge line (bottom of the door, back face), rotates about +Y (glTF)
           sliding door (wardrobe-sliding-*): origin bottom-centre, slides along X
           flip door (tv-wall-unit door_1..3, shoe-cabinet door_*): origin on the bottom edge, rotates about X
  drawer_N origin bottom-centre of the front's back face, slides along glTF +Z
Everything else is joined into `body`.
"""
import sys, math, json
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
sys.path.insert(0, str(FACTORY))
sys.path.insert(0, str(HERE))
import landing_build_v2 as LB  # noqa: E402
import landing_props as LP  # noqa: E402
from models import MODELS  # noqa: E402

rbox, prism, lathe, tube, leg = LB.rbox, LB.prism, LB.lathe, LB.tube, LB.leg
ORIG = {}
T = .018      # board thickness
GAP = .003    # shadow gap between fronts


# =========================================================================== materials
def m_wood(kind="oak", color=None, name="primary", coat=.08, contrast=1.15):
    slot = "primary" if name == "primary" else name
    m = LB.wood(name, kind, color, slot=slot, size=1024, coat=coat, contrast=contrast)
    if name == "primary":
        ORIG["color"] = m["orig"]
    return m


def m_paint(color, name="primary", rough=.62):
    """Matte lacquer / melamine: near-flat albedo (low-contrast wood detail) so baseColorFactor drives the colour."""
    slot = "primary" if name == "primary" else name
    m = LB.pbr(name, "white_oak_veneer", color, rough=rough, nstr=.08, size=512, slot=slot, contrast=.12, rmap=False, coat=.04)
    LB.TILE[m.name] = 1.6
    if name == "primary":
        ORIG["color"] = color
    return m


def m_metal(name, color, rough=.35):
    return LB.plain(name, color, rough, 1)


def m_fabric(name, kind, color):
    return LB.fabric(name, kind, color, sheen=.2)


def m_mirror():
    return LB.plain("mirror", "#eef1f1", .025, 1)


# =========================================================================== object utilities
def bake(o):
    if o.matrix_basis != Matrix.Identity(4):
        o.data.transform(o.matrix_basis)
        o.matrix_basis = Matrix.Identity(4)
    return o


def node(name, objs, origin):
    """Movable part: join `objs` into one object whose origin = `origin` (motion axis)."""
    objs = [bake(o) for o in objs if o is not None]
    o = LB.join(name, objs, origin)
    return o


def xform(objs, M):
    for o in objs:
        o.matrix_basis = M @ o.matrix_basis
    return objs


def place(rot_z=0.0, loc=(0, 0, 0)):
    return Matrix.Translation(Vector(loc)) @ Matrix.Rotation(rot_z, 4, "Z")


# =========================================================================== handles (callbacks: f(x, y_front_face, z) -> [objs])
def h_bar(length, mat, vertical=True, r=.006, stand=.028):
    return lambda x, y, z: [LB.bar_pull("pull", x, z, y, length, mat, vertical=vertical, r=r, stand=stand)]


def h_knob(mat, scale=1.0):
    pr = [(0, 0), (.011, 0), (.012, .004), (.008, .012), (.015, .021), (.0145, .027), (.009, .029), (0, .0295)]
    pr = [(a * scale, b * scale) for a, b in pr]
    return lambda x, y, z: [lathe("knob", pr, mat, (x, y + .0005, z), 24, rot=(math.pi / 2, 0, 0))]


def h_edge(mat, length=.16):
    """Clip-on edge pull along the top edge of a front: thin plate + forward lip."""
    def f(x, y, z):
        return [rbox("edge_plate", (length, .002, .028), (x, y - .001, z - .014), mat, r=.0008, seg=1),
                rbox("edge_lip", (length, .022, .0025), (x, y - .011, z - .0013), mat, r=.001, seg=1)]
    return f


def h_tab(mat, length=.05):
    """Small horizontal pull (block) for low drawers/doors."""
    return lambda x, y, z: [rbox("tab", (length, .016, .012), (x, y - .008, z), mat, r=.004, seg=2)]


# =========================================================================== fronts
def front_panel(w, h, cx, z0, ydf, mat, t=T, style="flat"):
    """Front slab occupying y in [ydf, ydf + t] (ydf = front face)."""
    if style == "groove":     # integrated finger pull: recessed lip along the top edge
        g = .026
        lt = t * .42
        return [rbox("front", (w, t, h - g), (cx, ydf + t / 2, z0 + (h - g) / 2), mat, r=.0022, seg=2, grain=0),
                rbox("front_lip", (w, lt, g + .002), (cx, ydf + t - lt / 2, z0 + h - g / 2 - .001), mat, r=.0015, seg=2, grain=0)]
    return [rbox("front", (w, t, h), (cx, ydf + t / 2, z0 + h / 2), mat, r=.0022, seg=2, grain=0 if w > h else 2)]


def hinged_door(name, x0, x1, z0, z1, yf, mat, hinge="L", handle=None, hz=None, t=T, inset_mirror=None, glass=None, frame_mat=None):
    """Overlay hinged door in front of the carcass face y = yf. origin = hinge line (bottom, back face)."""
    yb = yf - .001
    ydf = yb - t
    w, h = x1 - x0, z1 - z0
    cx = (x0 + x1) / 2
    parts = []
    if glass is not None:      # framed glass door
        fw = .055
        fm = frame_mat or mat
        parts += [rbox("stile_l", (fw, t, h), (x0 + fw / 2, ydf + t / 2, z0 + h / 2), fm, r=.002, grain=2),
                  rbox("stile_r", (fw, t, h), (x1 - fw / 2, ydf + t / 2, z0 + h / 2), fm, r=.002, grain=2),
                  rbox("rail_b", (w - 2 * fw, t, fw), (cx, ydf + t / 2, z0 + fw / 2), fm, r=.002, grain=0),
                  rbox("rail_t", (w - 2 * fw, t, fw), (cx, ydf + t / 2, z1 - fw / 2), fm, r=.002, grain=0),
                  rbox("pane", (w - 2 * fw + .012, .004, h - 2 * fw + .012), (cx, ydf + t * .6, z0 + h / 2), glass, r=0, smooth=False)]
    else:
        parts += front_panel(w, h, cx, z0, ydf, mat, t)
    if inset_mirror is not None:
        m = .06
        parts.append(rbox("mirror", (w - 2 * m, .004, h - 2 * m), (cx, ydf - .002, z0 + h / 2), inset_mirror, r=.0015, seg=1, smooth=False))
        parts.append(rbox("mirror_bezel", (w - 2 * m + .012, .002, h - 2 * m + .012), (cx, ydf - .0008, z0 + h / 2), frame_mat or mat, r=.0008, seg=1))
    if handle:
        hx = x1 - .045 if hinge == "L" else x0 + .045
        parts += handle(hx, ydf, hz if hz is not None else z0 + h / 2)
    origin = (x0 if hinge == "L" else x1, yb, z0)
    return node(name, parts, origin)


def flip_door(name, x0, x1, z0, z1, yf, mat, handle=None, style="flat", t=T, hz=None, inner=None):
    """Flap hinged on its bottom edge (rotates about X)."""
    yb = yf - .001
    ydf = yb - t
    w, h = x1 - x0, z1 - z0
    cx = (x0 + x1) / 2
    parts = front_panel(w, h, cx, z0, ydf, mat, t, style)
    if handle:
        parts += handle(cx, ydf, hz if hz is not None else z1 - .03)
    if inner is not None:
        parts += inner(cx, w, z0, z1, yb)
    return node(name, parts, (cx, yb, z0))


def drawer(name, x0, x1, z0, z1, yf, mat, box_mat, depth, handle=None, style="flat", t=T, hz=None, box_w=None):
    yb = yf - .001
    ydf = yb - t
    w, h = x1 - x0, z1 - z0
    cx = (x0 + x1) / 2
    parts = front_panel(w, h, cx, z0, ydf, mat, t, style)
    bw = box_w if box_w else w - .07
    bh = max(.06, h - .06)
    bz = z0 + .025
    bd = depth
    for sx in (-1, 1):
        parts.append(rbox("box_side", (.012, bd, bh), (cx + sx * (bw / 2 - .006), yb + bd / 2, bz + bh / 2), box_mat, r=.001, seg=1, grain=1))
    parts.append(rbox("box_back", (bw - .024, .012, bh - .01), (cx, yb + bd - .006, bz + bh / 2 + .005), box_mat, r=.001, seg=1, grain=0))
    parts.append(rbox("box_front", (bw - .024, .012, bh - .01), (cx, yb + .006, bz + bh / 2 + .005), box_mat, r=.001, seg=1, grain=0))
    parts.append(rbox("box_bottom", (bw - .024, bd - .024, .006), (cx, yb + bd / 2, bz + .012), box_mat, r=0, smooth=False))
    if handle:
        parts += handle(cx, ydf, hz if hz is not None else (z1 - .03 if style != "groove" else z0 + h / 2))
    return node(name, parts, (cx, yb, z0))


# =========================================================================== carcass
def carcass(p, w, d, h, mat, base=.07, base_type="plinth", kick_mat=None, top_over=(0.0, 0.0), top_t=T, top_mat=None,
            back=True, back_mat=None, t=T, kick_inset=.045, bottom=True):
    """Box with its front face at y = -d/2 and back at +d/2. Returns (parts, z_in0, z_in1)."""
    parts = []
    sz0 = 0.0 if base_type == "plinth" else base
    sz1 = h - top_t
    for sx in (-1, 1):
        parts.append(rbox(f"{p}_side", (t, d, sz1 - sz0), (sx * (w / 2 - t / 2), 0, (sz0 + sz1) / 2), mat, r=.0022, grain=2))
    ox, oy = top_over
    parts.append(rbox(f"{p}_top", (w + 2 * ox, d + oy, top_t), (0, -oy / 2, h - top_t / 2), top_mat or mat, r=.0025 if not ox else .004, grain=0))
    zb = base if base_type == "plinth" else base
    if bottom:
        parts.append(rbox(f"{p}_bottom", (w - 2 * t, d - .006, t), (0, -.003, zb + t / 2), mat, r=.0015, grain=0))
    if base_type == "plinth" and base > 0:
        parts.append(rbox(f"{p}_kick", (w - 2 * t, t, base - .002), (0, -d / 2 + kick_inset, (base - .002) / 2), kick_mat or mat, r=.0015, grain=0))
        parts.append(rbox(f"{p}_kick_b", (w - 2 * t, t, base - .002), (0, d / 2 - .03, (base - .002) / 2), mat, r=.0015, grain=0))
    if back:
        parts.append(rbox(f"{p}_back", (w - 2 * t, .005, sz1 - zb - t), (0, d / 2 - .0045, (zb + t + sz1) / 2), back_mat or mat, r=0, smooth=False, grain=2))
    return parts, zb + t, sz1


def shelf(p, x0, x1, z, y0, y1, mat, t=T):
    return rbox(p, (x1 - x0, y1 - y0, t), ((x0 + x1) / 2, (y0 + y1) / 2, z + t / 2), mat, r=.0015, grain=0)


def rail(p, x0, x1, z, y, mat, r=.0095):
    parts = [tube(p, [(x0 + .004, y, z), (x1 - .004, y, z)], r, mat, segs=12)]
    for x in (x0 + .006, x1 - .006):
        parts.append(rbox(p + "_cup", (.012, .03, .03), (x, y, z), mat, r=.004, seg=2))
    return parts


def wardrobe_interior(p, x0, x1, zi0, zi1, y0, y1, mat, metal, rail_on=True, shelves=()):
    parts = [shelf(f"{p}_hat", x0, x1, zi1 - .36, y0, y1, mat)]
    for z in shelves:
        parts.append(shelf(f"{p}_sh", x0, x1, z, y0, y1, mat))
    if rail_on:
        parts += rail(f"{p}_rail", x0, x1, zi1 - .41, (y0 + y1) / 2, metal)
    return parts


def split(x0, x1, n, gap=GAP):
    """n equal fronts covering x0..x1 with `gap` between them and gap/2 at the ends."""
    w = (x1 - x0 - n * gap) / n
    return [(x0 + gap / 2 + i * (w + gap), x0 + gap / 2 + i * (w + gap) + w) for i in range(n)]


def legs_tapered(prefix, w, d, h, mat, inset=.045, r_top=.018, r_bot=.011, splay=.016, z_top=None):
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - inset), sy * (d / 2 - inset)
            out.append(leg(f"{prefix}_{sx}_{sy}", (x, y, (z_top or h) + .001), (x + sx * splay, y + sy * splay * .8, 0), r_top, r_bot, mat))
    return out


# =========================================================================== decor
def books(prefix, x0, x1, z, y, seed, hmax=.27, dmax=.22):
    return LB.books_row(prefix, x0, x1, z, y, dmax, hmax, LB.book_mats(6, seed), seed)


def book_stack(prefix, x, y, z, n, mats, w=.22, d=.16, seed=0):
    out = []
    for k in range(n):
        th = .026 + .009 * ((k + seed) % 2)
        out.append(rbox(f"{prefix}_{k}", (w - .015 * k, d - .008 * k, th), (x, y, z + th / 2), mats[(k + seed) % len(mats)], r=.002, rot=(0, 0, .05 * (k - n / 2))))
        z += th
    return out, z


# =========================================================================== builders
def b_wardrobe_2door():
    oak = m_wood("oak")
    inner = m_paint("#e9e3d8", name="interior")
    black = m_metal("handle_black", "#1f1f21", .4)
    chrome = m_metal("rail_chrome", "#cfd2d4", .2)
    w, d, h = 1.0, .58, 2.1
    body, zi0, zi1 = carcass("c", w, d - T - .001, h, oak, base=.07)
    yf = -(d - T - .001) / 2
    body = xform(body, place(loc=(0, (T + .001) / 2, 0)))
    yf += (T + .001) / 2
    body += [bake(o) for o in xform(wardrobe_interior("in", -w / 2 + T, w / 2 - T, zi0, zi1, yf + .002, (d - T) / 2 + (T + .001) / 2 - .01, inner, chrome,
                                                     shelves=(zi0 + .32,)), place())]
    nodes = []
    for i, (x0, x1) in enumerate(split(-w / 2, w / 2, 2)):
        nodes.append(hinged_door(f"door_{i + 1}", x0, x1, .07 + .002, h - .002, yf, oak, "L" if i == 0 else "R", h_bar(.42, black, r=.0065, stand=.03), hz=1.05))
    return body, nodes


def b_wardrobe_3door_mirror():
    pm = m_paint("#e8e2d8")
    inner = m_paint("#ebe5da", name="interior")
    brass = m_metal("brass", "#c3a26a", .3)
    chrome = m_metal("rail_chrome", "#cfd2d4", .2)
    mir = m_mirror()
    w, d, h = 1.5, .58, 2.2
    cw = .022
    body_d = d - T - .001 - cw
    body, zi0, zi1 = carcass("c", w, body_d, h - .045, pm, base=.08, top_over=(0.0, 0.0))
    body = xform(body, place(loc=(0, d / 2 - body_d / 2 - .0, 0)))
    yf = d / 2 - body_d
    # stepped cornice
    body += [rbox("cornice_a", (w + .02, body_d + .012, .02), (0, d / 2 - (body_d + .012) / 2, h - .045 + .01), pm, r=.004),
             rbox("cornice_b", (w + .05, body_d + .032, .025), (0, d / 2 - (body_d + .032) / 2, h - .0125), pm, r=.006)]
    body += [shelf("partition_shelf", -w / 2 + T, w / 2 - T, zi0 + .35, yf + .002, d / 2 - .01, inner)]
    body.append(rbox("partition", (T, body_d - .01, zi1 - zi0), (-w / 2 + w / 3, yf + (body_d - .01) / 2, (zi0 + zi1) / 2), inner, r=.001))
    body += wardrobe_interior("in", -w / 2 + w / 3 + T / 2, w / 2 - T, zi0, zi1, yf + .002, d / 2 - .01, inner, chrome)
    for z in (zi0 + .75, zi0 + 1.1, zi0 + 1.45):
        body.append(shelf("sh_l", -w / 2 + T, -w / 2 + w / 3 - T / 2, z, yf + .002, d / 2 - .01, inner))
    nodes = []
    for i, (x0, x1) in enumerate(split(-w / 2, w / 2, 3)):
        hinge = ["L", "L", "R"][i]
        nodes.append(hinged_door(f"door_{i + 1}", x0, x1, .08 + .002, h - .045 - .002, yf, pm, hinge, h_bar(.2, brass, r=.0055, stand=.026), hz=1.08,
                                 inset_mirror=mir if i == 1 else None, frame_mat=brass if i == 1 else None))
    return body, nodes


def sliding_wardrobe(w, n, infills, body_mat, frame, inner, chrome):
    d, h = .6, 2.4
    base = .06
    parts, zi0, zi1 = carcass("c", w, d, h, body_mat, base=base, kick_inset=.11)
    # carcass front zone for the doors: interior starts at y0
    y0 = -d / 2 + .085
    parts.append(rbox("rail_top", (w - 2 * T, .075, .014), (0, -d / 2 + .0425, h - T - .007), frame, r=.002))
    parts.append(rbox("rail_bottom", (w - 2 * T, .075, .006), (0, -d / 2 + .0425, zi0 + .003), frame, r=.0015))
    parts.append(rbox("face_frame", (w - 2 * T, .008, .06), (0, y0 + .004, h - T - .03), body_mat, r=.001))
    # interior: vertical partitions per door width, shelves + rail
    nb = n
    bx = np.linspace(-w / 2 + T, w / 2 - T, nb + 1)
    for k in range(1, nb):
        parts.append(rbox("partition", (T, d / 2 - y0 - .006, zi1 - zi0 - .06), (bx[k], (y0 + d / 2 - .006) / 2, zi0 + (zi1 - zi0 - .06) / 2), inner, r=.001))
    for k in range(nb):
        a, b = bx[k] + (T / 2 if k else 0), bx[k + 1] - (T / 2 if k < nb - 1 else 0)
        if k % 2 == 0:
            parts += wardrobe_interior(f"in{k}", a, b, zi0, zi1, y0, d / 2 - .006, inner, chrome)
        else:
            for z in np.linspace(zi0 + .3, zi1 - .36, 5):
                parts.append(shelf(f"sh{k}", a, b, z, y0, d / 2 - .006, inner))
    # doors
    W_in = w - 2 * T
    ov = .03
    dw = (W_in + (n - 1) * ov) / n
    z0, z1 = zi0 + .006, h - T - .016
    nodes = []
    for i in range(n):
        x0 = -w / 2 + T + i * (dw - ov)
        track = 1 if (i % 2 == 0) else 0       # alternate tracks (0 = front)
        yc = -d / 2 + (.06 if track else .024)
        nodes.append(sliding_door(f"door_{i + 1}", x0 + .001, x0 + dw - .001, z0, z1, yc, infills[i], frame))
    return parts, nodes


def sliding_door(name, x0, x1, z0, z1, yc, infill, frame):
    """Aluminium-framed sliding door centred on track y = yc; infill = list of (fraction_height, material)."""
    sw, td = .024, .034
    w, h = x1 - x0, z1 - z0
    cx = (x0 + x1) / 2
    parts = [rbox("stile", (sw, td, h), (x0 + sw / 2, yc, z0 + h / 2), frame, r=.004, seg=2),
             rbox("stile", (sw, td, h), (x1 - sw / 2, yc, z0 + h / 2), frame, r=.004, seg=2),
             rbox("rail_t", (w - 2 * sw, .02, .036), (cx, yc, z1 - .018), frame, r=.002),
             rbox("rail_b", (w - 2 * sw, .02, .06), (cx, yc, z0 + .03), frame, r=.002)]
    iz0, iz1 = z0 + .06, z1 - .036
    tot = sum(f for f, _ in infill)
    z = iz0
    for k, (f, mat) in enumerate(infill):
        hh = (iz1 - iz0) * f / tot
        if k:
            parts.append(rbox("divider", (w - 2 * sw, .016, .012), (cx, yc, z), frame, r=.002))
        th = .005 if mat.name.startswith("mirror") else .01
        parts.append(rbox("infill", (w - 2 * sw + .006, th, hh - .002), (cx, yc, z + hh / 2), mat, r=.001, seg=1, grain=2,
                          smooth=False if mat.name.startswith("mirror") else None))
        z += hh
    return node(name, parts, (cx, yc, z0))


def b_wardrobe_sliding_180():
    oak = m_wood("oak", "#c9a57c")
    inner = m_paint("#e6dfd3", name="interior")
    frame = m_metal("profile_black", "#232325", .45)
    chrome = m_metal("rail_chrome", "#cfd2d4", .2)
    mir = m_mirror()
    return sliding_wardrobe(1.8, 2, [[(1, oak)], [(1, mir)]], oak, frame, inner, chrome)


def b_wardrobe_sliding_240():
    pm = m_paint("#d8cdbf")
    inner = m_paint("#e9e3d8", name="interior")
    frame = m_metal("profile_silver", "#c4c6c8", .32)
    chrome = m_metal("rail_chrome", "#cfd2d4", .2)
    mir = m_mirror()
    side = [(1, pm), (1, pm), (1, pm)]
    return sliding_wardrobe(2.4, 3, [side, [(.12, pm), (1, mir), (.12, pm)], side], pm, frame, inner, chrome)


def b_wardrobe_corner():
    oak = m_wood("oak", "#d6bd98")
    inner = m_paint("#eae4d9", name="interior")
    black = m_metal("handle_black", "#1f1f21", .4)
    chrome = m_metal("rail_chrome", "#cfd2d4", .2)
    W, D, h, c, a = 1.7, 1.5, 2.2, .56, .9
    base = .07
    bd = c - T - .001   # carcass depth (doors in front)
    body, nodes = [], []

    def module(prefix, mw, n, hinges, M, first_id):
        parts, zi0, zi1 = carcass(prefix, mw, bd, h, oak, base=base)
        yf = -bd / 2
        parts += wardrobe_interior(prefix + "in", -mw / 2 + T, mw / 2 - T, zi0, zi1, yf + .002, bd / 2 - .01, inner, chrome)
        ds = []
        for i, (x0, x1) in enumerate(split(-mw / 2, mw / 2, n)):
            ds.append(hinged_door(f"door_{first_id + i}", x0, x1, base + .002, h - .002, yf, oak, hinges[i], h_bar(.36, black, r=.006), hz=1.06))
        # shift so that the doors are inside the module footprint depth c
        Mloc = M @ Matrix.Translation((0, (T + .001) / 2, 0))
        body.extend(xform(parts, Mloc))
        nodes.extend(xform(ds, Mloc))

    # right run along the back wall (y = D/2), x from -W/2 + a to W/2, doors face -Y
    mw_r = W - a
    module("r", mw_r, 2, ["L", "R"], place(0, (a / 2, D / 2 - c / 2, 0)), 2)
    # left run along the left wall (x = -W/2), y from D/2 - a to -D/2, doors face +X
    mw_l = D - a
    module("l", mw_l, 1, ["R"], place(math.pi / 2, (-W / 2 + c / 2, -a / 2, 0)), 4)
    # corner unit: pentagon, diagonal door between A and B
    X0, Y0 = -W / 2, D / 2
    A = (X0 + bd, Y0 - a)
    B = (X0 + a, Y0 - bd)
    poly = [(X0, Y0), (X0, Y0 - a), A, B, (X0 + a, Y0)]
    body.append(prism("corner_top", poly, h - T, h, oak, r=.0025))
    body.append(prism("corner_bottom", poly, base, base + T, oak, r=.0015))
    inset = LP.offset_poly(poly, .045)
    body.append(prism("corner_kick", [tuple(p) for p in inset], 0, base - .002, oak, r=.0015))
    for z in (base + T + .5, base + T + 1.0, h - .38):
        sp = LP.offset_poly(poly, .004)
        body.append(prism("corner_shelf", [tuple(p) for p in sp], z, z + T, inner, r=.0015))
    body.append(rbox("corner_back_y", (a - T, .005, h - base - 2 * T), (X0 + (a - T) / 2 + T * 0, Y0 - .0045, (base + T + h - T) / 2), oak, r=0, smooth=False))
    body.append(rbox("corner_back_x", (.005, a - .01, h - base - 2 * T), (X0 + .0045, Y0 - a / 2 - .005, (base + T + h - T) / 2), oak, r=0, smooth=False))
    # diagonal door
    L = math.dist(A, B)
    mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
    dd = hinged_door("door_1", -L / 2 + T + .003, L / 2 - T - .003, base + .002, h - .002, 0.0, oak, "L", h_bar(.36, black, r=.006), hz=1.06)
    xform([dd], place(math.pi / 4, (mid[0], mid[1], 0)))
    nodes.append(dd)
    return body, sorted(nodes, key=lambda o: o.name)


def hanger_garment(prefix, x, y, z_rod, length, mat, hanger_mat, seed=0, width=.42, thick=.05):
    parts = []
    hz = z_rod - .02
    pts = [(x, y - width / 2 + .02, hz - .06), (x, y, hz), (x, y + width / 2 - .02, hz - .06), (x, y - width / 2 + .02, hz - .06)]
    parts.append(tube(prefix + "_hanger", pts, .0035, hanger_mat, segs=6, closed=False))
    parts.append(tube(prefix + "_hook", [(x, y, hz), (x, y, z_rod + .012), (x, y + .012, z_rod + .018), (x, y + .02, z_rod + .004)], .0022, hanger_mat, segs=6))
    g = LB.pillow(prefix + "_garment", width, length, thick, mat, (x, y, hz - .05 - length / 2), (0, 0, math.pi / 2), seed=seed,
                  pinch=.035, nu=12, nv=18, wr=.004, corner=.35)
    # shoulders: narrow the top corners a little toward the hanger
    P = LB.verts_np(g)
    top = hz - .05
    t_ = np.clip((P[:, 2] - (top - .12)) / .12, 0, 1)
    P[:, 1] = y + (P[:, 1] - y) * (1 - .1 * t_ ** 2)
    LB.set_verts(g, P)
    parts.append(g)
    return parts


def b_shelving_walkin():
    oak = m_wood("oak", "#d0b48e")
    steel = m_metal("steel_black", "#1c1c1e", .42)
    chrome = m_metal("rail_chrome", "#cfd2d4", .2)
    fabs = [m_fabric("cloth_a", "linen", "#d9d2c5"), m_fabric("cloth_b", "jersey", "#3e4a5a"), m_fabric("cloth_c", "linen", "#a9603f"),
            m_fabric("cloth_d", "knit", "#8c8f7e"), m_fabric("cloth_e", "jersey", "#e9e6df")]
    hanger = LB.plain("hanger_wood", "#b88d5e", .5)
    w, d, h = 1.8, .45, 2.0
    bays = 3
    bw = w / bays
    fx = np.linspace(-w / 2 + .015, w / 2 - .015, bays + 1)
    parts = []
    st = .03
    for x in fx:   # ladder frames: two square posts + rungs
        for sy in (-1, 1):
            parts.append(rbox("post", (st, st, h), (x, sy * (d / 2 - st / 2), h / 2), steel, r=.003, seg=2))
        for z in (.05, h - .03):
            parts.append(rbox("rung", (.02, d - 2 * st, .02), (x, 0, z), steel, r=.002, seg=1))
        parts.append(rbox("foot", (.04, d, .01), (x, 0, .005), steel, r=.002, seg=1))
    board = .025

    def bay_shelf(k, z, depth=d - .01):
        a, b = fx[k] + st / 2 + .001, fx[k + 1] - st / 2 - .001
        return rbox("shelf", (b - a, depth, board), ((a + b) / 2, 0, z + board / 2), oak, r=.003, grain=0)

    # bay 0: top shelf + rod + shirts, bottom shelf with shoes
    parts += [bay_shelf(0, 1.72), bay_shelf(0, .22)]
    parts += rail("rod0", fx[0] + st / 2, fx[1] - st / 2, 1.62, 0, chrome, r=.011)
    xs = np.linspace(fx[0] + .07, fx[1] - .07, 6)
    for i, x in enumerate(xs):
        parts += hanger_garment(f"g0{i}", x + (i % 2) * .006, 0, 1.62, .78 + .06 * ((i * 7) % 3), fabs[i % 5], hanger, seed=i, width=.42)
    # bay 1: shelves with folded stacks and a basket
    zs = [.12, .5, .88, 1.26, 1.72]
    for z in zs:
        parts.append(bay_shelf(1, z))
    rng = np.random.default_rng(4)
    for zi, z in enumerate(zs[1:4]):
        for s in (-1, 1):
            zz = z + board
            n = int(rng.integers(3, 6))
            for k in range(n):
                th = .045
                parts.append(rbox("folded", (.3 - .004 * (k % 2), .3, th), (s * .135 + rng.uniform(-.005, .005), -.01, zz + th / 2), fabs[int(rng.integers(5))],
                                  r=.012, seg=2, subd=1, puff=(0, 0, .006), wrinkle=.002, seed=k + zi * 7))
                zz += th
    basket = m_fabric("basket", "jute", "#b49a74")
    parts.append(rbox("basket", (.4, .32, .22), (0, -.01, zs[0] + board + .11), basket, r=.02, seg=2, subd=1, puff=(.008, .008, 0), wrinkle=.002))
    # bay 2: upper rod with long coats, shelf, slanted shoe shelves
    parts += [bay_shelf(2, 1.72), bay_shelf(2, .42)]
    parts += rail("rod2", fx[2] + st / 2, fx[3] - st / 2, 1.62, 0, chrome, r=.011)
    for i, x in enumerate(np.linspace(fx[2] + .09, fx[3] - .09, 4)):
        parts += hanger_garment(f"g2{i}", x, 0, 1.62, 1.02 - .1 * (i % 2), fabs[(i + 2) % 5], hanger, seed=10 + i, width=.44, thick=.07)
    for k, z in enumerate((.06, .24)):
        a, b = fx[2] + st / 2 + .001, fx[3] - st / 2 - .001
        s = rbox("shoe_shelf", (b - a, .34, .018), ((a + b) / 2, .02, z + .05), oak, r=.002, grain=0, rot=(.3, 0, 0))
        parts.append(s)
        parts.append(rbox("shoe_lip", (b - a, .012, .03), ((a + b) / 2, -.15, z + .015 + .03), steel, r=.002, seg=1))
    return parts, []


def b_dresser_3():
    pm = m_paint("#e3dcd0")
    box = m_wood("oak", "#d9c3a3", name="drawer_box", contrast=.9)
    w, d, h = .8, .45, .8
    base = .06
    cd = d - T - .001
    body, zi0, zi1 = carcass("c", w, cd, h, pm, base=base, top_t=.022)
    body = xform(body, place(loc=(0, (T + .001) / 2, 0)))
    yf = -d / 2 + T + .001
    nodes = []
    z_lo, z_hi = base + .002, h - .022 - .002
    hs = [.27, .23, .21]
    tot = sum(hs)
    z = z_lo
    for i, hh in enumerate(hs):
        hh = (z_hi - z_lo) * hh / tot
        nodes.append(drawer(f"drawer_{i + 1}", -w / 2 + GAP / 2, w / 2 - GAP / 2, z + GAP / 2, z + hh - GAP / 2, yf, pm, box, cd - .03, style="groove"))
        z += hh
    nodes.reverse()
    for k, o in enumerate(nodes):
        o.name = f"tmp_{k}"
    for k, o in enumerate(nodes):
        o.name = f"drawer_{k + 1}"
    return body, nodes


def b_dresser_6():
    oak = m_wood("oak", "#c9a57c", coat=.12)
    box = m_wood("oak", "#dcc8a8", name="drawer_box", contrast=.9)
    steel = m_metal("steel_black", "#1d1d1f", .42)
    w, d, h = 1.2, .48, .82
    base = .1
    cd = d - T - .001 - .01
    body, zi0, zi1 = carcass("c", w, cd, h, oak, base=base, base_type="legs", top_over=(.008, .01), top_t=.025)
    body = xform(body, place(loc=(0, (T + .001) / 2 + .005, 0)))
    yf = -cd / 2 + (T + .001) / 2 + .005
    body.append(rbox("divider", (T, cd - .01, zi1 - zi0), (0, yf + (cd - .01) / 2, (zi0 + zi1) / 2), oak, r=.001))
    # steel sled base: per side a U of flat tube
    for sx in (-1, 1):
        x = sx * (w / 2 - .06)
        y0, y1 = -d / 2 + .05, d / 2 - .05
        parts = [(x, y0, base), (x, y0, .012), (x, y1, .012), (x, y1, base)]
        body.append(tube("sled", parts, .011, steel, segs=10))
        body.append(rbox("sled_pad", (.05, .05, .008), (x, y0 + .02, base - .003), steel, r=.002, seg=1))
        body.append(rbox("sled_pad", (.05, .05, .008), (x, y1 - .02, base - .003), steel, r=.002, seg=1))
    body.append(tube("sled_x", [(-(w / 2 - .06), d / 2 - .05, .07), (w / 2 - .06, d / 2 - .05, .07)], .008, steel, segs=8))
    nodes = []
    z_lo, z_hi = base + .002, h - .025 - .002
    rows = 3
    rh = (z_hi - z_lo) / rows
    k = 1
    for r_ in reversed(range(rows)):
        for c, (x0, x1) in enumerate(split(-w / 2, w / 2, 2)):
            z0 = z_lo + r_ * rh + GAP / 2
            nodes.append(drawer(f"drawer_{k}", x0, x1, z0, z0 + rh - GAP, yf, oak, box, cd - .03, h_edge(steel, .18), hz=z0 + rh - GAP))
            k += 1
    return body, nodes


def b_nightstand_classic():
    wal = m_wood("walnut", coat=.15)
    box = m_wood("oak", "#dcc8a8", name="drawer_box", contrast=.9)
    brass = m_metal("brass", "#c3a26a", .3)
    w, d, h = .48, .4, .58
    leg_h = .17
    cd = d - T - .001
    body, zi0, zi1 = carcass("c", w, cd, h, wal, base=leg_h, base_type="legs", top_over=(.008, .008), top_t=.022)
    body = xform(body, place(loc=(0, (T + .001) / 2, 0)))
    yf = -d / 2 + T + .001
    body += legs_tapered("leg", w, d, leg_h, wal, inset=.05, r_top=.017, r_bot=.01, splay=.02, z_top=leg_h)
    nodes = []
    z_lo, z_hi = leg_h + .002, h - .022 - .002
    hh = (z_hi - z_lo) / 2
    for i in range(2):
        z0 = z_hi - (i + 1) * hh + GAP / 2
        nodes.append(drawer(f"drawer_{i + 1}", -w / 2 + GAP / 2, w / 2 - GAP / 2, z0, z0 + hh - GAP, yf, wal, box, cd - .03, h_knob(brass), hz=z0 + hh / 2))
    return body, nodes


def b_nightstand_niche():
    pm = m_paint("#ddd6ca")
    oak = m_wood("oak", "#c9a57c", name="top_oak")
    box = m_wood("oak", "#dcc8a8", name="drawer_box", contrast=.9)
    brass = m_metal("brass", "#c3a26a", .3)
    dark = LB.plain("plinth_dark", "#2a2725", .7)
    w, d, h = .5, .4, .46
    base = .05
    cd = d
    body, zi0, zi1 = carcass("c", w, cd, h - .025, pm, base=base, kick_mat=dark, kick_inset=.035)
    body.append(rbox("top", (w + .006, d + .006, .025), (0, -.003, h - .0125), oak, r=.004, grain=0))
    yf = -d / 2
    niche_z = zi1 - .17
    body.append(shelf("niche_floor", -w / 2 + T, w / 2 - T, niche_z, yf, d / 2 - .006, pm))
    # drawer is inset (flush with carcass) below the niche
    nodes = [drawer("drawer_1", -w / 2 + T + GAP, w / 2 - T - GAP, zi0 - T + GAP + T, niche_z - GAP, yf + T + .001, pm, box, d - T - .05, h_edge(brass, .14),
                    hz=niche_z - GAP)]
    return body, nodes


def b_bookcase():
    oak = m_wood("oak", "#d2b48c")
    black = m_metal("knob_black", "#1f1f21", .4)
    w, d, h = .9, .33, 2.0
    base = .06
    body, zi0, zi1 = carcass("c", w, d, h, oak, base=base)
    yf = -d / 2
    low = zi0 + .7
    body.append(rbox("mid", (w - 2 * T, d - .006, T + .004), (0, -.003, low + (T + .004) / 2), oak, r=.002, grain=0))
    body.append(shelf("in_low", -w / 2 + T, w / 2 - T, zi0 + .33, yf + .025, d / 2 - .006, oak))
    zs = list(np.linspace(low + T + .004, zi1, 5)[1:-1])
    for z in zs:
        body.append(shelf("sh", -w / 2 + T, w / 2 - T, z, yf + .006, d / 2 - .006, oak))
    levels = [low + T + .004] + [z + T for z in zs]
    cer = LB.ceramic()
    clay = LB.ceramic("ceramic_clay", "#b57452")
    x0, x1 = -w / 2 + T + .006, w / 2 - T - .006
    body += books("bk0", x0, -.05, levels[0], 0, 5, .25)
    body.append(LB.vase_obj("v0", (.22, -.02, levels[0]), .2, clay, 0))
    body += books("bk1", .02, x1, levels[1], 0, 6, .25)
    mats = LB.book_mats(5, 11)
    st, top = book_stack("stk", -.24, -.02, levels[2], 4, mats)
    body += st
    body.append(LB.vase_obj("v1", (-.24, -.02, top), .1, cer, 1))
    body += books("bk2", .0, x1 - .05, levels[2], 0, 7, .24)
    body.append(LB.vase_obj("v2", (-.12, -.03, levels[3]), .15, cer, 2))
    nodes = []
    for i, (a, b) in enumerate(split(-w / 2, w / 2, 2)):
        nodes.append(hinged_door(f"door_{i + 1}", a, b, base + .002, low + (T + .004) / 2 - .0015, yf, oak, "L" if i == 0 else "R", h_knob(black, .9),
                                 hz=low - .07))
    return body, nodes


def b_cube_4x4():
    oak = m_wood("white_oak", "#e2d3bc", contrast=1.0)
    bin_f = m_fabric("bin_fabric", "linen", "#b7ab98")
    bin_f2 = m_fabric("bin_fabric_dark", "linen", "#4f5359")
    leather = LB.pbr("tab_leather", "fabric_leather_02", "#7a4a2c", rough=.9, nstr=.6, size=256)
    LB.TILE[leather.name] = .3
    t, cell, d = .025, .33, .39
    W = 4 * cell + 5 * t
    parts = []
    for i in range(5):
        x = -W / 2 + t / 2 + i * (cell + t)
        parts.append(rbox("v", (t, d, W - 2 * t), (x, 0, W / 2), oak, r=.002, grain=2))
    for j in range(5):
        z = t / 2 + j * (cell + t)
        parts.append(rbox("hz", (W if j in (0, 4) else W - 2 * t, d, t), (0, 0, z), oak, r=.0025 if j in (0, 4) else .0015, grain=0))
    parts.append(rbox("back", (W - .01, .004, W - .01), (0, d / 2 - .003, W / 2), oak, r=0, smooth=False))
    cx = lambda i: -W / 2 + t + cell / 2 + i * (cell + t)  # noqa: E731
    cz = lambda j: t + j * (cell + t)                       # noqa: E731
    nodes = []
    for k, (i, j, f) in enumerate(((0, 0, bin_f), (3, 1, bin_f2), (1, 2, bin_f), (2, 0, bin_f2))):
        bw = cell - .012
        b = [rbox("bin", (bw, d - .02, cell - .015), (cx(i), .005, cz(j) + (cell - .015) / 2 + .001), f, r=.012, seg=2, subd=1, cuts=1,
                  puff=(0, -.0, .0), wrinkle=.0015, seed=k)]
        b.append(rbox("tab", (.06, .006, .022), (cx(i), -d / 2 + .0125, cz(j) + cell * .72), leather, r=.002, seg=1))
        nodes.append(node(f"drawer_{k + 1}", b, (cx(i), -d / 2 + .015, cz(j))))
    # decor in a few cells
    body = parts
    body += books("bk", cx(1) - cell / 2 + .01, cx(1) + cell / 2 - .01, cz(1), 0, 21, .29, .25)
    body += books("bk", cx(0) - cell / 2 + .01, cx(0) + cell / 2 - .09, cz(3), 0, 22, .29, .25)
    body.append(LB.vase_obj("v", (cx(2), -.02, cz(3)), .22, LB.ceramic("ceramic_clay", "#b57452"), 0))
    mats = LB.book_mats(4, 23)
    st, top = book_stack("stk", cx(3), -.02, cz(2), 3, mats, w=.24, d=.18)
    body += st
    body.append(LB.vase_obj("v", (cx(3), -.02, top), .1, LB.ceramic(), 1))
    body.append(LB.vase_obj("v", (cx(0), -.03, cz(1)), .14, LB.ceramic("ceramic_b", "#d8d3c8"), 2))
    return body, nodes


def b_wall_shelf():
    oak = m_wood("oak", "#d2b48c")
    steel = m_metal("steel_black", "#1c1c1e", .42)
    w, d = 1.0, .25
    bt = .028
    zs = (0.0, .32)
    parts = []
    for z in zs:
        parts.append(rbox("board", (w, d - .007, bt), (0, -.0035, z + bt / 2 + .004), oak, r=.003, grain=0))
    # flat-bar steel frames at x = +-0.36: wall strap, support arm and front lip per board
    fb = .025
    for x in (-.36, .36):
        parts.append(rbox("strap", (fb, .006, zs[1] + bt + .09), (x, d / 2 - .003, (zs[1] + bt + .09) / 2 - .001), steel, r=.001, seg=1))
        for z in zs:
            parts.append(rbox("arm", (fb, d - .007, .005), (x, -.0035, z + .0015), steel, r=.001, seg=1))
            parts.append(rbox("lip", (fb, .005, .028), (x, -d / 2 - .0025, z - .001 + .014), steel, r=.001, seg=1))
        parts.append(rbox("screw", (.012, .004, .012), (x, d / 2 - .008, zs[1] + bt + .06), steel, r=.004, seg=2))
    top = zs[1] + bt + .004
    lo = zs[0] + bt + .004
    parts += books("bk", -.47, -.15, lo, 0, 31, .23, .19)
    parts.append(LB.vase_obj("v", (.2, 0, lo), .2, LB.ceramic("ceramic_clay", "#b57452"), 0))
    mats = LB.book_mats(4, 32)
    st, t2 = book_stack("stk", -.25, 0, top, 3, mats, w=.21, d=.15)
    parts += st
    parts.append(LB.vase_obj("v", (-.25, 0, t2), .09, LB.ceramic(), 1))
    parts += books("bk", .18, .45, top, 0, 33, .22, .18)
    return parts, []


def fluted_front(w, h, x0, z0, ydf, mat, t=T, pitch=.026, depth=.0055, k=6):
    """Door slab with vertical flutes on its face: prism (XY outline) extruded along Z."""
    n = max(4, int(round(w / pitch)))
    p = w / n
    yb = ydf + t
    out = [(x0, ydf + depth)]
    for i in range(n):
        c = x0 + p * (i + .5)
        for j in range(k + 1):
            a = math.pi * j / k
            out.append((c - p / 2 * math.cos(a), ydf + depth - depth * math.sin(a)))
    out += [(x0 + w, ydf + depth), (x0 + w, yb), (x0, yb)]
    # dedupe consecutive points
    pts = [out[0]]
    for q in out[1:]:
        if math.dist(q, pts[-1]) > 1e-6:
            pts.append(q)
    if math.dist(pts[0], pts[-1]) < 1e-6:
        pts.pop()
    return prism("fluted", pts, z0, z0 + h, mat, r=.0015, seg=2, grain=2)


def b_sideboard():
    oak = m_wood("oak", "#b98d62", coat=.12)
    steel = m_metal("steel_black", "#1c1c1e", .42)
    inner = m_paint("#e7e0d4", name="interior")
    w, d, h = 1.6, .45, .78
    base = .17
    cd = d - T - .001 - .008
    body, zi0, zi1 = carcass("c", w, cd, h, oak, base=base, base_type="legs", top_over=(.006, .008), top_t=.025)
    body = xform(body, place(loc=(0, (T + .001) / 2 + .004, 0)))
    yf = -cd / 2 + (T + .001) / 2 + .004
    body.append(rbox("divider", (T, cd - .01, zi1 - zi0), (0, yf + (cd - .01) / 2, (zi0 + zi1) / 2), oak, r=.001))
    for x in (-.4, .4):
        body.append(shelf("shelf", x - .38, x + .38, (zi0 + zi1) / 2 - .01, yf + .02, d / 2 - .01, inner))
    # steel frame base
    s = .022
    fw, fd = w - .08, d - .08
    for sx in (-1, 1):
        for sy in (-1, 1):
            body.append(rbox("leg", (s, s, base), (sx * (fw / 2 - s / 2), sy * (fd / 2 - s / 2), base / 2), steel, r=.003, seg=2))
    for sy in (-1, 1):
        body.append(rbox("apron", (fw - 2 * s, s * .8, .03), (0, sy * (fd / 2 - s / 2), base - .015), steel, r=.002, seg=1))
    for sx in (-1, 1):
        body.append(rbox("apron", (s * .8, fd - 2 * s, .03), (sx * (fw / 2 - s / 2), 0, base - .015), steel, r=.002, seg=1))
    nodes = []
    for i, (x0, x1) in enumerate(split(-w / 2, w / 2, 4)):
        hinge = "L" if i % 2 == 0 else "R"
        z0, z1 = base + .002, h - .025 - .002
        yb = yf - .001
        f = fluted_front(x1 - x0, z1 - z0, x0, z0, yb - T, oak)
        nodes.append(node(f"door_{i + 1}", [f], (x0 if hinge == "L" else x1, yb, z0)))
    return body, nodes


def b_tv_unit():
    pm = m_paint("#e4ded3")
    oak = m_wood("oak", "#c9a57c", name="wood_oak")
    steel = m_metal("steel_black", "#1c1c1e", .42)
    glass = LB.glass("glass", "#dfe6e4", .14)
    dark = LB.plain("plinth_dark", "#2a2725", .7)
    D = .42
    wall = D / 2
    body, nodes = [], []
    # low TV bench (x -1.2 .. 0.6), floating look on a recessed dark plinth
    lw, lh = 1.8, .46
    lcx = -1.2 + lw / 2
    cd = D - T - .001
    lb, zi0, zi1 = carcass("low", lw, cd, lh, pm, base=.08, kick_mat=dark, kick_inset=.08, top_t=.025, top_mat=oak)
    xform(lb, place(loc=(lcx, wall - cd / 2, 0)))
    body += lb
    yf = wall - cd
    for k in (1, 2):
        body.append(rbox("div", (T, cd - .01, zi1 - zi0), (lcx - lw / 2 + k * lw / 3, yf + (cd - .01) / 2, (zi0 + zi1) / 2), pm, r=.001))
    for i, (x0, x1) in enumerate(split(lcx - lw / 2, lcx + lw / 2, 3)):
        nodes.append(flip_door(f"door_{i + 1}", x0, x1, .08 + .002, lh - .025 - .002, yf, pm, style="groove"))
    # tall cabinet with glass door (x 0.62 .. 1.2)
    tw, th, td = .55, 1.9, .38
    tcx = 1.2 - tw / 2
    tcd = td - T - .001
    tb, tz0, tz1 = carcass("tall", tw, tcd, th, pm, base=.08, kick_mat=dark, kick_inset=.08, top_t=.025, top_mat=oak)
    xform(tb, place(loc=(tcx, wall - tcd / 2, 0)))
    body += tb
    tyf = wall - tcd
    zs = list(np.linspace(tz0, tz1, 6)[1:-1])
    for z in zs:
        body.append(rbox("glass_shelf", (tw - 2 * T - .004, tcd - .03, .008), (tcx, tyf + .01 + (tcd - .03) / 2, z), glass, r=0, smooth=False))
    body.append(LB.vase_obj("v", (tcx - .08, tyf + .16, zs[0] + .004), .22, LB.ceramic("ceramic_clay", "#b57452"), 0))
    st, top = book_stack("stk", tcx + .05, tyf + .17, zs[1] + .004, 3, LB.book_mats(4, 41), w=.2, d=.15)
    body += st
    body.append(LB.vase_obj("v", (tcx + .05, tyf + .17, top), .1, LB.ceramic(), 1))
    body.append(LB.vase_obj("v", (tcx, tyf + .16, zs[2] + .004), .16, LB.ceramic("ceramic_b", "#d8d3c8"), 2))
    body += books("bk", tcx - tw / 2 + T + .02, tcx + tw / 2 - T - .03, zs[3] + .004, tyf + .17, 42, .26, .2)
    body.append(LB.vase_obj("v", (tcx, tyf + .16, tz0 + .001), .26, LB.ceramic("ceramic_d", "#5b5f57"), 0))
    nodes.append(hinged_door("door_4", tcx - tw / 2 + GAP / 2, tcx + tw / 2 - GAP / 2, .08 + .002, th - .025 - .002, tyf, pm, "R",
                             h_bar(.3, steel, r=.0055, stand=.024), hz=1.0, glass=glass, frame_mat=pm))
    # floating shelf above the bench
    sw, sd = 1.4, .24
    body.append(rbox("wall_shelf", (sw, sd, .035), (lcx + .05, wall - sd / 2, 1.42 + .0175), oak, r=.004, grain=0))
    body += books("bk", lcx - .6, lcx - .3, 1.42 + .035, wall - sd / 2, 43, .24, .19)
    body.append(LB.vase_obj("v", (lcx + .5, wall - sd / 2, 1.455), .18, LB.ceramic("ceramic_clay", "#b57452"), 2))
    # decor on the bench
    body.append(LB.vase_obj("v", (lcx - .7, wall - cd / 2, lh), .16, LB.ceramic(), 1))
    return body, nodes


def b_shoe_cabinet():
    pm = m_paint("#e4ddd1")
    oak = m_wood("oak", "#c9a57c", name="top_oak")
    box = m_wood("oak", "#dcc8a8", name="drawer_box", contrast=.9)
    brass = m_metal("brass", "#c3a26a", .3)
    steel = m_metal("steel_black", "#1c1c1e", .42)
    w, d, h = .8, .24, 1.05
    leg_h = .1
    cd = d - T - .001
    body, zi0, zi1 = carcass("c", w, cd, h - .022, pm, base=leg_h, base_type="legs")
    body = xform(body, place(loc=(0, (T + .001) / 2, 0)))
    body.append(rbox("top", (w + .01, d + .006, .022), (0, -.003, h - .011), oak, r=.004, grain=0))
    body += legs_tapered("leg", w, d, leg_h, steel, inset=.04, r_top=.012, r_bot=.009, splay=0.0, z_top=leg_h)
    yf = -d / 2 + T + .001
    nodes = []
    z_lo, z_hi = leg_h + .002, h - .022 - .002
    dh = .14
    zf = z_hi - dh

    def tip_inner(cx, fw, z0, z1, yb):
        return [rbox("shoe_rack", (fw - .07, .012, (z1 - z0) * .75), (cx, yb + .09, z0 + (z1 - z0) * .45), box, r=.001, rot=(.35, 0, 0)),
                rbox("shoe_tray", (fw - .07, .08, .012), (cx, yb + .045, z0 + .02), box, r=.001)]

    hh = (zf - z_lo) / 2
    for i in range(2):
        z0 = zf - (i + 1) * hh + GAP / 2
        nodes.append(flip_door(f"door_{i + 1}", -w / 2 + GAP / 2, w / 2 - GAP / 2, z0, z0 + hh - GAP, yf, pm,
                               h_bar(.2, brass, vertical=False, r=.005, stand=.022), hz=z0 + hh - .05, inner=tip_inner))
    nodes.append(drawer("drawer_1", -w / 2 + GAP / 2, w / 2 - GAP / 2, zf + GAP / 2, z_hi - GAP / 2, yf, pm, box, cd - .03,
                        h_bar(.2, brass, vertical=False, r=.005, stand=.022), hz=zf + dh / 2))
    return body, nodes


def b_hallway():
    oak = m_wood("oak", "#d6bd98")
    steel = m_metal("steel_black", "#1c1c1e", .42)
    cush = m_fabric("cushion", "boucle", "#d9d0c1")
    w, d, h = 1.0, .38, 1.9
    du = .3
    t = .022
    parts = []
    bench_z = .44
    for sx in (-1, 1):
        x = sx * (w / 2 - t / 2)
        parts.append(rbox("side_lo", (t, d, bench_z + t), (x, 0, (bench_z + t) / 2), oak, r=.003, grain=2))
        parts.append(rbox("side_hi", (t, du, h - bench_z - t), (x, d / 2 - du / 2, bench_z + t + (h - bench_z - t) / 2), oak, r=.003, grain=2))
    parts.append(rbox("seat", (w - 2 * t, d, t), (0, 0, bench_z + t / 2), oak, r=.003, grain=0))
    parts.append(rbox("top", (w, du, t), (0, d / 2 - du / 2, h - t / 2), oak, r=.003, grain=0))
    parts.append(rbox("hat_shelf", (w - 2 * t, du - .01, t), (0, d / 2 - du / 2 + .005, 1.62), oak, r=.002, grain=0))
    parts.append(rbox("hat_lip", (w - 2 * t, .012, .04), (0, d / 2 - du + .006, 1.62 + t + .012), oak, r=.002, grain=0))
    # back panel (slatted) between seat and hat shelf
    nsl = 9
    for k in range(nsl):
        sw = (w - 2 * t) / nsl
        x = -w / 2 + t + sw * (k + .5)
        parts.append(rbox("slat", (sw - .006, .016, 1.62 - bench_z - t), (x, d / 2 - .008, bench_z + t + (1.62 - bench_z - t) / 2), oak, r=.002, grain=2))
    # hooks
    for k, x in enumerate(np.linspace(-.36, .36, 5)):
        y = d / 2 - .016
        z = 1.38 if k % 2 == 0 else 1.28
        pts = [(x, y, z + .02), (x, y - .05, z - .01), (x, y - .07, z + .01), (x, y - .072, z + .025)]
        parts.append(tube("hook", pts, .006, steel, segs=8))
        parts.append(rbox("hook_plate", (.024, .006, .05), (x, y - .003, z + .01), steel, r=.002, seg=1))
    # shoe racks (slatted) under the seat
    for z in (.05, .24):
        for k in range(5):
            parts.append(rbox("rack_slat", (w - 2 * t, .045, .016), (0, -d / 2 + .04 + k * .07, z + .008), oak, r=.002, grain=0))
    parts.append(rbox("kick_back", (w - 2 * t, .012, .44), (0, d / 2 - .006, .22), oak, r=.001))
    # bench cushion
    parts.append(rbox("cushion", (w - 2 * t - .03, d - .03, .06), (0, -.005, bench_z + t + .03), cush, r=.022, seg=3, subd=2, cuts=2,
                      puff=(.004, .004, .01), wrinkle=.0018, seed=3))
    # a tote bag on a hook
    bag = m_fabric("bag", "jute", "#b59c78")
    hx, hy, hz = -.18, d / 2 - .076, 1.285
    parts.append(tube("strap", [(hx - .07, hy, 1.15), (hx, hy, hz), (hx + .07, hy, 1.15)], .006, bag, segs=6))
    parts.append(LB.pillow("bag", .3, .34, .07, bag, (hx, hy, .98), (0, 0, 0), seed=5, pinch=.03, nu=14, nv=14, wr=.004, corner=.3))
    return parts, []


BUILDERS = {
    "wardrobe-2door-100": b_wardrobe_2door, "wardrobe-3door-mirror-150": b_wardrobe_3door_mirror,
    "wardrobe-sliding-180": b_wardrobe_sliding_180, "wardrobe-sliding-240": b_wardrobe_sliding_240,
    "wardrobe-corner-l": b_wardrobe_corner, "shelving-walkin-open": b_shelving_walkin,
    "dresser-3-drawer": b_dresser_3, "dresser-6-drawer": b_dresser_6, "nightstand-classic": b_nightstand_classic,
    "nightstand-niche": b_nightstand_niche, "bookcase-tall": b_bookcase, "shelving-cube-4x4": b_cube_4x4,
    "wall-shelf-2tier": b_wall_shelf, "sideboard-fluted": b_sideboard, "tv-wall-unit": b_tv_unit,
    "shoe-cabinet": b_shoe_cabinet, "hallway-unit": b_hallway,
}


# =========================================================================== export
def world_bounds(objs):
    pts = []
    for o in objs:
        M = np.array(o.matrix_basis)
        co = np.empty(len(o.data.vertices) * 3)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        pts.append(co @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(pts)
    return P.min(axis=0), P.max(axis=0)


def build(asset_id, out):
    LB.reset()
    ORIG.clear()
    meta = MODELS[asset_id]
    static, nodes = BUILDERS[asset_id]()
    static = [bake(o) for o in static if o is not None]
    body = LB.join("body", static)
    objs = [body] + list(nodes)
    lo, hi = world_bounds(objs)
    if meta.get("installation") == "wall":
        shift = Vector((-(lo[0] + hi[0]) / 2, -hi[1], -lo[2]))      # back face on the wall plane, bottom at 0
    else:
        shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in objs:
        o.matrix_basis = Matrix.Translation(shift) @ o.matrix_basis
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in objs:
        mb = o.matrix_basis.copy()
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_basis = mb
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/storage/gen.py"
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.data.objects:
        o.select_set(True)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out / f"{asset_id}.glb"), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False, export_lights=False,
                              export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92, export_apply=True)
    info = {"orig_color": ORIG.get("color"), "textures": LB.used_textures(), "nodes": sorted(o.name for o in nodes)}
    (out / f"{asset_id}.meta.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
    print("STORAGE_BUILT", asset_id, flush=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(BUILDERS)
    for asset_id in only:
        build(asset_id, out)


if __name__ == "__main__":
    main()

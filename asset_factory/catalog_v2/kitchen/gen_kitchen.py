"""RoomFit catalog v2 — kitchen generator (Blender, procedural, CC0).

    run_blender.sh -b -P asset_factory/catalog_v2/kitchen/gen_kitchen.py -- <raw_dir> [--only id,id]

Writes <raw_dir>/<asset_id>.glb (unoptimised) + <asset_id>.meta.json ({nodes, textures}).
Reuses the geometry / material helpers of asset_factory/landing_build_v2.py (imported, not copied).

Authoring frame (Blender axes, metres): X right, -Y = FRONT (glTF +Z), Z up. Every module is
built against a back wall at y = 0 and with its left edge at x = 0, so modules can be dropped
into a run (sets) unchanged; stand-alone models are then re-centred to the contract pivot:
floor -> bottom centre of the footprint, wall -> bottom centre of the back face.
"""
import sys, json, math
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
sys.path.insert(0, str(FACTORY))
sys.path.insert(0, str(HERE))
import landing_build_v2 as LB  # noqa: E402
import catalog as CAT  # noqa: E402

rbox, lathe, tube, prism, join = LB.rbox, LB.lathe, LB.tube, LB.prism, LB.join
PLINTH, CARC, WT, TOP = CAT.PLINTH, CAT.CARC, CAT.WT, CAT.TOP
WALL_Z, WALL_H, TALL_H, HOOD_Z = CAT.WALL_Z, CAT.WALL_H, CAT.TALL_H, CAT.HOOD_Z

BASE_D = .60          # worktop depth
CD = .555             # base / tall carcass depth
WD = .30              # wall carcass depth
FT = .018             # front thickness
GAP = .003            # gap between fronts
ST = .016             # carcass panel thickness
YR = -CD - .001       # rear plane of base / tall fronts
ZA, ZB = PLINTH + .002, PLINTH + CARC - .002
GOLA = .03            # handle-less channel height

M = {}


# =========================================================================== materials
def make_materials(primary, worktop="quartz", handle="steel"):
    M.clear()
    p = LB.pbr("primary", "ash_veneer", primary, rough=.6, nstr=.22, size=1024, slot="primary", rmap=False, contrast=.28, gain=.9)
    LB.TILE["primary"] = 1.1
    M["primary"] = p
    M["carcass"] = LB.plain("carcass", "#e7e4dd", .55)
    if worktop == "quartz":
        M["worktop"] = quartz("worktop")
    else:
        M["worktop"] = LB.wood("worktop", "oak", "#b39272", size=1024, coat=.15, nstr=.5, contrast=.95)
    M["plinth"] = LB.plain("plinth", "#33312e", .62)
    M["steel"] = LB.plain("steel", "#d2d2cf", .26, 1)
    M["brass"] = LB.plain("brass", "#c9a56b", .28, 1)
    M["alu"] = LB.plain("aluminium", "#a9aaa9", .32, 1)
    M["handle"] = M["brass"] if handle == "brass" else (LB.plain("black_metal", "#1d1d1e", .42, .7) if handle == "black" else M["steel"])
    M["glass_black"] = LB.plain("glass_black", "#0a0a0b", .05, coat=1)
    M["oven_window"] = LB.plain("oven_window", "#2a2420", .04, coat=1)
    M["sink"] = LB.plain("sink_steel", "#a3a3a0", .42, 1)
    M["display"] = LB.plain("display", "#ffa45a", .4, emit=5.0)
    M["zone"] = LB.plain("hob_print", "#55565a", .35)
    M["rubber"] = LB.plain("rubber", "#18181a", .75)
    M["led"] = LB.plain("led_warm", "#ffe4bd", .3, emit=4.0)
    return M


def quartz(name, base="#e2ded7", size=1024, tile=.7, seed=3):
    """Procedural engineered-quartz albedo (cloudy base + fine mineral speckles), CC0."""
    rng = np.random.default_rng(seed)
    def cloud(n, octaves=5):
        out = np.zeros((size, size))
        for o in range(octaves):
            k = 4 * 2 ** o
            g = rng.normal(0, 1, (k, k))
            g = np.kron(g, np.ones((size // k, size // k)))
            for ax in (0, 1):     # cheap blur for soft cells (wraps -> tileable)
                for sh in (1, 2, 3):
                    g = g + np.roll(g, sh * size // k // 4, axis=ax)
            out += g / (2 ** o) / g.std()
        return out / out.std()
    srgb = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    c = srgb(base)
    px = np.ones((size, size, 3)) * c
    px *= (1 + .025 * cloud(size))[..., None]
    for col, dens, sz in (("#8f8b86", .012, 1), ("#6d6964", .004, 2), ("#f6f4f0", .01, 1), ("#b9ad9b", .006, 2)):
        m = rng.random((size, size)) < dens / sz
        if sz > 1:
            m = m | np.roll(m, 1, 0) | np.roll(m, 1, 1)
        px[m] = srgb(col) * rng.uniform(.9, 1.1, (m.sum(), 1))
    img = bpy.data.images.new(name + "_quartz", size, size, alpha=False)
    rgba = np.concatenate([px, np.ones((size, size, 1))], axis=2).astype(np.float32)
    img.pixels.foreach_set(rgba.reshape(-1))
    img.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = name
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .32
    b.inputs["Coat Weight"].default_value = .25
    b.inputs["Coat Roughness"].default_value = .12
    LB.TILE[mat.name] = tile
    return mat


def appliance_materials(color):
    make_materials("#ebe9e3")
    M["primary"].name = "_unused"
    M["primary"] = LB.plain("primary", color, .32, .45, coat=.35, slot="primary")


# =========================================================================== small parts
def front(name, x0, x1, z0, z1, style, yr=YR, grain=2):
    """One front (door / drawer face) whose rear face lies on y = yr. Returns objects."""
    w, h = x1 - x0 - GAP, z1 - z0 - GAP
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    p = M["primary"]
    if style != "shaker":
        return [rbox(name, (w, FT, h), (cx, yr - FT / 2, cz), p, r=.0018, seg=2, grain=grain)]
    sw = min(.068, w * .17, h * .3)
    out = [rbox(name, (w, .011, h), (cx, yr - .0055, cz), p, r=.0012, seg=2, grain=grain)]
    yt = yr - .011 - .0035
    for s in (-1, 1):
        out.append(rbox(f"{name}_st{s}", (sw, .007, h), (cx + s * (w - sw) / 2, yt, cz), p, r=.0022, seg=2, grain=2))
        out.append(rbox(f"{name}_rl{s}", (w - 2 * sw + .002, .007, sw), (cx, yt, cz + s * (h - sw) / 2), p, r=.0022, seg=2, grain=0))
    return out


def bar(name, cx, cz, yf, L, vertical=False, stand=.016, mat=None):
    """Slim rectangular bar handle on two round posts; yf = face it is mounted on."""
    mat = mat or M["handle"]
    t = .010
    yb = yf - stand - t / 2
    size = (t, t, L) if vertical else (L, t, t)
    out = [rbox(name, size, (cx, yb, cz), mat, r=.0045, seg=2)]
    for s in (-1, 1):
        px, pz = (cx, cz + s * (L / 2 - .018)) if vertical else (cx + s * (L / 2 - .018), cz)
        out.append(lathe(f"{name}_post{s}", [(0, 0), (.0055, 0), (.0045, stand), (0, stand)], mat, (px, yf + .0005, pz), 12,
                         rot=(math.pi / 2, 0, 0)))
    return out


def knob(name, x, z, yf, mat=None, r=.017, d=.022):
    mat = mat or M["steel"]
    return lathe(name, [(0, 0), (r, 0), (r, d * .85), (r * .92, d), (0, d)], mat, (x, yf, z), 28, rot=(math.pi / 2, 0, 0))


def handle_for(style, name, kind, x0, x1, z0, z1, hinge, yf, wall=False):
    """Handle placement rules of the family. kind: door | drawer."""
    if style == "gola":
        return []
    shaker = style == "shaker"
    w = x1 - x0
    if kind == "drawer":
        L = .128 if shaker else min(.32, w - .16)
        return bar(name, (x0 + x1) / 2, z1 - (.06 if z1 - z0 > .2 else (z1 - z0) / 2), yf, L)
    L = .128 if shaker else .2
    x = x1 - .045 if hinge == "l" else x0 + .045
    z = z0 + .04 + L / 2 if wall else z1 - .05 - L / 2
    return bar(name, x, z, yf, L, vertical=True)


def carcass(x0, x1, y0, y1, z0, z1, shelves=(), back=True, sides=True):
    """Panel carcass (sides in `primary`, inside in `carcass`)."""
    p, c = M["primary"], M["carcass"]
    out = []
    if sides:
        for k, x in enumerate((x0 + ST / 2, x1 - ST / 2)):
            out.append(rbox(f"side{k}", (ST, y1 - y0, z1 - z0), (x, (y0 + y1) / 2, (z0 + z1) / 2), p, r=.0012, seg=2, grain=2))
    xi0, xi1 = x0 + ST, x1 - ST
    for k, z in enumerate((z0 + ST / 2, z1 - ST / 2)):
        out.append(rbox(f"tb{k}", (xi1 - xi0, y1 - y0 - .004, ST), ((xi0 + xi1) / 2, (y0 + y1) / 2 + .002, z), p, r=.001, seg=1, grain=0))
    if back:
        out.append(rbox("back", (xi1 - xi0, .006, z1 - z0 - 2 * ST), ((xi0 + xi1) / 2, y1 - .003, (z0 + z1) / 2), c, r=0, grain=2))
    for k, z in enumerate(shelves):
        out.append(rbox(f"shelf{k}", (xi1 - xi0 - .002, y1 - y0 - .03, ST), ((xi0 + xi1) / 2, (y0 + y1) / 2 + .01, z), c, r=.001, seg=1, grain=0))
    return out


def plinth(x0, x1, y_front=-CD + .05, y_back=-.03):
    return [rbox("plinth", (x1 - x0 - .002, y_back - y_front, PLINTH - .003), ((x0 + x1) / 2, (y_front + y_back) / 2, (PLINTH - .003) / 2),
                 M["plinth"], r=.0015, seg=1, grain=0)]


def gola_channel(x0, x1, z0, z1, yr=YR):
    """Recessed aluminium channel (integrated grip) between z0..z1 across the module."""
    w = x1 - x0 - .002
    cx = (x0 + x1) / 2
    return [rbox("gola_back", (w, .002, z1 - z0), (cx, yr + .001 + .0, (z0 + z1) / 2), M["alu"], r=0),
            rbox("gola_lip", (w, .02, .002), (cx, yr - .009, z0 + .001), M["alu"], r=0)]


def worktop(x0, x1, y0, y1, mat=None, grain=0, name="worktop"):
    mat = mat or M["worktop"]
    pts = [(x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return prism(name, pts, TOP - WT, TOP, mat, r=.003, seg=2, grain=grain)


def cutter_rrect(cx, cy, w, d, r):
    return prism("_cut", LB.rrect(w, d, r, 6, cx, cy), TOP - WT - .02, TOP + .02, M["carcass"], r=0)


def boolean_cut(o, cutters):
    for c in cutters:
        m = o.modifiers.new("cut", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.object = c
        m.solver = "EXACT"
        LB.apply_mods(o)
        bpy.data.objects.remove(c, do_unlink=True)
    return o


# =========================================================================== sink / tap / hob / ovens
def sink_bowl(cx, cy, W, D, bx, by, bw, bd, depth=.18):
    def loop(w, d, r, x, y, z):
        return [(px, py, z) for px, py in LB.rrect(w, d, r, 6, x, y)]
    L = [loop(W, D, .016, cx, cy, TOP + .0003), loop(W - .006, D - .006, .013, cx, cy, TOP + .0022),
         loop(bw + .03, bd + .03, .048, bx, by, TOP + .0022), loop(bw + .012, bd + .012, .038, bx, by, TOP + .0004),
         loop(bw, bd, .03, bx, by, TOP - .014), loop(bw, bd, .03, bx, by, TOP - depth + .012),
         loop(bw - .014, bd - .014, .02, bx, by, TOP - depth), [(bx, by, TOP - depth - .001)] * len(LB.rrect(1, 1, .1, 6))]
    P = np.array(L).transpose(1, 0, 2)
    o = LB.grid_obj("sink", P, close_u=True)
    LB.merge_doubles(o, 1e-6)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    up = sum(f.normal.z * f.calc_area() for f in bm.faces if f.calc_center_median().z > TOP + .001)
    if up < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(o.data)
    bm.free()
    LB.finish(o, M["sink"], smooth="sharp", sharp=50)
    parts = [o, lathe("drain", [(0, 0), (.042, 0), (.042, .002), (.03, .003), (0, .001)], M["sink"], (bx, by, TOP - depth + .0005), 32),
             lathe("drain_hole", [(0, 0), (.022, 0), (.022, .0006), (0, .0006)], M["rubber"], (bx, by, TOP - depth + .0028), 24)]
    return parts


def tap(x, y, mat=None):
    mat = mat or M["steel"]
    z = TOP
    out = [lathe("tap_base", [(0, 0), (.029, 0), (.029, .004), (.024, .012), (.021, .05), (0, .05)], mat, (x, y, z), 32)]
    pts = [(x, y, z + .04), (x, y, z + .30)]
    R = .085
    for k in range(1, 13):
        a = math.pi * k / 12
        pts.append((x, y - R + R * math.cos(a), z + .30 + R * math.sin(a)))
    pts.append((x, y - 2 * R, z + .30 - .05))
    out.append(tube("tap_spout", pts, .0115, mat, segs=14))
    out.append(lathe("tap_aerator", [(0, 0), (.0135, 0), (.0135, .022), (0, .022)], mat, (x, y - 2 * R, z + .23), 20))
    out.append(rbox("tap_lever", (.075, .011, .011), (x + .055, y + .005, z + .13), mat, r=.004, rot=(0, math.radians(-12), 0)))
    out.append(lathe("tap_lever_hub", [(0, 0), (.016, 0), (.016, .03), (0, .03)], mat, (x + .016, y, z + .13), 20, rot=(0, math.pi / 2, 0)))
    return out


def hob(cx, cy, w=.58, d=.51):
    out = [rbox("hob", (w, d, .005), (cx, cy, TOP + .0025), M["glass_black"], r=.0025, seg=2)]
    zones = ((-.135, .1, .1), (.135, .1, .085), (-.135, -.105, .085), (.135, -.105, .1))
    for k, (dx, dy, r_) in enumerate(zones):
        out.append(lathe(f"zone{k}", [(r_ - .003, 0), (r_, 0), (r_, .0004), (r_ - .003, .0004)], M["zone"], (cx + dx, cy + dy, TOP + .0051), 48))
        out.append(lathe(f"zonec{k}", [(.004, 0), (.007, 0), (.007, .0004), (.004, .0004)], M["zone"], (cx + dx, cy + dy, TOP + .0051), 16))
    for k in range(7):     # touch slider dots
        out.append(lathe(f"touch{k}", [(0, 0), (.0035, 0), (.0035, .0004), (0, .0004)], M["zone"], (cx - .09 + k * .03, cy - d / 2 + .028, TOP + .0051), 12))
    out.append(rbox("touch_on", (.018, .006, .0004), (cx + .2, cy - d / 2 + .028, TOP + .0053), M["display"], r=0))
    return out


def oven(x0, x1, z0, z1, yr=YR):
    """Built-in oven face filling the niche x0..x1 / z0..z1 (fixed, part of the body)."""
    w, h = x1 - x0 - .004, z1 - z0 - .004
    cx = (x0 + x1) / 2
    yf = yr - .016
    out = [rbox("oven_frame", (w, .016, h), (cx, yr - .008, (z0 + z1) / 2), M["glass_black"], r=.003)]
    ps = .085
    zp = z1 - .002 - ps / 2
    out.append(rbox("oven_panel", (w - .006, .004, ps - .006), (cx, yf - .002, zp), M["steel"], r=.0015))
    for s in (-1, 1):
        out.append(knob(f"oven_knob{s}", cx + s * w * .34, zp, yf - .004))
    out.append(rbox("oven_display", (.085, .003, .03), (cx, yf - .0045, zp), M["glass_black"], r=.001))
    out.append(rbox("oven_digits", (.04, .001, .011), (cx, yf - .0062, zp), M["display"], r=0))
    dh = h - ps - .006
    zd = z0 + .002 + dh / 2
    out.append(rbox("oven_door", (w - .006, .004, dh), (cx, yf - .002, zd), M["glass_black"], r=.0015))
    out.append(rbox("oven_glass", (w - .17, .002, dh * .52), (cx, yf - .0045, zd - dh * .06), M["oven_window"], r=.006))
    out += bar("oven_bar", cx, z0 + .002 + dh - .045, yf - .004, w - .1, stand=.013, mat=M["steel"])
    return out


def microwave(x0, x1, z0, z1, yr=YR):
    w, h = x1 - x0 - .004, z1 - z0 - .004
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    yf = yr - .02
    out = [rbox("mw_frame", (w, .02, h), (cx, yr - .01, cz), M["glass_black"], r=.003)]
    out.append(rbox("mw_window", (w * .62, .002, h * .62), (x0 + .03 + w * .31, yf - .001, cz), M["oven_window"], r=.008))
    out.append(rbox("mw_strip", (w * .2, .003, h - .03), (x1 - .02 - w * .1, yf - .0015, cz), M["steel"], r=.002))
    out.append(rbox("mw_digits", (.05, .001, .012), (x1 - .02 - w * .1, yf - .0035, z1 - .06), M["display"], r=0))
    out.append(knob("mw_knob", x1 - .02 - w * .1, cz - .04, yf - .003, r=.016))
    return out


# =========================================================================== modules
def module(body=None, moving=None, cutters=None):
    return {"body": body or [], "moving": moving or [], "cutters": cutters or []}


def add_door(mod, name, x0, x1, z0, z1, hinge, style, yr=YR, wall=False):
    parts = front(name, x0, x1, z0, z1, style, yr)
    parts += handle_for(style, name + "_h", "door", x0, x1, z0, z1, hinge, yr - FT, wall)
    hx = x0 + GAP / 2 if hinge == "l" else x1 - GAP / 2
    mod["moving"].append((name, parts, (hx, yr, (z0 + z1) / 2)))


def add_drawer(mod, name, x0, x1, z0, z1, style, yr=YR):
    parts = front(name, x0, x1, z0, z1, style, yr, grain=0)
    parts += handle_for(style, name + "_h", "drawer", x0, x1, z0, z1, None, yr - FT)
    # drawer box behind the front (visible when opened)
    parts.append(rbox(name + "_box", (x1 - x0 - .06, CD - .07, max(.06, z1 - z0 - .07)), ((x0 + x1) / 2, yr + .005 + (CD - .07) / 2, z0 + .02 + max(.06, z1 - z0 - .07) / 2),
                      M["carcass"], r=.002, seg=1))
    mod["moving"].append((name, parts, ((x0 + x1) / 2, yr - FT, (z0 + z1) / 2)))


def fronts(mod, zones, x0, x1, style, tag=""):
    """zones: list of (kind, z0, z1[, hinge]) bottom -> top; kind door | doors2 | drawer.
    Gola: every zone loses GOLA at its top for the channel."""
    nd = nr = 0
    for z in zones:
        kind, z0, z1 = z[:3]
        if style == "gola":
            mod["body"].extend(gola_channel(x0, x1, z1 - GOLA, z1 + .002))
            z1 -= GOLA
        if kind == "drawer":
            add_drawer(mod, f"drawer_{tag}{nr}", x0, x1, z0, z1, style)
            nr += 1
        elif kind == "doors2":
            xm = (x0 + x1) / 2
            add_door(mod, f"door_{tag}{nd}", x0, xm, z0, z1, "l", style)
            add_door(mod, f"door_{tag}{nd + 1}", xm, x1, z0, z1, "r", style)
            nd += 2
        else:
            add_door(mod, f"door_{tag}{nd}", x0, x1, z0, z1, z[3] if len(z) > 3 else "l", style)
            nd += 1


def base_unit(kind, w, style="bar", tag="", x0=0.0):
    """Base module of width w, left edge x0, back y=0, worktop NOT included (see standalone_base)."""
    x1 = x0 + w
    mod = module()
    shelves = [PLINTH + CARC * .5]
    if kind in ("sink", "dishwasher", "cooker"):
        shelves = []
    if kind != "dishwasher":
        mod["body"] += carcass(x0, x1, -CD, -.0, PLINTH, PLINTH + CARC, shelves)
    mod["body"] += plinth(x0, x1)
    top_dr = .17
    if kind == "door1":
        fronts(mod, [("door", ZA, ZB, "l")], x0, x1, style, tag)
    elif kind == "drawer_door":
        fronts(mod, [("door", ZA, ZB - top_dr, "l"), ("drawer", ZB - top_dr, ZB)], x0, x1, style, tag)
    elif kind == "doors2":
        fronts(mod, [("doors2", ZA, ZB)], x0, x1, style, tag)
    elif kind == "drawers3":
        h = ZB - ZA
        a, b = ZA + h * .38, ZA + h * .76
        fronts(mod, [("drawer", ZA, a), ("drawer", a, b), ("drawer", b, ZB)], x0, x1, style, tag)
    elif kind == "sink":
        fronts(mod, [("doors2" if w > .65 else "door", ZA, ZB, "l")], x0, x1, style, tag)
        cy = -.315
        if w > .65:
            W, D = w - .02, .5
            bw, bd = .4, .4
            bx, by = x0 + w / 2 + W / 2 - bw / 2 - .045, cy
            mod["body"] += sink_bowl(x0 + w / 2, cy, W, D, bx, by, bw, bd)
            for k in range(7):    # drainer ribs
                mod["body"].append(rbox(f"rib{k}", (.008, D - .14, .0016), (x0 + w / 2 - W / 2 + .05 + k * .033, cy - .01, TOP + .003), M["sink"], r=.0007, seg=1))
            mod["body"] += tap(bx, -.04)
            mod["cutters"].append(cutter_rrect(bx, by, bw + .012, bd + .012, .035))
        else:
            W, D = w - .1, .46
            bw, bd = W - .09, D - .1
            bx, by = x0 + w / 2, cy
            mod["body"] += sink_bowl(bx, cy, W, D, bx, by, bw, bd)
            mod["body"] += tap(bx, -.045)
            mod["cutters"].append(cutter_rrect(bx, by, bw + .012, bd + .012, .035))
    elif kind == "cooker":
        dz = ZA + .118
        fronts(mod, [("drawer", ZA, dz)], x0, x1, style, tag)
        z1 = ZB + (0 if style != "gola" else 0)
        if style == "gola":
            mod["body"].extend(gola_channel(x0, x1, z1 - GOLA, z1 + .002))
            z1 -= GOLA
        mod["body"] += oven(x0 + .002, x1 - .002, dz + .001, z1)
        mod["body"] += hob(x0 + w / 2, -.31, min(.58, w - .02))
    elif kind == "dishwasher":
        mod["body"].append(rbox("dw_body", (w - .004, CD - .02, CARC - .01), (x0 + w / 2, -CD / 2 - .01, PLINTH + (CARC - .01) / 2), M["steel"], r=.002))
        sh = .07
        zs = ZB - sh
        cx = x0 + w / 2
        mod["body"].append(rbox("dw_panel", (w - GAP, FT + .004, sh - GAP), (cx, YR - FT / 2 - .001, zs + sh / 2), M["steel"], r=.002, seg=2))
        for k in range(5):
            mod["body"].append(rbox(f"dw_btn{k}", (.024, .003, .008), (cx + .04 + k * .036, YR - FT - .0045, zs + sh / 2), M["glass_black"], r=.001))
        mod["body"].append(rbox("dw_disp", (.07, .003, .024), (x0 + .11, YR - FT - .0045, zs + sh / 2), M["glass_black"], r=.001))
        mod["body"].append(rbox("dw_digits", (.034, .001, .009), (x0 + .11, YR - FT - .0062, zs + sh / 2), M["display"], r=0))
        name = f"door_{tag}0"
        parts = front(name, x0, x1, ZA, zs, "flat" if style != "shaker" else "shaker")
        if style != "gola":
            parts += bar(name + "_h", cx, zs - .05, YR - FT, min(.32, w - .16))
        mod["moving"].append((name, parts, (cx, YR - FT, ZA)))
    return mod


def tall_unit(kind, w=.6, style="bar", tag="", x0=0.0):
    x1 = x0 + w
    mod = module()
    zt = TALL_H
    mod["body"] += carcass(x0, x1, -CD, 0, PLINTH, zt, [PLINTH + .55, 1.0, 1.4, 1.8] if kind == "pantry" else [])
    mod["body"] += plinth(x0, x1)
    top = zt - .002
    if kind == "pantry":
        split = 1.33
        fronts(mod, [("door", ZA, split, "l"), ("door", split, top, "l")], x0, x1, style, tag)
    else:
        zo0 = .69
        zo1 = zo0 + .596
        zm1 = zo1 + .386
        fronts(mod, [("drawer", ZA, ZA + (zo0 - ZA) * .45), ("drawer", ZA + (zo0 - ZA) * .45, zo0)], x0, x1, style, tag)
        mod["body"] += oven(x0 + .002, x1 - .002, zo0 + .001, zo1)
        mod["body"] += microwave(x0 + .002, x1 - .002, zo1 + .002, zm1)
        fronts(mod, [("door", zm1 + .002, top, "l")], x0, x1, style, tag + "u")
    return mod


def wall_unit(w, kind="door", style="bar", tag="", x0=0.0):
    """Wall unit: back y=0, carcass bottom z=0 (sets add WALL_Z)."""
    x1 = x0 + w
    mod = module()
    yr = -WD - .001
    mod["body"] += carcass(x0, x1, -WD, 0, 0, WALL_H, [WALL_H / 3, WALL_H * 2 / 3])
    z0, z1 = .002, WALL_H - .002
    if style == "gola":
        z0 = -.02   # fronts overhang the bottom = finger grip
    if kind == "doors2" or w > .65:
        xm = (x0 + x1) / 2
        add_door(mod, f"door_{tag}0", x0, xm, z0, z1, "l", style, yr, wall=True)
        add_door(mod, f"door_{tag}1", xm, x1, z0, z1, "r", style, yr, wall=True)
    else:
        add_door(mod, f"door_{tag}0", x0, x1, z0, z1, "l", style, yr, wall=True)
    return mod


def wall_open(w=.3, x0=0.0):
    x1 = x0 + w
    oak = M["worktop"]
    t = .018
    mod = module()
    b = mod["body"]
    for k, x in enumerate((x0 + t / 2, x1 - t / 2)):
        b.append(rbox(f"os_side{k}", (t, WD, WALL_H), (x, -WD / 2, WALL_H / 2), oak, r=.0015, seg=2, grain=2))
    for k, z in enumerate((t / 2, WALL_H / 3, WALL_H * 2 / 3, WALL_H - t / 2)):
        b.append(rbox(f"os_shelf{k}", (w - 2 * t, WD - .004, t), ((x0 + x1) / 2, -WD / 2 - .002, z), oak, r=.0015, seg=2, grain=0))
    b.append(rbox("os_back", (w - 2 * t, .008, WALL_H - 2 * t), ((x0 + x1) / 2, -.004, WALL_H / 2), oak, r=0, grain=2))
    cer = LB.plain("ceramic", "#e9e3d8", .25, coat=.4)
    terr = LB.plain("ceramic_clay", "#b9785a", .55)
    cx = (x0 + x1) / 2
    b.append(lathe("jar0", [(0, 0), (.042, 0), (.045, .01), (.045, .13), (.036, .14), (.036, .15), (0, .15)], cer, (cx - .05, -.15, t), 32))
    b.append(lathe("jar0_lid", [(0, 0), (.04, 0), (.04, .012), (.012, .018), (.012, .028), (0, .03)], LB.wood("lid", "oak", "#a37a4f", size=256), (cx - .05, -.15, t + .15), 24))
    b.append(lathe("jar1", [(0, 0), (.03, 0), (.034, .02), (.034, .09), (.02, .11), (0, .11)], terr, (cx + .065, -.16, t), 24))
    b.append(lathe("bowl", [(0, 0), (.04, 0), (.07, .04), (.072, .045), (.066, .045), (.035, .006), (0, .006)], cer, (cx, -.16, WALL_H / 3 + t / 2), 32))
    for k in range(4):   # stacked plates
        b.append(lathe(f"plate{k}", [(0, 0), (.07, 0), (.1, .012), (.096, .014), (0, .004)], cer, (cx, -.155, WALL_H * 2 / 3 + t / 2 + k * .012), 32))
    return mod


def _rot_left(objs):
    """Back-run geometry built along x in [-S, -a] -> left-run (front faces +X): (x, y) -> (-y, x)."""
    R = Matrix.Rotation(math.pi / 2, 4, "Z")
    for o in objs:
        o.data.transform(R)
    return objs


def corner_base(style="bar", tag="", S=.9):
    """L corner base: back wall y=0, left wall x=0, extends to x=S / y=-S. Bi-fold fronts on the inside corner."""
    mod = module()
    a = CD
    sh = [PLINTH + CARC * .5]
    mod["body"] += carcass(0, S, -a, 0, PLINTH, PLINTH + CARC, sh)
    mod["body"] += _rot_left(carcass(-S, -a, -a, 0, PLINTH, PLINTH + CARC, sh, back=False))
    mod["body"] += plinth(.03, S)
    mod["body"] += _rot_left(plinth(-S, -a + .05))
    z0, z1 = ZA, ZB
    if style == "gola":
        z1 = ZB - GOLA
        mod["body"] += gola_channel(a, S, z1, ZB + .002)
        mod["body"] += _rot_left(gola_channel(-S, -a - FT, z1, ZB + .002))
    pa = front(f"door_{tag}0", a, S, z0, z1, style)
    mod["moving"].append((f"door_{tag}0", pa, (S - GAP / 2, YR, (z0 + z1) / 2)))
    pb = front(f"door_{tag}1", -S, -a - FT - .001, z0, z1, style)
    pb += handle_for(style, f"door_{tag}1_h", "door", -S, -a - FT, z0, z1, "l", YR - FT)
    _rot_left(pb)
    mod["moving"].append((f"door_{tag}1", pb, (-YR, -S + GAP / 2, (z0 + z1) / 2)))
    return mod


def corner_wall(style="bar", tag="", S=.6):
    mod = module()
    a = WD
    sh = [WALL_H / 3, WALL_H * 2 / 3]
    mod["body"] += carcass(0, S, -a, 0, 0, WALL_H, sh)
    mod["body"] += _rot_left(carcass(-S, -a, -a, 0, 0, WALL_H, sh, back=False))
    yr = -WD - .001
    z0, z1 = (.002 if style != "gola" else -.02), WALL_H - .002
    pa = front(f"door_{tag}0", a, S, z0, z1, style, yr)
    pa += handle_for(style, f"door_{tag}0_h", "door", a, S, z0, z1, "r", yr - FT, wall=True)
    mod["moving"].append((f"door_{tag}0", pa, (S - GAP / 2, yr, (z0 + z1) / 2)))
    pb = front(f"door_{tag}1", -S, -a - FT - .001, z0, z1, style, yr)
    pb += handle_for(style, f"door_{tag}1_h", "door", -S, -a - FT, z0, z1, "l", yr - FT, wall=True)
    _rot_left(pb)
    mod["moving"].append((f"door_{tag}1", pb, (-yr, -S + GAP / 2, (z0 + z1) / 2)))
    return mod


def hood(w=.6, x0=0.0, top=2.4 - HOOD_Z, mat=None):
    """T-shaped chimney hood; bottom of the canopy at z=0 (sets add HOOD_Z)."""
    p = mat or M["primary"]
    cx = x0 + w / 2
    d, ch = .5, .065
    mod = module()
    b = mod["body"]
    b.append(prism("hood_canopy", [(x0 + w, -d), (x0 + w, 0), (x0, 0), (x0, -d)], 0, ch, p, r=.004, seg=3, grain=0))
    cw, cd = .27, .23
    zl = ch + (top - ch) * .5
    b.append(rbox("hood_chimney_lo", (cw, cd, zl - ch + .002), (cx, -cd / 2, ch + (zl - ch) / 2), p, r=.003, seg=2))
    b.append(rbox("hood_chimney_up", (cw - .008, cd - .004, top - zl), (cx, -(cd - .004) / 2, zl + (top - zl) / 2), p, r=.003, seg=2))
    b.append(rbox("hood_filter", (w - .07, d - .08, .004), (cx, -d / 2, -.0015), M["alu"], r=.004))
    for k in range(9):
        b.append(rbox(f"hood_slot{k}", (.004, d - .12, .0012), (cx - .2 + k * .05, -d / 2, -.0038), M["rubber"], r=0))
    for s in (-1, 1):
        b.append(lathe(f"hood_lamp{s}", [(0, 0), (.025, 0), (.025, .002), (0, .002)], M["led"], (cx + s * (w / 2 - .06), -d + .07, -.0035), 24))
    for k in range(4):
        b.append(rbox(f"hood_btn{k}", (.022, .002, .012), (cx + .1 + k * .034, -d - .001, ch / 2), M["glass_black"], r=.0008))
    b.append(rbox("hood_disp", (.04, .001, .01), (cx + .02, -d - .0012, ch / 2), M["display"], r=0))
    return mod


# =========================================================================== appliances
def fridge_french():
    w, d, h = .91, .72, 1.78
    p = M["primary"]
    mod = module()
    b = mod["body"]
    body_d = .60
    b.append(rbox("fr_body", (w, body_d, h - .02), (w / 2, -body_d / 2, .02 + (h - .02) / 2), p, r=.012, seg=3))
    b.append(rbox("fr_grille", (w - .03, .03, .05), (w / 2, -body_d - .01, .045), M["rubber"], r=.003))
    for k in range(10):
        b.append(rbox(f"fr_vent{k}", (.05, .002, .006), (w / 2 - .25 + k * .055, -body_d - .026, .045), M["glass_black"], r=0))
    dt = .062
    yr = -body_d - .001
    split = .72
    z0 = .075
    zt = h - .004
    for k, (xa, xb, hinge) in enumerate(((0, w / 2, "l"), (w / 2, w, "r"))):
        name = f"door_{k}"
        parts = [rbox(name, (xb - xa - .004, dt, zt - split - .004), ((xa + xb) / 2, yr - dt / 2, (split + zt) / 2), p, r=.016, seg=4)]
        hx = xb - .055 if hinge == "l" else xa + .055
        parts += bar(name + "_h", hx, split + .5, yr - dt, .62, vertical=True, stand=.04, mat=M["steel"])
        if k == 0:
            parts.append(rbox("dispenser", (.19, .006, .3), ((xa + xb) / 2 - .04, yr - dt - .001, split + .62), M["glass_black"], r=.03, seg=4))
            parts.append(rbox("dispenser_bay", (.14, .004, .17), ((xa + xb) / 2 - .04, yr - dt - .004, split + .57), LB.plain("bay", "#202224", .4), r=.02, seg=3))
            parts.append(rbox("dispenser_ui", (.09, .001, .022), ((xa + xb) / 2 - .04, yr - dt - .0045, split + .735), M["display"], r=0))
        mod["moving"].append((name, parts, (xa + .002 if hinge == "l" else xb - .002, yr, (split + zt) / 2)))
    parts = [rbox("drawer_0", (w - .004, dt, split - z0 - .006), (w / 2, yr - dt / 2, (z0 + split - .006) / 2 + .0), p, r=.016, seg=4)]
    parts += bar("drawer_0_h", w / 2, split - .07, yr - dt, .62, stand=.04, mat=M["steel"])
    mod["moving"].append(("drawer_0", parts, (w / 2, yr - dt, (z0 + split) / 2)))
    return mod


def fridge_60():
    w, d, h = .595, .65, 2.01
    p = M["primary"]
    mod = module()
    body_d = .59
    mod["body"].append(rbox("fr_body", (w, body_d, h - .015), (w / 2, -body_d / 2, .015 + (h - .015) / 2), p, r=.01, seg=3))
    mod["body"].append(rbox("fr_kick", (w - .03, .02, .05), (w / 2, -body_d - .005, .03), M["rubber"], r=.003))
    dt = .052
    yr = -body_d - .001
    split = .69
    for k, (za, zb) in enumerate(((.06, split), (split + .004, h - .003))):
        name = f"door_{k}"
        parts = [rbox(name, (w - .004, dt, zb - za - .004), (w / 2, yr - dt / 2, (za + zb) / 2), p, r=.012, seg=4)]
        L = .32 if k == 0 else .5
        hz = zb - .06 - L / 2 if k == 0 else za + .08 + L / 2
        parts.append(rbox(name + "_grip", (.022, .028, L), (w - .03, yr - dt - .012, hz), M["alu"], r=.006, seg=3))
        if k == 1:
            parts.append(rbox("fr_display", (.11, .002, .035), (w / 2, yr - dt - .001, za + .32), M["glass_black"], r=.006, seg=2))
            parts.append(rbox("fr_digits", (.04, .001, .011), (w / 2, yr - dt - .002, za + .32), M["display"], r=0))
        mod["moving"].append((name, parts, (.002, yr, (za + zb) / 2)))
    return mod


def stool(name, x, y, rot=0.0):
    oak = LB.wood("stool_oak", "oak", "#b4875a", size=512, coat=.1) if "stool_oak" not in bpy.data.materials else bpy.data.materials["stool_oak"]
    blk = M["handle"]
    sh = .65
    out = [lathe(f"{name}_seat", [(0, -.035), (.17, -.035), (.185, -.03), (.19, -.018), (.188, -.006), (.18, 0), (0, .004)], oak, (x, y, sh), 48, smooth="smooth")]
    out.append(lathe(f"{name}_hub", [(0, 0), (.12, 0), (.12, .015), (0, .015)], blk, (x, y, sh - .05), 32))
    for k in range(4):
        a = rot + math.pi / 4 + k * math.pi / 2
        top = (x + .1 * math.cos(a), y + .1 * math.sin(a), sh - .04)
        bot = (x + .18 * math.cos(a), y + .18 * math.sin(a), .0)
        out.append(LB.leg(f"{name}_leg{k}", top, bot, .011, .011, blk, segs=12))
        out.append(lathe(f"{name}_foot{k}", [(0, 0), (.013, 0), (.012, .008), (0, .008)], M["rubber"], (bot[0], bot[1], 0), 12))
    ring = [(x + .152 * math.cos(t), y + .152 * math.sin(t), .25) for t in np.linspace(0, 2 * math.pi, 40, endpoint=False)]
    out.append(tube(f"{name}_ring", ring, .008, blk, segs=10, closed=True))
    return out


def island(style="gola"):
    W, D = 1.88, .9
    t = WT
    mod = module()
    stone = M["worktop"]
    b = mod["body"]
    ov = .30
    cab_back = -ov
    for k, x in enumerate((t / 2, W - t / 2)):     # waterfall ends
        b.append(rbox(f"waterfall{k}", (t, D, TOP), (x, -D / 2, TOP / 2), stone, r=.002, seg=2, grain=2))
    b.append(rbox("island_top", (W - 2 * t + .002, D, t), (W / 2, -D / 2, TOP - t / 2), stone, r=.002, seg=2, grain=0))
    x0 = t
    # cabinets face -Y, back panel at y=-ov
    for k, kind in enumerate(("drawers3", "doors2", "drawers3")):
        xa = x0 + k * .6
        m = base_unit(kind, .6, style, tag=f"i{k}_", x0=xa)
        # shift module from back y=0 to back y=-ov
        T = Matrix.Translation((0, -ov - (D - ov - .6) * 0, 0))
        for o in m["body"]:
            o.data.transform(T)
        moved = []
        for nm, parts, org in m["moving"]:
            for o in parts:
                o.data.transform(T)
            moved.append((nm, parts, (org[0], org[1] - ov, org[2])))
        b += m["body"]
        mod["moving"] += moved
    b.append(rbox("island_back", (W - 2 * t, .018, TOP - t - .002), (W / 2, cab_back + .009 + .0, (TOP - t) / 2), M["primary"], r=.0015, seg=2, grain=2))
    for k in range(5):     # grooved back panel (stool side)
        b.append(rbox(f"island_groove{k}", (.004, .002, TOP - t - .08), (t + .3 * (k + 1), cab_back + .0185, (TOP - t) / 2), M["plinth"], r=0))
    for k, x in enumerate((W / 2 - .45, W / 2 + .45)):
        b += stool(f"stool{k}", x, -.07, rot=.2 * k)
    return mod


# =========================================================================== assembly
def place(mod, M_):
    for o in mod["body"] + mod["cutters"]:
        o.data.transform(M_)
    out = []
    for nm, parts, org in mod["moving"]:
        for o in parts:
            o.data.transform(M_)
        out.append((nm, parts, tuple(M_ @ Vector(org))))
    mod["moving"] = out
    return mod


def T(x=0, y=0, z=0, rz=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(rz, 4, "Z")


def finish_module(mod, name="body", extra_body=()):
    body = [o for o in mod["body"] + list(extra_body)]
    objs = [join(name, body)]
    for nm, parts, org in mod["moving"]:
        objs.append(join(nm, parts, origin=org))
    return objs


def standalone_base(kind, w, style="bar"):
    m = base_unit(kind, w, style)
    wt = worktop(0, w, -BASE_D, 0)
    boolean_cut(wt, m["cutters"])
    m["cutters"] = []
    return finish_module(m, extra_body=[wt])


# ----------------------------------------------------------------------- builders
def b_base(kind, w, style="bar", color=None, handle="steel"):
    def f(spec):
        make_materials(color or spec["material_variants"][0]["color"], worktop="oak" if style == "shaker" else "quartz", handle=handle)
        return standalone_base(kind, w, style)
    return f


def b_corner_base(spec):
    make_materials(spec["material_variants"][0]["color"])
    m = corner_base()
    wt = prism("worktop", [(.9, -.6), (.9, 0), (0, 0), (0, -.9), (.6, -.9), (.6, -.6)], TOP - WT, TOP, M["worktop"], r=.003, seg=2, grain=0)
    return finish_module(m, extra_body=[wt])


def b_tall(kind):
    def f(spec):
        make_materials(spec["material_variants"][0]["color"])
        return finish_module(tall_unit(kind))
    return f


def b_wall(w, style="bar", handle="steel"):
    def f(spec):
        make_materials(spec["material_variants"][0]["color"], handle=handle)
        return finish_module(wall_unit(w, style=style))
    return f


def b_wall_corner(spec):
    make_materials(spec["material_variants"][0]["color"])
    return finish_module(corner_wall())


def b_wall_open(spec):
    make_materials("#ebe9e3")
    M["primary"].name = "_unused"
    M["worktop"] = LB.wood("primary", "oak", spec["material_variants"][0]["color"], slot="primary", size=1024, nstr=.5, contrast=1.1)
    return finish_module(wall_open())


def b_hood(spec):
    appliance_materials(spec["material_variants"][0]["color"])
    return finish_module(hood())


def b_fridge(fn):
    def f(spec):
        appliance_materials(spec["material_variants"][0]["color"])
        return finish_module(fn())
    return f


def b_island(spec):
    make_materials(spec["material_variants"][0]["color"], worktop="quartz", handle="black")
    # seating side (overhang + stools) faces the room = +Z (front); drawers / doors face -Z (the kitchen run)
    return finish_module(place(island(), T(rz=math.pi)))


def wall_led(x0, x1):
    return rbox("wc_led", (x1 - x0 - .04, .012, .006), ((x0 + x1) / 2, -WD + .03, WALL_Z - .003 + .0), M["led"], r=.001)


def b_set_straight(spec):
    make_materials(spec["material_variants"][0]["color"], worktop="oak", handle="black")
    style = "bar"
    run = [("sink", .6), ("dishwasher", .6), ("cooker", .6), ("drawers3", .6)]
    base_body, moving, cutters = [], [], []
    x = 0.0
    for i, (kind, w) in enumerate(run):
        m = base_unit(kind, w, style, tag=f"b{i}_", x0=x)
        base_body += m["body"]; moving += m["moving"]; cutters += m["cutters"]
        x += w
    L = x
    wt = worktop(0, L, -BASE_D, 0)
    boolean_cut(wt, cutters)
    objs = [join("body", base_body + [wt])]
    objs += [join(nm, parts, origin=org) for nm, parts, org in moving]
    wall_body, wall_moving = [], []
    x = 0.0
    for i, w in enumerate((.6, .6, None, .6)):
        if w is None:
            m = place(hood(.6, x0=x, mat=M["steel"]), T(z=HOOD_Z))
            w = .6
        else:
            m = place(wall_unit(w, style=style, tag=f"w{i}_", x0=x), T(z=WALL_Z))
            wall_body.append(wall_led(x, x + w))
        wall_body += m["body"]; wall_moving += m["moving"]
        x += w
    wc = join("wall_cabinets", wall_body)
    for nm, parts, org in wall_moving:
        o = join(nm, parts, origin=org)
        o.parent = wc
    return objs + [wc]


def b_set_l(spec):
    make_materials(spec["material_variants"][0]["color"], worktop="oak")
    style = "gola"
    base_body, moving, cutters = [], [], []
    m = corner_base(style, tag="c_")
    base_body += m["body"]; moving += m["moving"]
    x = .9
    for i, (kind, w) in enumerate((("sink", .8), ("dishwasher", .6), ("door1", .4))):
        m = base_unit(kind, w, style, tag=f"b{i}_", x0=x)
        base_body += m["body"]; moving += m["moving"]; cutters += m["cutters"]
        x += w
    Lb = x
    y = .9
    for i, (kind, w) in enumerate((("cooker", .6), ("drawers3", .6))):
        m = place(base_unit(kind, w, style, tag=f"l{i}_"), T(0, -(y + w), 0, math.pi / 2))
        base_body += m["body"]; moving += m["moving"]
        y += w
    Ll = y
    wt_back = worktop(0, Lb, -BASE_D, 0)
    boolean_cut(wt_back, cutters)
    wt_left = worktop(0, BASE_D, -Ll, -BASE_D, grain=1, name="worktop_l")
    objs = [join("body", base_body + [wt_back, wt_left])]
    objs += [join(nm, parts, origin=org) for nm, parts, org in moving]
    wall_body, wall_moving = [], []
    m = place(corner_wall(style, tag="wc_"), T(z=WALL_Z))
    wall_body += m["body"]; wall_moving += m["moving"]
    x = .6
    for i, w in enumerate((.6, .8, .4)):
        m = place(wall_unit(w, style=style, tag=f"w{i}_", x0=x), T(z=WALL_Z))
        wall_body += m["body"] + [wall_led(x, x + w)]; wall_moving += m["moving"]
        x += w
    m = place(wall_open(.3, x0=x), T(z=WALL_Z))
    wall_body += m["body"]
    # left wall: open shelf (0.6-0.9), hood over the cooker (0.9-1.5), wall unit (1.5-2.1)
    m = place(wall_open(.3), T(0, -.9, WALL_Z, math.pi / 2))
    wall_body += m["body"]
    m = place(hood(.6, mat=M["steel"]), T(0, -1.5, HOOD_Z, math.pi / 2))
    wall_body += m["body"]
    m = place(wall_unit(.6, style=style, tag="wl_"), T(0, -2.1, WALL_Z, math.pi / 2))
    wall_body += m["body"]; wall_moving += m["moving"]
    led = wall_led(0, .6)
    led.data.transform(T(0, -2.1, 0, math.pi / 2))
    wall_body.append(led)
    wc = join("wall_cabinets", wall_body)
    for nm, parts, org in wall_moving:
        o = join(nm, parts, origin=org)
        o.parent = wc
    return objs + [wc]


BUILDERS = {
    "base_40": b_base("door1", .4), "base_60": b_base("drawer_door", .6), "base_80": b_base("doors2", .8),
    "base_60_shaker": b_base("drawer_door", .6, "shaker", handle="brass"), "drawers_60": b_base("drawers3", .6),
    "sink_60": b_base("sink", .6), "sink_80": b_base("sink", .8), "corner_base": b_corner_base,
    "dishwasher_60": b_base("dishwasher", .6), "cooker_60": b_base("cooker", .6),
    "oven_tall": b_tall("oven"), "pantry_tall": b_tall("pantry"),
    "wall_40": b_wall(.4), "wall_60": b_wall(.6), "wall_80": b_wall(.8), "wall_60_shaker": b_wall(.6, "shaker", "brass"),
    "wall_corner": b_wall_corner, "wall_open_30": b_wall_open, "hood_60": b_hood,
    "fridge_french": b_fridge(fridge_french), "fridge_60": b_fridge(fridge_60), "island": b_island,
    "set_straight": b_set_straight, "set_l": b_set_l,
}


# =========================================================================== export
def recentre(tops, installation):
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    P = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in meshes])
    lo, hi = P.min(axis=0), P.max(axis=0)
    if installation == "wall":
        shift = Vector((-(lo[0] + hi[0]) / 2, -hi[1], -lo[2]))
    else:
        shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in tops:
        if o.parent is None:
            o.location += shift
    return (hi - lo)


def export(asset_id, tops, out):
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in tops:
        if o.parent is None:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/kitchen/gen_kitchen.py"
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.data.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92,
                              export_apply=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    out.mkdir(parents=True, exist_ok=True)
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(CAT.MODELS)
    for asset_id in only:
        spec = CAT.MODELS[asset_id]
        LB.reset()
        try:
            tops = BUILDERS[spec["builder"]](spec)
        except Exception:
            import traceback
            traceback.print_exc()
            print("KITCHEN_FAILED", asset_id, flush=True)
            continue
        size = recentre(tops, spec["installation"])
        nodes = sorted(o.name for o in bpy.data.objects if o.type in ("MESH", "EMPTY") and o.name != "body")
        export(asset_id, tops, out / f"{asset_id}.glb")
        meta = {"nodes": nodes, "textures": LB.used_textures(), "size_m": [round(float(v), 4) for v in size]}
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("KITCHEN_BUILT", asset_id, meta["size_m"], flush=True)


if __name__ == "__main__":
    main()

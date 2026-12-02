"""Cooking: freestanding cookers (electric glass-ceramic 50/60, gas 50 with lid), hobs (induction, gas on glass),
built-in oven, microwaves (countertop, built-in), hoods (inclined glass, T-shaped chimney 60/90).

Oven doors (`door`) hinge at the bottom: object origin on the bottom hinge line, rotate about X.
Microwave doors hinge on the left (vertical axis). Gas-cooker `lid` hinges at the back edge.
"""
import math
from mathutils import Matrix, Vector
import lib as L
from lib import box, rbox, lathe, join, tube

B = {}


def reg(i):
    def d(f):
        B[i] = f
        return f
    return d


def body_mat(g):
    if g.get("finish") == "inox":
        return L.inox("primary", g["color"], .34, .85)
    return L.enamel("primary", g["color"], .2, coat=.6)


def bar_handle(name, x0, x1, zc, yf, m, r=.0075, stand=.04, posts=True):
    """Tubular bar handle across a door, on two posts (front face at yf)."""
    parts = [tube(name, [(x0, yf - stand, zc), (x1, yf - stand, zc)], r, m, segs=16)]
    if posts:
        for x in (x0 + .02, x1 - .02):
            parts.append(tube(name + f"_p{x:.2f}", [(x, yf - stand + .002, zc), (x, yf + .002, zc + .004)], r * .7, m, segs=12))
    return join(name, parts)


def oven_door(name, x0, x1, z0, z1, yf, t, frame_m, glass_m, handle_m, style="window", window=None, trim_m=None, handle_z=None):
    """Drop-down oven door: 'glass' = full black glass panel with a steel top strip; 'window' = frame in body
    colour with a black glass window. Returns object with origin on the bottom hinge line."""
    W = x1 - x0
    parts = []
    if style == "glass":
        parts.append(box(name + "_core", x0 + .004, x1 - .004, yf + .004, yf + t, z0 + .004, z1 - .004, L.mat("door_core", "#202123", .5), r=.003, seg=1))
        parts.append(box(name + "_glass", x0, x1, yf, yf + .006, z0, z1 - (.05 if trim_m else 0), glass_m, r=.0025, seg=2))
        if trim_m:
            parts.append(box(name + "_trim", x0, x1, yf - .0005, yf + .012, z1 - .05, z1, trim_m, r=.003, seg=2, grain=0))
    else:
        wx0, wx1, wz0, wz1 = window
        fr = box(name + "_frame", x0, x1, yf, yf + t, z0, z1, frame_m, r=.004, seg=3, grain=0)
        fr = L.cut(fr, [L.cutter(wx0, wx1, yf - .01, yf + .006, wz0, wz1, r=.01, seg=3)], L.mat("win_edge", "#2a2b2d", .4))
        parts.append(fr)
        parts.append(box(name + "_win", wx0 - .002, wx1 + .002, yf + .004, yf + .008, wz0 - .002, wz1 + .002, glass_m, r=.006, seg=2))
    hz = handle_z if handle_z is not None else z1 - .045
    parts.append(bar_handle(name + "_handle", x0 + .05, x1 - .05, hz, yf, handle_m))
    o = join(name, parts)
    L.set_origin(o, ((x0 + x1) / 2, yf + t, z0))
    return o


def zone_print(name, zones, z, m, crop=False):
    """Printed cooking-zone circles on glass (flat rings)."""
    polys = []
    for cx, cy, r in zones:
        if crop:   # corner marks like induction hobs
            for k in range(4):
                a = k * math.pi / 2 + math.pi / 4
                polys += L.q_ring(cx, cy, r - .0015, r, 10, a - .35, a + .35)
        else:
            polys += L.q_ring(cx, cy, r - .002, r, 64)
            polys += L.q_ring(cx, cy, r * .62 - .0015, r * .62, 48)
    return L.flat_obj(name, polys, L.top_basis(0, 0, z), m)


def knob_row(prefix, xs, zc, yf, m, r=.019, h=.022, ind_m=None, skirt=None, face_m=None):
    return [L.knob(f"{prefix}{i}", r, h, m, x, yf, zc, segs=36, skirt=skirt, grip=True, face_m=face_m, ind_m=ind_m) for i, x in enumerate(xs)]


# =========================================================================== freestanding cookers
@reg("cooker-electric-50")
@reg("cooker-electric-60")
def build_cooker_electric(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    prim = body_mat(g)
    cer = L.black_glass("ceramic_glass", "#0c0c0d", .04)
    print_m = L.mat("glass_print", "#8c8e91", .5)
    steel = L.alu("handle_steel", "#cfd0d2", .25)
    knob_m = L.mat("knob", g.get("knob", "#1c1d1f"), .35, .3) if g.get("knob") != "steel" else steel
    ledm = L.led("display", "#ff9a3c" if g.get("timer") else "#ffffff", 1.6)
    dark = L.mat("dark", "#141517", .6)
    t = .045
    yf = -D
    # carcass
    parts = [box("carcass", -W / 2, W / 2, -D + t, 0, .012, H - .006, prim, r=.004, seg=2)]
    # glass-ceramic top with a bevelled front edge
    parts.append(box("hob", -W / 2, W / 2, -D, -.005, H - .006, H, cer, r=.0025, seg=2))
    zones = [(-W * .24, -D * .3, .09), (W * .24, -D * .3, .072), (-W * .24, -D * .7 + .0, .072), (W * .24, -D * .7, .09)]
    zones = [(x, y, r) for x, y, r in zones]
    parts.append(zone_print("zones", [(x, y + 0, r) for x, y, r in zones], H + .0004, print_m))
    parts.append(L.flat_obj("hot_led", [L.q_disc(0, -D * .9, .003, 10)], L.top_basis(0, 0, H + .0004), L.led("hot", "#ff4a2a", 1.0)))
    # fascia (control panel), flush with the door front
    fz0, fz1 = H - .115, H - .008
    fas_m = steel if g.get("fascia") == "steel" else prim
    parts.append(box("fascia", -W / 2, W / 2, yf, yf + t, fz0, fz1, fas_m, r=.004, seg=3, grain=0))
    zc = (fz0 + fz1) / 2
    nk = g.get("knobs", 6)
    span = W * .8
    xs = [-span / 2 + span * i / (nk - 1) for i in range(nk)]
    if g.get("timer"):
        xs = [x for x in xs if abs(x) > .05]
        parts.append(box("timer", -.045, .045, yf - .002, yf + .002, zc - .018, zc + .018, L.black_glass(), r=.004, seg=2))
        tw = L.text_width("12:00", .014)
        parts.append(L.flat_obj("timer_t", L.q_text("12:00", -tw / 2, -.007, .014), L.front_basis(0, yf - .0022, zc), ledm))
    parts += knob_row("knob", xs, zc, yf, knob_m, r=.018, h=.02, ind_m=L.mat("ind", "#e9e9e9", .4))
    # small zone pictograms above knobs
    pic = []
    for x in xs:
        pic.append(L.q_ring(x, .03, .0035, .0045, 16))
    parts.append(L.flat_obj("pict", pic, L.front_basis(0, yf - .0003, zc), print_m if g.get("fascia") == "steel" else dark))
    # oven door
    dz0, dz1 = .15, fz0 - .004
    style = g.get("door", "window")
    door = oven_door("door", -W / 2 + .001, W / 2 - .001, dz0, dz1, yf, t, prim, L.black_glass("door_glass", "#0b0c0e", .03), steel, style,
                     window=(-W / 2 + .06, W / 2 - .06, dz0 + .08, dz1 - .1), trim_m=steel if style == "glass" else None)
    # drawer
    dr = box("drawer", -W / 2 + .001, W / 2 - .001, yf, yf + t * .6, .02, dz0 - .004, prim, r=.004, seg=3, grain=0)
    dr = L.cut(dr, [L.cutter(-W * .3, W * .3, yf - .01, yf + .012, dz0 - .025, dz0, r=.004)], dark)
    dr.name = "drawer"
    parts.append(box("plinth", -W / 2 + .02, W / 2 - .02, yf + .02, yf + .05, .0, .02, dark, r=.002, seg=1))
    meta["notes"] = g.get("notes", "")
    return [join("cooker", parts), door, dr]


def burner(prefix, x, y, z, r, cap_m, crown_m, ring_m=None):
    """Gas burner: enamel/steel spill ring, aluminium crown with flame ports, black enamel cap."""
    parts = []
    if ring_m is not None:
        parts.append(lathe(prefix + "_ring", [(r * 1.45, 0), (r * 1.4, .004), (r * 1.1, .006), (r * 1.05, .006)], ring_m, (x, y, z), 40))
    parts.append(lathe(prefix + "_crown", [(r * 1.05, 0), (r * 1.05, .014), (r * .98, .018), (r * .5, .018)], crown_m, (x, y, z), 40))
    parts.append(lathe(prefix + "_cap", [(0, .018), (r * 1.0, .018), (r * .98, .022), (r * .7, .026), (0, .027)], cap_m, (x, y, z), 40, smooth="smooth"))
    return parts


def grate(prefix, x0, x1, y0, y1, z, m, centers):
    """Cast-iron grate section: rounded rectangular frame + fingers pointing to each burner
    (raised pan-support tips), no bars over the flame."""
    parts = []
    w = .008
    h = .014
    for nm, (a, b, c, d) in {"f": (x0, x1, y0, y0 + w), "b": (x0, x1, y1 - w, y1), "l": (x0, x0 + w, y0, y1), "r": (x1 - w, x1, y0, y1)}.items():
        parts.append(box(f"{prefix}_{nm}", a, b, c, d, z, z + h, m, r=.0025, seg=2))
    for k, (cx, cy, r) in enumerate(centers):
        ri = r + .014
        for j, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
            if dx:
                end = x1 - w / 2 if dx > 0 else x0 + w / 2
                a_, b_ = sorted((cx + dx * ri, end))
                parts.append(box(f"{prefix}_{k}{j}", a_, b_, cy - w / 2, cy + w / 2, z + .001, z + h, m, r=.0025, seg=2))
                tip = cx + dx * ri
                parts.append(box(f"{prefix}_{k}{j}t", tip - (.025 if dx > 0 else 0) + (0 if dx > 0 else 0), tip + (0 if dx > 0 else .025), cy - w / 2, cy + w / 2, z + h - .002, z + h + .007, m, r=.003, seg=2))
            else:
                end = y1 - w / 2 if dy > 0 else y0 + w / 2
                a_, b_ = sorted((cy + dy * ri, end))
                parts.append(box(f"{prefix}_{k}{j}", cx - w / 2, cx + w / 2, a_, b_, z + .001, z + h, m, r=.0025, seg=2))
                tip = cy + dy * ri
                parts.append(box(f"{prefix}_{k}{j}t", cx - w / 2, cx + w / 2, tip - (.025 if dy > 0 else 0), tip + (0 if dy > 0 else .025), z + h - .002, z + h + .007, m, r=.003, seg=2))
    for i, (xa, ya) in enumerate(((x0 + .01, y0 + .01), (x1 - .01, y0 + .01), (x0 + .01, y1 - .01), (x1 - .01, y1 - .01))):
        parts.append(lathe(f"{prefix}_foot{i}", [(0, 0), (.005, 0), (.005, .004), (0, .004)], L.rubber(), (xa, ya, z - .003), 10))
    return join(prefix, parts)


@reg("cooker-gas-50")
def build_cooker_gas(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    prim = body_mat(g)
    iron = L.cast_iron()
    cap_m = L.mat("burner_cap", "#151516", .35, coat=.4)
    crown = L.alu("burner_crown", "#9a9c9f", .45)
    steel = L.alu("handle_steel", "#d2d3d5", .22)
    knob_m = L.mat("knob", "#f2f1ee", .3, coat=.4)
    dark = L.mat("dark", "#141517", .6)
    t = .045
    yf = -D
    ztop = H - .034  # grates + closed lid above the cooktop
    parts = [box("carcass", -W / 2, W / 2, -D + t, 0, .012, ztop - .01, prim, r=.004, seg=2)]
    # enamel cooktop with a raised rim and a back strip carrying the lid hinges
    parts.append(box("cooktop", -W / 2, W / 2, -D, -.02, ztop - .012, ztop - .004, prim, r=.004, seg=2, grain=0))
    zt = ztop - .004
    bs = [(-W * .24, -D * .66, .033), (W * .24, -D * .66, .026), (-W * .24, -D * .3, .026), (W * .24, -D * .3, .04)]
    for i, (x, y, r) in enumerate(bs):
        parts += burner(f"b{i}", x, y, zt, r, cap_m, crown, ring_m=steel)
    # two cast-iron grate sections (left / right)
    for side, sx in (("l", -1), ("r", 1)):
        cen = [(x, y, r) for x, y, r in bs if (x < 0) == (sx < 0)]
        x0, x1 = (-W / 2 + .012, -.004) if sx < 0 else (.004, W / 2 - .012)
        parts.append(grate(f"grate_{side}", x0, x1, -D + .018, -.045, zt + .004, iron, cen))
    # fascia with 4 burner knobs + oven knob + ignition button, chrome trim line
    fz0, fz1 = ztop - .125, ztop - .02
    parts.append(box("fascia", -W / 2, W / 2, yf, yf + t, fz0, fz1, prim, r=.004, seg=3, grain=0))
    zc = (fz0 + fz1) / 2
    xs = [-W * .38, -W * .22, -W * .06, W * .1, W * .26]
    parts += knob_row("knob", xs, zc, yf, knob_m, r=.019, h=.024, skirt=.026, face_m=steel, ind_m=dark)
    parts.append(L.disc_front("ignite", .01, .006, steel, W * .39, yf, zc, segs=24, dome=.002))
    parts.append(L.flat_obj("pict", [L.q_disc(x, .042, .003, 10) for x in xs], L.front_basis(0, yf - .0003, zc), dark))
    parts.append(box("trim", -W / 2 + .01, W / 2 - .01, yf - .001, yf + .002, fz0 + .004, fz0 + .008, steel, r=.001, seg=1))
    dz0, dz1 = .15, fz0 - .004
    door = oven_door("door", -W / 2 + .001, W / 2 - .001, dz0, dz1, yf, t, prim, L.black_glass("door_glass", "#0f1012", .03), steel, "window",
                     window=(-W / 2 + .07, W / 2 - .07, dz0 + .07, dz1 - .1))
    dr = box("drawer", -W / 2 + .001, W / 2 - .001, yf, yf + t * .6, .02, dz0 - .004, prim, r=.004, seg=3, grain=0)
    dr = L.cut(dr, [L.cutter(-W * .3, W * .3, yf - .01, yf + .012, dz0 - .025, dz0, r=.004)], dark)
    dr.name = "drawer"
    parts.append(box("plinth", -W / 2 + .02, W / 2 - .02, yf + .02, yf + .05, .0, .02, dark, r=.002, seg=1))
    # glass lid (closed), hinged at the back strip
    lid_m = L.tinted_glass("lid_glass", "#2b2f33", .35)
    lid = box("lid", -W / 2 + .003, W / 2 - .003, -D + .002, -.006, H - .006, H, lid_m, r=.003, seg=2, grain=0)
    parts.append(box("lid_posts", -W / 2, W / 2, -.035, 0, ztop, H - .006, prim, r=.004, seg=2, grain=0))
    lid = join("lid", [lid, box("lid_hinge_l", -W / 2 + .03, -W / 2 + .07, -.03, -.004, H - .012, H - .002, steel, r=.003, seg=1),
                       box("lid_hinge_r", W / 2 - .07, W / 2 - .03, -.03, -.004, H - .012, H - .002, steel, r=.003, seg=1)])
    L.set_origin(lid, (0, -.012, H - .006))
    meta["notes"] = g.get("notes", "")
    return [join("cooker", parts), door, dr, lid]


# =========================================================================== hobs
@reg("hob-induction-60")
def build_hob_induction(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    glass = L.mat("primary", g["color"], .04, 0.0, coat=1.0, coat_rough=.01, slot="primary")
    print_m = L.mat("glass_print", "#a4a6a9", .5)
    body = L.mat("hob_body", "#3c3d40", .6, .3)
    tg = .005
    parts = [box("body", -W / 2 + .016, W / 2 - .016, -D + .016, -.016, 0, H - tg, body, r=.003, seg=1)]
    # frameless glass, polished bevelled front edge
    parts.append(box("glass", -W / 2, W / 2, -D, 0, H - tg, H, glass, r=.0025, seg=3))
    zc = [(-W * .25, -D * .4, .105), (-W * .25, -D * .77, .085), (W * .25, -D * .77, .105), (W * .25, -D * .4, .085)]
    zc = [(x, y + D * .0, r) for x, y, r in zc]
    parts.append(zone_print("zones", [(x, y, r) for x, y, r in zc], H + .0003, print_m, crop=True))
    # TouchSelect strip: on/off, zone selectors, 0..9 digits, timer
    ui = []
    y = -D + .045
    for i in range(10):
        ui += L.q_text(str(i), -.1 + i * .02, -.005, .01)
    ui.append(L.q_ring(-.2, 0, .006, .0075, 20))
    ui.append(L.q_rect(-.2 - .0007, .0, -.2 + .0007, .006))
    for k, x in enumerate((-.15, .15, .2)):
        ui.append(L.q_ring(x, 0, .0045, .0058, 16))
    parts.append(L.flat_obj("touch", ui, L.top_basis(0, y, H + .0003), print_m))
    meta["notes"] = g.get("notes", "")
    return [join("hob", parts)]


@reg("hob-gas-60")
def build_hob_gas(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    glass = L.mat("primary", g["color"], .04, 0.0, coat=1.0, coat_rough=.01, slot="primary")
    iron = L.cast_iron()
    cap_m = L.mat("burner_cap", "#121314", .35, coat=.4)
    crown = L.alu("burner_crown", "#8f9194", .45)
    steel = L.alu("knob_steel", "#c9cacc", .25)
    body = L.mat("hob_body", "#3c3d40", .6, .3)
    tg = .006
    zt = .028
    parts = [box("body", -W / 2 + .02, W / 2 - .02, -D + .02, -.02, 0, zt - tg, body, r=.003, seg=1)]
    parts.append(box("glass", -W / 2, W / 2, -D, 0, zt - tg, zt, glass, r=.0025, seg=3))
    bs = [(-W * .27, -D * .35, .026), (-W * .27, -D * .73, .035), (W * .2, -D * .73, .026), (W * .2, -D * .35, .045)]
    for i, (x, y, r) in enumerate(bs):
        parts += burner(f"b{i}", x, y, zt, r, cap_m, crown, ring_m=steel)
    gz = zt + .001
    gh = H - gz - .024
    for side, (x0, x1) in (("l", (-W / 2 + .015, -.006)), ("r", (.006, W / 2 - .11))):
        cen = [(x, y, r) for x, y, r in bs if (x < 0) == (side == "l")]
        parts.append(grate(f"grate_{side}", x0, x1, -D + .02, -.02, gz, iron, cen))
    # knobs on the right front edge (top-mounted)
    for i in range(4):
        y = -D + .09 + i * .1
        k = L.knob(f"knob{i}", .02, .016, steel, 0, 0, 0, segs=36, grip=True)
        L.xform(k, Matrix.Rotation(-math.pi / 2, 4, "X"))
        L.move(k, (W / 2 - .055, y, zt))
        parts.append(k)
        parts.append(L.flat_obj(f"kp{i}", [L.q_ring(0, 0, .027, .0285, 32)], L.top_basis(W / 2 - .055, y, zt + .0003), L.mat("glass_print", "#a4a6a9", .5)))
    meta["notes"] = g.get("notes", "")
    return [join("hob", parts)]


# =========================================================================== built-in oven
@reg("oven-builtin-60")
def build_oven(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    glass = L.mat("primary", g["color"], .04, 0.0, coat=1.0, coat_rough=.01, slot="primary")
    steel = L.inox("trim_steel", "#cfd0d2", .3, .9, slot="trim_steel")
    box_m = L.mat("oven_box", "#8d8f92", .5, .7)
    ledm = L.led("display", "#ffffff", 1.6)
    knob_m = L.alu("knob_steel", "#cfd0d2", .25)
    tf = .022
    yf = -D
    bd = D - tf - .04  # installation box behind the front frame
    parts = [box("box", -.28, .28, -bd, 0, .005, H - .015, box_m, r=.003, seg=1)]
    # front frame + control panel (black glass with steel strip)
    pz0 = H - .095
    parts.append(box("frame", -W / 2, W / 2, yf + .006, yf + tf + .04 - .02, 0, H, L.mat("frame", "#1a1b1d", .5), r=.003, seg=2))
    parts.append(box("panel", -W / 2, W / 2, yf, yf + .008, pz0, H, glass, r=.003, seg=2))
    parts.append(box("panel_trim", -W / 2, W / 2, yf - .0006, yf + .003, pz0, pz0 + .006, steel, r=.0015, seg=1, grain=0))
    zc = (pz0 + H) / 2 + .003
    for i, x in enumerate((-W * .33, W * .33)):
        parts.append(L.knob(f"knob{i}", .019, .02, knob_m, x, yf, zc, segs=36, grip=False, ind_m=L.mat("ind", "#1a1a1a", .4)))
    parts.append(box("disp", -.07, .07, yf - .0005, yf + .002, zc - .016, zc + .016, L.black_glass("disp_glass", "#050506"), r=.003, seg=1))
    tw = L.text_width("12:00", .016)
    parts.append(L.flat_obj("disp_t", L.q_text("12:00", -tw / 2, -.008, .016), L.front_basis(0, yf - .0008, zc), ledm))
    parts.append(L.flat_obj("disp_ic", [L.q_disc(-.06 + i * .024, 0, .0025, 10) for i in range(6)], L.front_basis(0, yf - .0003, pz0 + .012), L.mat("glass_print", "#9b9da0", .5)))
    door = oven_door("door", -W / 2 + .001, W / 2 - .001, .004, pz0 - .003, yf, tf + .018, None, glass, steel, "glass", trim_m=steel, handle_z=pz0 - .05)
    meta["notes"] = g.get("notes", "")
    return [join("oven", parts), door]


# =========================================================================== microwaves
@reg("microwave-countertop")
def build_mw_counter(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    prim = L.enamel("primary", g["color"], .3, coat=.4)
    glass = L.black_glass("door_glass", "#070809", .02)
    ctrl = L.black_glass("panel_glass", "#0c0d0f", .05)
    print_m = L.mat("panel_print", "#b9bbbe", .5)
    ledm = L.led("display", "#7fe0ff", 1.8)
    feet = L.rubber()
    yf = -D
    t = .03
    parts = [box("cabinet", -W / 2, W / 2, -D + t, 0, .012, H, prim, r=.012, seg=4)]
    pw = .125
    # control panel (right)
    parts.append(box("panel", W / 2 - pw, W / 2 - .002, yf, yf + t + .002, .014, H - .002, ctrl, r=.006, seg=3, grain=0))
    px = W / 2 - pw / 2
    tw = L.text_width("12:00", .016)
    parts.append(L.flat_obj("disp", L.q_text("12:00", -tw / 2, 0, .016), L.front_basis(px, yf - .0004, H - .055), ledm))
    btn = []
    for r in range(5):
        for c in range(2):
            u, v = -.026 + c * .052, -.03 - r * .028
            btn.append(L.q_rect(u - .02, v - .009, u + .02, v + .009) if False else L.q_ring(u, v, .0085, .0095, 4, math.pi / 4, math.pi / 4 + 2 * math.pi))
    parts.append(L.flat_obj("btns", btn, L.front_basis(px, yf - .0004, H - .055), print_m))
    parts.append(L.knob("dial", .022, .014, L.alu("dial_steel", "#c3c4c6", .3), px, yf, .075, segs=36, grip=False))
    parts.append(L.disc_front("release", .02, .004, L.mat("release", "#1b1c1e", .3), px, yf, .03 + .0, segs=24) if False else
                 box("release", px - .04, px + .04, yf - .003, yf + .002, .022, .04, L.mat("release", "#1b1c1e", .3), r=.004, seg=2))
    for sx in (-1, 1):
        for y in (-D + .05, -.05):
            parts.append(lathe(f"foot{sx}{y:.2f}", [(0, 0), (.012, 0), (.012, .012), (0, .012)], feet, (sx * (W / 2 - .04), y, 0), 12))
    # door (handle-less mirror glass, hinge on the left)
    dx0, dx1 = -W / 2 + .002, W / 2 - pw - .003
    d = [box("door_glass", dx0, dx1, yf, yf + t, .014, H - .002, glass, r=.006, seg=3, grain=0)]
    d.append(L.slab("door_view", (dx1 - dx0) * .72, (H - .016) * .62, .0006, L.mat("view", "#1a1d20", .1, coat=1), cx=(dx0 + dx1) / 2 - .01, cz=H / 2, y_back=yf + .0001,
                    rc=.01, bev=.0002, seg=1))
    door = join("door", d)
    L.set_origin(door, (dx0, yf + t, .014))
    meta["notes"] = g.get("notes", "")
    return [join("microwave", parts), door]


@reg("microwave-builtin")
def build_mw_builtin(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    glass = L.mat("primary", g["color"], .04, 0.0, coat=1.0, coat_rough=.01, slot="primary")
    box_m = L.mat("box", "#8d8f92", .5, .7)
    print_m = L.mat("panel_print", "#a9abae", .5)
    ledm = L.led("display", "#ffffff", 1.6)
    steel = L.alu("knob_steel", "#cfd0d2", .25)
    tf = .02
    yf = -D
    parts = [box("box", -.27, .27, -D + tf, 0, .01, H - .01, box_m, r=.003, seg=1),
             box("frame", -W / 2, W / 2, yf + .004, yf + tf, 0, H, L.mat("frame", "#1a1b1d", .5), r=.003, seg=2)]
    pw = .13
    parts.append(box("panel", W / 2 - pw, W / 2, yf, yf + .006, 0, H, glass, r=.003, seg=2, grain=0))
    px = W / 2 - pw / 2
    tw = L.text_width("12:00", .015)
    parts.append(L.flat_obj("disp", L.q_text("12:00", -tw / 2, 0, .015), L.front_basis(px, yf - .0004, H - .07), ledm))
    parts.append(L.flat_obj("icons", [L.q_ring(-.03 + c * .03, -.03 - r * .03, .006, .007, 16) for r in range(2) for c in range(3)],
                            L.front_basis(px, yf - .0004, H - .07), print_m))
    parts.append(L.knob("dial", .022, .02, steel, px, yf, .15, segs=36, grip=False))
    parts.append(box("open_btn", px - .035, px + .035, yf - .002, yf + .002, .04, .056, steel, r=.004, seg=2))
    dx0, dx1 = -W / 2 + .001, W / 2 - pw - .002
    d = [box("door_glass", dx0, dx1, yf, yf + .02, .001, H - .001, glass, r=.003, seg=2, grain=0),
         L.slab("door_view", (dx1 - dx0) * .7, H * .55, .0006, L.mat("view", "#1b1e21", .1, coat=1), cx=(dx0 + dx1) / 2, cz=H / 2, y_back=yf + .0001, rc=.01, bev=.0002, seg=1)]
    door = join("door", d)
    L.set_origin(door, (dx0, yf + .02, .001))
    meta["notes"] = g.get("notes", "")
    return [join("microwave", parts), door]


# =========================================================================== hoods
@reg("hood-inclined-60")
def build_hood_inclined(info, meta):
    """Angled black-glass hood on a steel chimney. Wall item: pivot = bottom centre of the back face."""
    g = info["geo"]
    W, D, H = g["size"]
    hb = g["body_h"]
    glass = L.mat("primary", g["color"], .04, 0.0, coat=1.0, coat_rough=.01, slot="primary")
    steel = L.inox("chimney_steel", "#c9cacc", .3, .9, slot="chimney_steel")
    body_m = L.mat("hood_body", "#1d1e20", .45, .3)
    ledm = L.led("display", "#ffffff", 1.4)
    # side profile of the body: back vertical, sloping front
    prof = [(0, 0), (-D, 0), (-D, .05), (-D * .3, hb), (0, hb)]
    prof = L.fillet(prof, [0, .004, .01, .01, 0], 4)
    parts = [L.profile_x("body", prof, -W / 2 + .004, W / 2 - .004, body_m, bev=.003, seg=2)]
    # glass panel over the slope
    ang = math.atan2(hb - .05, D * .7)
    L_ = math.hypot(hb - .05, D * .7)
    gp = L.slab("glass", W, L_ + .01, .006, glass, cx=0, cz=0, y_back=0, rc=.004, bev=.0015, seg=2, grain=0)
    L.xform(gp, Matrix.Rotation(-(math.pi / 2 - ang), 4, "X"))
    L.move(gp, (0, -D * .65 + .003, (hb + .05) / 2))
    # position: centre of the slope
    parts.append(gp)
    # front lower edge: touch strip
    parts.append(box("edge", -W / 2, W / 2, -D - .002, -D + .02, 0, .05, glass, r=.003, seg=2, grain=0))
    tw = L.text_width("3", .012)
    parts.append(L.flat_obj("ui", [L.q_ring(-.05 + i * .03, .0, .005, .006, 16) for i in range(4)] + L.q_text("3", .08, -.006, .012), L.front_basis(0, -D - .0025, .025), ledm))
    # underside: two grease filters + LED spots
    filt = L.perforated("filter", "#b7b9bb", .35, .9, pitch=10, hole=.32, tile=.05)
    for sx in (-1, 1):
        parts.append(box(f"filter{sx}", sx * W / 4 - W * .2, sx * W / 4 + W * .2, -D + .03, -.04, -.0015, .002, filt, r=.002, seg=1))
    for sx in (-1, 1):
        parts.append(L.flat_obj(f"spot{sx}", [L.q_disc(0, 0, .012, 20)], (Vector((sx * W * .35, -D + .05, -.0018)), Vector((1, 0, 0)), Vector((0, -1, 0))), L.led("lamp", "#fff3dc", 3)))
    # chimney (stainless, telescopic look: two sections)
    cw, cd = g["chimney"]
    ch_top = H
    parts.append(box("chimney_lo", -cw / 2, cw / 2, -cd, 0, hb - .01, hb + (ch_top - hb) * .55, steel, r=.002, seg=2))
    parts.append(box("chimney_hi", -cw / 2 + .004, cw / 2 - .004, -cd + .004, 0, hb + (ch_top - hb) * .55 - .02, ch_top, steel, r=.002, seg=2))
    meta["notes"] = g.get("notes", "")
    return [join("hood", parts)]


@reg("hood-chimney-60")
@reg("hood-chimney-90")
def build_hood_t(info, meta):
    """T-shaped box hood: slim flat canopy with push-buttons on the front edge, rectangular steel chimney."""
    g = info["geo"]
    W, D, H = g["size"]
    ct = g.get("canopy_t", .053)
    prim = L.inox("primary", g["color"], .3, .9)
    btn_m = L.alu("buttons", "#d6d7d9", .2)
    ledm = L.led("led", "#7fd8ff", 1.5)
    filt = L.perforated("filter", "#b7b9bb", .35, .9, pitch=10, hole=.32, tile=.05)
    parts = [box("canopy", -W / 2, W / 2, -D, 0, 0, ct, prim, r=.003, seg=3, grain=0)]
    # push buttons along the front edge (right)
    for i in range(4):
        x = W / 2 - .2 + i * .032
        parts.append(box(f"btn{i}", x - .012, x + .012, -D - .004, -D + .002, ct * .28, ct * .72, btn_m, r=.003, seg=2))
    parts.append(L.flat_obj("led", [L.q_disc(0, 0, .0018, 10)], L.front_basis(W / 2 - .2 - .03, -D - .0003, ct / 2), ledm))
    nf = 2 if W < .8 else 3
    fw = (W - .06) / nf
    for i in range(nf):
        x = -W / 2 + .03 + fw * (i + .5)
        parts.append(box(f"filter{i}", x - fw / 2 + .006, x + fw / 2 - .006, -D + .03, -.04, -.0015, .002, filt, r=.002, seg=1))
    for sx in (-1, 1):
        parts.append(L.flat_obj(f"spot{sx}", [L.q_disc(0, 0, .014, 20)], (Vector((sx * W * .38, -D + .025, -.0018)), Vector((1, 0, 0)), Vector((0, -1, 0))),
                                L.led("lamp", "#fff3dc", 3)))
    cw, cd = g["chimney"]
    ycen = -D * .55
    parts.append(box("chimney_lo", -cw / 2, cw / 2, -cd, 0, ct - .002, ct + (H - ct) * .5, prim, r=.002, seg=2))
    parts.append(box("chimney_hi", -cw / 2 + .004, cw / 2 - .004, -cd + .004, 0, ct + (H - ct) * .5 - .02, H, prim, r=.002, seg=2))
    meta["notes"] = g.get("notes", "")
    return [join("hood", parts)]

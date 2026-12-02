"""Refrigerators: bottom-freezer (two looks), side-by-side, cross-door, under-counter.

Doors are separate nodes (`door_*`) with the object origin on the vertical hinge axis
(outer front corner of the cabinet, bottom of the door) so a planner can swing them.
"""
import math
from mathutils import Matrix
import lib as L
from lib import box, rbox, lathe, join

B = {}


def reg(i):
    def d(f):
        B[i] = f
        return f
    return d


def front_mat(g):
    f = g.get("finish", "inox")
    if f == "inox":
        return L.inox("primary", g["color"], g.get("rough", .34), g.get("metal", .85))
    if f == "matte":
        return L.painted("primary", g["color"], g.get("rough", .5), g.get("metal", .35), slot="primary")
    return L.enamel("primary", g["color"], g.get("rough", .25), coat=g.get("coat", .5))


def door(name, x0, x1, z0, z1, yf, t, m, gk, hinge, r=.008, channel=None, bar=None, grip_top=None, inner=None, extras=()):
    """Door slab x0..x1, z0..z1, front face at yf, thickness t (toward +y).
    channel = (z_a, z_b, depth): vertical grip recess cut into the opening-side edge.
    bar = (z_a, z_b, material): vertical bar handle on the opening side.
    grip_top = depth: finger groove along the top front edge."""
    slab = rbox(name, (x1 - x0, t, z1 - z0), ((x0 + x1) / 2, yf + t / 2, (z0 + z1) / 2), m, r=r, seg=4)
    open_x = x0 if hinge == "right" else x1
    sgn = 1 if hinge == "right" else -1          # +x direction from the opening edge into the door
    cuts = []
    if channel:
        za, zb, dep = channel
        # side pocket: slot in the side face, front lip kept (t * .3)
        xa, xb = (open_x - .01, open_x + sgn * dep) if sgn > 0 else (open_x + sgn * dep, open_x + .01)
        cuts.append(L.cutter(min(xa, xb), max(xa, xb), yf - .01, yf + t * .62, za, zb, r=.006))
    if grip_top:
        cuts.append(L.cutter(x0 + .03, x1 - .03, yf + .006, yf + t * .7, z1 - grip_top, z1 + .01, r=.004))
    if cuts:
        slab = L.cut(slab, cuts, inner)
    parts = [slab]
    # gasket behind the door (fills the 3 mm gap -> dark shadow lines between doors)
    parts.append(L.gasket(name + "_gk", x0 + .006, x1 - .006, z0 + .006, z1 - .006, yf + t, gk, t=.014, depth=.0028))
    if bar:
        za, zb, bm = bar
        bx = open_x + sgn * .035
        parts.append(box(name + "_bar", bx - .011, bx + .011, yf - .03, yf - .016, za, zb, bm, r=.007, seg=3))
        for zz in (za + .03, zb - .03):
            parts.append(box(name + "_post", bx - .008, bx + .008, yf - .018, yf + .001, zz - .015, zz + .015, bm, r=.004, seg=2))
    parts += list(extras)
    o = join(name, parts)
    hx = x1 if hinge == "right" else x0
    L.set_origin(o, (hx, yf + t, z0))
    return o


def carcass(W, Db, H, m, back_m, plinth_m, zb):
    """Cabinet (back plane y = 0) and the recessed vent plinth below the lowest door."""
    parts = [box("carcass", -W / 2, W / 2, -Db, 0, .012, H, m, r=.008, seg=3)]
    parts.append(box("backplate", -W / 2 + .02, W / 2 - .02, -.001, .002, .05, H - .05, back_m, r=.002, seg=1))
    parts.append(box("plinth", -W / 2 + .006, W / 2 - .006, -Db - .012, -Db + .02, .012, zb - .004, plinth_m, r=.003, seg=2))
    parts.append(L.slots("vent", 10, -W / 2 + .06, W / 2 - .06, .016, zb - .01, -Db - .0125, plinth_m.__class__ and L.mat("vent_dark", "#0b0b0c", .8),
                         horizontal=False, depth=.002, r=.001, gap_ratio=.5))
    for sx in (-1, 1):
        for y in (-Db + .05, -.06):
            parts.append(lathe(f"foot{sx}{y:.2f}", [(0, 0), (.018, 0), (.018, .006), (.012, .012), (0, .012)], plinth_m, (sx * (W / 2 - .05), y, 0), 16))
    return parts


def hinge_caps(xs, y0, y1, H, h, m):
    return [box(f"hcap{i}", x - .03, x + .03, y0, y1, H - .003, H + h, m, r=.006, seg=3) for i, x in enumerate(xs)]


def led_panel(name, cx, cz, yf, w, h, text, glass, ledm, icons=4):
    p = [L.slab(name, w, h, .002, glass, cx=cx, cz=cz, y_back=yf + .0002, rc=.006, bev=.0006, seg=1, grain=0)]
    tw = L.text_width(text, h * .32)
    p.append(L.flat_obj(name + "_t", L.q_text(text, -tw / 2, 0, h * .32), L.front_basis(cx, yf - .0021, cz - h * .02), ledm))
    ic = []
    for i in range(icons):
        u = -w * .36 + i * w * .72 / max(1, icons - 1)
        ic.append(L.q_disc(u, -h * .3, h * .045, 12))
    p.append(L.flat_obj(name + "_ic", ic, L.front_basis(cx, yf - .0021, cz), ledm))
    return p


@reg("fridge-bottom-60-185")
@reg("fridge-bottom-60-203")
def build_bottom_freezer(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    t = g.get("door_t", .055)
    gap = .003
    Db = D - t - gap - .002
    prim = front_mat(g)
    gk = L.rubber("gasket", "#151516")
    plinth = L.mat("plinth", "#1f2022", .6)
    back = L.mat("back", "#3a3b3d", .7)
    inner = L.mat("grip_inner", g.get("grip", "#2a2b2d"), .45, .3)
    zb = .055
    hz = H - g.get("cap_h", .008)
    parts = carcass(W, Db, hz, prim, back, plinth, zb)
    parts += hinge_caps([W / 2 - .04], -Db - .001, -Db + .05, hz, g.get("cap_h", .008), L.mat("hinge_cap", g.get("cap", "#9a9c9e"), .35, .6))
    yf = -Db - gap - t
    split = g["split"]
    hinge = g.get("hinge", "right")
    ch = g["channel"]   # (fridge za, zb), (freezer za, zb) as absolute heights
    d_fz = door("door_freezer", -W / 2 + .001, W / 2 - .001, zb, split - .002, yf, t, prim, gk, hinge, r=.009, channel=(*ch[1], .028), inner=inner)
    extras = []
    if g.get("display"):
        dx, dz = g["display"]
        extras = led_panel("disp", dx, dz, yf, .1, .055, "-3", L.black_glass(), L.led("display", "#eef4ff", 1.4))
    d_fr = door("door_fridge", -W / 2 + .001, W / 2 - .001, split + .002, hz - .004, yf, t, prim, gk, hinge, r=.009, channel=(*ch[0], .028), inner=inner, extras=extras)
    meta["notes"] = g.get("notes", "")
    return [join("fridge", parts), d_fr, d_fz]


@reg("fridge-side-by-side-91")
def build_sbs(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    t = .07
    gap = .003
    bar_m = L.mat("handle", g.get("handle", "#2c2d2f"), .35, .6)
    Db = D - t - gap - .002 - .03          # depth includes the bar handles (30 mm)
    prim = front_mat(g)
    gk = L.rubber("gasket", "#151516")
    plinth = L.mat("plinth", "#1c1d1f", .6)
    back = L.mat("back", "#3a3b3d", .7)
    zb = .05
    cap_h = g.get("cap_h", .036)
    hz = H - cap_h
    parts = carcass(W, Db, hz, prim, back, plinth, zb)
    capm = L.mat("hinge_cap", g.get("cap", "#1f2022"), .4)
    parts += [box("hcap_l", -W / 2 + .01, -W / 2 + .1, -Db - .001, -Db + .07, hz - .003, H, capm, r=.01, seg=3),
              box("hcap_r", W / 2 - .1, W / 2 - .01, -Db - .001, -Db + .07, hz - .003, H, capm, r=.01, seg=3)]
    yf = -Db - gap - t
    xs = -W / 2 + W * g.get("left_frac", .44)
    za, zbh = g["bar_z"]
    # dispenser recess on the freezer (left) door
    dw, dz0, dz1 = .2, g["disp_z"][0], g["disp_z"][1]
    dcx = (-W / 2 + xs) / 2 + .01
    dark = L.mat("dispenser", "#141517", .5)
    disp_cut = L.cutter(dcx - dw / 2, dcx + dw / 2, yf - .01, yf + .045, dz0, dz1, r=.012, seg=3)
    left = rbox("door_freezer", (xs - .002 - (-W / 2 + .001), t, hz - .004 - zb), ((-W / 2 + .001 + xs - .002) / 2, yf + t / 2, (zb + hz - .004) / 2), prim, r=.01, seg=4)
    left = L.cut(left, [disp_cut], dark)
    lp = [left, L.gasket("gk_l", -W / 2 + .007, xs - .008, zb + .006, hz - .01, yf + t, gk, t=.014, depth=.0028)]
    # dispenser details: paddle, control strip with icons, drip tray grid
    ledm = L.led("icons", "#cfe8ff", 1.6)
    lp.append(box("paddle", dcx - .035, dcx + .035, yf + .02, yf + .03, dz0 + .08, dz1 - .1, L.mat("paddle", "#2a2b2d", .4), r=.006, seg=2))
    lp.append(box("disp_panel", dcx - dw / 2 + .012, dcx + dw / 2 - .012, yf - .001, yf + .006, dz1 + .02, dz1 + .06, L.black_glass(), r=.004, seg=2))
    lp.append(L.flat_obj("disp_ic", [L.q_disc(-.06 + i * .04, 0, .004, 12) for i in range(4)], L.front_basis(dcx, yf - .0015, dz1 + .04), ledm))
    lp.append(box("drip", dcx - dw / 2 + .015, dcx + dw / 2 - .015, yf + .005, yf + .04, dz0 + .001, dz0 + .012, L.perforated("drip_grid", "#3b3c3f", .4, .3, pitch=10), r=.003, seg=1))
    lp += bar_parts("l", xs - .035, za, zbh, yf, bar_m)
    d_l = join("door_freezer", lp)
    L.set_origin(d_l, (-W / 2, yf + t, zb))
    rp = [rbox("door_fridge", (W / 2 - .001 - xs - .002, t, hz - .004 - zb), ((xs + .002 + W / 2 - .001) / 2, yf + t / 2, (zb + hz - .004) / 2), prim, r=.01, seg=4),
          L.gasket("gk_r", xs + .008, W / 2 - .007, zb + .006, hz - .01, yf + t, gk, t=.014, depth=.0028)]
    rp += bar_parts("r", xs + .035, za, zbh, yf, bar_m)
    d_r = join("door_fridge", rp)
    L.set_origin(d_r, (W / 2, yf + t, zb))
    meta["notes"] = g.get("notes", "")
    return [join("fridge", parts), d_l, d_r]


def bar_parts(p, x, za, zb, yf, m, w=.024, depth=.03):
    """Flat vertical bar handle with two posts; the grip face is a slim rounded bar."""
    out = [box(f"bar_{p}", x - w / 2, x + w / 2, yf - depth, yf - depth + .016, za, zb, m, r=.007, seg=3)]
    for zz in (za + .025, zb - .025):
        out.append(box(f"post_{p}{zz:.2f}", x - w / 2 + .004, x + w / 2 - .004, yf - depth + .012, yf + .002, zz - .02, zz + .02, m, r=.005, seg=2))
    return out


@reg("fridge-cross-door-91")
def build_cross(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    t = .065
    gap = .003
    Db = D - t - gap - .002 - .028
    prim = front_mat(g)
    gk = L.rubber("gasket", "#151516")
    plinth = L.mat("plinth", "#1c1d1f", .6)
    back = L.mat("back", "#3a3b3d", .7)
    bar_m = L.alu("handle", g.get("handle", "#c9cbcd"), .25)
    zb = .06
    cap_h = .012
    hz = H - cap_h
    parts = carcass(W, Db, hz, prim, back, plinth, zb)
    capm = L.mat("hinge_cap", "#2a2b2d", .4)
    parts += [box("hcap_l", -W / 2 + .01, -W / 2 + .09, -Db - .001, -Db + .06, hz - .003, H, capm, r=.006, seg=3),
              box("hcap_r", W / 2 - .09, W / 2 - .01, -Db - .001, -Db + .06, hz - .003, H, capm, r=.006, seg=3)]
    yf = -Db - gap - t
    split = g["split"]
    roots = []
    ledm = L.led("display", "#f2f5ff", 1.6)
    for side, hinge in (("left", "left"), ("right", "right")):
        x0, x1 = (-W / 2 + .001, -.002) if side == "left" else (.002, W / 2 - .001)
        op = x1 if side == "left" else x0
        sg = -1 if side == "left" else 1
        for lvl, (z0, z1, za, zbh) in (("top", (split + .002, hz - .004, split + .06, split + .06 + g["bar_top"])),
                                        ("bottom", (zb, split - .002, split - .06 - g["bar_bot"], split - .06))):
            extras = bar_parts(f"{side}{lvl}", op + sg * .03, za, zbh, yf, bar_m, w=.02, depth=.028)
            if side == "left" and lvl == "top" and g.get("display"):
                dz = g["display"]
                extras += led_panel("disp", (x0 + x1) / 2 + .03, dz, yf, .1, .07, "-18", L.black_glass(), ledm, icons=5)
            name = f"door_{lvl}_{side}"
            slab = rbox(name, (x1 - x0, t, z1 - z0), ((x0 + x1) / 2, yf + t / 2, (z0 + z1) / 2), prim, r=.008, seg=4)
            gkt = L.gasket(name + "_gk", x0 + .006, x1 - .006, z0 + .006, z1 - .006, yf + t, gk, t=.014, depth=.0028)
            o = join(name, [slab, gkt] + extras)
            L.set_origin(o, (x0 if hinge == "left" else x1, yf + t, z0))
            roots.append(o)
    meta["notes"] = g.get("notes", "")
    return [join("fridge", parts)] + roots


@reg("fridge-compact-85")
def build_compact(info, meta):
    """Table-top fridge: worktop lid, one door with a finger groove along its top edge."""
    g = info["geo"]
    W, D, H = g["size"]
    t = .05
    gap = .003
    Db = D - t - gap - .002
    prim = front_mat(g)
    gk = L.rubber("gasket", "#8d8e8f")
    plinth = L.mat("plinth", "#d9d9d6", .5)
    back = L.mat("back", "#3a3b3d", .7)
    top_m = L.painted("worktop", g.get("top", "#ecebe7"), .5)
    zb = .035
    ztop = H - .02
    parts = [box("carcass", -W / 2, W / 2, -Db, 0, .01, ztop, prim, r=.004, seg=2),
             box("worktop", -W / 2, W / 2, -Db - gap - t - .002, 0, ztop, H, top_m, r=.004, seg=3, grain=0),
             box("backplate", -W / 2 + .02, W / 2 - .02, -.001, .002, .05, ztop - .05, back, r=.002, seg=1),
             box("plinth", -W / 2 + .004, W / 2 - .004, -Db - .01, -Db + .01, .01, zb - .003, plinth, r=.003, seg=2)]
    parts.append(L.slots("vent", 8, -W / 2 + .1, W / 2 - .1, .014, zb - .008, -Db - .0105, L.mat("vent_dark", "#2a2a2a", .8), horizontal=False, depth=.002, r=.001))
    for sx in (-1, 1):
        for y in (-Db + .04, -.05):
            parts.append(lathe(f"foot{sx}{y:.2f}", [(0, 0), (.016, 0), (.016, .01), (0, .01)], plinth, (sx * (W / 2 - .05), y, 0), 16))
    yf = -Db - gap - t
    inner = L.mat("grip_inner", g["color"], .35)
    d = door("door", -W / 2 + .001, W / 2 - .001, zb, ztop - .004, yf, t, prim, gk, "right", r=.006, grip_top=.028, inner=inner)
    meta["notes"] = g.get("notes", "")
    return [join("fridge", parts), d]

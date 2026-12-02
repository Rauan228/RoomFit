"""Laundry and dishwashing: front-load washers (deep / slim), top-loader, heat-pump dryer, dishwashers 45 / 60.

Washer / dryer porthole doors (`door`) hinge on a vertical axis at the left (dryer: right) edge of the ring.
Top-loader `lid` hinges at its back edge. Dishwasher `door` hinges at the bottom (rotate about X).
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
    return L.enamel("primary", g["color"], .22, coat=.55)


R90 = (math.pi / 2, 0, 0)


def porthole(name, R, cx, cz, yf, ring_m, glass_m, inner_m, style, hinge="left", grip_m=None):
    """Round door facing -Y, back plane at yf. style: 'samsung' (dark ring + domed tinted glass),
    'lg' (full black tinted glass disc with thin chrome rim), 'dryer' (flat dark frame, grey glass)."""
    p = []
    if style == "lg":
        p.append(lathe(name + "_rim", [(R - .012, 0), (R - .002, 0), (R + .002, .006), (R + .002, .02), (R - .006, .03), (R - .014, .03)], inner_m, (0, 0, 0), 96, rot=R90))
        p.append(lathe(name + "_glass", [(0, .036), (R - .014, .03), (R - .016, .026)], glass_m, (0, 0, 0), 96, rot=R90, smooth="smooth"))
        p.append(lathe(name + "_back", [(R - .02, .002), (R - .05, .01), (0, .012)], L.mat("door_inner", "#3a3d41", .2, .6), (0, 0, 0), 64, rot=R90, smooth="smooth"))
    elif style == "dryer":
        p.append(lathe(name + "_frame", [(R - .07, 0), (R - .06, .02), (R - .004, .022), (R + .002, .016), (R + .002, .002), (R - .004, 0)], ring_m, (0, 0, 0), 96, rot=R90))
        p.append(lathe(name + "_glass", [(0, .026), (R - .07, .022), (R - .072, .018)], glass_m, (0, 0, 0), 64, rot=R90, smooth="smooth"))
    else:
        p.append(lathe(name + "_ring", [(R - .062, 0), (R - .04, -.002), (R - .004, -.002), (R + .004, .008), (R + .004, .024), (R - .006, .036), (R - .05, .04),
                                        (R - .068, .032)], ring_m, (0, 0, 0), 96, rot=R90))
        p.append(lathe(name + "_glass", [(0, .05), (R - .068, .032), (R - .066, .026)], glass_m, (0, 0, 0), 64, rot=R90, smooth="smooth"))
        p.append(lathe(name + "_chrome", [(R - .07, .028), (R - .066, .033), (R - .06, .038), (R - .064, .04)], inner_m, (0, 0, 0), 64, rot=R90, smooth="smooth"))
    if grip_m is not None:
        gx = R - .01 if hinge == "left" else -R + .01
        p.append(box(name + "_grip", gx - .012, gx + .012, -.03, -.01, -.045, .045, grip_m, r=.006, seg=2))
    d = join(name, p)
    d.data.transform(Matrix.Translation((cx, yf, cz)))
    d.data.update()
    hx = cx - R if hinge == "left" else cx + R
    L.set_origin(d, (hx, yf, cz))
    return d


def drum(prefix, R, cx, cz, yf, steel):
    """Visible drum behind the glass: dark gasket bellows + perforated steel drum back."""
    p = [lathe(prefix + "_gasket", [(R, 0), (R - .02, .02), (R - .03, .06), (R - .02, .09)], L.mat("bellows", "#9da0a3", .5), (cx, yf, cz), 64, rot=(-math.pi / 2, 0, 0)),
         L.slab(prefix + "_back", 2 * R - .02, 2 * R - .02, .002, steel, cx=cx, cz=cz, y_back=yf + .1, rc=R - .011, bev=0, seg=1, n=16)]
    return p


def control_panel(prefix, W, z0, z1, yf, panel_m, layout, ledm, print_m, knob_m, drawer_m, dark):
    parts = []
    zc = (z0 + z1) / 2
    # detergent drawer (left)
    if layout.get("drawer"):
        dw = layout["drawer"]
        parts.append(box(prefix + "_drawer", -W / 2 + .012, -W / 2 + .012 + dw, yf - .004, yf + .01, z0 + .008, z1 - .006, drawer_m, r=.004, seg=3, grain=0))
        parts.append(box(prefix + "_drawer_seam", -W / 2 + .01, -W / 2 + .014 + dw, yf - .0012, yf + .01, z0 + .006, z1 - .004, dark, r=.004, seg=1))
        parts.append(box(prefix + "_drawer_grip", -W / 2 + .03, -W / 2 + dw - .01, yf - .0045, yf - .002, z0 + .012, z0 + .02, dark, r=.002, seg=1))
    kx = layout["knob_x"]
    kr = layout.get("knob_r", .03)
    parts.append(lathe(prefix + "_knob_ring", [(kr + .006, 0), (kr + .008, -.001), (kr + .008, -.003), (kr + .004, -.004)], print_m, (kx, yf, zc), 64, rot=R90))
    parts.append(L.knob(prefix + "_knob", kr, .024, knob_m, kx, yf, zc, segs=48, grip=False))
    parts.append(L.flat_obj(prefix + "_knob_ind", [L.q_rect(-.0015, kr * .55, .0015, kr * .9)], L.front_basis(kx, yf - .0245, zc), dark))
    # programme dots around the knob
    parts.append(L.flat_obj(prefix + "_prog", [L.q_disc((kr + .018) * math.cos(a), (kr + .018) * math.sin(a), .0016, 8)
                                                for a in [math.radians(200 - i * 20) for i in range(12)]], L.front_basis(kx, yf - .0003, zc), print_m))
    # display
    dx, dw = layout["display_x"], layout.get("display_w", .11)
    parts.append(box(prefix + "_disp", dx - dw / 2, dx + dw / 2, yf - .0015, yf + .001, zc - .02, zc + .022, L.black_glass("disp_glass", "#08090a"), r=.004, seg=2))
    tw = L.text_width("1:39", .018)
    parts.append(L.flat_obj(prefix + "_digits", L.q_text("1:39", -tw / 2, -.006, .018), L.front_basis(dx, yf - .0017, zc), ledm))
    parts.append(L.flat_obj(prefix + "_dicons", [L.q_disc(-dw * .38 + i * dw * .25, -.013, .0018, 10) for i in range(4)], L.front_basis(dx, yf - .0017, zc), ledm))
    # buttons row
    bx0, n = layout.get("buttons", (dx + dw / 2 + .03, 4))
    for i in range(n):
        x = bx0 + i * .034
        parts.append(box(f"{prefix}_btn{i}", x - .013, x + .013, yf - .002, yf + .001, zc - .007, zc + .005, layout.get("btn_m", print_m), r=.003, seg=2))
        parts.append(L.flat_obj(f"{prefix}_bl{i}", [L.q_disc(0, 0, .0013, 8)], L.front_basis(x, yf - .0003, zc + .014), print_m))
    return parts


@reg("washer-front-60")
@reg("washer-slim-45")
@reg("dryer-heatpump-60")
def build_front_loader(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    style = g["style"]
    prim = body_mat(g)
    ring_m = L.mat("door_ring", g.get("ring", "#2e3134"), .25, .5, coat=.6)
    glass_m = L.tinted_glass("door_glass", g.get("glass", "#1c2126"), g.get("glass_a", .7))
    chrome = L.chrome("chrome", "#dcdcdc", .1)
    steel = L.perforated("drum", "#9fa3a7", .3, 1.0, pitch=18, hole=.25, tile=.08)
    panel_m = prim
    print_m = L.mat("panel_print", g.get("print", "#9b9ea2"), .45)
    knob_m = L.alu("knob", g.get("knob", "#c9cbcd"), .25) if g.get("knob_metal", True) else L.mat("knob", g.get("knob", "#f1f1ef"), .3, coat=.4)
    ledm = L.led("display", g.get("led", "#f4f6f8"), 1.6)
    dark = L.mat("dark", "#1a1b1d", .5)
    dp = g.get("door_proud", .045)
    Db = D - dp
    yf = -Db
    top_t = .02
    parts = [box("cabinet", -W / 2, W / 2, -Db, 0, .012, H - top_t, prim, r=.006, seg=3)]
    parts.append(box("worktop", -W / 2, W / 2, -Db - .002, .0, H - top_t + .0015, H, prim, r=.006, seg=3, grain=0))
    parts.append(box("top_seam", -W / 2 + .004, W / 2 - .004, -Db - .001, -.004, H - top_t - .001, H - top_t + .002, dark, r=.0006, seg=1))
    # control panel band (separate plastic part, seam below)
    pz0, pz1 = H - top_t - g.get("panel_h", .105), H - top_t - .004
    parts.append(box("panel_seam", -W / 2 + .004, W / 2 - .004, yf - .0006, yf + .002, pz0 - .0025, pz0 - .0005, dark, r=.0004, seg=1))
    parts += control_panel("cp", W, pz0, pz1, yf, panel_m, g["layout"], ledm, print_m, knob_m, prim, dark)
    # porthole door + drum
    R, cz = g["door_r"], g["door_z"]
    door = porthole("door", R, 0, cz, yf, ring_m, glass_m, chrome, style, g.get("hinge", "left"), grip_m=None)
    bez = g.get("bezel_m")
    parts.append(lathe("bezel", [(R + .012, 0), (R + .018, -.0015), (R + .018, -.003), (R + .006, -.004)], L.mat("bezel", bez or "#d9dadb", .35, .3), (0, yf, cz), 96, rot=R90))
    parts += drum("drum", R - .05, 0, cz, yf, steel)
    # service hatch bottom right / condensate filter flap
    if style == "dryer":
        parts.append(box("tank", -W / 2 + .012, -W / 2 + .2, yf - .004, yf + .01, pz0 + .01, pz1 - .006, prim, r=.004, seg=3))
        parts.append(L.slots("grille", 7, -W / 2 + .05, W / 2 - .05, .035, .11, yf - .0005, dark, horizontal=True, depth=.002, r=.001))
    else:
        parts.append(box("hatch", W / 2 - .16, W / 2 - .03, yf - .0015, yf + .002, .03, .11, prim, r=.004, seg=2))
        parts.append(box("hatch_seam", W / 2 - .162, W / 2 - .028, yf - .0008, yf + .002, .028, .112, dark, r=.004, seg=1))
    for sx in (-1, 1):
        for y in (-Db + .05, -.05):
            parts.append(lathe(f"foot{sx}{y:.2f}", [(0, 0), (.02, 0), (.02, .006), (.015, .012), (0, .012)], dark, (sx * (W / 2 - .05), y, 0), 16))
    meta["notes"] = g.get("notes", "")
    return [join("washer", parts), door]


@reg("washer-top-40")
def build_top_loader(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    prim = body_mat(g)
    ledm = L.led("display", "#9fe3ff", 1.6)
    print_m = L.mat("panel_print", "#8f9296", .45)
    knob_m = L.alu("knob", "#c9cbcd", .25)
    console_m = L.mat("console", g.get("console", "#e9e9e7"), .3, coat=.4)
    dark = L.mat("dark", "#1a1b1d", .5)
    ct = .1           # console depth (rear strip)
    zt = H - .045     # top deck height; console rises to H
    parts = [box("cabinet", -W / 2, W / 2, -D, 0, .012, zt, prim, r=.008, seg=3)]
    # console: sloped rear block with display and knob facing the user (front-up)
    prof = [(0, zt - .005), (0, H), (-ct * .45, H), (-ct, zt + .012), (-ct, zt - .005)]
    prof = L.fillet(prof, [0, .006, .012, .006, 0], 4)
    parts.append(L.profile_x("console", prof, -W / 2 + .002, W / 2 - .002, console_m, bev=.004, seg=2))
    tilt = math.atan2(ct * .55, H - zt - .012)
    zc = zt + .012 + (H - zt - .012) * .45
    yc = -ct + .45 * ct * .55 - .0012
    k = L.knob("knob", .022, .016, knob_m, 0, 0, 0, segs=40, grip=False)
    L.xform(k, Matrix.Rotation(-tilt, 4, "X"))
    L.move(k, (-W * .22, yc, zc))
    parts.append(k)
    parts.append(L.flat_obj("disp_bg", [L.q_rect(-.006, -.012, .07, .012)], L.tilted_basis(.0, yc - .0002, zc, tilt), L.black_glass("disp_glass", "#08090a")))
    parts.append(L.flat_obj("disp", L.q_text("0:59", 0, -.007, .014), L.tilted_basis(.005, yc - .0006, zc, tilt), ledm))
    parts.append(L.flat_obj("btns", [L.q_disc(i * .028, 0, .0045, 14) for i in range(2)], L.tilted_basis(W * .25, yc - .0004, zc, tilt), print_m))
    # lid (front 2/3 of the deck), hinged at its back edge
    lid_y0, lid_y1 = -D + .015, -ct - .012
    lid = box("lid", -W / 2 + .012, W / 2 - .012, lid_y0, lid_y1, zt - .002, zt + .008, prim, r=.004, seg=2, grain=0)
    lid = join("lid", [lid, box("lid_grip", -.06, .06, lid_y0 - .004, lid_y0 + .015, zt - .003, zt + .004, dark, r=.003, seg=2)])
    L.set_origin(lid, (0, lid_y1, zt + .008))
    # recessed deck rim around the lid
    parts.append(box("deck_seam", -W / 2 + .009, W / 2 - .009, lid_y0 - .003, lid_y1 + .003, zt - .001, zt + .0005, dark, r=.002, seg=1))
    # front: filter hatch + plinth seam
    parts.append(box("hatch", -W / 2 + .03, W / 2 - .03, -D - .0015, -D + .002, .03, .13, prim, r=.004, seg=2))
    parts.append(box("hatch_seam", -W / 2 + .028, W / 2 - .028, -D - .0008, -D + .002, .028, .132, dark, r=.004, seg=1))
    for sx in (-1, 1):
        for y in (-D + .05, -.05):
            parts.append(lathe(f"foot{sx}{y:.2f}", [(0, 0), (.018, 0), (.018, .012), (0, .012)], dark, (sx * (W / 2 - .04), y, 0), 16))
    meta["notes"] = g.get("notes", "")
    return [join("washer", parts), lid]


@reg("dishwasher-45")
@reg("dishwasher-60")
def build_dishwasher(info, meta):
    """Freestanding dishwasher: worktop lid, full-height door with control strip and recessed
    grip along its top, kick plinth. Door hinges at the bottom."""
    g = info["geo"]
    W, D, H = g["size"]
    prim = body_mat(g)
    side_m = L.enamel("cabinet", g.get("side", "#ecebe8"), .3, coat=.3, slot="cabinet") if g.get("finish") == "inox" else prim
    top_m = L.painted("worktop", g.get("top", "#e3e2df"), .45)
    strip_m = L.mat("control_strip", g.get("strip", "#e8e8e6"), .3, coat=.4)
    print_m = L.mat("panel_print", "#6f7276", .45)
    ledm = L.led("display", "#ffffff", 1.6)
    dark = L.mat("dark", "#2a2b2d", .5)
    t = .06
    Db = D - t - .002
    ztop = H - .025
    parts = [box("cabinet", -W / 2, W / 2, -Db, 0, .01, ztop, side_m, r=.004, seg=2)]
    parts.append(box("worktop", -W / 2, W / 2, -D, 0, ztop, H, top_m, r=.005, seg=3, grain=0))
    pz = .1
    parts.append(box("plinth", -W / 2 + .003, W / 2 - .003, -D + .015, -D + .04, .01, pz - .004, L.mat("plinth", g.get("plinth", "#55585c"), .5), r=.003, seg=2))
    for sx in (-1, 1):
        parts.append(lathe(f"foot{sx}", [(0, 0), (.016, 0), (.016, .012), (0, .012)], dark, (sx * (W / 2 - .04), -D + .06, 0), 16))
    yf = -D
    z0, z1 = pz, ztop - .003
    door = box("door", -W / 2 + .001, W / 2 - .001, yf, yf + t, z0, z1, prim, r=.004, seg=3, grain=0 if g.get("finish") == "inox" else 2)
    # recessed grip under the control strip
    door = L.cut(door, [L.cutter(-W * .3, W * .3, yf - .01, yf + .02, z1 - .085, z1 - .06, r=.006)], dark)
    parts_d = [door]
    # control strip on the top front of the door
    sz0, sz1 = z1 - .055, z1 - .004
    parts_d.append(box("strip", -W / 2 + .003, W / 2 - .003, yf - .002, yf + .004, sz0, sz1, strip_m, r=.003, seg=2, grain=0))
    zc = (sz0 + sz1) / 2
    bx = [-W * .38, -W * .3] + [W * (-.06 + .07 * i) for i in range(5)]
    for i, x in enumerate(bx):
        parts_d.append(L.flat_obj(f"btn{i}", [L.q_ring(0, 0, .0045, .0058, 16)], L.front_basis(x, yf - .0025, zc), print_m))
    parts_d.append(box("disp", -W * .2 - .03, -W * .2 + .03, yf - .0028, yf, zc - .011, zc + .011, L.black_glass("disp_glass", "#08090a"), r=.003, seg=1))
    tw = L.text_width("2:55", .012)
    parts_d.append(L.flat_obj("digits", L.q_text("2:55", -tw / 2, -.006, .012), L.front_basis(-W * .2, yf - .0029, zc), ledm))
    d = join("door", parts_d)
    L.set_origin(d, (0, yf + t, z0))
    meta["notes"] = g.get("notes", "")
    return [join("dishwasher", parts), d]

"""Climate and small appliances: split-AC indoor unit, air purifier, robot vacuum, coffee machine."""
import math
import numpy as np
from mathutils import Matrix, Vector
import lib as L
from lib import box, rbox, lathe, join, tube

B = {}


def reg(i):
    def d(f):
        B[i] = f
        return f
    return d


@reg("ac-split-wall")
def build_ac(info, meta):
    """Wall split-system indoor unit: soft D-section body, flat glossy front panel, bottom louver,
    hidden-until-lit LED temperature display at the front right. Pivot = bottom centre of the back face."""
    g = info["geo"]
    W, D, H = g["size"]
    prim = L.mat("primary", g["color"], .32, 0.0, coat=.35, coat_rough=.08, slot="primary")
    panel = L.mat("front_panel", g.get("panel", g["color"]), .14, 0.0, coat=.8, coat_rough=.03)
    dark = L.mat("outlet_dark", "#2a2c2f", .7)
    vane = L.mat("louver", g.get("louver", "#ecedea"), .3, coat=.3)
    disp = L.led("display", g.get("led", "#d9f1ff"), 2.0)
    capw = .012
    # side profile (y, z): back flat, top flat, front gently curved, underside rising toward the wall
    prof = [(0, H * .22), (0, H), (-D * .82, H), (-D, H * .78), (-D, H * .32), (-D * .93, H * .08), (-D * .78, 0), (-D * .42, .004), (-D * .08, H * .12)]
    prof = L.fillet(prof, [.0, .004, .035, .05, .03, .03, .02, .05, .03], 8)
    parts = [L.profile_x("body", prof, -W / 2 + capw, W / 2 - capw, prim, bev=0, seg=1)]
    for sx in (-1, 1):
        c = L.profile_x(f"cap{sx}", prof, -capw / 2, capw / 2, prim, bev=.005, seg=3)
        L.move(c, (sx * (W / 2 - capw / 2), 0, 0))
        parts.append(c)
    # front panel: flat glossy plate over the upper front
    pz0, pz1 = H * .36, H * .97
    fp = L.slab("panel", W - .035, pz1 - pz0, .006, panel, cx=0, cz=(pz0 + pz1) / 2, y_back=-D + .003, rc=.006, bev=.002, seg=2, grain=0)
    parts.append(fp)
    # air outlet: dark recess under the front with a curved louver blade
    parts.append(box("outlet", -W / 2 + .04, W / 2 - .04, -D * .93, -D * .5, .006, .024, dark, r=.004, seg=2))
    blade = [(-D * .98, .03), (-D * .9, .012), (-D * .62, .016), (-D * .66, .022), (-D * .9, .02)]
    parts.append(L.profile_x("louver", L.fillet(blade, [.004, .02, .002, .002, .02], 6), -W / 2 + .045, W / 2 - .045, vane, bev=.0015, seg=1))
    # LED display (two digits + small icons) at the lower right of the panel
    dx = W / 2 - .12
    parts.append(L.flat_obj("disp", L.q_text("24", 0, 0, .016), L.front_basis(dx, -D - .0035, pz0 + .03), disp))
    parts.append(L.flat_obj("disp_ic", [L.q_disc(-.012, .008, .0018, 12), L.q_disc(.04, .008, .0018, 12)], L.front_basis(dx, -D - .0035, pz0 + .03), disp))
    # thin seam between panel and lower body
    meta["notes"] = g.get("notes", "")
    return [join("ac_unit", parts)]


@reg("air-purifier")
def build_purifier(info, meta):
    """Tall rounded-square column: solid base and top collar, 360° perforated intake shell,
    round outlet grille on top with a circular display in the centre."""
    g = info["geo"]
    W, D, H = g["size"]
    rc = g.get("rc", .045)
    prim = L.mat("primary", g["color"], .38, 0.0, coat=.2, slot="primary")
    perf = L.perforated("intake", g["color"], .5, 0.0, pitch=16, hole=.3, tile=.15)
    grille = L.mat("outlet_grille", g.get("grille", "#d8d8d6"), .45)
    dark = L.mat("dark", "#1e1f21", .4, coat=.6)
    disp = L.led("display", "#eef6ff", 1.6)
    out = L.LP.rrect(W, D, rc, 10)
    zb, zt = .045, H - .07
    c0 = (0, -D / 2, 0)
    parts = [L.plate("base", out, zb, prim, bev=.004, seg=2, loc=c0), L.plate("intake", out, zt - zb, perf, z0=zb, bev=.0005, seg=1, loc=c0),
             L.plate("collar", out, H - zt, prim, z0=zt, bev=.006, seg=3, loc=c0)]
    # seams (shadow lines) between shells
    for z in (zb, zt):
        parts.append(L.plate(f"seam{z:.3f}", L.LP.rrect(W - .003, D - .003, rc - .0015, 10), .002, dark, z0=z - .001, bev=0, seg=1, loc=c0))
    # outlet grille: slightly recessed disc of concentric fins
    R = min(W, D) * .42
    parts.append(lathe("outlet_well", [(0, 0), (R + .004, 0), (R + .004, .004)], dark, (0, -D / 2, H - .004), 64))
    fins = []
    for i in range(9):
        r0 = .045 + i * (R - .045) / 9
        fins.append(lathe(f"fin{i}", [(r0, 0), (r0 + .0035, 0), (r0 + .0035, .0035), (r0, .0035)], grille, (0, -D / 2, H - .0045), 64))
    parts += fins
    for k in range(6):  # radial spokes
        a = k * math.pi / 3
        s = rbox(f"spoke{k}", (R - .04, .004, .004), ((R + .04) / 2 * math.cos(a), -D / 2 + (R + .04) / 2 * math.sin(a), H - .0025), grille, r=.001, seg=1)
        L.rot(s, a, "Z", ((R + .04) / 2 * math.cos(a), -D / 2 + (R + .04) / 2 * math.sin(a), 0))
        parts.append(s)
    parts.append(lathe("display", [(0, 0), (.042, 0), (.042, .004), (.04, .005), (0, .005)], dark, (0, -D / 2, H - .004), 48))
    parts.append(L.flat_obj("pm", L.q_text("12", 0, 0, .014), L.top_basis(-.011, -D / 2 - .007, H + .0012), disp))
    parts.append(L.ring_flat("disp_ring", 0, -D / 2, H + .0011, .033, .035, disp, 48))
    # feet ring (rubber) to lift the base visually
    parts.append(L.plate("foot", L.LP.rrect(W - .03, D - .03, rc - .015, 10), .003, L.rubber(), z0=-.003, bev=.001, seg=1, loc=c0))
    meta["notes"] = g.get("notes", "")
    return [join("purifier", parts)]


@reg("robot-vacuum")
def build_vacuum(info, meta):
    """Round robot vacuum with a lidar turret, front bumper band, two buttons, side brush."""
    g = info["geo"]
    Dm, H = g["diameter"], g["height"]
    Ht = g.get("turret_h", .012)
    Hb = H - Ht
    R = Dm / 2
    prim = L.mat("primary", g["color"], .2, 0.0, coat=.6, coat_rough=.04, slot="primary")
    side = L.mat("side_band", g.get("side", "#2a2b2d"), .45)
    bump = L.mat("bumper", g.get("bumper", "#1f2022"), .5)
    turret_m = L.mat("turret", g.get("turret", g["color"]), .25, coat=.5)
    btn = L.mat("button", g.get("btn", "#d0d1d2"), .3, .5)
    ledm = L.led("led", "#ffffff", 1.4)
    cy = -R
    parts = [lathe("chassis", [(0, 0), (R - .012, 0), (R - .004, .006), (R - .001, .02), (R - .001, Hb - .022), (0, Hb - .022)], side, (0, cy, 0), 96)]
    parts.append(lathe("top", [(R - .002, Hb - .023), (R - .002, Hb - .01), (R - .008, Hb - .002), (R - .02, Hb), (0, Hb)], prim, (0, cy, 0), 96, smooth="smooth"))
    # front bumper: 160 deg arc band slightly proud
    a0, a1 = math.radians(-170), math.radians(-10)
    n = 40
    rings = []
    for (r, z) in ((R + .0015, .012), (R + .003, .016), (R + .003, Hb - .028), (R + .0015, Hb - .024)):
        rings.append([(r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n), z) for i in range(n + 1)])
    G = np.array(rings).transpose(1, 0, 2)
    bo = L.LB.grid_obj("bumper", G)
    bo.data.materials.append(bump)
    bo.data.shade_smooth()
    parts.append(bo)
    # lidar turret (slightly toward the back), with a dark window band
    ty = cy + R * .18
    parts.append(lathe("turret", [(0, Hb - .001), (.042, Hb - .001), (.042, Hb + Ht * .3), (.04, Hb + Ht * .36), (.04, Hb + Ht * .72), (.042, Hb + Ht * .78),
                                  (.042, Hb + Ht - .002), (.04, H), (0, H)], turret_m, (0, ty, 0), 64))
    parts.append(lathe("turret_win", [(.0405, Hb + Ht * .34), (.0405, Hb + Ht * .74)], L.mat("lidar_window", "#0d0e10", .1, coat=1), (0, ty, 0), 64, smooth="smooth"))
    # buttons in front of the turret
    for i, x in enumerate((-.018, .018)):
        parts.append(lathe(f"btn{i}", [(0, 0), (.007, 0), (.007, .0012), (.005, .0018), (0, .0018)], btn, (x, cy - R * .32, Hb - .0003), 24))
    parts.append(L.flat_obj("btn_led", [L.q_ring(0, 0, .0045, .0055, 24)], L.top_basis(.018, cy - R * .32, Hb + .0018), ledm))
    # side brush (front right, underneath)
    br = L.mat("brush", "#3a3b3e", .6)
    for k in range(3):
        a = -math.pi / 2 + .5 + k * 2 * math.pi / 3
        p0 = Vector((R * .62, cy - R * .55, .004))
        parts.append(tube(f"bristle{k}", [tuple(p0), tuple(p0 + Vector((math.cos(a) * .06, math.sin(a) * .06, -.001)))], .0012, br, segs=6))
    parts.append(lathe("brush_hub", [(0, 0), (.009, 0), (.009, .004), (0, .005)], br, (R * .62, cy - R * .55, .002), 20))
    meta["notes"] = g.get("notes", "")
    return [join("vacuum", parts)]


@reg("coffee-machine")
def build_coffee(info, meta):
    """Bean-to-cup espresso machine: tall box body with soft vertical edges, top control panel with
    two dials and buttons, central height-adjustable spout, drip tray with steel grid, steam wand on the right,
    bean-hopper lid at the back left. Pivot = bottom centre."""
    g = info["geo"]
    W, D, H = g["size"]
    prim = L.mat("primary", g["color"], .3, 0.0, coat=.4, coat_rough=.06, slot="primary")
    face = L.mat("front_panel", g.get("face", "#2b2c2e"), .35, .4)
    steel = L.alu("steel", "#c7c8ca", .25)
    dark = L.mat("dark", "#111214", .4)
    disp = L.led("icons", "#f2f2f2", 1.3)
    # body: footprint is wider at the front, with rounded vertical edges
    zt = H
    out = L.LP.rrect(W, D - .012, .03, 8)
    parts = [L.plate("body", out, zt - .065, prim, z0=.065, bev=.008, seg=3, loc=(0, -(D - .012) / 2, 0))]
    # lower body around the drip tray (narrower recess for cups)
    parts.append(box("base_back", -W / 2, W / 2, -D * .62, -.0, 0, .068, prim, r=.008, seg=3))
    # cup recess: dark back wall between spout and tray
    parts.append(box("recess", -W / 2 + .03, W / 2 - .03, -D + .004, -D + .016, .07, .21, dark, r=.004, seg=2))
    # front facade above the recess (silver/graphite panel)
    parts.append(L.slab("facade", W - .012, zt - .225, .006, face, cx=0, cz=(zt + .225) / 2 - .003, y_back=-D + .012, rc=.02, bev=.002, seg=2, grain=0))
    # control strip: two dials + buttons on the top front
    zc = zt - .045
    for i, x in enumerate((-W * .32, W * .32)):
        parts.append(L.knob(f"dial{i}", .018, .012, steel, x, -D + .006, zc, segs=40, grip=False))
        parts.append(L.flat_obj(f"dial_ind{i}", [L.q_rect(-.001, .009, .001, .016)], L.front_basis(x, -D - .0062, zc), dark))
    for i in range(4):
        x = -W * .14 + i * W * .093
        parts.append(L.disc_front(f"btn{i}", .0075, .003, steel, x, -D + .006, zc, segs=24))
        parts.append(L.flat_obj(f"btn_ic{i}", [L.q_disc(0, 0, .0022, 10)], L.front_basis(x, -D + .006 - .0033, zc + .0125), disp))
    # spout block (two nozzles)
    parts.append(box("spout", -.035, .035, -D - .012, -D + .02, .2, .245, steel, r=.008, seg=3))
    for sx in (-1, 1):
        parts.append(lathe(f"nozzle{sx}", [(0, 0), (.0055, 0), (.0065, .012), (0, .012)], dark, (sx * .012, -D - .002, .188), 16))
    # drip tray (pulls out) with steel cup grid
    tray = box("tray", -W / 2 + .006, W / 2 - .006, -D - .02, -D * .55, .006, .07, prim, r=.008, seg=3)
    grid = box("tray_grid", -W / 2 + .025, W / 2 - .025, -D - .012, -D * .7, .07, .073, L.perforated("grid", "#c6c7c8", .3, 1.0, pitch=18, hole=.3, tile=.04), r=.002, seg=1)
    parts += [tray, grid]
    # steam wand on the right front corner
    sw = [(W / 2 - .02, -D + .03, zt - .09), (W / 2 + .006, -D + .01, zt - .11), (W / 2 + .012, -D - .005, zt - .16), (W / 2 + .012, -D - .01, .12)]
    parts.append(tube("wand", sw, .0045, steel, segs=12))
    parts.append(lathe("wand_tip", [(0, 0), (.008, 0), (.009, .05), (.006, .055), (0, .055)], dark, (W / 2 + .012, -D - .01, .07), 20))
    # top: bean hopper lid (back left) + water tank lid (back right)
    parts.append(L.plate("hopper_lid", L.LP.rrect(W * .42, D * .34, .03, 10), .004, L.mat("hopper_lid", "#151618", .25, coat=.6), z0=zt - .001, bev=.002, seg=2, loc=(-W * .2, -D * .36, 0)))
    parts.append(L.plate("tank_lid", L.LP.rrect(W * .3, D * .22, .015, 8), .002, prim, z0=zt - .001, bev=.001, seg=1, loc=(W * .26, -D * .2, 0)))
    parts.append(L.plate("cup_warmer", L.LP.rrect(W * .8, D * .25, .015, 8), .002, steel, z0=zt - .001, bev=.001, seg=1, loc=(0, -D * .8, 0)))
    meta["notes"] = g.get("notes", "")
    return [join("coffee", parts)]

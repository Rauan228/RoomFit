"""Bathroom models for RoomFit catalog v2 (Blender generator).

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/bathroom/gen.py -- <raw_dir> [--only id,id]

Normally run by build.py. Writes <raw_dir>/<id>.glb (unoptimised) + <id>.meta.json.
Authoring axes (Blender): X = right, -Y = FRONT (glTF +Z), Z = up, metres.
Floor items: pivot = bottom centre of the bounding box. Wall items: pivot = bottom centre
of the back face (back face at Blender y = 0, model at y < 0).

Reuses the helpers of asset_factory/landing_build_v2.py (rbox, lathe, tube, Poly Haven
PBR materials). Shells (baths, basins, trays, toilet bowls, basket) are lofts of
resampled closed rings along a filleted (inset, z) profile, so rims and bowls are
smooth and watertight without boolean ops.
"""
import sys, math, json
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
sys.path.insert(0, str(FACTORY))
sys.path.insert(0, str(HERE))
import landing_build_v2 as LB  # noqa: E402
import catalog as CAT  # noqa: E402

LP = LB.LP
rbox, lathe, tube, finish, join, pbr, plain = LB.rbox, LB.lathe, LB.tube, LB.finish, LB.join, LB.pbr, LB.plain
verts_np, set_verts, vnormals, fbm, apply_mods = LB.verts_np, LB.set_verts, LB.vnormals, LB.fbm, LB.apply_mods
TILE = LB.TILE
META = {}


# =========================================================================== materials
def ceramic(name="ceramic", color="#f4f3ef", slot=None):
    return pbr(name, None, color, rough=.07, coat=1.0, coat_rough=.03, slot=slot)


def chrome(name="chrome", color="#f0f0f0", rough=.06, slot=None):
    return pbr(name, None, color, rough=rough, metal=1.0, slot=slot)


def glass(name="glass", color="#d9e8e5", alpha=.14):
    return LB.glass(name, color, alpha)


def primary_plain(color, rough, metal=0.0, coat=0.0):
    m = pbr("primary", None, color, rough=rough, metal=metal, coat=coat, slot="primary")
    return m


# =========================================================================== ring / loft helpers
def ccw(P):
    P = np.asarray(P, float)
    a = np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1))
    return P if a > 0 else P[::-1].copy()


def resample(poly, k, c, lam=.06):
    """Closed polygon -> k points, starting where the +X ray from c crosses it, spaced by
    arclength + lam * turning angle (more points on tight corners), CCW."""
    P = ccw(poly)
    n = len(P)
    best = None
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        if (a[1] - c[1]) * (b[1] - c[1]) <= 0 and abs(b[1] - a[1]) > 1e-12:
            t = (c[1] - a[1]) / (b[1] - a[1])
            x = a[0] + t * (b[0] - a[0])
            if x > c[0] and (best is None or x > best[0]):
                best = (x, i)
    x, i = best
    s = np.array([x, c[1]])
    Q = np.vstack([s, np.roll(P, -(i + 1), axis=0), s])
    d = np.diff(Q, axis=0)
    seg = np.linalg.norm(d, axis=1)
    ang = np.arctan2(d[:, 1], d[:, 0])
    turn = np.abs((np.diff(ang, prepend=ang[-1]) + np.pi) % (2 * np.pi) - np.pi)
    w = seg + lam * turn
    cum = np.concatenate([[0], np.cumsum(w)])
    t = np.linspace(0, cum[-1], k, endpoint=False)
    return np.stack([np.interp(t, cum, Q[:, 0]), np.interp(t, cum, Q[:, 1])], 1)


def fillet_path(pts, radii, n=6):
    """Open 2D polyline with rounded interior corners (radius per point)."""
    P = [np.asarray(p, float) for p in pts]
    out = [tuple(P[0])]
    for i in range(1, len(P) - 1):
        a, b, c = P[i - 1], P[i], P[i + 1]
        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        d1, d2 = a - b, c - b
        l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
        d1, d2 = d1 / l1, d2 / l2
        ang = math.acos(np.clip(np.dot(d1, d2), -1, 1))
        if r <= 0 or ang > math.pi - 1e-3:
            out.append(tuple(b)); continue
        t = min(r / math.tan(ang / 2), l1 * .49, l2 * .49)
        r = t * math.tan(ang / 2)
        p1, p2 = b + d1 * t, b + d2 * t
        bis = (d1 + d2) / np.linalg.norm(d1 + d2)
        cen = b + bis * (r / math.sin(ang / 2))
        a1, a2 = math.atan2(*(p1 - cen)[::-1]), math.atan2(*(p2 - cen)[::-1])
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        for j in range(n + 1):
            aa = a1 + da * j / n
            out.append((cen[0] + r * math.cos(aa), cen[1] + r * math.sin(aa)))
    out.append(tuple(P[-1]))
    return out


def loft(name, rings, mats, band_mat=None, cap_first=None, cap_last=None, closed_v=False, smooth_angle=40):
    """Quad loft through rings (list of (k, 3) arrays). Normals point outward for rings that
    are CCW (seen from +Z) and rise, upward for rings moving inward at one height.
    cap_* = 'down' / 'up' adds a fan cap at that ring."""
    k = len(rings[0])
    V = np.concatenate(rings)
    F, M = [], []
    nr = len(rings)
    for j in range(nr if closed_v else nr - 1):
        j2 = (j + 1) % nr
        for i in range(k):
            i2 = (i + 1) % k
            F.append((j * k + i, j * k + i2, j2 * k + i2, j2 * k + i))
            M.append(band_mat(j) if band_mat else 0)
    extra = []
    for which, mode in ((0, cap_first), (nr - 1, cap_last)):
        if not mode:
            continue
        ci = len(V) + len(extra)
        extra.append(rings[which].mean(axis=0))
        for i in range(k):
            a, b = which * k + i, which * k + (i + 1) % k
            F.append((ci, a, b) if mode == "up" else (ci, b, a))
            M.append(band_mat(which - (1 if which else 0)) if band_mat else 0)
    if extra:
        V = np.vstack([V, extra])
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], F)
    me.update()
    o = LB.new_obj(name, me)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", np.array(M, dtype=np.int32))
    me.update()
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    return o


def shell(name, ring_fn, path, k, mats, band_mat=None, cap_first=None, cap_last="up", smooth_angle=40, uv_tile=None, grain=2):
    rings = [np.column_stack([ring_fn(s), np.full(k, z)]) for s, z in path]
    o = loft(name, rings, mats, band_mat, cap_first, cap_last, smooth_angle=smooth_angle)
    if uv_tile:
        LB.box_uv(o, uv_tile, grain)
    return o


def lerp_keys(keys, s):
    """keys: list of (s, params-tuple); piecewise-linear interpolation of the params."""
    ss = [kk[0] for kk in keys]
    if s <= ss[0]:
        return np.array(keys[0][1], float)
    for (s0, p0), (s1, p1) in zip(keys, keys[1:]):
        if s <= s1:
            t = (s - s0) / max(1e-9, s1 - s0)
            return np.array(p0, float) * (1 - t) + np.array(p1, float) * t
    return np.array(keys[-1][1], float)


def rect_ring(x0, x1, y0, y1, r, k):
    w, d = x1 - x0, y1 - y0
    r = max(0.0, min(r, w / 2 * .98, d / 2 * .98))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    poly = LP.rrect(w, d, r, 12, cx=cx, cy=cy) if r > 1e-5 else [(x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return resample(poly, k, (cx, cy))


def keyed_rect_fn(keys, k):
    """keys: [(s, (x0, x1, y0, y1, r)), ...] -> ring_fn(s)."""
    return lambda s: rect_ring(*lerp_keys(keys, s), k)


def poly_ring_fn(base, radii_fn, k, c=None):
    """Offset a coarse CCW polygon inward by s and fillet each corner with radii_fn(s)."""
    base = ccw(base)
    c = c if c is not None else base.mean(axis=0)

    def f(s):
        Q = LP.offset_poly(base, s) if s else [tuple(p) for p in base]
        return resample(LP.fillet_poly(Q, radii_fn(s), 10), k, c)
    return f


def set_origin(o, p):
    p = Vector(p)
    o.data.transform(Matrix.Translation(-p))
    o.data.update()
    o.location = p
    return o


def rot_obj(o, angle, axis="Z", about=(0, 0, 0)):
    a = Vector(about)
    o.data.transform(Matrix.Translation(a) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-a))
    o.data.update()
    return o


def disc(name, r, t, mat, loc, rot=None, segs=40, dome=0.0):
    prof = [(0, 0), (r, 0), (r, t * .6), (r * .92, t), (r * .5, t + dome * .7), (0, t + dome)]
    return lathe(name, prof, mat, loc, segs, rot=rot, smooth="sharp", sharp=50)


def drain(name, mat, loc, r=.034):
    parts = [disc(name, r, .004, mat, loc, dome=.0015)]
    sl = plain(name + "_slot", "#2b2b2b", .5)
    for i in range(5):
        parts.append(rbox(f"{name}_s{i}", (r * 1.1 - abs(i - 2) * r * .25, .003, .0006), (loc[0], loc[1] + (i - 2) * r * .3, loc[2] + .0049), sl, r=.0012, seg=2))
    return join(name, parts)


def strip_sweep(name, pts2d, z0, z1, t, mat, nz=2, closed=False):
    """Vertical panel (glass) along a 2D path, thickness t (centred)."""
    P = np.asarray(pts2d, float)
    zs = np.linspace(z0, z1, nz)
    G = np.zeros((len(P), nz, 3))
    G[..., 0] = P[:, None, 0]
    G[..., 1] = P[:, None, 1]
    G[..., 2] = zs[None, :]
    o = LB.grid_obj(name, G, close_u=closed)
    m = o.modifiers.new("solid", "SOLIDIFY")
    m.thickness = t
    m.offset = 0
    m.use_even_offset = True
    apply_mods(o)
    me = o.data
    me.materials.append(mat)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(30))
    return o


def mixer(prefix, x, y, z, mat, h=.16, reach=.12, spout_r=.0095, body_r=.022, lever=True):
    """Single-lever basin mixer standing at (x, y, z), spout toward -Y."""
    parts = [lathe(prefix + "_body", [(0, 0), (body_r + .006, 0), (body_r + .006, .004), (body_r, .012), (body_r * .95, h), (body_r * .8, h + .004), (0, h + .005)], mat, (x, y, z), 40)]
    zt = z + h - .045
    pts = []
    for i in range(13):
        t = i / 12
        if t < .5:
            u = t / .5
            pts.append((x, y - .005 - reach * .55 * u, zt + .012 * math.sin(u * math.pi / 2)))
        else:
            u = (t - .5) / .5
            a = u * math.pi / 2 * .8
            pts.append((x, y - .005 - reach * .55 - reach * .45 * math.sin(a), zt + .012 - (.06 * (1 - math.cos(a)))))
    parts.append(tube(prefix + "_spout", pts, spout_r, mat, segs=16))
    tip = pts[-1]
    parts.append(lathe(prefix + "_aerator", [(0, 0), (spout_r * 1.05, 0), (spout_r * 1.05, .012), (0, .012)], mat, (tip[0], tip[1], tip[2] - .008), 20))
    parts.append(lathe(prefix + "_aer_in", [(0, 0), (spout_r * .75, 0), (0, .0005)], plain(prefix + "_dark", "#333333", .6), (tip[0], tip[1], tip[2] - .0085), 16))
    if lever:
        lv = rbox(prefix + "_lever", (.013, .075, .011), (0, .03, 0), mat, r=.004, seg=3)
        rot_obj(lv, math.radians(-12), "X")
        lv.data.transform(Matrix.Translation((x, y, z + h + .012)))
        parts.append(lv)
        parts.append(lathe(prefix + "_cap", [(0, 0), (body_r * .8, 0), (body_r * .8, .006), (body_r * .6, .012), (0, .013)], mat, (x, y, z + h + .002), 32))
    return join(prefix, parts)


def basin_shell(name, W, D, z_top, apron, bowl_top, bowl_bot, depth, mat, k=128):
    """Integrated furniture basin: apron (front/sides) + flat deck + bowl recess."""
    x0, x1, y0, y1 = -W / 2, W / 2, -D / 2, D / 2
    keys = [(0.0, (x0 + .003, x1 - .003, y0 + .003, y1 - .003, .012)),
            (.008, (x0, x1, y0, y1, .014)),
            (.016, (x0 + .008, x1 - .008, y0 + .008, y1 - .008, .012)),
            (.05, bowl_top), (.2, bowl_bot)]
    path = fillet_path([(0.0, z_top - apron), (.008, z_top - .006), (.008, z_top), (.05, z_top), (.07, z_top - .03), (.16, z_top - depth + .01), (.2, z_top - depth)],
                       [0, .004, .004, .012, .03, .03, 0], 5)
    return shell(name, keyed_rect_fn(keys, k), path, k, [mat])


# =========================================================================== baths
def bath_shell(name, ring_fn, path, k, mats, split_z=None, cap_first=None):
    """Outer bands (until the first point at the rim height) use mats[0], the rest mats[-1]."""
    zs = [z for _, z in path]
    jsplit = next((j for j, z in enumerate(zs) if split_z is not None and z >= split_z - 1e-6), len(zs))
    bm = (lambda j: 0 if j < jsplit else len(mats) - 1)
    return shell(name, ring_fn, path, k, mats, band_mat=bm, cap_first=cap_first, cap_last="up", smooth_angle=50)


def interior_point(path, z, start):
    """s on the descending interior part of a profile at height z."""
    for (s0, z0), (s1, z1) in zip(path[start:], path[start + 1:]):
        if (z0 - z) * (z1 - z) <= 0 and z0 != z1:
            return s0 + (s1 - s0) * (z - z0) / (z1 - z0)
    return path[-1][0]


def build_bath_builtin():
    W, D, H = 1.7, .75, .6
    acr = ceramic("acrylic", "#f6f5f1")
    panel = primary_plain("#f2f1ed", .15, coat=.5)
    cr = chrome()
    ax, ay = 1.3, .85
    rim = .065

    def ring(s):
        if s <= .013:
            r = .015 + .005 * (1 - s / .013)
            return rect_ring(-W / 2 + s, W / 2 - s, -D / 2 + s, D / 2 - s, r, 160)
        u = max(0.0, s - rim)
        sh = .45 * u
        return rect_ring(-W / 2 + s * ax + sh, W / 2 - s * ax + sh * .4, -D / 2 + s * ay, D / 2 - s * ay, .02 + 1.1 * s, 160)
    base = [(.013, 0.0), (.013, .566), (0.0, .578), (0.0, H), (rim, H), (.082, .55), (.1, .38), (.125, .25), (.15, .185), (.19, .175)]
    path = fillet_path(base, [0, .006, .004, .006, .012, .06, .12, .06, .04, 0], 6)
    tub = bath_shell("tub", ring, path, 160, [acr])
    parts = [tub]
    zb = path[-1][1]
    sb = path[-1][0]
    # drain toward +X, overflow on the +X end wall
    xb1 = W / 2 - sb * ax + .45 * (sb - rim) * .4
    parts.append(drain("drain", cr, (xb1 - .14, 0, zb - .001)))
    so = interior_point(path, .47, 4)
    xo = W / 2 - so * ax + .45 * max(0, so - rim) * .4
    parts.append(disc("overflow", .03, .006, cr, (xo - .002, 0, .47), rot=(0, -math.pi / 2 - .25, 0), dome=.002))
    body = join("bath", parts)
    # front screen + recessed plinth (node: panel_front, removable)
    yf = -D / 2 + .012
    sc = [rbox("screen", (W - .006, .018, .49), (0, yf + .009 - .002, .075 + .245), panel, r=.004, seg=3, grain=0),
          rbox("plinth", (W - .03, .016, .07), (0, yf + .04, .035), panel, r=.002, grain=0)]
    scr = join("panel_front", sc)
    META.update(notes="Built-in rectangular acrylic bath 170x75 (outer acrylic shell to the floor) with a removable front screen node `panel_front` (`primary`, recolourable) and recessed plinth; chrome drain + overflow. Install against the back wall; mixer is wall-mounted (not part of the model).")
    return [body, scr]


def build_bath_freestanding():
    a, b, n = .85, .4, 2.7
    inner = ceramic("ceramic", "#f6f5f1")
    outer = ceramic("primary", "#f4f3ef", slot="primary")
    cr = chrome()
    ax, ay = .85, .62

    def ring(s):
        return resample(LB.superellipse(a - s * ax, b - s * ay, n, 256), 176, (0, 0))
    base = [(.0, 0.0), (.13, 0.0), (.115, .02), (.04, .3), (0.0, .575), (0.0, .6), (.025, .6), (.035, .56), (.07, .36), (.13, .19), (.22, .14), (.3, .14)]
    path = fillet_path(base, [0, 0, .01, .25, .08, .006, .006, .03, .2, .12, .06, 0], 6)
    path = path[1:]
    tub = bath_shell("tub", ring, path, 176, [outer, inner], split_z=.6, cap_first="down")
    parts = [tub]
    zb = path[-1][1]
    parts.append(drain("drain", cr, (.0, 0, zb - .001)))
    so = interior_point(path, .45, 6)
    parts.append(disc("overflow", .028, .006, cr, (a - so * ax - .002, 0, .45), rot=(0, -math.pi / 2 - .3, 0), dome=.002))
    META.update(notes="Double-ended oval freestanding bath, thin rolled rim; outer skin = `primary` (recolourable, e.g. black-matte outside), inside always glossy white `ceramic`; central chrome drain.")
    return [join("bath", parts)]


def build_bath_corner():
    acr = ceramic("primary", "#f4f3ef", slot="primary")
    cr = chrome()
    base = np.array([(-.8, -.5), (.15, -.5), (.8, -.12), (.8, .5), (-.8, .5)])

    def radii(s):
        return [.32 + s * .3, .7, .14 + s * .4, .02 + s * .6, .02 + s * .6]
    ring = poly_ring_fn(base, radii, 192, c=np.array([-.1, .1]))
    rim = .075
    pts = [(.012, 0.0), (.012, .566), (0.0, .578), (0.0, .6), (rim, .6), (.09, .55), (.11, .38), (.14, .25), (.17, .18), (.21, .17)]
    path = fillet_path(pts, [0, .006, .004, .006, .012, .06, .12, .06, .04, 0], 6)
    tub = bath_shell("tub", ring, path, 192, [acr])
    zb = path[-1][1]
    parts = [tub, drain("drain", cr, (-.25, .1, zb - .001))]
    so = interior_point(path, .47, 4)
    parts.append(disc("overflow", .03, .006, cr, (-.8 + so + .002, .12, .47), rot=(0, math.pi / 2 + .25, 0), dome=.002))
    # two grab handles on the rim (wide end) and a headrest pad
    for k, x in enumerate((-.45, .05)):
        p0, p1 = (x - .07, .5 - rim * .55, .6), (x + .07, .5 - rim * .55, .6)
        hp = [(p0[0], p0[1], .6), (p0[0] + .015, p0[1], .635), (p1[0] - .015, p1[1], .635), (p1[0], p1[1], .6)]
        parts.append(tube(f"grip_{k}", hp, .008, cr, segs=12))
    META.update(notes="Asymmetric corner acrylic bath 160x100, left-hand (wide end at -X, walls at back and left), integrated curved apron; chrome drain, overflow, two rim grab handles. `primary` = acrylic (white by default).")
    return [join("bath", parts)]


# =========================================================================== showers
def tray_shell(name, ring_fn, H, mat, k, inner=.04, dip=.012):
    pts = [(.004, 0.0), (.004, H - .006), (0.0, H), (inner, H), (inner + .012, H - dip), (inner + .1, H - dip)]
    path = fillet_path(pts, [0, .004, .004, .004, .006, 0], 4)
    return shell(name, ring_fn, path, k, [mat], cap_last="up", smooth_angle=50)


def handle_on(name, p, n, length, mat, r=.009, stand=.035):
    """Vertical bar handle centred at p (on a surface with outward normal n in XY)."""
    h = LB.bar_pull(name, 0, 0, 0, length, mat, vertical=True, r=r, stand=stand)
    phi = math.atan2(n[1], n[0]) + math.pi / 2
    h.data.transform(Matrix.Translation(Vector(p)) @ Matrix.Rotation(phi, 4, "Z"))
    h.data.update()
    return h


def build_shower_quadrant():
    trim = chrome("primary", slot="primary")
    acr = ceramic("acrylic", "#f6f5f1")
    gl = glass()
    cr = chrome()
    S, R, H = .9, .55, .05
    h = S / 2
    base = np.array([(-h, -h), (h, -h), (h, h), (-h, h)])
    ring = poly_ring_fn(base, lambda s: [.015 + s * .5, R - s, .015 + s * .5, .015 + s * .5], 176, c=np.array([0, 0]))
    tray = tray_shell("tray", ring, H, acr, 176, inner=.05, dip=.01)
    parts = [tray, drain("drain", cr, (-.12, .12, H - .011), r=.045)]
    # glass path: inset .03 from the tray edge
    g = .03
    cx, cy, rg = h - R, -(h - R), R - g          # arc centre (+X/-Y corner is round)
    z0, z1 = H + .006, 1.985
    gt = .006
    right = [(h - g, h - .004), (h - g, cy)]
    front = [(cx, -h + g), (-h + .004, -h + g)]
    parts.append(strip_sweep("glass_right", right, z0, z1, gt, gl))
    parts.append(strip_sweep("glass_front", front, z0, z1, gt, gl))
    body_rails = []
    arc_all = [(cx + rg * math.cos(a), cy + rg * math.sin(a)) for a in np.linspace(0, -math.pi / 2, 33)]
    path_all = [right[0]] + arc_all + [front[-1]]
    for zz, nm in ((z1 + .0, "rail_top"), (H + .012, "rail_bottom")):
        body_rails.append(tube(nm, [(x, y, zz) for x, y in path_all], .012 if nm == "rail_top" else .008, trim, segs=12))
    # wall profiles
    body_rails.append(rbox("profile_back", (.03, .012, z1 - H), (h - g, h - .006, (H + z1) / 2), trim, r=.002))
    body_rails.append(rbox("profile_left", (.012, .03, z1 - H), (-h + .006, -h + g, (H + z1) / 2), trim, r=.002))
    # vertical posts where fixed panels meet the arc
    body_rails.append(rbox("post_r", (.016, .02, z1 - H), (h - g, cy, (H + z1) / 2), trim, r=.004))
    body_rails.append(rbox("post_f", (.02, .016, z1 - H), (cx, -h + g, (H + z1) / 2), trim, r=.004))
    parts += body_rails
    body = join("shower", parts)
    doors = []
    for nm, a0, a1, dr, ha in (("door_right", 3, -49, .008, -41), ("door_left", -41, -93, -.008, -51)):
        A = np.radians(np.linspace(a0, a1, 25))
        rr = rg + dr
        pts = [(cx + rr * math.cos(a), cy + rr * math.sin(a)) for a in A]
        gls = strip_sweep(nm + "_glass", pts, z0 + .004, z1 - .02, gt, gl, nz=2)
        a = math.radians(ha)
        nrm = (math.cos(a), math.sin(a))
        hp = (cx + (rr + gt / 2) * nrm[0], cy + (rr + gt / 2) * nrm[1], 1.05)
        hd = handle_on(nm + "_handle", hp, nrm, .3, trim, r=.008, stand=.032)
        hp2 = (cx + (rr - gt / 2) * nrm[0], cy + (rr - gt / 2) * nrm[1], 1.05)
        hd2 = handle_on(nm + "_handle_in", hp2, (-nrm[0], -nrm[1]), .12, trim, r=.007, stand=.022)
        # rollers on the top rail
        rl = []
        for k, aa in enumerate((a0 - 6 * np.sign(a0 - a1), a1 + 6 * np.sign(a0 - a1))):
            aa = math.radians(aa)
            rl.append(disc(f"{nm}_roller{k}", .018, .006, trim, (cx + (rr + .004 * np.sign(dr)) * math.cos(aa), cy + (rr + .004 * np.sign(dr)) * math.sin(aa), z1 - .045),
                           rot=(math.pi / 2, 0, aa + math.pi / 2)))
        d = join(nm, [gls, hd, hd2] + rl)
        set_origin(d, (cx, cy, 0))
        doors.append(d)
    META.update(notes="Quadrant shower enclosure 90x90 (R 550) for a back-left corner (walls at back and -X): low acrylic tray, 6 mm clear glass (`glass`, alpha blend), fixed side panels, two curved sliding doors `door_right` / `door_left` (origin = arc centre: rotate about Y to slide), profiles/rails/handles = `primary` (chrome by default).")
    return [body] + doors


def build_shower_walkin():
    tray_m = pbr("primary", None, "#efeee9", rough=.55, slot="primary")
    gl = glass()
    cr = chrome()
    W, D, H = 1.2, .8, .035
    ring = keyed_rect_fn([(0, (-W / 2, W / 2, -D / 2, D / 2, .01)), (.03, (-W / 2 + .03, W / 2 - .03, -D / 2 + .03, D / 2 - .03, .01)),
                          (.2, (-W / 2 + .2, W / 2 - .2, -D / 2 + .2, D / 2 - .2, .01))], 160)
    pts = [(.004, 0.0), (.004, H - .005), (0.0, H), (.03, H), (.2, H - .006)]
    path = fillet_path(pts, [0, .004, .004, .02, 0], 4)
    tray = shell("tray", ring, path, 160, [tray_m], cap_last="up", smooth_angle=50)
    parts = [tray]
    # linear drain along the back
    dz = H - .002
    parts.append(rbox("drain_frame", (.7, .07, .006), (0, D / 2 - .09, dz), cr, r=.002))
    sl = plain("slot_dark", "#1f1f1f", .6)
    for i in range(14):
        parts.append(rbox(f"drain_slot{i}", (.04, .045, .002), (-.315 + i * .0485, D / 2 - .09, dz + .0021), sl, r=.0008, seg=2))
    # fixed glass screen along the front, mounted on the left wall
    yg = -D / 2 + .05
    z0, z1 = H, 2.0
    x0, x1 = -W / 2 + .004, -W / 2 + .8
    parts.append(rbox("glass_screen", (x1 - x0, .008, z1 - .01 - z0 - .005), ((x0 + x1) / 2, yg, (z0 + .005 + z1 - .01) / 2), gl, r=.002, seg=2))
    parts.append(rbox("wall_profile", (.012, .026, z1 - .01 - z0), (-W / 2 + .006, yg, (z0 + z1 - .01) / 2), cr, r=.002))
    parts.append(rbox("floor_profile", (x1 - x0, .022, .012), ((x0 + x1) / 2, yg, z0 + .006), cr, r=.002))
    # stabiliser bar to the back wall + clamp
    xb = x1 - .1
    parts.append(tube("bar", [(xb, yg + .006, z1 - .03), (xb, D / 2 - .01, z1 - .03)], .0095, cr, segs=16))
    parts.append(rbox("bar_clamp", (.04, .03, .05), (xb, yg, z1 - .03), cr, r=.006))
    parts.append(disc("bar_flange", .025, .012, cr, (xb, D / 2, z1 - .03), rot=(math.pi / 2, 0, 0)))
    # exposed thermostatic shower column on the back wall (+Y)
    xs = -.25
    yw = D / 2
    yr = yw - .045
    parts.append(tube("riser", [(xs, yr, 1.02), (xs, yr, 1.9), (xs, yr - .01, 1.94), (xs, yr - .06, 1.955), (xs, yw - .32, 1.955)], .0115, cr, segs=16))
    parts.append(lathe("rain_head", [(0, 0), (.14, 0), (.15, .004), (.15, .01), (.135, .014), (0, .016)], cr, (xs, yw - .32, 1.955 - .006), 64, smooth="sharp", sharp=40))
    parts.append(lathe("rain_face", [(0, 0), (.135, 0), (0, .0003)], plain("nozzles", "#2c2c2e", .5), (xs, yw - .32, 1.955 - .0068), 64))
    parts.append(rbox("thermo_bar", (.36, .07, .07), (xs, yr - .002, 1.0), cr, r=.03, seg=5))
    for sx in (-1, 1):
        parts.append(lathe(f"thermo_knob{sx}", [(0, 0), (.034, 0), (.036, .004), (.036, .03), (.032, .034), (0, .035)], cr, (xs + sx * .2, yr - .002, 1.0), 40, rot=(0, math.pi / 2 * sx, 0)))
        parts.append(tube(f"thermo_arm{sx}", [(xs + sx * .16, yr, 1.0), (xs + sx * .16, yw - .01, 1.0)], .012, cr, segs=12))
        parts.append(disc(f"thermo_flange{sx}", .03, .01, cr, (xs + sx * .16, yw, 1.0), rot=(math.pi / 2, 0, 0)))
    parts.append(rbox("wall_bracket", (.03, .05, .03), (xs, yw - .025, 1.7), cr, r=.008))
    # hand shower parked in a slider
    parts.append(rbox("slider", (.04, .03, .05), (xs, yr - .02, 1.45), cr, r=.008))
    hs = join("hand_shower", [lathe("hand_body", [(0, 0), (.014, 0), (.016, .17), (.04, .2), (.045, .215), (.04, .225), (0, .227)], cr, (0, 0, 0), 40),
                               lathe("hand_face", [(.038, .2272), (0, .2275)], plain("nozzles2", "#2c2c2e", .5), (0, 0, 0), 32)])
    hs.data.transform(Matrix.Translation((xs, yr - .05, 1.3)) @ Matrix.Rotation(math.radians(-14), 4, "X"))
    hs.data.update()
    parts.append(hs)
    hose = []
    for t in np.linspace(0, 1, 16):
        hose.append((xs + .09 * math.sin(t * math.pi), yr - .05 + .025 * t, 1.3 + (.965 - 1.3) * t - .26 * math.sin(t * math.pi)))
    parts.append(tube("hose", hose, .0065, cr, segs=10))
    META.update(notes="Walk-in shower 120x80 for a back-left corner: 35 mm stone-resin tray `primary`, linear chrome drain, 80 cm fixed 8 mm glass (`glass`, alpha blend) on the left wall with stabiliser bar, exposed thermostatic column with 300 mm rain head and hand shower on the back wall.")
    return [join("shower", parts)]


# =========================================================================== toilets
def egg_ring(a, yf, yb, k=128, n=2.3, taper=.18, flat_back=None):
    """Toilet bowl section: x half-width a, from y = yf (front, negative) to yb (back)."""
    cy, bb = (yf + yb) / 2, (yb - yf) / 2
    P = np.array(LB.superellipse(a, bb, n, 512))
    P[:, 1] += cy
    t = np.clip((cy - P[:, 1]) / bb, -1, 1)          # 1 at the front
    P[:, 0] *= 1 - taper * np.clip(t, 0, 1) ** 1.6
    if flat_back is not None:
        P[:, 1] = np.minimum(P[:, 1], flat_back)
    return resample(P, k, (0, cy))


def seat_lid(prefix, outer_ring, z, mat, hole=.62, t_seat=.02, t_lid=.018, lid_gap=.002, k=128):
    """Seat ring + closed lid on outline `outer_ring` ((k, 2) array) at height z."""
    c = outer_ring.mean(axis=0)
    c[1] += (outer_ring[:, 1].max() - c[1]) * .12
    inner = c + (outer_ring - c) * np.array([hole, hole * 1.02])
    inner_top = c + (inner - c) * 1.025
    rings = [np.column_stack([P, np.full(k, z + dz)]) for P, dz in
             ((outer_ring, 0.0), (outer_ring, t_seat * .6), (c + (outer_ring - c) * .985, t_seat), (inner_top, t_seat), (inner, t_seat * .4), (inner, 0.0))]
    # outer bottom -> up -> top inward -> inner down -> bottom outward (closed)
    seat = loft(prefix + "_seat", rings, [mat], closed_v=True, smooth_angle=60)
    zl = z + t_seat + lid_gap
    lid_rings = []
    for sc, dz in ((.995, 0.0), (1.0, t_lid * .5), (.985, t_lid), (.9, t_lid + .004), (.6, t_lid + .006)):
        P = c + (outer_ring - c) * sc
        lid_rings.append(np.column_stack([P, np.full(k, zl + dz)]))
    lid = loft(prefix + "_lid", lid_rings, [mat], cap_first="down", cap_last="up", smooth_angle=60)
    return seat, lid


def bowl_loft(name, sections, mat, k=128, cap_first="down", cap_last="up", flat_back=None):
    rings = [np.column_stack([egg_ring(a, yf, yb, k, flat_back=flat_back), np.full(k, z)]) for z, a, yf, yb in sections]
    return loft(name, rings, [mat], cap_first=cap_first, cap_last=cap_last, smooth_angle=55)


def smooth_sections(keys, n=14):
    """Catmull-like resampling of section keys (z, a, yf, yb) -> denser list."""
    K = np.array(keys, float)
    t = np.linspace(0, len(K) - 1, n)
    out = []
    for tt in t:
        i = min(int(tt), len(K) - 2)
        u = tt - i
        p0, p1, p2, p3 = K[max(i - 1, 0)], K[i], K[i + 1], K[min(i + 2, len(K) - 1)]
        out.append(.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    return [tuple(o) for o in out]


def build_toilet_floor():
    cer = ceramic("primary", "#f4f3ef", slot="primary")
    cr = chrome()
    D = .66
    yb_bowl = .19
    secs = smooth_sections([(0.0, .115, -.13, .16), (.012, .118, -.135, .16), (.15, .105, -.15, .17), (.29, .15, -.27, .19), (.375, .178, -.315, yb_bowl), (.398, .18, -.322, yb_bowl)], 16)
    parts = [bowl_loft("bowl", secs, cer)]
    # rim edge roll on top of the bowl
    outer = egg_ring(.177, -.318, .145)
    seat, lid = seat_lid("t", outer, .401, cer, hole=.64)
    parts += [seat, lid]
    # hinges
    for sx in (-1, 1):
        parts.append(lathe(f"hinge{sx}", [(0, 0), (.012, 0), (.012, .03), (0, .03)], cr, (sx * .07, .128, .41), 20, rot=(0, math.pi / 2, 0)))
    # tank: soft box, lid, dual flush
    ty0, ty1 = .155, D / 2 + .0
    tank = rbox("tank", (.36, ty1 - ty0, .37), (0, (ty0 + ty1) / 2, .398 + .185), cer, r=.035, seg=5)
    parts.append(tank)
    parts.append(rbox("tank_lid", (.37, ty1 - ty0 + .01, .03), (0, (ty0 + ty1) / 2, .768 + .015), cer, r=.012, seg=4))
    yb = (ty0 + ty1) / 2
    parts.append(lathe("flush_ring", [(0, 0), (.032, 0), (.032, .004), (.03, .006), (0, .006)], cr, (0, yb, .798), 40))
    for sx in (-1, 1):
        b = rbox(f"flush_btn{sx}", (.026, .05, .006), (sx * .0145, yb, .803), cr, r=.003, seg=2)
        parts.append(b)
    # floor bolt caps
    for sx in (-1, 1):
        parts.append(lathe(f"cap{sx}", [(0, 0), (.012, 0), (.011, .01), (0, .014)], cer, (sx * .11, .02, 0), 20))
    META.update(notes="Close-coupled floor toilet: lofted pedestal/bowl, slim seat with closed lid, cistern with dual-flush chrome button. `primary` = ceramic.")
    return [join("toilet", parts)]


def build_toilet_wall():
    cer = ceramic("ceramic", "#f4f3ef")
    panel = primary_plain("#f2f1ed", .15, coat=.4)
    cr = chrome()
    D = .74
    yb = D / 2
    pd = .2
    yp = yb - pd                      # panel front
    parts = [rbox("box", (.6, pd, 1.2), (0, yb - pd / 2, .6), panel, r=.006, seg=3, grain=2)]
    # flush plate (vertical, on the box front)
    fp = rbox("flush_plate", (.246, .164, .008), (0, 0, 0), cr, r=.012, seg=4)
    fp.data.transform(Matrix.Translation((0, yp - .003, 1.0)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    parts.append(fp)
    for k, (w, x) in enumerate(((.13, -.052), (.075, .074))):
        b = rbox(f"flush_btn{k}", (w, .14, .006), (0, 0, 0), cr, r=.01, seg=3)
        b.data.transform(Matrix.Translation((x, yp - .008, 1.0)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
        parts.append(b)
    # bowl hanging from the box face
    yf = yp - .54
    secs = smooth_sections([(.215, .1, yf + .26, yp + .02), (.235, .14, yf + .14, yp + .02), (.3, .168, yf + .03, yp + .02), (.37, .18, yf + .003, yp + .02), (.395, .18, yf, yp + .02)], 14)
    bowl = bowl_loft("bowl", secs, cer, flat_back=yp + .001)
    parts.append(bowl)
    outer = egg_ring(.178, yf + .002, yp - .02)
    seat, lid = seat_lid("t", outer, .397, cer, hole=.63, t_seat=.016, t_lid=.016)
    parts += [seat, lid]
    for sx in (-1, 1):
        parts.append(lathe(f"hinge{sx}", [(0, 0), (.011, 0), (.011, .028), (0, .028)], cr, (sx * .065, yp - .045, .405), 20, rot=(0, math.pi / 2, 0)))
    META.update(notes="Wall-hung rimless toilet on a concealed frame boxed into a 60x20x120 cm false wall (`primary`, recolourable as tiles/paint) with a chrome dual flush plate. Bowl rim at 40 cm.")
    return [join("toilet", parts)]


# =========================================================================== vanities
def open_carcass(prefix, w, y0, y1, z0, z1, mat, t=.018):
    """Cabinet without a top (the basin sits into it): sides, back, bottom, front top rail."""
    d = y1 - y0
    yc = (y0 + y1) / 2
    parts = [rbox(f"{prefix}_bottom", (w - 2 * t, d - .01, t), (0, yc + .005, z0 + t / 2), mat, r=.002, grain=0),
             rbox(f"{prefix}_back", (w - 2 * t, .01, z1 - z0 - t), (0, y1 - .005, z0 + t + (z1 - z0 - t) / 2), mat, r=.001, grain=0)]
    for sx in (-1, 1):
        parts.append(rbox(f"{prefix}_side{sx}", (t, d, z1 - z0), (sx * (w / 2 - t / 2), yc, (z0 + z1) / 2), mat, r=.003, grain=2))
    return parts


def door_front(name, w, h, cx, cz, y_front, mat, t=.019, gap=.003):
    """Tall door: grain runs vertically."""
    return rbox(name, (w - gap, t, h - gap), (cx, y_front + t / 2, cz), mat, r=.0025, seg=2, grain=2)


def vanity_wood():
    return LB.wood("primary", "oak", None, slot="primary", size=512, nstr=.5)


def basin_set(prefix, W, D, z_top, cer, cr, bowl_w=None, deck_back=.11, depth=.14):
    bw = bowl_w or W - .1
    bowl_top = (-bw / 2, bw / 2, -D / 2 + .045, D / 2 - deck_back, .06)
    bowl_bot = (-bw / 2 + .08, bw / 2 - .08, -D / 2 + .11, D / 2 - deck_back - .06, .05)
    b = basin_shell(prefix + "_basin", W, D, z_top, .035, bowl_top, bowl_bot, depth, cer)
    yb = (-D / 2 + .11 + D / 2 - deck_back - .06) / 2
    parts = [b, drain(prefix + "_drain", cr, (0, yb, z_top - depth - .0005), r=.019)]
    parts.append(mixer(prefix + "_mixer", 0, D / 2 - deck_back / 2 - .005, z_top, cr, h=.15, reach=.11))
    parts.append(disc(prefix + "_overflow", .011, .003, cr, (0, D / 2 - deck_back + .01, z_top - .035), rot=(math.radians(-70), 0, 0)))
    return parts


def build_vanity_60():
    wd = vanity_wood()
    cer = ceramic()
    cr = chrome()
    blk = plain("legs", "#2a2a2b", .4, .9)
    W, D = .61, .465
    z_top = .85
    zc0, zc1 = .15, z_top - .035
    cw, cd = .6, D - .025
    yc = -D / 2 + .025 + .018 + cd / 2 - .018
    yfront = yc + .009 - (cd - .018) / 2
    parts = open_carcass("carcass", cw, yfront, D / 2, zc0, zc1, wd)
    parts += basin_set("v", W, D, z_top, cer, cr)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (cw / 2 - .035), yc + sy * (cd / 2 - .05)
            parts.append(LB.leg(f"leg{sx}{sy}", (x, y, zc0), (x + sx * .004, y + sy * .004, 0), .012, .009, blk, segs=16))
    body = join("vanity", parts)
    doors = []
    for nm, sx in (("door_left", -1), ("door_right", 1)):
        dw = cw / 2 - .003
        cx = sx * (cw / 4 + .0005)
        d = [door_front(nm + "_front", dw + .003, zc1 - zc0 - .004, cx, (zc0 + zc1) / 2, yfront - .019, wd)]
        d.append(LB.bar_pull(nm + "_pull", cx - sx * (dw / 2 - .035), (zc0 + zc1) / 2 + .1, yfront - .019, .16, blk, vertical=True, r=.0055, stand=.022))
        o = join(nm, d)
        set_origin(o, (sx * cw / 2, yfront - .019, zc0))
        doors.append(o)
    META.update(notes="Floor vanity 60: oak carcass and two doors (`door_left` / `door_right`, origins on the hinges), black metal legs and pulls, integrated glossy ceramic basin with chrome mixer, drain and overflow. `primary` = oak (recolourable).")
    return [body] + doors


def build_vanity_80():
    wd = vanity_wood()
    cer = ceramic()
    cr = chrome()
    blk = plain("pull_black", "#2a2a2b", .35, .9)
    W, D = .81, .465
    z_top = .5
    zc0, zc1 = 0.0, z_top - .035
    cw, cd = .8, D - .043
    # wall item: back face at y = 0
    yb = 0.0
    yc = yb - cd / 2
    yfront = yb - cd
    parts = open_carcass("carcass", cw, yfront, yb, zc0, zc1, wd)
    bset = basin_set("v", W, D, z_top, cer, cr)
    for p in bset:
        p.data.transform(Matrix.Translation((0, -D / 2 + yb, 0)))
    parts += bset
    body = join("vanity", parts)
    drawers = []
    hs = [(zc0 + .002, zc0 + (zc1 - zc0) * .5 - .0015), (zc0 + (zc1 - zc0) * .5 + .0015, zc1 - .002)]
    for nm, (z0, z1) in zip(("drawer_bottom", "drawer_top"), hs):
        d = [LB.drawer_front(nm + "_front", cw, z1 - z0, 0, (z0 + z1) / 2, yfront - .019, wd)]
        d.append(rbox(nm + "_pull", (.36, .02, .012), (0, yfront - .019 - .009, z1 - .025), blk, r=.004, seg=3))
        d.append(rbox(nm + "_pull_lip", (.36, .004, .03), (0, yfront - .019 - .018, z1 - .036), blk, r=.0018, seg=2))
        o = join(nm, d)
        set_origin(o, (0, yfront - .019, z0))
        drawers.append(o)
    META.update(notes="Wall-hung vanity 80 with two drawers (`drawer_top` / `drawer_bottom`, slide along +Z), black edge pulls, integrated glossy ceramic basin, chrome mixer. Pivot = bottom centre of the back face; mount with the carcass bottom at 350 mm (basin top at 850 mm). `primary` = oak.")
    return [body] + drawers


def vessel(name, mat, loc, rx=.21, ry=.17, h=.13, t=.008):
    prof = [(0, 0), (.08, 0), (.085, .004), (.16, .03), (.198, .075), (.21, .118), (.208, h), (.2, h), (.2 - t * .2, h - .006),
            (.198 - t, .075), (.16 - t, .035), (.09, .016 + t * .3), (0, .015 + t * .3)]
    o = lathe(name, prof, mat, (0, 0, 0), 64, smooth="sharp", sharp=60)
    o.data.transform(Matrix.Translation(Vector(loc)) @ Matrix.Diagonal((rx / .21, ry / .21, 1, 1)))
    o.data.update()
    return o


def build_vanity_double():
    wd = vanity_wood()
    cer = ceramic()
    cr = chrome()
    stone = LB.marble("stone", 1024)
    blk = plain("legs", "#2a2a2b", .4, .9)
    W, D = 1.21, .48
    zc0, zc1 = .2, .77
    cw, cd = 1.2, D - .02
    yc = D / 2 - cd / 2
    parts = [rbox("carcass", (cw, cd - .019, zc1 - zc0), (0, yc + .0095, (zc0 + zc1) / 2), wd, r=.003, grain=0)]
    yfront = yc - cd / 2 + .019
    parts.append(rbox("top", (W, D, .03), (0, 0, zc1 + .015), stone, r=.004, seg=3, grain=0))
    zt = zc1 + .03
    for sx in (-1, 1):
        x = sx * .3
        parts.append(vessel(f"bowl{sx}", cer, (x, -.03, zt)))
        parts.append(drain(f"drain{sx}", cr, (x, -.03, zt + .0185), r=.02))
        parts.append(mixer(f"mixer{sx}", x, .175, zt, cr, h=.3, reach=.15, spout_r=.01, body_r=.017))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (cw / 2 - .04), yc + sy * (cd / 2 - .05)
            parts.append(LB.leg(f"leg{sx}{sy}", (x, y, zc0), (x + sx * .006, y + sy * .006, 0), .014, .01, blk, segs=16))
    body = join("vanity", parts)
    drawers = []
    hh = (zc1 - zc0) / 2
    for col, sx in (("left", -1), ("right", 1)):
        for row, k in (("bottom", 0), ("top", 1)):
            nm = f"drawer_{col}_{row}"
            z0, z1 = zc0 + k * hh, zc0 + (k + 1) * hh
            cx = sx * cw / 4
            d = [LB.drawer_front(nm + "_front", cw / 2, z1 - z0, cx, (z0 + z1) / 2, yfront - .019, wd)]
            d.append(LB.bar_pull(nm + "_pull", cx, z1 - .06, yfront - .019, .22, blk, r=.0055, stand=.022))
            o = join(nm, d)
            set_origin(o, (cx, yfront - .019, z0))
            drawers.append(o)
    META.update(notes="Double vanity 120 on black legs: four oak drawers (`drawer_<left|right>_<top|bottom>`), marble top (`stone`), two oval glossy vessel basins, tall chrome mixers. `primary` = oak.")
    return [body] + drawers


# =========================================================================== wall pieces
def build_mirror_cabinet():
    body_m = primary_plain("#f2f1ed", .2, coat=.3)
    mirror = pbr("mirror", None, "#e6ecec", rough=.015, metal=1.0)
    led = plain("led", "#fff1dc", .3, emit=4.0)
    W, Dp, H = .6, .15, .7
    t = .016
    yf = -Dp
    niche = .1
    parts = [rbox("back", (W - 2 * t, .008, H - 2 * t), (0, -.004, H / 2), body_m, r=.001)]
    for sx in (-1, 1):
        parts.append(rbox(f"side{sx}", (t, Dp, H), (sx * (W / 2 - t / 2), -Dp / 2, H / 2), body_m, r=.002))
    parts.append(rbox("top", (W - 2 * t, Dp, t), (0, -Dp / 2, H - t / 2), body_m, r=.002))
    parts.append(rbox("bottom", (W - 2 * t, Dp, t), (0, -Dp / 2, t / 2), body_m, r=.002))
    parts.append(rbox("floor", (W - 2 * t, Dp - .02, t), (0, -Dp / 2 + .01, niche + t / 2), body_m, r=.002))
    parts.append(rbox("led_strip", (W - 2 * t - .04, .012, .004), (0, -Dp + .03, niche - .002), led, r=.001))
    # small items in the niche
    cer = ceramic("cup", "#e7e1d6")
    parts.append(lathe("cup", [(0, 0), (.026, 0), (.03, .08), (.027, .08), (.023, .006), (0, .006)], cer, (-.17, -.07, t), 32))
    parts.append(lathe("bottle", [(0, 0), (.022, 0), (.024, .004), (.024, .08), (.012, .095), (.008, .1), (.008, .11), (0, .11)],
                       pbr("bottle", None, "#b8a58a", rough=.25, coat=.5), (.16, -.07, t), 32))
    body = join("cabinet", parts)
    doors = []
    dz0, dz1 = niche + t + .002, H - .002
    for nm, sx in (("door_left", -1), ("door_right", 1)):
        dw = W / 2 - .002
        cx = sx * (W / 4)
        d = [rbox(nm + "_frame", (dw, .018, dz1 - dz0), (cx, yf - .009, (dz0 + dz1) / 2), body_m, r=.0025, seg=2)]
        d.append(rbox(nm + "_mirror", (dw - .008, .004, dz1 - dz0 - .008), (cx, yf - .018 - .0015, (dz0 + dz1) / 2), mirror, r=.0015, seg=2))
        o = join(nm, d)
        set_origin(o, (sx * W / 2, yf - .009, dz0))
        doors.append(o)
    META.update(notes="Mirror cabinet 60x70x15: carcass `primary` (white by default), two mirror doors `door_left` / `door_right` (origins on the hinges), open niche with warm LED strip (`led`, emissive), cup and bottle props. Pivot = bottom centre of the back face; recommended bottom at 1100 mm.")
    return [body] + doors


def towel(name, mat, x0, x1, yc, zc, rr, z_front, z_back, seed=4):
    """Waffle towel folded over a horizontal rung at (yc, zc)."""
    prof = []
    nf = 22
    for i in range(nf):                     # front panel, bottom -> top
        u = i / (nf - 1)
        z = z_front + (zc - z_front) * u
        prof.append((yc - rr - .004 - .012 * (1 - u) ** 2, z))
    for a in np.linspace(math.pi, 0, 13)[1:-1]:
        prof.append((yc + rr * math.cos(a), zc + rr * math.sin(a)))
    nb = 18
    for i in range(nb):
        u = i / (nb - 1)
        prof.append((yc + rr + .002 + .006 * u ** 2, zc + (z_back - zc) * u))
    prof = np.array(prof)
    nx = 30
    xs = np.linspace(x0, x1, nx)
    G = np.zeros((nx, len(prof), 3))
    G[..., 0] = xs[:, None]
    G[..., 1] = prof[None, :, 0]
    G[..., 2] = prof[None, :, 1]
    flat = G.reshape(-1, 3)
    hang = np.clip((zc - flat[:, 2]) / (zc - min(z_front, z_back)), 0, 1)
    wob = fbm(flat * np.array((1, 0, 1)), 6.0, 3, seed) * .007 * hang ** .8
    side = np.sign(flat[:, 1] - yc)
    flat[:, 1] += wob * np.where(side < 0, 1, .5)
    # sides pulled in a little at the bottom
    xc = (x0 + x1) / 2
    flat[:, 0] = xc + (flat[:, 0] - xc) * (1 - .03 * hang)
    G = flat.reshape(G.shape)
    uv = np.stack(((G[..., 0] - x0) / .25, np.cumsum(np.r_[0, np.linalg.norm(np.diff(prof, axis=0), axis=1)])[None, :].repeat(nx, 0) / .25), -1)
    o = LB.grid_obj(name, G, uv=uv, flip=True)
    m = o.modifiers.new("solid", "SOLIDIFY")
    m.thickness = .005
    m.offset = 0
    m.use_even_offset = True
    m2 = o.modifiers.new("sub", "SUBSURF")
    m2.levels = 1
    apply_mods(o)
    o.data.materials.append(mat)
    o.data.shade_smooth()
    return o


def build_towel_rail():
    metal = chrome("primary", slot="primary")
    tw = LB.fabric("towel", "waffle", "#e7e0d4", nstr=1.0, sheen=.3)
    W, H = .5, .8
    yr = -.085                      # rail axis (back of model = wall at y = 0)
    R = .016
    parts = []
    for sx in (-1, 1):
        x = sx * W / 2
        parts.append(lathe(f"post{sx}", [(0, 0), (R * .6, 0), (R * .95, .004), (R, .012), (R, H - .012), (R * .95, H - .004), (R * .6, H), (0, H)], metal, (x, yr, 0), 32, smooth="sharp", sharp=50))
        for zb in (.12, H - .12):
            parts.append(tube(f"arm{sx}{zb:.2f}", [(x, yr + R * .5, zb), (x, -.015, zb)], .009, metal, segs=12))
            parts.append(disc(f"rose{sx}{zb:.2f}", .026, .014, metal, (x, 0, zb), rot=(math.pi / 2, 0, 0), dome=.002))
    rungs = [.07, .19, .31, .47, .59, .73]
    for i, z in enumerate(rungs):
        parts.append(tube(f"rung{i}", [(-W / 2, yr, z), (W / 2, yr, z)], .0105, metal, segs=16, caps=False))
    parts.append(towel("towel", tw, -.2, .2, yr, .59, .0105 + .003, .26, .36))
    META.update(notes="Ladder towel warmer 50x80 (centres 500 mm): round tubes, six rungs, four wall brackets with roses (`primary`, chrome by default), waffle towel `towel` folded over a rung. Pivot = bottom centre of the back face (wall); recommended bottom at 900 mm.")
    return [join("towel_rail", parts)]


# =========================================================================== laundry
def appliance_shell(prefix, z0, H, body, panel, cr, dark_glass, ring_m, kind="washer"):
    """One 60x60 front loader or dryer standing at z0; returns (body_parts, door_obj)."""
    W, D = .6, .57
    yc = .3 - D / 2
    yf = yc - D / 2
    parts = [rbox(prefix + "_body", (W, D, H - .012), (0, yc, z0 + .012 + (H - .012) / 2), body, r=.014, seg=4)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            if z0 < .01:
                parts.append(lathe(f"{prefix}_foot{sx}{sy}", [(0, 0), (.022, 0), (.022, .006), (.016, .013), (0, .013)], panel, (sx * .25, yc + sy * .23, z0), 20))
    zp = z0 + H - .065
    parts.append(rbox(prefix + "_panel", (W - .03, .006, .095), (0, yf - .002, zp), panel, r=.004, seg=3))
    parts.append(rbox(prefix + "_display", (.15, .004, .042), (.04, yf - .005, zp), dark_glass, r=.004, seg=2))
    icons = plain(prefix + "_icons", "#9ad1ff", .4, emit=1.2)
    for i in range(4):
        parts.append(rbox(f"{prefix}_ic{i}", (.014, .001, .005), (-.02 + i * .03 + .02, yf - .0072, zp - .012), icons, r=.0008, seg=1))
    parts.append(rbox(f"{prefix}_digits", (.05, .001, .016), (.07, yf - .0072, zp + .006), icons, r=.001, seg=1))
    parts.append(lathe(prefix + "_knob", [(0, 0), (.03, 0), (.031, .006), (.029, .022), (.024, .026), (0, .026)], cr, (.2, yf - .002, zp), 40, rot=(math.pi / 2, 0, 0)))
    parts.append(lathe(prefix + "_knob_face", [(.022, 0), (0, .001)], panel, (.2, yf - .0286, zp), 32, rot=(math.pi / 2, 0, 0)))
    parts.append(rbox(prefix + "_btn", (.03, .004, .012), (.115, yf - .005, zp - .018), cr, r=.002, seg=2))
    if kind == "washer":
        parts.append(rbox(prefix + "_drawer", (.17, .012, .08), (-.19, yf - .004, zp), body, r=.005, seg=3))
        parts.append(rbox(prefix + "_drawer_grip", (.1, .004, .012), (-.19, yf - .0105, zp - .026), panel, r=.002, seg=2))
        parts.append(rbox(prefix + "_hatch", (.13, .004, .1), (.21, yf - .001, z0 + .085), body, r=.004, seg=2))
    else:
        parts.append(rbox(prefix + "_tank", (.17, .012, .08), (-.19, yf - .004, zp), body, r=.005, seg=3))
        parts.append(rbox(prefix + "_grille", (W - .06, .004, .09), (0, yf - .001, z0 + .08), panel, r=.004, seg=2))
        for i in range(7):
            parts.append(rbox(f"{prefix}_vent{i}", (W - .12, .002, .004), (0, yf - .0035, z0 + .05 + i * .01), dark_glass, r=.001, seg=1))
    # door: ring + glass bowl; origin on the hinge (left)
    cz = z0 + (.44 if kind == "washer" else .45)
    R = .2
    d = [lathe(prefix + "_door_ring", [(R - .055, .0), (R - .035, -.004), (R - .002, -.004), (R + .006, .006), (R + .006, .022), (R - .004, .034), (R - .04, .036), (R - .06, .03)],
               ring_m, (0, 0, 0), 72, rot=(math.pi / 2, 0, 0), smooth="sharp", sharp=50)]
    gz = .028 if kind == "washer" else .03
    d.append(lathe(prefix + "_door_glass", [(0, -.03 if kind == "washer" else .0), (R - .06, .0), (R - .055, gz - .004), (R - .058, gz), (0, gz + .012)], dark_glass, (0, 0, 0), 64,
                   rot=(math.pi / 2, 0, 0), smooth="smooth"))
    d.append(lathe(prefix + "_door_inner", [(R - .062, -.0), (R - .056, .004), (R - .05, .02), (R - .053, .026)], cr, (0, 0, 0), 64, rot=(math.pi / 2, 0, 0), smooth="smooth"))
    d.append(rbox(prefix + "_door_grip", (.02, .012, .07), (R - .01, -.025, 0), panel, r=.005, seg=2))
    door = join(prefix + "_door", d)
    door.data.transform(Matrix.Translation((0, yf - .004, cz)))
    door.data.update()
    set_origin(door, (-R, yf - .004, cz))
    # bezel on the body around the door
    parts.append(lathe(prefix + "_bezel", [(R + .015, 0), (R + .02, -.001), (R + .02, -.003), (R + .01, -.004)], panel, (0, yf, cz), 72, rot=(math.pi / 2, 0, 0)))
    return parts, door


def appliance_mats():
    body = primary_plain("#f3f2ef", .3, coat=.5)
    panel = pbr("trim", None, "#d9d8d5", rough=.35)
    cr = chrome("chrome", "#e2e2e2", .12)
    dark = pbr("glass_smoked", None, "#141619", rough=.04, coat=1.0, coat_rough=.02)
    ring = pbr("door_ring", None, "#3b3e42", rough=.25, metal=.6, coat=.6)
    return body, panel, cr, dark, ring


def build_washer():
    body, panel, cr, dark, ring = appliance_mats()
    parts, door = appliance_shell("w", 0.0, .85, body, panel, cr, dark, ring, "washer")
    door.name = "door"
    META.update(notes="Front-loading washing machine 60x60x85: body `primary` (white by default), graphite door ring with smoked glass and chrome inner ring, control strip with display and selector. Node `door` (origin on the left hinge, opens about Y).")
    return [join("washer", parts), door]


def build_washer_dryer():
    body, panel, cr, dark, ring = appliance_mats()
    pw, dw = appliance_shell("w", 0.0, .85, body, panel, cr, dark, ring, "washer")
    kit = pbr("stack_kit", None, "#8d8f92", rough=.35, metal=.8)
    ks = [rbox("kit", (.6, .57, .025), (0, .015, .85 + .0125), kit, r=.004, seg=2),
          rbox("kit_shelf", (.5, .02, .016), (0, -.27 - .01, .85 + .0125), kit, r=.004, seg=2)]
    pd, dd = appliance_shell("d", .875, .85, body, panel, cr, dark, ring, "dryer")
    dw.name, dd.name = "door_washer", "door_dryer"
    META.update(notes="Washer + dryer stacked with a stacking kit (grey, pull-out shelf). Bodies `primary`. Nodes `door_washer` / `door_dryer` (origins on the left hinges).")
    return [join("stack", pw + ks + pd), dw, dd]


def build_laundry_basket():
    fab = LB.fabric("primary", "jute", "#a88f6c", slot="primary", nstr=1.3, sheen=.1, contrast=1.5, scale=.7)
    cuff = LB.fabric("cuff", "linen", "#e6dfd1", nstr=1.0, sheen=.15)
    leather = LB.pbr("leather", "fabric_leather_02", "#6b4a33", rough=.9, size=512)
    TILE[leather.name] = .3
    W, D, H = .4, .31, .56
    k = 128

    def ring_at(s, z):
        w = W - .04 * (1 - z / H) - 2 * s
        d = D - .03 * (1 - z / H) - 2 * s
        return rect_ring(-w / 2, w / 2, -d / 2, d / 2, .075 - s, k)
    zs = np.linspace(0, H, 16)
    rings = [np.column_stack([ring_at(0, z), np.full(k, z)]) for z in zs]
    inner = [np.column_stack([ring_at(.006, z), np.full(k, z)]) for z in zs[::-1]]
    inner[-1][:, 2] = .012
    allr = rings + inner
    o = loft("basket", allr, [fab], cap_first="down", cap_last="up", smooth_angle=70)
    # soft fabric: radial sag + creases
    P = verts_np(o)
    c = np.array([0, 0])
    rad = P[:, :2] - c
    rn = np.linalg.norm(rad, axis=1, keepdims=True) + 1e-9
    zt = np.clip(P[:, 2] / H, 0, 1)
    bulge = .008 * np.sin(zt * math.pi) + .004 * zt
    cre = fbm(P * np.array((1, 1, .5)), 7.0, 3, 9) * .004 * (.3 + zt)
    P[:, :2] += rad / rn * (bulge + cre)[:, None] * (P[:, 2] > .001)[:, None]
    set_verts(o, P)
    LB.box_uv(o, TILE[fab.name], 2)
    parts = [o]
    # folded cuff
    top = ring_at(-.004, H)
    cz = H - .035
    c_rings = []
    for (s, z) in [(-.002, H - .07), (-.012, H - .065), (-.016, H - .035), (-.014, H - .006), (-.004, H + .006), (.006, H + .004), (.011, H - .01)]:
        R_ = ring_at(s, min(z, H)) if True else None
        c_rings.append(np.column_stack([R_, np.full(k, z)]))
    cf = loft("cuff", c_rings, [cuff], smooth_angle=70)
    P = verts_np(cf)
    P[:, :2] *= 1 + (fbm(P, 9.0, 2, 3) * .006)[:, None]
    set_verts(cf, P)
    LB.box_uv(cf, TILE[cuff.name], 0)
    parts.append(cf)
    # leather handles on the short sides
    for sx in (-1, 1):
        x = sx * (W / 2 + .012)
        hp = [(x - sx * .01, -.06, H - .11), (x + sx * .005, -.05, H - .06), (x + sx * .012, 0, H - .04), (x + sx * .005, .05, H - .06), (x - sx * .01, .06, H - .11)]
        parts.append(tube(f"handle{sx}", hp, .007, leather, segs=10))
        for yy in (-.06, .06):
            parts.append(lathe(f"rivet{sx}{yy}", [(0, 0), (.007, 0), (.006, .003), (0, .004)], plain("rivet", "#b49a6a", .3, 1), (x - sx * .012, yy, H - .11), 16, rot=(0, sx * math.pi / 2, 0)))
    # laundry inside, peeking over the rim
    cols = ["#e9e4da", "#9db0c2", "#d9c7a8", "#7f8a7a"]
    for i, (x, y, z, sx_, sy_, sz_, rz) in enumerate(((-.07, -.03, H - .03, .2, .18, .09, .3), (.08, .04, H - .025, .2, .16, .085, -.5),
                                                         (.0, -.06, H - .005, .17, .12, .07, .9), (.05, -.04, H - .055, .18, .16, .08, .1))):
        m = LB.fabric(f"cloth{i}", "jersey", cols[i], nstr=.8, sheen=.2)
        b = rbox(f"cloth{i}", (sx_, sy_, sz_), (0, 0, 0), m, r=min(sx_, sy_, sz_) * .45, seg=3, subd=2, wrinkle=.008, wfreq=14, seed=i + 2, puff=(.01, .01, .02))
        b.data.transform(Matrix.Translation((x, y, z)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(.25 * (i - 1.5), 4, "X"))
        b.data.update()
        parts.append(b)
    META.update(notes="Soft fabric laundry basket: jute body `primary` (recolourable), folded linen cuff, leather handles with rivets, laundry inside.")
    return [join("basket", parts)]


# =========================================================================== export
BUILDERS = {
    "bath-builtin-170x75": build_bath_builtin, "bath-freestanding-oval": build_bath_freestanding, "bath-corner-asym-160x100": build_bath_corner,
    "shower-quadrant-90": build_shower_quadrant, "shower-walkin-120x80": build_shower_walkin,
    "toilet-floor-compact": build_toilet_floor, "toilet-wall-hung": build_toilet_wall,
    "vanity-60-floor": build_vanity_60, "vanity-80-wall": build_vanity_80, "vanity-double-120": build_vanity_double,
    "mirror-cabinet-60": build_mirror_cabinet, "towel-rail-ladder": build_towel_rail,
    "washer-front-60": build_washer, "washer-dryer-stack": build_washer_dryer, "laundry-basket": build_laundry_basket,
}


def all_bounds():
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    return LB.bounds(meshes)


def place(roots, wall):
    lo, hi = all_bounds()
    if wall:
        shift = Vector((-(lo[0] + hi[0]) / 2, -hi[1], -lo[2]))
    else:
        shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in roots:
        if o.parent is None:
            o.location += shift
    return shift


def export(asset_id, roots, out):
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/bathroom/gen.py"
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.data.objects:
        o.select_set(True)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92,
                              export_apply=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(BUILDERS)
    for asset_id in only:
        LB.reset()
        META.clear()
        roots = BUILDERS[asset_id]()
        info = CAT.MODELS[asset_id]
        wall = info["installation"] == "wall"
        place(roots, wall)
        mats = sorted({m.name for o in bpy.data.objects if o.type == "MESH" for m in o.data.materials if m})
        prim = bpy.data.materials.get("primary")
        meta = dict(META, textures=LB.used_textures(), materials=mats, primary_orig=(prim["orig"] if prim and "orig" in prim else None),
                    nodes=[o.name for o in roots if o.name.startswith(("door", "drawer", "panel"))])
        export(asset_id, roots, out / f"{asset_id}.glb")
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("BATH_GEN", asset_id, flush=True)


if __name__ == "__main__":
    main()

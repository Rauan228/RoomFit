"""Blender generator for the RoomFit catalog v2 `armchairs` category (armchairs, chairs, stools, poufs).

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/armchairs/gen.py -- <raw_dir> [--only id,id]

Normally run by build.py. Writes <raw_dir>/<id>.glb (unoptimised) + <id>.meta.json.
Authoring axes = Blender: X right, -Y = FRONT (glTF +Z), Z up, metres; pivot = bottom centre.
Geometry helpers / scan materials come from asset_factory/landing_build_v2.py (imported as LB);
this module adds swept members (wood frames), voxel-remeshed upholstery (organic soft shells),
button tufting, seams and the 16 builders. Every tiling texture is a Poly Haven CC0 scan.
"""
import sys, math, json
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
sys.path.insert(0, str(FACTORY))
sys.path.insert(0, str(HERE))
import landing_build_v2 as LB  # noqa: E402
from models import MODELS  # noqa: E402

LB.FAB.update({
    "boucle_wool": ("wool_boucle", .32), "corduroy": ("ribbed_corduroy", .2), "suede": ("scuba_suede", .3),
    "leather_brown": ("brown_leather", .42), "leather_white": ("leather_white", .3), "caban": ("caban", .27),
    "melange": ("jersey_melange", .22),
})
LB.WOOD.update({"ash": ("ash_veneer", 1.0), "plywood": ("plywood", .5)})
SCANS = []          # Poly Haven model ids used by the current build
PI = math.pi


def col(asset_id, k=0):
    return MODELS[asset_id]["variants"][k]["color"]


# =========================================================================== materials
def fab(name, kind, color, slot=None, nstr=1.0, sheen=.25, rough=1.0, size=1024, scale=1.0, contrast=1.0):
    return LB.fabric(name, kind, color, slot=slot, nstr=nstr, sheen=sheen, rough=rough, size=size, scale=scale, contrast=contrast)


def primary_fab(aid, kind, **kw):
    kw.setdefault("sheen", .08)
    return fab("primary", kind, col(aid), slot="primary", **kw)


def wood(name, kind="oak", color=None, slot=None, size=1024, coat=.15, rough=.9, nstr=.5, contrast=1.15):
    return LB.wood(name, kind, color, slot=slot, size=size, coat=coat, rough=rough, nstr=nstr, contrast=contrast)


def plain(name, color, rough=.5, metal=0.0, coat=0.0, slot=None):
    return LB.plain(name, color, rough, metal, coat=coat, slot=slot)


def steel(name="steel"):
    return plain(name, "#cfd0ce", .2, 1.0)


def black_metal(name="black_metal"):
    return plain(name, "#1f1f20", .45, .55)


# =========================================================================== mesh utils
P_ = LB.verts_np


def fix_normals(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def spline(ctrl, n=12):
    """Catmull-Rom through control points."""
    P = np.array(ctrl, float)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1:i + 3]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2])
    return np.array(out)


def resample(P, step):
    P = np.asarray(P, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    n = max(2, int(math.ceil(d[-1] / step)) + 1)
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, P[:, k]) for k in range(3)], axis=1)


def rr_loop(w, h, r, n=4):
    """Rounded rectangle section (CCW), x = width, y = height."""
    r = min(r, w / 2 * .999, h / 2 * .999)
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return np.array(pts)


def ell_loop(a, b, n=16):
    t = np.linspace(0, 2 * PI, n, endpoint=False)
    return np.stack((a * np.cos(t), b * np.sin(t)), axis=1)


def sweep(name, path, sec, mat, up=(0, 0, 1), scale=None, caps=("round", "round"), cap_len=None, tile=None,
          smooth="weighted", sharp=40, step=None):
    """Sweep a closed 2D section (x -> lateral B, y -> N 'up') along a 3D path (parallel transport frames).
    scale: per path point (N,) or (N, 2). caps: 'round' | 'flat' | None at each end. UV: v along the path (grain)."""
    P = np.asarray(path, float)
    if step:
        P = resample(P, step)
    N = len(P)
    S = np.ones((N, 2)) if scale is None else np.asarray(scale, float)
    if S.ndim == 1:
        S = np.stack((S, S), axis=1)
    if len(S) != N:     # scale given for the control points -> interpolate along length
        t0 = np.linspace(0, 1, len(S))
        t1 = np.linspace(0, 1, N)
        S = np.stack([np.interp(t1, t0, S[:, k]) for k in range(2)], axis=1)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    u = np.array(up, float)
    n = u - T[0] * np.dot(u, T[0])
    if np.linalg.norm(n) < 1e-6:
        n = np.cross(T[0], (1, 0, 0) if abs(T[0][0]) < .9 else (0, 1, 0))
    Ns = []
    for i in range(N):
        n = n - T[i] * np.dot(n, T[i])
        n /= np.linalg.norm(n)
        Ns.append(n.copy())
    Ns = np.array(Ns)
    Bs = np.cross(T, Ns)
    sec = np.asarray(sec, float)
    ext = np.abs(sec).max(axis=0)
    pos, scl, fr = [], [], []

    def cap(idx, sign, kind):
        half = float(min(ext * S[idx]))
        if kind == "round":
            L = cap_len or half
            th = np.linspace(0, PI / 2, 6)[1:]
            return [(P[idx] + sign * T[idx] * L * math.sin(a), S[idx] * max(math.cos(a), 0), idx) for a in th]
        if kind == "flat":
            b = min(.0025, half * .25)
            return [(P[idx] + sign * T[idx] * b, S[idx] * (1 - b / half), idx), (P[idx] + sign * T[idx] * b, S[idx] * 0, idx)]
        return []

    start = cap(0, -1, caps[0])[::-1]
    end = cap(N - 1, 1, caps[1])
    rings = start + [(P[i], S[i], i) for i in range(N)] + end
    secc = np.vstack((sec, sec[:1]))
    Q = np.zeros((len(secc), len(rings), 3))
    for k, (p, s, i) in enumerate(rings):
        Q[:, k] = p + Bs[i] * (secc[:, :1] * s[0]) + Ns[i] * (secc[:, 1:] * s[1])
    tile = tile or LB.TILE.get(mat.name, .5)
    per = np.r_[0, np.cumsum(np.linalg.norm(np.diff(secc * S.mean(axis=0), axis=0), axis=1))]
    rp = np.array([r[0] for r in rings])
    alen = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rp, axis=0), axis=1))]
    off = LB.RNG.uniform(0, 1, 2)
    UV = np.stack(np.meshgrid(per / tile + off[0], alen / tile + off[1], indexing="ij"), axis=-1)
    o = LB.grid_obj(name, Q, uv=UV)
    LB.merge_doubles(o, 1e-6)
    fix_normals(o)
    return LB.finish(o, mat, smooth=smooth, uv=False, sharp=sharp)


def remesh(o, voxel=.008, smooth=4, factor=.5, target=None):
    m = o.modifiers.new("rm", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0
    if smooth:
        s = o.modifiers.new("sm", "SMOOTH")
        s.iterations = smooth
        s.factor = factor
    LB.apply_mods(o)
    if target and len(o.data.polygons) * 2 > target:
        d = o.modifiers.new("dec", "DECIMATE")
        d.ratio = target / (len(o.data.polygons) * 2)
        LB.apply_mods(o)
    o.data.shade_smooth()
    return o


def displace(o, d):
    """Move vertices along their normals by d (array, metres)."""
    P = P_(o)
    N = LB.vnormals(o)
    LB.set_verts(o, P + N * np.asarray(d)[:, None])


def wrinkle(o, amp, freq, seed=0, mask=None):
    P = P_(o)
    w = LB.fbm(P, freq, 3, seed) * amp
    if mask is not None:
        w = w * mask
    displace(o, w)


def seg_dist(P, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def polyline_dist(P, pts):
    return np.min([seg_dist(P, pts[i], pts[i + 1]) for i in range(len(pts) - 1)], axis=0)


def groove(o, dist, depth, width, mask=None):
    """Seam / channel: push in along -normal where dist (per vertex) ~ 0."""
    d = -depth * np.exp(-(np.asarray(dist) / width) ** 2)
    if mask is not None:
        d = d * mask
    displace(o, d)


def to_mesh_obj(name, o):
    o.name = name
    o.data.name = name
    return o


def boxuv(o, mat, grain=2, tile=None):
    LB.box_uv(o, tile or LB.TILE.get(mat.name, .5), grain)
    o.data.materials.clear()
    o.data.materials.append(mat)


def button_mesh(name, mat, r=.011, h=.006):
    return LB.lathe(name, [(0, 0), (r * .98, 0), (r, h * .35), (r * .8, h * .85), (0, h)], mat, segs=14, smooth="smooth")


def tuft(o, origin, ex, ey, n, centers, depth=.016, rad=.03, links=(), crease=.005, cw=.01, btn_mat=None, btn_r=.011, face=.35):
    """Button tufting on the face of `o` whose outward normal is ~n: dimples at 2D centers (panel frame
    origin/ex/ey), diagonal creases along `links` (pairs of centre indices), button meshes in the dimples."""
    origin, ex, ey, n = (np.asarray(v, float) for v in (origin, ex, ey, n))
    P = P_(o)
    N = LB.vnormals(o)
    q = P - origin
    X, Y = q @ ex, q @ ey
    w = np.clip((N @ n - face) / .3, 0, 1)
    d = np.zeros(len(P))
    for cx, cy in centers:
        d = np.maximum(d, depth * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / rad ** 2))
    Q2 = np.stack((X, Y, np.zeros_like(X)), axis=1)
    for a, b in links:
        ca, cb = centers[a], centers[b]
        dist = seg_dist(Q2, (*ca, 0), (*cb, 0))
        L = math.dist(ca, cb)
        t = np.clip(((Q2[:, :2] - ca) @ (np.array(cb) - ca)) / L ** 2, 0, 1)
        fade = np.sin(t * PI) * .6 + .4
        d = np.maximum(d, crease * fade * np.exp(-(dist / cw) ** 2))
    LB.set_verts(o, P - N * (d * w)[:, None])
    o.data.update()
    btns = []
    if btn_mat is not None:
        bvh = BVHTree.FromPolygons([tuple(v.co) for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])
        for k, (cx, cy) in enumerate(centers):
            src = origin + ex * cx + ey * cy + n * .25
            hit = bvh.ray_cast(Vector(src), Vector(-n))
            if hit[0] is None:
                continue
            b = button_mesh(f"btn_{k}", btn_mat, btn_r)
            q = Vector(n).to_track_quat("Z", "Y")
            b.data.transform(Matrix.Translation(hit[0] - Vector(n) * .003) @ q.to_matrix().to_4x4())
            btns.append(b)
    return btns


def join(name, objs):
    return LB.join(name, [o for o in objs if o is not None])


def leg_sq(name, top, bottom, w_top, w_bot, mat, r=.004):
    """Tapered square leg (wood grain along the leg)."""
    return sweep(name, [bottom, top], rr_loop(1, 1, .18, 3), mat, up=(0, -1, 0), scale=[w_bot, w_top], caps=("flat", "flat"), step=.02)


def leg_round(name, top, bottom, r_top, r_bot, mat, n=20):
    return sweep(name, [bottom, top], ell_loop(1, 1, n), mat, up=(0, -1, 0), scale=[r_bot, r_top], caps=("flat", "flat"), step=.03, sharp=60)


def caster_glide(name, x, y, mat, r=.012):
    return LB.lathe(name, [(0, 0), (r * .9, 0), (r, .002), (r, .006), (0, .006)], mat, loc=(x, y, 0), segs=16, smooth="sharp")


def cushion(name, size, loc, mat, seed=0, rot=None, puff=None, r=.045, piping=.006, wr=.0042, wf=5.0, sag=None, cuts=3):
    """Boxed cushion with welt piping, creases and an optional sitting dent sag=(x, y, depth, radius) (local, top face)."""
    o = LB.rbox(name, size, (0, 0, 0), mat, r=r, seg=4, subd=2, puff=puff or (.006, .012, .018), wrinkle=wr, wfreq=wf, seed=seed,
                piping=piping, cuts=cuts)
    if sag:
        P = P_(o)
        sx, sy, dep, rad = sag
        top = np.clip((P[:, 2] - size[2] * .1) / (size[2] * .4), 0, 1)
        P[:, 2] -= dep * top * np.exp(-((P[:, 0] - sx) ** 2 + (P[:, 1] - sy) ** 2) / rad ** 2)
        LB.set_verts(o, P)
    M = Matrix.Translation(Vector(loc))
    if rot is not None:
        M = M @ Euler(rot, "XYZ").to_matrix().to_4x4()
    o.data.transform(M)
    o.data.update()
    return o


# =========================================================================== builders: armchairs
def build_lounge_oak(aid):
    W, D = .72, .80
    fabm = primary_fab(aid, "linen", nstr=2.2, contrast=1.9)
    wd = wood("wood", "oak", "#b58a5c")
    sec = rr_loop(.038, .038, .009)
    x0 = W / 2 - .025
    frame = []
    for s in (-1, 1):
        x = s * x0
        # front leg: slight taper toward the floor, a hint of rake
        frame.append(sweep(f"fl{s}", [(x, -.325, 0), (x, -.335, .565)], sec, wd, up=(0, -1, 0), scale=[.82, 1], caps=("flat", "flat"), step=.03))
        # back leg -> raked back post in one bent piece
        post = spline([(x, .30, 0), (x, .285, .20), (x, .31, .40), (x, .375, .62), (x, .415, .77)], 8)
        frame.append(sweep(f"bp{s}", post, sec, wd, up=(0, -1, 0), scale=[.82, 1, 1, 1, .9], caps=("flat", "round")))
        # wide flat armrest, rounded front, a slight downward sweep at the back
        arm = spline([(x + s * .008, -.40, .578), (x + s * .008, -.1, .585), (x + s * .006, .2, .588), (x, .37, .6)], 6)
        frame.append(sweep(f"arm{s}", arm, rr_loop(.068, .024, .008), wd, caps=("round", "round"), cap_len=.03))
        # side seat rail
        frame.append(sweep(f"sr{s}", [(x, -.33, .215), (x, .29, .215)], rr_loop(.03, .05, .008), wd, caps=("flat", "flat")))
    # cross rails: front + back seat rails, lumbar rail, top rail (slightly bowed back)
    frame.append(sweep("rail_f", [(-x0, -.33, .215), (x0, -.33, .215)], rr_loop(.05, .03, .008), wd, up=(0, -1, 0), caps=("flat", "flat")))
    frame.append(sweep("rail_b", [(-x0, .29, .215), (x0, .29, .215)], rr_loop(.05, .03, .008), wd, up=(0, -1, 0), caps=("flat", "flat")))
    for z, yb, h in ((.40, .315, .045), (.705, .395, .06)):
        rail = spline([(-x0, yb, z), (0, yb + .02, z), (x0, yb, z)], 8)
        frame.append(sweep(f"rail_{z}", rail, rr_loop(h, .022, .008), wd, up=(0, -1, 0), caps=("flat", "flat")))
    # webbing straps under the seat cushion
    for k in range(4):
        x = -.21 + .14 * k
        frame.append(LB.rbox(f"web{k}", (.05, .62, .004), (x, -.02, .243), fabm, r=.001, seg=1))
    seat = cushion("cushion_seat", (.625, .63, .13), (0, -.04, .31), fabm, seed=3, sag=(0, -.06, .012, .2))
    back = cushion("cushion_back", (.62, .12, .43), (0, .285, .585), fabm, seed=4, rot=(-math.radians(15), 0, 0), puff=(.006, .026, .012))
    return [join("frame", frame), seat, back]


def build_wingback(aid):
    W, D = .80, .86
    fabm = primary_fab(aid, "velvet", nstr=.9, sheen=.1)
    LB.TILE["primary"] = .28
    wd = wood("wood", "walnut", "#4e3626")
    z0 = .15
    parts = []
    # seat deck between the arms
    parts.append(LB.rbox("deck", (.56, .78, .23), (0, -.02, z0 + .115), fabm, r=.05, seg=3))
    for s in (-1, 1):
        # arm + wing side panel (profile in YZ, extruded in X)
        prof = [(-.40, z0), (.40, z0), (.40, .97), (.30, .985), (.17, .95), (.10, .86), (.13, .72), (.10, .64), (-.10, .62),
                (-.33, .625), (-.40, .60)]
        prof2 = spline(prof + [prof[0]], 6)[:-1]
        side = LB.prism(f"side{s}", [(y, z) for y, z in prof2], -.065, .065, fabm, r=.035, seg=3)
        # prism authored as (x=y, y=z, z=thickness) -> (x=thickness, y, z)
        side.data.transform(Matrix.Translation((s * (W / 2 - .07), 0, 0)) @ Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
        fix_normals(side)
        Pv = P_(side)
        flare = np.clip((Pv[:, 2] - .62) / .35, 0, 1) * np.clip((Pv[:, 1] + .1) / .3, 0, 1)
        Pv[:, 0] += s * .008 * flare ** 1.4
        LB.set_verts(side, Pv)
        parts.append(side)
        # rolled arm front
        roll = sweep(f"roll{s}", [(s * (W / 2 - .07), -.43, .565), (s * (W / 2 - .07), .12, .58)], ell_loop(.075, .055, 20), fabm, caps=("round", "round"), cap_len=.03)
        parts.append(roll)
    # tall back with soft camel top
    bk = LB.rbox("backp", (.815, .17, .86), (0, .335, z0 + .43), fabm, r=.07, seg=4, cuts=6)
    Pv = P_(bk)
    top = Pv[:, 2] > z0 + .43
    Pv[top, 2] += .04 * np.cos(np.clip(Pv[top, 0] / .36, -1, 1) * PI / 2) ** 2 * np.clip((Pv[top, 2] - z0 - .43) / .43, 0, 1)
    LB.set_verts(bk, Pv)
    bk.data.transform(Matrix.Translation((0, .33, z0)) @ Matrix.Rotation(math.radians(-7), 4, "X") @ Matrix.Translation((0, -.33, -z0)))
    parts.append(bk)
    body = join("body", parts)
    remesh(body, .006, smooth=6, factor=.6)
    # seam welt where the deck meets the arms is implied; tufting on the inner back
    n = np.array((0, -math.cos(math.radians(7)), math.sin(math.radians(7))))
    ey = np.array((0, math.sin(math.radians(7)), math.cos(math.radians(7))))
    cen = [(-.15, .66), (0, .66), (.15, .66), (-.075, .80), (.075, .80), (-.15, .94), (0, .94), (.15, .94)]
    links = [(0, 3), (1, 3), (1, 4), (2, 4), (3, 5), (3, 6), (4, 6), (4, 7)]
    btns = tuft(body, (0, .24, 0), (1, 0, 0), ey, n, cen, depth=.018, rad=.028, links=links, crease=.007, cw=.009, btn_mat=fabm)
    wrinkle(body, .0012, 9, seed=7)
    body.data.shade_smooth()
    boxuv(body, fabm, grain=2)
    body = join("body", [body] + btns)
    seat = cushion("cushion_seat", (.58, .66, .13), (0, -.07, z0 + .23 + .062), fabm, seed=5, r=.05, sag=(0, -.05, .01, .2))
    # front of the seat cushion slightly crowned toward the front edge (T-less box cushion)
    legs = []
    for sx in (-1, 1):
        legs.append(leg_sq(f"lf{sx}", (sx * .31, -.33, z0 + .01), (sx * .32, -.345, 0), .042, .026, wd))
        legs.append(leg_sq(f"lb{sx}", (sx * .31, .34, z0 + .01), (sx * .33, .40, 0), .042, .026, wd))
    return [body, seat, join("legs", legs)]


def build_boucle_round(aid):
    fabm = primary_fab(aid, "boucle", nstr=1.6, sheen=.1, scale=.8, contrast=1.3)
    dark = plain("plinth", "#2a2522", .6)
    cy = .02
    base = LB.lathe("base", [(0, .035), (.33, .035), (.355, .05), (.37, .12), (.378, .30), (.37, .37), (.33, .395), (0, .40)], fabm, segs=72)
    Pv = P_(base)
    Pv[:, 0] *= 1.05
    Pv[:, 1] = Pv[:, 1] + cy
    LB.set_verts(base, Pv)
    phis = np.linspace(-125, 125, 61)
    R = .30
    path, scl = [], []
    for ph in phis:
        a = math.radians(ph)
        t = abs(ph) / 125
        ztop = .75 - .17 * t ** 1.6
        zb = .07
        path.append((R * 1.05 * math.sin(a), cy + R * math.cos(a), (ztop + zb) / 2))
        scl.append((1.0 - .1 * t, (ztop - zb)))
    shell = sweep("shellr", path, rr_loop(.165, 1.0, .075, 5), fabm, scale=scl, caps=("round", "round"), cap_len=.07)
    body = join("body", [base, shell])
    remesh(body, .006, smooth=8, factor=.6)
    # welt seam where the shell meets the base, + soft creases
    P = P_(body)
    rr = np.hypot(P[:, 0] / 1.05, P[:, 1] - cy)
    seam = np.abs(P[:, 2] - .40) + np.where(rr > .25, 0, 1)
    P = P_(body)
    m = np.clip((P[:, 2] - .3) / .2, 0, 1)
    wrinkle(body, .0025, 6, seed=2, mask=m)
    body.data.shade_smooth()
    boxuv(body, fabm)
    # plump round seat cushion
    prof = [(0, 0), (.20, 0), (.26, .012), (.285, .055), (.275, .105), (.23, .13), (.12, .142), (0, .145)]
    cu = LB.lathe("cushion_seat", prof, fabm, segs=72, smooth="smooth")
    Pv = P_(cu)
    Pv[:, 0] *= 1.1
    LB.set_verts(cu, Pv)
    cu.data.transform(Matrix.Translation((0, -.035, .388)))
    remesh(cu, .005, smooth=3)
    wrinkle(cu, .003, 7, seed=4)
    cu.data.shade_smooth()
    boxuv(cu, fabm)
    pl = LB.lathe("plinth", [(0, 0), (.30, 0), (.305, .004), (.30, .04), (0, .04)], dark, segs=64, smooth="sharp")
    Pv = P_(pl)
    Pv[:, 0] *= 1.05
    Pv[:, 1] += cy
    LB.set_verts(pl, Pv)
    return [body, cu, pl]


def cloth(o, colliders, frames=40, mass=.3, tension=12, bending=.4, quality=6, dist=.004, friction=8, extra=None):
    """LB.cloth_sim + floor + a settings hook (pressure). Animated colliders are evaluated per frame."""
    sc = bpy.context.scene
    f = LB.mesh_obj("_floor", [(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)], [(0, 1, 2, 3)])
    cols = list(colliders) + [f]
    mod = o.modifiers.new("cloth", "CLOTH")
    st = mod.settings
    st.quality = quality
    st.mass = mass
    st.tension_stiffness = st.compression_stiffness = tension
    st.shear_stiffness = tension * .5
    st.bending_stiffness = bending
    st.air_damping = 2
    if extra:
        extra(st)
    cs = mod.collision_settings
    cs.use_collision = True
    cs.distance_min = dist
    mod.point_cache.frame_start = 1
    mod.point_cache.frame_end = frames
    for c in cols:
        c.modifiers.new("col", "COLLISION")
        c.collision.thickness_outer = dist
        c.collision.cloth_friction = friction
        c.collision.damping = .8
    sc.frame_start, sc.frame_end = 1, frames
    for fr in range(1, frames + 1):
        sc.frame_set(fr)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    old = o.data
    o.data = me
    bpy.data.meshes.remove(old)
    sc.frame_set(1)
    bpy.data.objects.remove(f, do_unlink=True)
    for c in colliders:
        for m in [m for m in c.modifiers if m.type == "COLLISION"]:
            c.modifiers.remove(m)
    return o


def ellipsoid(name, c, r, mat=None, seg=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=1)
    o = bpy.context.object
    o.name = name
    o.data.transform(Matrix.Translation(Vector(c)) @ Matrix.Diagonal((*r, 1)))
    if mat:
        o.data.materials.append(mat)
    return o


def cylinder(name, c, r, h, seg=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=seg, radius=r, depth=h, location=c)
    o = bpy.context.object
    o.name = name
    LB.apply_mods(o)
    o.data.transform(o.matrix_world)
    o.matrix_world = Matrix.Identity(4)
    return o


def boolean(o, cutter, op="DIFFERENCE"):
    m = o.modifiers.new("bool", "BOOLEAN")
    m.object = cutter
    m.operation = op
    m.solver = "EXACT"
    LB.apply_mods(o)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return o


def build_recliner(aid):
    lea = primary_fab(aid, "leather_brown", nstr=1.0, sheen=0, rough=.75, contrast=.8)
    blk = plain("plinth", "#1c1b1a", .6)
    z0 = .05
    body = []
    for s in (-1, 1):
        a = LB.rbox(f"arm{s}", (.21, .92, .58), (s * .345, .01, z0 + .29), lea, r=.1, seg=4, subd=2, cuts=3, puff=(.016, .008, .03),
                    wrinkle=.0018, wfreq=6, seed=10 + s, taper=(1.04, 1.0))
        P = P_(a)
        # stitched panel seam along the outer arm face
        groove(a, np.abs(P[:, 2] - (z0 + .47)) + np.where(P[:, 0] * s > .40, 0, 1), .003, .003)
        body.append(a)
    bk = LB.rbox("backshell", (.90, .26, .97), (0, .345, z0 + .485), lea, r=.12, seg=4, subd=2, cuts=3, puff=(.006, .012, .02),
                 wrinkle=.0015, wfreq=5, seed=3)
    bk.data.transform(Matrix.Translation((0, .345, z0)) @ Matrix.Rotation(math.radians(-5), 4, "X") @ Matrix.Translation((0, -.345, -z0)))
    body.append(bk)
    body.append(LB.rbox("deck", (.49, .72, .26), (0, -.07, z0 + .13), lea, r=.04, seg=3, subd=1))
    body.append(LB.rbox("footrest", (.48, .09, .28), (0, -.425, z0 + .17), lea, r=.04, seg=4, subd=2, cuts=2, puff=(.004, .014, .006),
                        wrinkle=.0015, seed=9))
    seat = cushion("cushion_seat", (.48, .64, .16), (0, -.10, z0 + .26 + .075), lea, seed=21, r=.06, wr=.0045, sag=(0, -.04, .014, .2), puff=(.006, .012, .024))
    backs = []
    for k, (zc, h, t, y) in enumerate(((z0 + .45, .18, .17, .175), (z0 + .63, .20, .19, .215), (z0 + .84, .22, .2, .26))):
        backs.append(cushion(f"c{k}", (.48, t, h), (0, y, zc), lea, seed=30 + k, r=.07, wr=.004, rot=(-math.radians(14), 0, 0),
                             puff=(.008, .03, .014), piping=0))
    plinth = LB.rbox("plinth", (.78, .80, z0 + .01), (0, .03, (z0 + .01) / 2), blk, r=.008, seg=2)
    return [join("body", body), seat, join("cushion_back", backs), plinth]


def build_egg_swivel(aid):
    sue = primary_fab(aid, "suede", nstr=1.0, sheen=.06, contrast=1.1)
    st = steel()
    cz = .60
    sh = ellipsoid("shell", (0, .03, cz), (.41, .39, .47), seg=96)
    d = np.array((0, .45, .70))
    n = np.array((0, -d[2], d[1])) / np.linalg.norm(d)      # points to the front/up side that is removed
    bm = bmesh.new()
    bm.from_mesh(sh.data)
    g = bm.verts[:] + bm.edges[:] + bm.faces[:]
    r = bmesh.ops.bisect_plane(bm, geom=g, plane_co=(0, -.39, .37), plane_no=tuple(n), clear_outer=True)
    g = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=g, plane_co=(0, 0, .17), plane_no=(0, 0, -1), clear_outer=True)
    bm.to_mesh(sh.data)
    bm.free()
    m = sh.modifiers.new("so", "SOLIDIFY")
    m.thickness = .065
    m.offset = -1
    m.use_rim = True
    m.use_even_offset = True
    LB.apply_mods(sh)
    fill = ellipsoid("fill", (0, .03, cz), (.38, .36, .44), seg=64)
    bm = bmesh.new()
    bm.from_mesh(fill.data)
    for co, no in (((0, 0, .375), (0, 0, 1)), ((0, 0, .17), (0, 0, -1))):
        g = bm.verts[:] + bm.edges[:] + bm.faces[:]
        res = bmesh.ops.bisect_plane(bm, geom=g, plane_co=co, plane_no=no, clear_outer=True)
        edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        bmesh.ops.holes_fill(bm, edges=edges)
    bm.to_mesh(fill.data)
    bm.free()
    shell = join("shell", [sh, fill])
    remesh(shell, .006, smooth=10, factor=.6)
    wrinkle(shell, .0012, 8, seed=5)
    shell.data.shade_smooth()
    boxuv(shell, sue)
    prof = [(0, 0), (.22, 0), (.27, .012), (.295, .05), (.285, .09), (.245, .112), (.12, .12), (0, .122)]
    cu = LB.lathe("cushion_seat", prof, sue, segs=64, smooth="smooth")
    Pv = P_(cu)
    Pv[:, 1] *= .92
    LB.set_verts(cu, Pv)
    cu.data.transform(Matrix.Translation((0, -.01, .375)))
    remesh(cu, .005, smooth=3)
    wrinkle(cu, .003, 7, seed=6)
    cu.data.shade_smooth()
    boxuv(cu, sue)
    pb = LB.pillow("cushion_back", .36, .34, .12, sue, (0, .2, .67), (math.radians(-16), 0, 0), seed=8, pinch=.05)
    base = LB.lathe("base", [(0, 0), (.30, 0), (.305, .004), (.302, .012), (.27, .02), (.07, .032), (.035, .04), (.032, .13), (.11, .135),
                             (.115, .15), (.11, .175), (0, .175)], st, segs=72, smooth="sharp", sharp=30)
    return [shell, cu, pb, base]


def build_rocking(aid):
    fabm = primary_fab(aid, "linen", nstr=2.0, contrast=1.8)
    wd = wood("wood", "walnut", "#5a3d2a")
    R = 1.4
    zr = lambda y: R - math.sqrt(R * R - y * y)
    x0 = .275
    fr = []
    for s in (-1, 1):
        x = s * x0
        ys = np.linspace(-.47, .47, 40)
        fr.append(sweep(f"rocker{s}", [(x, y, zr(y) + .022) for y in ys], rr_loop(.026, .044, .01), wd, caps=("round", "round"), cap_len=.03))
        fr.append(sweep(f"fl{s}", [(x, -.255, zr(-.255) + .03), (x, -.265, .585)], rr_loop(.034, .034, .008), wd, up=(0, -1, 0), scale=[.85, 1], caps=("flat", "flat"), step=.03))
        post = spline([(x, .20, zr(.20) + .03), (x, .225, .36), (x, .30, .66), (x, .37, .96)], 8)
        fr.append(sweep(f"bp{s}", post, rr_loop(.034, .034, .008), wd, up=(0, -1, 0), scale=[.85, 1, 1, .85], caps=("flat", "round")))
        arm = spline([(x + s * .006, -.37, .592), (x + s * .006, -.1, .598), (x + s * .004, .2, .605), (x, .305, .62)], 6)
        fr.append(sweep(f"arm{s}", arm, rr_loop(.06, .022, .008), wd, caps=("round", "round"), cap_len=.03))
        fr.append(sweep(f"sr{s}", [(x, -.265, .35), (x, .228, .35)], rr_loop(.026, .045, .008), wd, caps=("flat", "flat")))
    for nm, y, z, h, bow in (("rf", -.265, .35, .045, 0), ("rb", .228, .35, .045, 0), ("bt", .36, .92, .065, .025), ("bl", .275, .53, .04, .015)):
        fr.append(sweep(nm, spline([(-x0, y, z), (0, y + bow, z), (x0, y, z)], 8), rr_loop(h, .022, .008), wd, up=(0, -1, 0), caps=("flat", "flat")))
    fr.append(sweep("stretch", [(-x0, -.258, .16), (x0, -.258, .16)], ell_loop(.012, .012, 14), wd, up=(0, -1, 0), caps=("flat", "flat")))
    seat = cushion("cushion_seat", (.52, .50, .075), (0, -.015, .41), fabm, seed=2, r=.03, puff=(.005, .008, .012), sag=(0, -.02, .006, .18))
    back = cushion("cushion_back", (.50, .07, .44), (0, .262, .70), fabm, seed=3, r=.03, puff=(.004, .014, .008), rot=(-math.radians(14), 0, 0))
    return [join("frame", fr), seat, back]


PRESS = 1000.0
SIT_Z = .70


def build_beanbag(aid):
    cord = primary_fab(aid, "corduroy", nstr=2.6, sheen=.06, contrast=1.6, scale=.6)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=1)
    o = bpy.context.object
    o.name = "body"
    o.data.transform(Matrix.Translation((0, 0, .54)) @ Matrix.Diagonal((.43, .43, .53, 1)))
    o.matrix_world = Matrix.Identity(4)
    P = P_(o)
    k = 1 - .38 * np.clip((P[:, 2] - .54) / .53, 0, 1) ** 1.3
    P[:, 0] *= k
    P[:, 1] = P[:, 1] * k + .06 * np.clip((P[:, 2] - .54) / .53, 0, 1)
    LB.set_verts(o, P)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=.27, location=(0, -.13, 1.45))
    sit = bpy.context.object
    sit.scale = (1, 1.05, .85)
    sit.keyframe_insert("location", frame=1)
    sit.location = (0, -.13, SIT_Z)
    sit.keyframe_insert("location", frame=40)
    vol = 4 / 3 * PI * .43 * .43 * .53 * .85

    def press(st):
        st.use_pressure = True
        st.uniform_pressure_force = 0
        st.use_pressure_volume = True
        st.target_volume = vol * .95
        st.pressure_factor = PRESS
        st.fluid_density = 0
    cloth(o, [sit], frames=70, mass=.6, tension=8, bending=.08, quality=6, dist=.006, friction=10, extra=press)
    bpy.data.objects.remove(sit, do_unlink=True)
    P = P_(o)
    P[:, 2] = np.maximum(P[:, 2], 0)
    LB.set_verts(o, P)
    s_ = o.modifiers.new("sm", "SMOOTH")
    s_.iterations = 2
    s_.factor = .4
    LB.apply_mods(o)
    P = P_(o)
    ph = np.arctan2(P[:, 0], P[:, 1])
    rr = np.hypot(P[:, 0], P[:, 1])
    seam = rr * np.abs(np.sin(3 * ph)) / 3 + np.where(P[:, 2] > .05, 0, 1)
    groove(o, seam, .004, .004)
    # sitting dent + radial folds around it, a raised back
    P = P_(o)
    N = LB.vnormals(o)
    up = np.clip(N[:, 2], 0, 1)
    rd = np.hypot(P[:, 0], P[:, 1] + .12)
    hz = P[:, 2].max()
    topw = np.clip((P[:, 2] - .25) / .2, 0, 1)
    d = -.075 * np.exp(-(rd / .2) ** 2) * up * topw
    d += .05 * np.clip((P[:, 1] - .05) / .3, 0, 1) * up * topw
    ang = np.arctan2(P[:, 0], P[:, 1] + .12)
    d += .009 * np.sin(11 * ang + 2 * np.sin(3 * ang)) * np.exp(-((rd - .25) / .1) ** 2) * topw
    displace(o, d)
    wrinkle(o, .0035, 7, seed=3)
    wrinkle(o, .0012, 16, seed=4)
    o.data.shade_smooth()
    boxuv(o, cord, grain=2)
    return [o]


def knit_height(U, V):
    """Stockinette height field: U = stitch columns, V = rows (both in stitch units)."""
    a = (U % 1) - .5
    H = np.zeros_like(U)
    for db in (-1, 0, 1):
        bb = (V % 1) - .5 + db
        for side in (-1, 1):
            x = a - side * .24
            th = side * .42
            xr = x * math.cos(th) - bb * math.sin(th)
            yr = x * math.sin(th) + bb * math.cos(th)
            h = np.sqrt(np.clip(1 - (xr / .2) ** 2 - (yr / .56) ** 2, 0, 1))
            h = h * (.9 + .1 * np.sin(yr * 55 + side))
            H = np.maximum(H, h)
    return H


def knit_material(name, color, slot=None, px=512, cols=4, rows=4, strength=9.0):
    """Procedural chunky-knit maps (detail albedo + tangent normal map); colour = baseColorFactor."""
    g = (np.arange(px) + .5) / px
    U, V = np.meshgrid(g * cols, g * rows)
    H = knit_height(U, V)
    gy, gx = np.gradient(H)
    N = np.stack((-gx * strength, -gy * strength, np.ones_like(H)), axis=-1)
    N /= np.linalg.norm(N, axis=-1)[..., None]
    alb = .78 + .22 * H ** .5
    alb *= .9 / alb.mean()
    imgs = {}
    for key, arr, cs in (("alb", np.repeat(alb[..., None], 3, -1), "sRGB"), ("nor", N * .5 + .5, "Non-Color")):
        img = bpy.data.images.new(f"{name}_knit_{key}", px, px, alpha=False)
        img.colorspace_settings.name = cs
        img.pixels.foreach_set(np.concatenate((np.clip(arr, 0, 1), np.ones((px, px, 1))), -1).astype(np.float32).reshape(-1))
        img.pack()
        imgs[key] = img
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = slot or name
    mat["orig"] = color
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = .95
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = imgs["alb"]
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    mix.inputs[6].default_value = LB.lin(color)
    nt.links.new(t.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = imgs["nor"]
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 1.0
    nt.links.new(n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return mat


def build_pouf_knit(aid):
    ncol, row_h = 32, .05
    knit = knit_material("primary", col(aid), slot="primary")
    prof = spline([(0, 0), (.20, 0), (.245, .012), (.265, .07), (.272, .19), (.265, .31), (.243, .372), (.19, .398), (.09, .408), (0, .41)], 10)
    prof = resample(np.stack((prof[:, 0], np.zeros(len(prof)), prof[:, 1]), 1), .0045)[:, [0, 2]]
    sarc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]
    o = LB.lathe("pouf", [tuple(p) for p in prof], knit, segs=240, smooth="smooth")
    P = P_(o)
    rr = np.hypot(P[:, 0], P[:, 1])
    j = np.argmin((rr[:, None] - prof[None, :, 0]) ** 2 + (P[:, 2:3] - prof[None, :, 1]) ** 2, axis=1)
    sv = sarc[j]
    ph = (np.arctan2(P[:, 1], P[:, 0]) / (2 * PI)) % 1
    Uc = ph * ncol
    Vr = sv / row_h
    H = knit_height(Uc, Vr)
    N = LB.vnormals(o)
    fade = np.clip(rr / .06, 0, 1)
    LB.set_verts(o, P + N * ((H - .5) * .007 * fade)[:, None])
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    lay = me.uv_layers.new(name="UVMap")
    vi = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", vi)
    u = Uc[vi] / 4
    v = Vr[vi] / 4
    lt = np.empty(len(me.polygons), int)
    me.polygons.foreach_get("loop_total", lt)
    ls = np.r_[0, np.cumsum(lt)[:-1]]
    rep = ncol / 4
    for p0, n_ in zip(ls, lt):
        seg = u[p0:p0 + n_]
        if seg.max() - seg.min() > rep / 2:
            seg[seg < rep / 2] += rep
            u[p0:p0 + n_] = seg
    lay.data.foreach_set("uv", np.stack((u, v), 1).reshape(-1))
    o.data.shade_smooth()
    btn = LB.lathe("btn", [(0, 0), (.022, 0), (.024, .008), (.015, .016), (0, .018)], knit, loc=(0, 0, P[:, 2].max() - .012), segs=24, smooth="smooth")
    return [join("pouf", [o, btn])]


def build_ottoman(aid):
    vel = primary_fab(aid, "velvet", nstr=.9, sheen=.1)
    wd = wood("wood", "walnut", "#4e3626")
    zb, H = .12, .44
    body = LB.rbox("body", (.90, .50, H - zb), (0, 0, (zb + H) / 2), vel, r=.05, seg=4, subd=2, cuts=6, puff=(.008, .008, .02), piping=.006)
    cen = [(x, y) for y in (-.11, .11) for x in (-.3, -.1, .1, .3)] + [(x, 0) for x in (-.2, 0, .2)]
    links = []
    for k in range(3):
        for a in (k, k + 1, k + 4, k + 5):
            links.append((8 + k, a))
    btns = tuft(body, (0, 0, H), (1, 0, 0), (0, 1, 0), (0, 0, 1), cen, depth=.02, rad=.03, links=links, crease=.008, cw=.01, btn_mat=vel, btn_r=.012)
    wrinkle(body, .001, 9, seed=2)
    body.data.shade_smooth()
    legs = [leg_round(f"l{sx}{sy}", (sx * .38, sy * .18, zb + .01), (sx * .395, sy * .195, 0), .02, .013, wd) for sx in (-1, 1) for sy in (-1, 1)]
    return [join("body", [body] + btns), join("legs", legs)]



# =========================================================================== builders: chairs & stools
def bend_plan(o, depth, half_w, cx=0.0):
    """Curve a panel in plan: edges come forward (-Y) by `depth` at |x - cx| = half_w."""
    P = P_(o)
    P[:, 1] -= depth * ((P[:, 0] - cx) / half_w) ** 2
    LB.set_verts(o, P)


def lean(o, pivot, deg):
    o.data.transform(Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(-deg), 4, "X") @ Matrix.Translation(-Vector(pivot)))


def bow_rail(name, x0, y, z, h, t, bow, mat):
    return sweep(name, spline([(-x0, y, z), (0, y + bow, z), (x0, y, z)], 10), rr_loop(h, t, min(h, t) * .45), mat, up=(0, -1, 0), caps=("flat", "flat"))


def build_dining_upholstered(aid):
    vel = primary_fab(aid, "velvet", nstr=.9, sheen=.1)
    wd = wood("wood", "walnut", "#4e3626")
    seat = cushion("cushion_seat", (.47, .47, .085), (0, -.04, .4275), vel, seed=4, r=.035, wr=.0025, puff=(.004, .01, .014), sag=(0, -.03, .006, .17))
    legs = []
    for s in (-1, 1):
        legs.append(leg_sq(f"lf{s}", (s * .195, -.225, .395), (s * .205, -.245, 0), .036, .024, wd))
        bp = spline([(s * .205, .245, 0), (s * .198, .215, .2), (s * .195, .205, .39), (s * .195, .215, .60)], 8)
        legs.append(sweep(f"lb{s}", bp, rr_loop(1, 1, .18, 3), wd, up=(0, -1, 0), scale=[.024, .03, .034, .034], caps=("flat", "flat")))
    for s in (-1, 1):
        legs.append(sweep(f"st{s}", [(s * .2, -.235, .16), (s * .2, .222, .16)], ell_loop(.009, .009, 12), wd, caps=("flat", "flat")))
    back = LB.rbox("cushion_back", (.46, .065, .40), (0, 0, 0), vel, r=.03, seg=4, subd=2, cuts=6, puff=(.004, .014, .008), wrinkle=.0022,
                   wfreq=6, seed=7)
    bend_plan(back, .035, .23)
    back.data.transform(Matrix.Translation((0, .235, .695)))
    lean(back, (0, .235, .49), 9)
    return [seat, back, join("frame", legs)]


def build_dining_wood(aid):
    wd = wood("primary", "oak", col(aid), slot="primary", coat=.2)
    seat = LB.prism("seat", rrect_pts(.44, .42, .07), .425, .455, wd, r=.009, seg=3, grain=0)
    P = P_(seat)
    top = P[:, 2] > .45
    dish = .008 * np.clip(1 - (P[:, 0] / .21) ** 2, 0, 1) * np.clip(1 - ((P[:, 1] + .01) / .2) ** 2, 0, 1)
    P[top, 2] -= dish[top]
    LB.set_verts(seat, P)
    parts = [seat]
    for s in (-1, 1):
        parts.append(leg_round(f"lf{s}", (s * .185, -.165, .427), (s * .205, -.195, 0), .0175, .0125, wd))
        bp = spline([(s * .205, .215, 0), (s * .188, .19, .427), (s * .19, .203, .60), (s * .193, .231, .795)], 8)
        parts.append(sweep(f"lb{s}", bp, ell_loop(1, 1, 20), wd, up=(0, -1, 0), scale=[.0125, .017, .0155, .0125], caps=("flat", "round"), cap_len=.006))
        parts.append(sweep(f"ss{s}", [(s * .197, -.18, .17), (s * .2, .2, .17)], ell_loop(.0095, .0095, 12), wd, caps=("flat", "flat")))
    parts.append(sweep("sb", [(-.2, .2, .2), (.2, .2, .2)], ell_loop(.0095, .0095, 12), wd, up=(0, -1, 0), caps=("flat", "flat")))
    parts.append(sweep("sf", [(-.198, -.183, .2), (.198, -.183, .2)], ell_loop(.0095, .0095, 12), wd, up=(0, -1, 0), caps=("flat", "flat")))
    parts.append(bow_rail("top_rail", .212, .222, .765, .07, .02, .035, wd))
    parts.append(bow_rail("mid_rail", .198, .205, .595, .03, .017, .028, wd))
    return [join("chair", parts)]


def rrect_pts(w, d, r, n=8):
    return LB.rrect(w, d, r, n)


def shell_profile():
    C = spline([(0, -.262, .436), (0, -.215, .423), (0, -.12, .418), (0, .04, .424), (0, .14, .45), (0, .205, .525), (0, .24, .64), (0, .262, .80)], 10)
    return resample(C, .008)


def build_shell(aid):
    pl = plain("primary", col(aid), .38, coat=.15, slot="primary")
    beech = wood("wood", "white_oak", "#c9a57a")
    blk = black_metal()
    rub = plain("rubber", "#151515", .8)
    C = shell_profile()
    nv = len(C)
    s_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    t = s_ / s_[-1]
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    Nn = np.stack((np.zeros(nv), -T[:, 2], T[:, 1]), axis=1)
    hw = np.interp(t, [0, .25, .5, .62, .8, 1], [.222, .225, .2, .19, .215, .232])
    nu = 44
    u = np.linspace(-1, 1, nu)
    G = np.zeros((nu, nv, 3))
    for i, uu in enumerate(u):
        lift = .055 * abs(uu) ** 2.6 * np.interp(t, [0, .16, .9, 1], [.12, 1, 1, .5])
        G[i] = C + np.outer(np.full(nv, uu), (1, 0, 0)) * hw[:, None] + Nn * lift[:, None]
    # flatten the front lip a little
    sh = LB.grid_obj("shell", G)
    m = sh.modifiers.new("so", "SOLIDIFY")
    m.thickness = .0055
    m.offset = 0
    m.use_even_offset = True
    m.use_rim = True
    sub = sh.modifiers.new("sub", "SUBSURF")
    sub.levels = 1
    LB.apply_mods(sh)
    fix_normals(sh)
    sh = LB.finish(sh, pl, smooth="smooth", uv=False)
    sh.name = "shell"
    zs = lambda y: float(np.interp(y, C[:40, 1], C[:40, 2])) - .003
    parts = []
    for s in (-1, 1):
        zf, zb = zs(-.11), zs(.07)
        z0 = min(zf, zb) - .036
        parts.append(LB.rbox(f"bar{s}", (.022, .25, .008), (s * .115, -.02, z0 + .004), blk, r=.002, seg=2))
        for yy, zz in ((-.11, zf), (.07, zb)):
            parts.append(cylinder(f"mount{s}{yy}", (s * .115, yy, (z0 + .008 + zz) / 2), .016, zz - z0 - .008, seg=20))
        parts.append(sweep(f"xb{s}", [(s * .115, -.11, z0 + .004), (s * .115, .07, z0 + .004)], ell_loop(.004, .004, 8), blk, caps=("flat", "flat")))
    for o in parts:
        if o.name.startswith("mount"):
            o.data.materials.clear()
            o.data.materials.append(rub)
    legs = []
    for s in (-1, 1):
        zf, zb = zs(-.11), zs(.07)
        z0 = min(zf, zb) - .036
        legs.append(leg_round(f"lf{s}", (s * .115, -.11, z0 + .002), (s * .215, -.225, 0), .0155, .011, beech))
        legs.append(leg_round(f"lb{s}", (s * .115, .07, z0 + .002), (s * .215, .215, 0), .0155, .011, beech))
        legs.append(caster_glide(f"g{s}a", s * .215, -.225, rub, .011))
        legs.append(caster_glide(f"g{s}b", s * .215, .215, rub, .011))
    for g in legs:
        if g.name.startswith("g"):
            g.data.transform(Matrix.Translation((0, 0, -.004)))
    return [sh, join("legs", legs + parts)]


def splayed(x0, y0, x1, y1, ztop, z):
    t = z / ztop
    return (x1 + (x0 - x1) * t, y1 + (y0 - y1) * t, z)


def build_counter_stool(aid):
    fabm = primary_fab(aid, "linen", nstr=2.0, contrast=1.8)
    wd = wood("wood", "oak", "#b58a5c")
    zt = .605
    parts = [LB.prism("seatboard", rrect_pts(.42, .40, .08), zt, zt + .025, wd, r=.006, seg=2, grain=0)]
    pad = cushion("cushion_seat", (.39, .37, .04), (0, -.012, zt + .025 + .02), fabm, seed=3, r=.02, wr=.002, puff=(.003, .004, .008), piping=.004, cuts=2)
    L = {}
    for sx in (-1, 1):
        L[(sx, -1)] = ((sx * .16, -.145), (sx * .205, -.195))
        L[(sx, 1)] = ((sx * .16, .15), (sx * .205, .2))
        (a, b), (c, d) = L[(sx, -1)]
        parts.append(leg_round(f"lf{sx}", (a, b, zt), (c, d, 0), .019, .014, wd))
        bp = spline([(sx * .205, .2, 0), (sx * .16, .15, zt), (sx * .162, .17, .75), (sx * .165, .194, .862)], 10)
        parts.append(sweep(f"lb{sx}", bp, ell_loop(1, 1, 20), wd, up=(0, -1, 0), scale=[.014, .019, .016, .0135], caps=("flat", "round"), cap_len=.006))
    zr = .27
    pf = {k: splayed(*L[k][0], *L[k][1], zt, zr) for k in L}
    for a_, b_ in (((-1, -1), (1, -1)), ((-1, -1), (-1, 1)), ((1, -1), (1, 1)), ((-1, 1), (1, 1))):
        parts.append(sweep(f"fr{a_}{b_}", [pf[a_], pf[b_]], ell_loop(.012, .012, 14), wd, caps=("flat", "flat")))
    parts.append(bow_rail("back_rail", .178, .19, .835, .07, .02, .03, wd))
    return [pad, join("frame", parts)]


def build_bar_swivel(aid):
    lea = primary_fab(aid, "leather_brown", nstr=1.0, sheen=0, rough=.75, contrast=.8)
    st = steel()
    zc = .675
    base = LB.lathe("base", [(0, 0), (.225, 0), (.229, .004), (.226, .012), (.20, .018), (.06, .026), (.03, .032), (.03, .60), (.035, .61),
                             (.035, .64), (.085, .645), (.09, .655), (.085, zc), (0, zc)], st, segs=64, smooth="sharp", sharp=30)
    ring = sweep("ring", [(.19 * math.cos(a), .19 * math.sin(a), .30) for a in np.linspace(0, 2 * PI, 65)], ell_loop(.009, .009, 12), st, caps=(None, None))
    LB.merge_doubles(ring, 1e-5)
    spokes = [sweep(f"sp{k}", [(.03 * math.cos(a), .03 * math.sin(a), .30), (.188 * math.cos(a), .188 * math.sin(a), .30)], ell_loop(.007, .007, 10), st,
                    caps=("flat", "flat")) for k, a in enumerate(np.radians([-90, 30, 150]))]
    prof = [(0, zc), (.17, zc), (.20, zc + .01), (.215, zc + .04), (.21, zc + .065), (.18, zc + .08), (0, zc + .085)]
    seat = LB.lathe("seat", prof, lea, segs=72)
    path, scl = [], []
    for ph in np.linspace(-115, 115, 47):
        a = math.radians(ph)
        tt = abs(ph) / 115
        zt_ = .975 - .13 * tt ** 1.5
        zb_ = zc + .05
        path.append((.185 * math.sin(a), .185 * math.cos(a), (zt_ + zb_) / 2))
        scl.append((1 - .2 * tt, zt_ - zb_))
    back = sweep("back", path, rr_loop(.05, 1, .024, 5), lea, scale=scl, caps=("round", "round"), cap_len=.03)
    shell = join("seat", [seat, back])
    remesh(shell, .005, smooth=6, factor=.6)
    P = P_(shell)
    rr = np.hypot(P[:, 0], P[:, 1])
    groove(shell, np.abs(rr - .155) + np.where(P[:, 2] > zc + .06, 0, 1), .003, .004)
    wrinkle(shell, .0015, 9, seed=2)
    shell.data.shade_smooth()
    boxuv(shell, lea)
    return [shell, join("base", [base, ring] + spokes)]


def build_office(aid):
    fabm = primary_fab(aid, "waffle", nstr=1.4, sheen=.15, contrast=1.2, scale=.6)
    nyl = plain("nylon", "#1d1e20", .45)
    st = steel()
    pu = plain("armpad", "#222324", .75)
    parts = [LB.lathe("hub", [(0, .055), (.05, .055), (.065, .085), (.06, .145), (.035, .15), (0, .15)], nyl, segs=40, smooth="sharp")]
    casters = []
    for k in range(5):
        a = math.radians(90 + 72 * k)
        c, s_ = math.cos(a), math.sin(a)
        arm = [(.04 * c, .04 * s_, .115), (.17 * c, .17 * s_, .11), (.305 * c, .305 * s_, .088)]
        parts.append(sweep(f"arm{k}", arm, rr_loop(.05, .04, .012, 3), nyl, scale=[(1, 1), (.85, .85), (.72, .6)], caps=("flat", "round"), cap_len=.015, step=.02))
        hx, hy = .305 * c, .305 * s_
        casters.append(cylinder(f"stem{k}", (hx, hy, .075), .007, .03, seg=12))
        hood = LB.rbox(f"hood{k}", (.026, .05, .03), (0, 0, 0), nyl, r=.011, seg=3)
        hood.data.transform(Matrix.Translation((hx, hy, .052)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(PI / 2, 4, "Z"))
        casters.append(hood)
        for side in (-1, 1):
            wh = LB.lathe(f"wh{k}{side}", [(0, 0), (.022, 0), (.025, .003), (.025, .011), (.022, .014), (0, .014)], nyl, segs=24, smooth="sharp")
            wh.data.transform(Matrix.Translation((hx, hy, .025)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((side * .02 - (.014 if side < 0 else 0), 0, 0))
                              @ Matrix.Rotation(PI / 2, 4, "Y") @ Matrix.Translation((0, 0, 0)))
            casters.append(wh)
    for o in casters:
        if o.name.startswith("stem"):
            o.data.materials.append(st)
    gas = [LB.lathe("gas", [(0, .14), (.028, .14), (.028, .29), (.02, .3), (0, .3)], nyl, segs=32, smooth="sharp"),
           LB.lathe("piston", [(0, .29), (.0145, .29), (.0145, .405), (0, .405)], st, segs=24, smooth="sharp")]
    mech = [LB.rbox("mech", (.22, .25, .055), (0, .01, .43), nyl, r=.012, seg=3),
            LB.rbox("seatpan", (.48, .46, .014), (0, -.01, .462), nyl, r=.006, seg=2)]
    mech.append(sweep("lever", [(.11, -.05, .425), (.2, -.07, .42)], ell_loop(.005, .005, 8), nyl, caps=("flat", "round")))
    seat = LB.rbox("cushion_seat", (.49, .47, .07), (0, -.01, .505), fabm, r=.035, seg=4, subd=2, cuts=3, puff=(.004, .008, .012), wrinkle=.0015, seed=4)
    P = P_(seat)
    P[:, 2] -= .022 * np.clip((-.12 - P[:, 1]) / .13, 0, 1) ** 2
    P[:, 2] -= .008 * np.exp(-((P[:, 0]) ** 2 + (P[:, 1] + .02) ** 2) / .03) * (P[:, 2] > .5)
    LB.set_verts(seat, P)
    # mesh back on a frame
    nu, nv = 30, 40
    U, V = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    hw = .19 + .045 * np.sin(V * PI * .85)
    X = U * hw
    Z = .575 + V * .48
    Y = .215 + V * .09 - .028 * np.exp(-((V - .27) / .16) ** 2) - .035 * U ** 2
    G = np.stack((X, Y, Z), axis=-1)
    panel = LB.grid_obj("panel", G, uv=np.stack((X / .1, Z / .1), axis=-1))
    LB.thicken(panel, .004, 0, 0)
    panel = LB.finish(panel, fabm, smooth="smooth", uv=False)
    rim = np.concatenate([G[:, 0][::-1], G[0, :], G[:, -1], G[-1, ::-1]])
    rim = np.vstack((G[0, 0:1], G[1:, 0], G[-1, 1:], G[-2::-1, -1], G[0, -2:0:-1]))
    frame = sweep("frame", np.vstack((rim, rim[:1])), ell_loop(.012, .012, 12), nyl, caps=(None, None), smooth="smooth")
    LB.merge_doubles(frame, 1e-4)
    spine = sweep("spine", spline([(0, .1, .43), (0, .215, .44), (0, .255, .5), (0, .232, .59)], 8), ell_loop(.012, .03, 14), nyl, up=(1, 0, 0), caps=("flat", "round"))
    lumbar = LB.rbox("lumbar", (.30, .02, .065), (0, .186, .70), nyl, r=.009, seg=3)
    bend_plan(lumbar, .016, .15)
    armsl = []
    for s in (-1, 1):
        armsl.append(sweep(f"armpost{s}", spline([(s * .1, .02, .43), (s * .21, .02, .44), (s * .245, .035, .5), (s * .25, .05, .64)], 8), rr_loop(.035, .022, .009), nyl,
                           up=(0, -1, 0), caps=("flat", "flat")))
        armsl.append(LB.rbox(f"armpad{s}", (.075, .25, .028), (s * .25, .03, .655), pu, r=.012, seg=3))
    return [join("base", parts + casters + gas + mech), seat, join("back", [panel, frame, spine, lumbar]), join("arms", armsl)]


def build_kids(aid):
    pm = wood("primary", "plywood", col(aid), slot="primary", coat=.25, contrast=.45, nstr=.3)
    birch = wood("wood", "white_oak", "#d8bf98")
    zt = .275
    seat = LB.prism("seat", rrect_pts(.30, .29, .065), zt, zt + .024, pm, r=.007, seg=3, grain=0)
    legs = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            legs.append(leg_round(f"l{sx}{sy}", (sx * .11, sy * .1, zt), (sx * .135, sy * .125, 0), .0165, .0125, birch))
        legs.append(leg_round(f"p{sx}", (sx * .1, .152, .495), (sx * .1, .118, zt + .02), .0115, .0125, birch))
    back = LB.rbox("backrest", (.29, .022, .13), (0, 0, 0), pm, r=.009, seg=3, cuts=8, grain=0)
    slot = LB.prism("slot", rrect_pts(.10, .032, .016), -.05, .05, pm, r=0)
    slot.data.transform(Matrix.Translation((0, 0, .025)) @ Matrix.Rotation(PI / 2, 4, "X"))
    boolean(back, slot)
    bend_plan(back, .022, .145)
    back.data.transform(Matrix.Translation((0, .158, .49)))
    lean(back, (0, .158, .42), 7)
    LB.box_uv(back, LB.TILE.get("primary", .5), 0)
    return [join("seat", [seat, back]), join("legs", legs)]


# =========================================================================== export
BUILD = {
    "armchair-lounge-oak": build_lounge_oak, "armchair-wingback": build_wingback, "armchair-boucle-round": build_boucle_round,
    "armchair-recliner": build_recliner, "armchair-egg-swivel": build_egg_swivel, "armchair-rocking": build_rocking,
    "pouf-beanbag": build_beanbag, "pouf-round-knit": build_pouf_knit, "pouf-ottoman-tufted": build_ottoman,
    "chair-dining-upholstered": build_dining_upholstered, "chair-dining-wood": build_dining_wood, "chair-shell": build_shell,
    "stool-counter-65": build_counter_stool, "stool-bar-75": build_bar_swivel, "chair-office-task": build_office, "chair-kids": build_kids,
}


def ntris(o):
    lt = np.empty(len(o.data.polygons), int)
    o.data.polygons.foreach_get("loop_total", lt)
    return int((lt - 2).sum())


def budget(objs, target=52000):
    """Collapse-decimate the heavy meshes so the whole model stays under `target` triangles
    (Blender's decimator keeps shapes better than the optimizer's global simplify)."""
    tris = {o: ntris(o) for o in objs}
    total = sum(tris.values())
    if total <= target:
        return total
    big = {o: t for o, t in tris.items() if t > 2500}
    small = total - sum(big.values())
    r = max(.04, (target - small) / sum(big.values()))
    for o in big:
        d = o.modifiers.new("dec", "DECIMATE")
        d.ratio = r
        d.use_collapse_triangulate = True
        LB.apply_mods(o)
    return sum(ntris(o) for o in objs)


def ground(objs):
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    lo, hi = LB.bounds(meshes)
    shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in objs:
        o.data.transform(Matrix.Translation(shift))
        o.data.update()


def export(aid, objs, out):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects.new(aid, None)
    bpy.context.collection.objects.link(root)
    for o in objs:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = aid
    root["generator"] = "asset_factory/catalog_v2/armchairs/gen.py"
    for o in bpy.data.objects:
        o.select_set(o == root or o in objs)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92,
                              export_apply=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    out.mkdir(parents=True, exist_ok=True)
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(BUILD)
    for aid in only:
        LB.reset()
        SCANS.clear()
        LB.RNG = np.random.default_rng(sum(map(ord, aid)))
        objs = BUILD[aid](aid)
        # drop stray objects (helpers) that are not part of the export
        for o in list(bpy.data.objects):
            if o.type == "MESH" and o not in objs:
                bpy.data.objects.remove(o, do_unlink=True)
        for o in objs:
            o.data.update()
        print("TRIS", aid, budget(objs), flush=True)
        ground(objs)
        export(aid, objs, out / f"{aid}.glb")
        meta = {"textures": LB.used_textures(), "scans": list(SCANS), "nodes": [o.name for o in objs]}
        (out / f"{aid}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("GEN_DONE", aid, flush=True)


if __name__ == "__main__":
    main()

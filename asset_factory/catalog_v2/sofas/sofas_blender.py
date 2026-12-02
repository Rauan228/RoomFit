"""RoomFit catalog v2 - SOFAS (Диваны): procedural upholstered sofas with Poly Haven CC0 fabric scans.

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/sofas/sofas_blender.py -- <raw_dir> [--only id,id]

Normally run through build.py (fetch -> this -> optimise -> render -> spec). Writes
<raw_dir>/<id>.glb (unoptimised) + <raw_dir>/<id>.meta.json.

Authoring axes = Blender: X right, -Y FRONT (glTF +Z), Z up, metres. Pivot = bottom centre
of the bounding box. Reuses the helpers of asset_factory/landing_build_v2.py (materials with
"detail" albedo = scan / mean colour so baseColorFactor carries the colour, box UVs, pillows,
cloth sim) and adds:

* soft_box   - rounded box with an adaptive grid (equal-angle rounding bands), crown / bulge,
               lived-in sag, fabric creases weighted toward seams, welt piping that follows the
               deformation, button tufting with pleats;
* module()   - one sectional unit (seats, back / side backs, arms, back cushions, raked back
               frame) that is rotated and placed to build straight, corner (L), U and modular
               sofas;
* bend()     - curves a straight sofa around a vertical axis (curved boucle sofa).
"""
import sys, math, json
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, noise as mnoise

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "asset_factory"))
import landing_build_v2 as LB  # noqa: E402

LB.PH = ROOT / ".local" / "catalog-v2" / "sofas" / "polyhaven"
LB.FAB.update({"corduroy": ("ribbed_corduroy", .22), "suede": ("scuba_suede", .3), "melange": ("jersey_melange", .3),
               "caban": ("caban", .3), "brown_leather": ("brown_leather", .9), "white_leather": ("leather_white", .7)})
LB.WOOD.update({"ash": ("ash_veneer", 1.0)})
LB.WOOD_COLOR.update({"oak": "#b08655", "ash": "#c7ab86"})
RNG = np.random.default_rng(7)
META = {}


# =========================================================================== soft box
def _axis_coords(h, r, spacing, seg):
    f = max(h - r, 1e-4)
    n = max(1, int(round(2 * f / spacing)))
    flat = np.linspace(-f, f, n + 1)
    th = np.linspace(0, math.pi / 4, seg + 1)[1:]
    band = f + r * np.tan(th)
    return np.concatenate((-band[::-1], flat, band))


def _cube_grid(cx, cy, cz):
    """Quad grid on the surface of the box spanned by coordinate lists cx, cy, cz."""
    co = (cx, cy, cz)
    verts, faces, key = [], [], {}

    def vid(p):
        k = (round(p[0], 7), round(p[1], 7), round(p[2], 7))
        if k not in key:
            key[k] = len(verts)
            verts.append(p)
        return key[k]

    for a in range(3):
        b, c = [x for x in range(3) if x != a]
        for s in (0, -1):
            val = co[a][s]
            ids = np.empty((len(co[b]), len(co[c])), int)
            for i, vb in enumerate(co[b]):
                for j, vc in enumerate(co[c]):
                    p = [0.0, 0.0, 0.0]
                    p[a], p[b], p[c] = val, vb, vc
                    ids[i, j] = vid(tuple(p))
            for i in range(len(co[b]) - 1):
                for j in range(len(co[c]) - 1):
                    f = (ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1])
                    faces.append(f)
    return np.array(verts), faces


def fbm_np(P, freq, octaves=3, seed=0):
    return LB.fbm(P, freq, octaves, seed)


def tuft_field(P, N, H, face, lattice, depth, sigma=.016, pleat=.45):
    """Button tufting on one face (axis, sign). lattice = list of (b, c) points in the face's
    other two local axes. Returns displacement (along -N) and the button centres."""
    a, s = face
    b, c = [x for x in range(3) if x != a]
    m = (N[:, a] * s) > .35
    out = np.zeros(len(P))
    L = np.array(lattice, float)
    if not len(L) or not m.any():
        return out
    Q = P[m][:, [b, c]]
    d2 = ((Q[:, None, :] - L[None, :, :]) ** 2).sum(-1)
    dent = np.exp(-d2 / sigma ** 2).sum(1)
    # pleats: creases between diagonal neighbours (diamond pattern)
    segs = []
    for i in range(len(L)):
        for j in range(i + 1, len(L)):
            dv = L[j] - L[i]
            dist = np.hypot(*dv)
            if dist < 1e-6:
                continue
            if .05 < abs(dv[0]) and .05 < abs(dv[1]) and dist < LATTICE_MAXD[0]:
                segs.append((L[i], L[j]))
    crease = np.zeros(len(Q))
    for p0, p1 in segs:
        v = p1 - p0
        t = np.clip(((Q - p0) @ v) / (v @ v), 0, 1)
        dd = ((Q - (p0 + t[:, None] * v)) ** 2).sum(1)
        crease = np.maximum(crease, np.exp(-dd / (sigma * .45) ** 2) * (.35 + .65 * np.sin(math.pi * t) ** .5))
    # puff between buttons: field is 1 at buttons, falls to 0 between them
    w = np.clip(1 - N[m][:, a] * s, 0, 1)  # less on the rounded edges
    out[m] = depth * (np.clip(dent, 0, 1) + pleat * crease * (1 - np.clip(dent, 0, 1))) * (1 - w * .6)
    return out


LATTICE_MAXD = [.3]


def soft_box(name, size, center, mat, r=.04, spacing=.035, seg=4, puff=None, wrinkle=0.0, wfreq=7.0, seed=0, sag=None,
             piping=0.0, pipe_axes=((2, (-1, 1)),), extra=None, tufts=None, buttons_mat=None, grain=2, rot=None, sharp_seam=0.0):
    """Rounded box (soft furniture part) centred on `center`.
    puff: ((x-, x+), (y-, y+), (z-, z+)) bulge of each face in metres.
    sag: list of (x, y, depth, radius) dents on the top face (local coords).
    piping: welt radius; pipe_axes: [(axis, signs)] rings around the seams of those faces.
    extra: f(P, N, H) -> displacement (n, 3) added in local space (rakes, rolls, waves).
    tufts: [(face(axis, sign), lattice[(b, c)], depth)] diamond button tufting."""
    H = np.array(size, float) / 2
    r = min(r, H.min() * .98)
    sp = spacing if np.ndim(spacing) else (spacing, spacing, spacing)
    cx, cy, cz = (_axis_coords(H[i], r, sp[i], seg) for i in range(3))
    V, F = _cube_grid(cx, cy, cz)
    Fc = H - r
    q = np.clip(V, -Fc, Fc)
    d = V - q
    n = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    P = q + r * n

    def deform(P, N):
        u = np.clip(P / H, -1, 1)
        D = np.zeros_like(P)
        if puff is not None:
            for a in range(3):
                for k, sgn in enumerate((-1, 1)):
                    amt = puff[a][k]
                    if not amt:
                        continue
                    msk = u[:, a] * sgn > 0
                    w = np.ones(len(P))
                    for b in range(3):
                        if b != a:
                            w *= np.clip(1 - np.abs(u[:, b]) ** 2.4, 0, 1)
                    D[msk, a] += sgn * amt * w[msk] * np.abs(u[msk, a]) ** 3
        if sag:
            for (sx, sy, sd, sr) in sag:
                f = np.exp(-((P[:, 0] - sx) ** 2 + (P[:, 1] - sy) ** 2) / sr ** 2) * np.clip(u[:, 2], 0, 1) ** 2
                D[:, 2] -= sd * f
        if extra is not None:
            D += extra(P, N, H)
        if wrinkle:
            edge = 1 - np.prod(np.clip(1 - np.abs(u) ** 5, 0, 1), axis=1)
            amp = wrinkle * (.35 + .65 * edge)
            D += N * (amp * fbm_np(P, wfreq, 3, seed))[:, None]
        return D

    D = deform(P, n)
    btn = []
    if tufts:
        for face, lattice, depth in tufts:
            t = tuft_field(P, n, H, face, lattice, depth)
            D -= n * t[:, None]
            a, s = face
            b, c = [x for x in range(3) if x != a]
            for (pb, pc) in lattice:
                p = np.zeros(3)
                p[a], p[b], p[c] = s * H[a], pb, pc
                btn.append((p, a, s, depth))
    PD = P + D
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in PD], [], [tuple(int(x) for x in f) for f in F])
    me.update()
    o = LB.new_obj(name, me)
    me.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    parts = [o]
    if piping:
        k = 1 - math.sqrt(.5)
        for a, signs in pipe_axes:
            b, c = [x for x in range(3) if x != a]
            for sgn in signs:
                ring = LB.rrect(2 * (H[b] - r * k), 2 * (H[c] - r * k), r * (1 - k) + 1e-4, 6)
                R = np.zeros((len(ring), 3))
                R[:, a] = sgn * (H[a] - r * k)
                R[:, b] = [x for x, _ in ring]
                R[:, c] = [y for _, y in ring]
                qq = np.clip(R, -Fc, Fc)
                nn = (R - qq) / np.maximum(np.linalg.norm(R - qq, axis=1, keepdims=True), 1e-9)
                Rd = R + deform(R, nn) + nn * piping * .25
                parts.append(LB.tube(f"{name}_pipe{a}{sgn}", [tuple(p) for p in Rd], piping, mat, segs=6, closed=True))
    if btn:
        for i, (p, a, s, depth) in enumerate(btn):
            nn = np.zeros(3)
            nn[a] = s
            pp = p + deform(p[None], nn[None])[0] - nn * depth * .92
            bt = LB.lathe(f"{name}_btn{i}", [(0, 0), (.0095, 0), (.0085, .004), (.005, .0065), (0, .007)], buttons_mat or mat, segs=10,
                          smooth="smooth")
            q_ = Vector(nn).to_track_quat("Z", "Y")
            bt.data.transform(Matrix.Translation(Vector(pp)) @ q_.to_matrix().to_4x4())
            parts.append(bt)
    o = LB.join(name, parts) if len(parts) > 1 else o
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    LB.box_uv(o, LB.TILE.get(mat.name, .3), grain)
    M = Matrix.Translation(Vector(center))
    if rot is not None:
        M = M @ rot
    me.transform(M)
    me.update()
    me.shade_smooth()
    return o


# =========================================================================== small helpers
def rotz(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def rotx(deg):
    return Matrix.Rotation(math.radians(deg), 4, "X")


def roty(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Y")


def xform(objs, M):
    for o in objs:
        o.data.transform(M)
        o.data.update()
    return objs


def metal(name, color, rough=.35):
    return LB.plain(name, color, rough, metal=1.0)


def powder(name, color="#1d1d1e", rough=.55):
    return LB.plain(name, color, rough)


# =========================================================================== legs
def legs_at(kind, pts, h, mat, mat2=None, outward=None):
    """pts = [(x, y)] floor positions (Blender XY). Returns list of objects."""
    out = []
    for i, (x, y) in enumerate(pts):
        nm = f"leg{i}"
        if kind == "taper":            # mid-century splayed tapered round leg
            sx, sy = (np.sign(x) if x else 0), (np.sign(y) if y else 0)
            out.append(LB.leg(nm, (x - sx * .035, y - sy * .03, h), (x, y, 0), .019, .011, mat, segs=20))
        elif kind == "block":          # short square tapered wood block
            out.append(LB.rbox(nm, (.05, .05, h), (x, y, h / 2), mat, r=.006, taper=(1.15, 1.15), grain=2))
        elif kind == "cone":           # wood cone with brass ferrule
            out.append(LB.lathe(nm, [(0, 0), (.0105, 0), (.0115, .028), (.0105, .03), (.0135, .031), (.022, h - .004), (.021, h), (0, h)],
                                mat, (x, y, 0), segs=24, smooth="sharp", sharp=40))
            out.append(LB.lathe(nm + "f", [(0, 0), (.0118, 0), (.0122, .002), (.0128, .03), (0, .03)], mat2, (x, y, 0), segs=24,
                                smooth="sharp", sharp=40))
        elif kind == "bun":            # turned bun foot
            prof = [(0, 0), (.026, 0), (.031, .004)]
            for t in np.linspace(0, 1, 9)[1:]:
                prof.append((.036 + .012 * math.sin(math.pi * t), .006 + t * (h - .02)))
            prof += [(.03, h - .012), (.028, h - .004), (.03, h), (0, h)]
            out.append(LB.lathe(nm, prof, mat, (x, y, 0), segs=28, smooth="sharp", sharp=50))
        elif kind == "pin":            # slim metal pin leg with glide
            out.append(LB.lathe(nm, [(0, 0), (.012, 0), (.013, .006), (.0095, .008), (.0095, h - .01), (.024, h - .006), (.024, h), (0, h)],
                                mat, (x, y, 0), segs=18, smooth="sharp", sharp=40))
    return out


def sled(x, y0, y1, h, mat, r=.008):
    """Bent metal sled runner (square-ish tube look, round section) under one side."""
    rc = .025
    pts = []
    corners = [(y0, h + .002), (y0, r), (y1, r), (y1, h + .002)]
    pts.append((x, corners[0][0], corners[0][1]))
    for (ya, za), (yb, zb), (yc, zc) in ((corners[0], corners[1], corners[2]), (corners[1], corners[2], corners[3])):
        da = np.array((ya - yb, za - zb)); da /= np.linalg.norm(da)
        dc = np.array((yc - yb, zc - zb)); dc /= np.linalg.norm(dc)
        for t in np.linspace(0, 1, 6):
            # quadratic bezier fillet
            p0 = np.array((yb, zb)) + da * rc
            p2 = np.array((yb, zb)) + dc * rc
            p1 = np.array((yb, zb))
            p = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2
            pts.append((x, p[0], p[1]))
    pts.append((x, corners[3][0], corners[3][1]))
    return LB.tube("sled", pts, r, mat, segs=10, caps=True, smooth="smooth")


# =========================================================================== sofa module
class Style:
    def __init__(self, **kw):
        self.fab = None
        self.leg_kind, self.leg_h, self.leg_mat, self.leg_mat2 = "block", .08, None, None
        self.plinth_mat = None          # plinth instead of legs
        self.plinth_inset = .045
        self.base_top, self.seat_t, self.seat_r = .30, .15, .045
        self.seat_puff, self.seat_wr, self.seat_pipe = ((.003, .003), (.008, .003), (0, .016)), .0025, .0042
        self.back_d, self.back_top, self.back_r, self.rake = .2, .66, .06, 12.0
        self.bc = dict(n=None, t=.2, top=.86, r=.06, puff=((.004, .004), (.026, .006), (0, .014)), wr=.0035, pipe=0.0, lean=12.0, buttons=0)
        self.arm_w, self.arm_h, self.arm_r, self.arm_kind = .2, .62, .07, "round"
        self.arm_pipe = 0.0
        self.base_r = .03
        self.gap = 0.0                  # gap between modules (modular sofas)
        self.spacing = .035
        self.tuft = None                # chesterfield: dict(depth, dx, dz)
        self.seat_bench = False
        self.sag = .006
        self.__dict__.update(kw)


def raked(z0, lean_deg, ysgn=-1):
    """Extra-deform: front (ysgn side) verts above z0 move back by tan(lean) * (z - z0)."""
    t = math.tan(math.radians(lean_deg))

    def f(P, N, H, cz=0.0):
        D = np.zeros_like(P)
        zw = P[:, 2] + cz
        w = np.clip((ysgn * P[:, 1]) / H[1] * .5 + .5, 0, 1) ** 1.5    # 1 at the front face, 0 at the back
        D[:, 1] = -ysgn * t * np.clip(zw - z0, 0, None) * w
        return D
    return f


def back_unit(S, name, x0, x1, y1, seed, n_cush, cush_ranges=None, tuft=False, with_cush=True):
    """Back frame along +Y edge y1 (front face toward -Y), spanning x0..x1, plus back cushions.
    Returns (frame_parts, cushion_parts)."""
    fab = S.fab
    zb = S.leg_h if S.plinth_mat is None else S.leg_h
    zt = S.back_top
    cz = (zb + zt) / 2
    seat_top = S.base_top + S.seat_t
    rk = raked(seat_top - .04, S.rake if with_cush else S.rake * .9)
    ex = lambda P, N, H: rk(P, N, H, cz)
    tufts = None
    if tuft and S.tuft:
        dx, dz, depth = S.tuft["dx"], S.tuft["dz"], S.tuft["depth"]
        L = []
        rows = S.tuft.get("rows", 3)
        hz = (zt - zb) / 2
        ncol = int((x1 - x0 - .12) / dx)
        for j in range(rows):
            z = seat_top + .06 + j * dz - cz
            if z > hz - .035:
                break
            off = (j % 2) * dx / 2
            xs = np.arange(-ncol / 2, ncol / 2 + 1e-6) * dx + off
            for xx in xs:
                if abs(xx) < (x1 - x0) / 2 - .07:
                    L.append((xx, z))
        tufts = [((1, -1), L, depth)]
        LATTICE_MAXD[0] = math.hypot(dx / 2, dz) * 1.05
    frame = [soft_box(f"{name}_frame", (x1 - x0, S.back_d, zt - zb), ((x0 + x1) / 2, y1 - S.back_d / 2, cz), fab, r=S.back_r,
                      spacing=(S.spacing * (.6 if tufts else 1), S.spacing, S.spacing * (.6 if tufts else 1)),
                      puff=((0, 0), (.008, .004), (0, .01)), wrinkle=.0012, seed=seed, extra=ex, tufts=tufts, buttons_mat=fab)]
    cush = []
    if with_cush and n_cush:
        bc = S.bc
        t = bc["t"]
        lean = bc["lean"]
        z0 = seat_top - .025
        bh = bc["top"] - z0
        ranges = cush_ranges or [(x0 + (x1 - x0) * i / n_cush, x0 + (x1 - x0) * (i + 1) / n_cush) for i in range(n_cush)]
        y_back = y1 - S.back_d + .004   # front face of the frame at z0
        for i, (a, b) in enumerate(ranges):
            w = b - a - .006
            # built upright with its back-bottom edge at the origin, then leaned back around it
            M = Matrix.Translation(Vector(((a + b) / 2, y_back, z0))) @ rotx(-lean) @ Matrix.Translation(Vector((0, -t / 2, bh / 2)))
            btn = None
            if bc.get("buttons"):
                nb = bc["buttons"]
                btn = [((1, -1), [((k - (nb - 1) / 2) * w / nb, .03) for k in range(nb)], .018)]
                LATTICE_MAXD[0] = 0
            c = soft_box(f"{name}_bc{i}", (w, t, bh), (0, 0, 0), fab, r=bc["r"], spacing=(.016, S.spacing, .016) if btn else S.spacing, puff=bc["puff"], wrinkle=bc["wr"],
                         wfreq=5, seed=seed + 20 + i, piping=bc.get("pipe", 0), pipe_axes=((1, (-1, 1)),), tufts=btn)
            c.data.transform(M)
            cush.append(c)
    return frame, cush


def module(S, name, w, d, back=("back",), arms=(), seats=1, back_cush=True, legs=None, seed=0, seat_ranges=None, bc_n=None):
    """One sectional unit in local coords: x in [-w/2, w/2], y in [-d/2, d/2], front = -Y.
    back: subset of {"back", "left", "right"}; arms: subset of {"left", "right"}.
    Returns dict(frame=[...], seats=[...], backs=[...], legs=[...])."""
    fab = S.fab
    g = S.gap / 2
    X0, X1, Y0, Y1 = -w / 2 + g, w / 2 - g, -d / 2 + g, d / 2 - g
    aw, bd = S.arm_w, S.back_d
    zb = S.leg_h
    xl = X0 + (aw if "left" in arms else bd if "left" in back else 0)
    xr = X1 - (aw if "right" in arms else bd if "right" in back else 0)
    yf = Y0
    yb = Y1 - (bd if "back" in back else 0)
    seat_top = S.base_top + S.seat_t
    frame, seat_objs, back_objs = [], [], []
    # deck under the cushions
    ovl = .03 if ("left" in arms or "left" in back) else 0
    ovr = .03 if ("right" in arms or "right" in back) else 0
    frame.append(soft_box(f"{name}_deck", (xr - xl + ovl + ovr, yb - yf + .02, S.base_top - zb - .005),
                          ((xl - ovl + xr + ovr) / 2, (yf + .01 + yb + .03) / 2, (zb + .005 + S.base_top) / 2), fab, r=S.base_r, spacing=S.spacing * 1.3,
                          puff=((0, 0), (.006, 0), (0, 0)), wrinkle=.001, seed=seed))
    # arms
    for side in ("left", "right"):
        if side not in arms:
            continue
        sx = -1 if side == "left" else 1
        xc = (X0 + aw / 2) if side == "left" else (X1 - aw / 2)
        ah = S.arm_h - zb
        ex = None
        tufts = None
        if S.arm_kind == "roll":
            z0 = ah * .55

            def ex(P, N, H, sx=sx, z0=z0):
                D = np.zeros_like(P)
                t = np.clip((P[:, 2] + H[2] - z0) / (2 * H[2] - z0), 0, 1)
                D[:, 0] = sx * .06 * t ** 2
                return D
            if S.tuft:
                dz = S.tuft["dz"]
                L = []
                for j in range(2):
                    zz = seat_top + .07 + j * dz - (zb + S.arm_h) / 2
                    for k, yy in enumerate(np.arange(-d / 2 + .14 + (j % 2) * S.tuft["dx"] / 2, d / 2 - S.back_d - .04, S.tuft["dx"])):
                        L.append((yy, zz))
                tufts = [((0, -sx), L, S.tuft["depth"])]
        elif S.arm_kind == "slope":
            def ex(P, N, H):
                D = np.zeros_like(P)
                top = np.clip(P[:, 2] / H[2], 0, 1) ** 2
                D[:, 2] = -.03 * top * np.clip(-P[:, 1] / H[1], 0, 1)
                return D
        pipe = S.arm_pipe
        if tufts:
            LATTICE_MAXD[0] = math.hypot(S.tuft["dx"] / 2, S.tuft["dz"]) * 1.05
        frame.append(soft_box(f"{name}_arm_{side}", (aw, Y1 - Y0 - .006, ah), (xc, (Y0 + Y1 - .006) / 2, zb + ah / 2), fab, r=S.arm_r,
                              spacing=(S.spacing * (.65 if tufts else 1), S.spacing * (.55 if tufts else 1), S.spacing * (.55 if tufts else 1)),
                              puff=((.006, .006), (.004, .002), (0, .01)), wrinkle=.0014, seed=seed + 3 + sx, piping=pipe,
                              pipe_axes=((1, (-1,)),), extra=ex, tufts=tufts))
    # backs (+ side backs, built as a back and rotated about Z)
    n_seats = seats
    if "back" in back:
        bx0 = X0 + (aw * .5 if "left" in arms else 0)
        bx1 = X1 - (aw * .5 if "right" in arms else 0)
        cr = None
        if "left" in back or "right" in back:
            # corner: back cushions only in front of the open seat width
            cx0 = xl if "left" in back else xl
            cx1 = xr
            cr = [(cx0 + (cx1 - cx0) * i / (bc_n or 1), cx0 + (cx1 - cx0) * (i + 1) / (bc_n or 1)) for i in range(bc_n or 1)]
        else:
            cr = [(xl + (xr - xl) * i / (bc_n or n_seats), xl + (xr - xl) * (i + 1) / (bc_n or n_seats)) for i in range(bc_n or n_seats)]
        f_, c_ = back_unit(S, f"{name}_back", bx0, bx1, Y1, seed + 7, len(cr), cr, tuft=True, with_cush=back_cush)
        frame += f_
        back_objs += c_
    for side in ("left", "right"):
        if side not in back:
            continue
        # side back along the x = X0 (left) or X1 (right) edge, from the front to the back frame
        L0, L1 = Y0, (yb + bd * .5 if "back" in back else Y1)
        span = L1 - L0
        cut = (S.bc["t"] * .8 + bd * .5) if "back" in back else 0
        rng = [(-span / 2, span / 2 - cut)] if side == "left" else [(-span / 2 + cut, span / 2)]
        f_, c_ = back_unit(S, f"{name}_side_{side}", -span / 2, span / 2, 0, seed + 11, 1, rng, with_cush=back_cush)
        # back_unit builds along +Y edge y1 = 0, frame occupying y in [-bd, 0]
        if side == "left":
            M = Matrix.Translation(Vector((X0, (L0 + L1) / 2, 0))) @ rotz(90)
        else:
            M = Matrix.Translation(Vector((X1, (L0 + L1) / 2, 0))) @ rotz(-90)
        if side == "left":
            # rotz(90): local +Y -> -X ; we want the frame at x in [X0, X0 + bd]: local y in [-bd, 0] -> x in [0, bd]
            pass
        xform(f_ + c_, M)
        if "back" in back and side == "left":
            pass
        frame += f_
        back_objs += c_
    # seat cushions
    if seat_ranges is None:
        seat_ranges = [(xl + (xr - xl) * i / seats, xl + (xr - xl) * (i + 1) / seats) for i in range(seats)]
    for i, (a, b) in enumerate(seat_ranges):
        sw = b - a - .005
        sd = yb - yf + .012
        cxs, cys = (a + b) / 2, yf - .012 + sd / 2
        sag = [(0, -sd * .12, S.sag, min(sw, sd) * .32)] if S.sag else None
        seat_objs.append(soft_box(f"{name}_seat{i}", (sw, sd, S.seat_t), (cxs, cys, S.base_top + S.seat_t / 2 + .001), fab, r=S.seat_r,
                                  spacing=S.spacing, puff=S.seat_puff, wrinkle=S.seat_wr, wfreq=6, seed=seed + 30 + i, sag=sag,
                                  piping=S.seat_pipe, pipe_axes=((2, (-1, 1)),)))
    # legs
    lg = []
    if S.plinth_mat is not None:
        pi = S.plinth_inset
        lg.append(soft_box(f"{name}_plinth", (X1 - X0 - 2 * pi, Y1 - Y0 - 2 * pi, S.leg_h + .01), (0, 0, (S.leg_h + .01) / 2), S.plinth_mat,
                           r=.008, seg=2, spacing=.2))
    elif S.leg_kind == "sled":
        pass
    else:
        ins = .06
        want = legs if legs is not None else ("fl", "fr", "bl", "br")
        pos = {"fl": (X0 + ins, Y0 + ins), "fr": (X1 - ins, Y0 + ins), "bl": (X0 + ins, Y1 - ins), "br": (X1 - ins, Y1 - ins)}
        lg += legs_at(S.leg_kind, [pos[k] for k in want], S.leg_h + .004, S.leg_mat, S.leg_mat2)
    return dict(frame=frame, seats=seat_objs, backs=back_objs, legs=lg)


def place(mod, M):
    for k in mod:
        xform(mod[k], M)
    return mod


def merge_mods(mods):
    out = dict(frame=[], seats=[], backs=[], legs=[])
    for m in mods:
        for k in out:
            out[k] += m[k]
    return out


def pillow_at(name, mat, x, y, z, size=.46, yaw=0.0, tilt=-18, t=.15, seed=0, M=None):
    p = LB.pillow(name, size, size, t, mat, (x, y, z), (math.radians(tilt), yaw * .25, yaw), seed=seed)
    if M is not None:
        xform([p], M)
    return p


def throw_on(parts, x, y_mid, z_top, mat, tw=.55, tl=1.0, along="y", seed=0, pin_w=.035):
    """Knit throw draped by cloth simulation over the parts (landing_build_v2 recipe)."""
    nu, nv = 22, 38
    u = np.linspace(-tw / 2, tw / 2, nu)
    v = np.linspace(-tl / 2, tl / 2, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    if along == "x":
        G = np.stack((x + V, y_mid + U, z_top + RNG.normal(0, .002, U.shape)), axis=-1)
    else:
        G = np.stack((x + U, y_mid + V, z_top + RNG.normal(0, .002, U.shape)), axis=-1)
    th = LB.grid_obj("throw", G, uv=np.stack((U / .27, V / .27), axis=-1))
    th.data.materials.append(mat)
    pin = (np.abs(V) < pin_w).reshape(-1)
    LB.cloth_sim(th, parts, frames=60, pin=pin, mass=.4, tension=8, bending=.3, dist=.005, friction=15)
    LB.thicken(th, .008, 1)
    return th


def bend(objs, R0):
    """Curve the sofa around a vertical axis in front of it (ends come forward)."""
    for o in objs:
        P = LB.verts_np(o)
        phi = P[:, 0] / R0
        rho = R0 + P[:, 1]
        Q = P.copy()
        Q[:, 0] = rho * np.sin(phi)
        Q[:, 1] = -R0 + rho * np.cos(phi)
        LB.set_verts(o, Q)


def assemble(asset_id, m, extra=()):
    """Join module parts into named nodes: frame, legs, cushion_seat_i, cushion_back_i, extras."""
    roots = []
    if m["frame"]:
        roots.append(LB.join("frame", m["frame"]))
    for i, o in enumerate(m["seats"]):
        o.name = f"cushion_seat_{i + 1}"
        roots.append(o)
    for i, o in enumerate(m["backs"]):
        o.name = f"cushion_back_{i + 1}"
        roots.append(o)
    if m["legs"]:
        roots.append(LB.join("legs" if m["legs"][0].name.find("plinth") < 0 else "plinth", m["legs"]))
    roots += [o for o in extra if o is not None]
    for o in roots:
        o.data.name = o.name
    return roots


# =========================================================================== materials
def fab(kind, color, nstr=1.0, sheen=.25, scale=1.0, contrast=1.0, rough=1.0, size=512, name="primary"):
    m = LB.fabric(name, kind, color, slot="primary" if name == "primary" else name, nstr=nstr, sheen=sheen, scale=scale,
                  contrast=contrast, rough=rough, size=size)
    return m


def leather(kind, color, rough=.85, nstr=.8, coat=.15, scale=1.0, size=512, name="primary"):
    tid, tile = LB.FAB[kind]
    m = LB.pbr(name, tid, color, rough=rough, nstr=nstr, size=size, slot="primary" if name == "primary" else name, coat=coat,
               coat_rough=.35, contrast=1.0)
    LB.TILE[m.name] = tile * scale
    return m


def var(*rows):
    return [{"id": i, "name": n, "color": c, "roughness": r} for i, n, c, r in rows]


# =========================================================================== models
def base_style(**kw):
    return Style(**kw)


def straight(S, asset_id, w, d, seats, arms=("left", "right"), bc_n=None, seed=0, seat_ranges=None):
    return module(S, asset_id, w, d, back=("back",), arms=arms, seats=seats, seed=seed, bc_n=bc_n, seat_ranges=seat_ranges)


def std_pillows(S, w, d, mats, xs, seed=0, size=.46, y_off=0.0):
    yb = d / 2 - S.back_d - S.bc["t"] - .02 + y_off
    z = S.base_top + S.seat_t + size * .37
    out = []
    for k, (x, m, yaw) in enumerate(zip(xs, mats, (.22, -.25, .15, -.2))):
        out.append(pillow_at(f"pillow_{k + 1}", m, x, yb, z, size, yaw, seed=seed + k))
    return out


def m_2seat():
    w, d = 1.72, .9
    F = fab("linen", "#c9bca2", nstr=1.6, scale=1.0, contrast=1.9)
    S = Style(fab=F, leg_kind="block", leg_h=.085, leg_mat=LB.wood("legs", "walnut", "#4a3426", size=256),
              base_top=.30, seat_t=.16, arm_w=.19, arm_h=.61, arm_r=.085, arm_kind="round", back_top=.64,
              bc=dict(t=.2, top=.83, r=.07, puff=((.004, .004), (.03, .008), (0, .016)), wr=.004, lean=13))
    m = straight(S, "s", w, d, 2, seed=2)
    pa = fab("boucle", "#e9e1d3", nstr=1.2, sheen=.3, size=256, name="pillow_boucle")
    pb = fab("velvet", "#8c5a3c", nstr=.8, sheen=.5, size=256, name="pillow_velvet")
    pil = std_pillows(S, w, d, [pa, pb], [-w / 2 + S.arm_w + .27, w / 2 - S.arm_w - .27], seed=3)
    META.update(name="Диван двухместный, классический", tags=["двухместный", "прямой", "лён", "на ножках"], style="modern",
                description_ru="Компактный двухместный диван с мягкими округлыми подлокотниками, съёмными подушками и деревянными ножками. Обивка — фактурный лён.",
                inspiration="Classic two-seater with rounded arms, loose seat and back cushions, short wooden block legs",
                clearance_mm=600,
                variants=var(("original", "Овсяный лён", F["orig"], .92), ("sand", "Песочный", "#bda882", .92), ("graphite", "Графит", "#55585c", .9),
                             ("sage", "Шалфей", "#8d9a85", .92), ("terracotta", "Терракота", "#a5654a", .92), ("navy", "Тёмно-синий", "#3a4a63", .9)))
    return assemble("sofa-2-seat-classic", m, pil)


def m_3seat_slim():
    w, d = 2.14, .92
    F = fab("melange", "#b8b4ad", nstr=1.1, scale=1.3, contrast=.55, sheen=.2)
    blk = powder("metal_black", "#1e1e1f", .5)
    S = Style(fab=F, leg_kind="sled", leg_h=.15, leg_mat=blk, base_top=.33, seat_t=.14, seat_r=.035, arm_w=.1, arm_h=.6, arm_r=.035,
              arm_kind="slim", back_top=.62, back_d=.17, back_r=.045, base_r=.02, seat_pipe=0.0,
              seat_puff=((.002, .002), (.006, .002), (0, .012)),
              bc=dict(t=.18, top=.82, r=.05, puff=((.003, .003), (.02, .005), (0, .012)), wr=.003, lean=12))
    m = straight(S, "s", w, d, 3, seed=5)
    for sx in (-1, 1):
        m["legs"].append(sled(sx * (w / 2 - .14), -d / 2 + .07, d / 2 - .07, S.leg_h, blk))
    pa = fab("knit", "#2f3a3c", nstr=1.1, size=256, name="pillow_knit")
    pb = fab("linen", "#d9cdb4", nstr=1.2, size=256, name="pillow_linen")
    pil = std_pillows(S, w, d, [pa, pb], [-w / 2 + .38, w / 2 - .38], seed=6, size=.45)
    META.update(name="Диван трёхместный, тонкие подлокотники", tags=["трёхместный", "прямой", "минимализм", "металлические полозья"], style="minimal",
                description_ru="Трёхместный диван с тонкими подлокотниками на металлических полозьях. Три сиденья и три спинки, обивка — меланжевая рогожка.",
                inspiration="Contemporary three-seater with slim arms on bent metal sled legs",
                clearance_mm=600,
                variants=var(("original", "Светло-серый меланж", F["orig"], .9), ("charcoal", "Антрацит", "#45474b", .88),
                             ("ivory", "Молочный", "#ddd6c9", .9), ("ocean", "Морская волна", "#3f6670", .88), ("mustard", "Горчичный", "#b89040", .9)))
    return assemble("sofa-3-seat-slim", m, pil)


def m_3seat_track():
    w, d = 2.3, .98
    F = fab("suede", "#3c4a5f", nstr=1.3, scale=.8, contrast=1.4, sheen=.4, rough=.95)
    S = Style(fab=F, plinth_mat=powder("plinth", "#1b1a19", .6), leg_h=.035, plinth_inset=.035, base_top=.29, seat_t=.18, seat_r=.04,
              arm_w=.25, arm_h=.6, arm_r=.035, arm_kind="track", arm_pipe=.0045, back_top=.6, back_d=.22, back_r=.04,
              seat_puff=((.003, .003), (.008, .003), (0, .014)),
              bc=dict(t=.22, top=.8, r=.045, puff=((.003, .003), (.022, .006), (0, .012)), wr=.003, lean=11, pipe=.0042))
    m = straight(S, "s", w, d, 3, seed=8)
    pa = fab("velvet", "#c69a5a", nstr=.8, sheen=.5, size=256, name="pillow_velvet")
    pb = fab("herringbone", "#d8d0c2", nstr=1.4, size=256, name="pillow_wool", scale=1.2)
    pil = std_pillows(S, w, d, [pa, pb], [-w / 2 + .45, w / 2 - .45], seed=9, size=.47)
    yb = d / 2 - S.back_d - S.bc["t"] - .08
    pil.append(pillow_at("pillow_3", pa, w / 2 - .86, yb, S.base_top + S.seat_t + .15, .4, .12, seed=19))
    META.update(name="Диван трёхместный, широкие подлокотники", tags=["трёхместный", "прямой", "широкие подлокотники", "на цоколе"], style="contemporary",
                description_ru="Глубокий трёхместный диван с широкими прямыми подлокотниками-полками, кантом по швам и утопленным цоколем. Обивка — микровелюр.",
                inspiration="Deep three-seater with wide square track arms, welted seams and a recessed plinth base",
                clearance_mm=650,
                variants=var(("original", "Тёмно-синий", F["orig"], .9), ("greige", "Грейж", "#a39a8c", .9), ("olive", "Оливковый", "#666a4a", .9),
                             ("graphite", "Графит", "#4b4d51", .88), ("cream", "Кремовый", "#d8cfbe", .9), ("cognac", "Коньячный", "#8a5a36", .9)))
    return assemble("sofa-3-seat-track", m, pil)


def m_loveseat():
    w, d = 1.42, .84
    F = fab("corduroy", "#a8613f", nstr=2.2, scale=2.0, contrast=1.5, sheen=.45)
    S = Style(fab=F, leg_kind="cone", leg_h=.15, leg_mat=LB.wood("legs", "walnut", "#4a3426", size=256),
              leg_mat2=metal("brass", "#c9a15a", .3), base_top=.31, seat_t=.14, seat_r=.05, arm_w=.13, arm_h=.6, arm_r=.06,
              arm_kind="round", back_top=.6, back_d=.17, sag=.008,
              bc=dict(t=.17, top=.8, r=.06, puff=((.004, .004), (.028, .006), (0, .014)), wr=.004, lean=13))
    m = straight(S, "s", w, d, 1, bc_n=2, seed=11)
    pa = fab("boucle", "#efe8dc", nstr=1.2, sheen=.3, size=256, name="pillow_boucle")
    pil = std_pillows(S, w, d, [pa], [w / 2 - S.arm_w - .24], seed=12, size=.42)
    META.update(name="Диванчик компактный (лавсит)", tags=["двухместный", "компактный", "вельвет", "на ножках"], style="retro",
                description_ru="Небольшой двухместный диванчик с цельной подушкой сиденья, на конических ножках с латунными наконечниками. Обивка — вельвет в рубчик.",
                inspiration="Compact loveseat with a bench seat cushion and cone legs with metal ferrules",
                clearance_mm=550,
                variants=var(("original", "Терракотовый вельвет", F["orig"], .88), ("rust", "Ржавчина", "#8c4a2c", .88), ("moss", "Мох", "#6b7046", .88),
                             ("caramel", "Карамель", "#b98a52", .88), ("stone", "Камень", "#9c958a", .9)))
    return assemble("sofa-loveseat-compact", m, pil)


def m_sofabed():
    w, d = 2.24, .98
    F = fab("velvet", "#5a5c60", nstr=1.0, scale=.9, contrast=1.4, sheen=.6)
    plinth = powder("plinth", "#1b1a19", .6)
    S = Style(fab=F, plinth_mat=plinth, leg_h=.03, plinth_inset=.03, base_top=.25, seat_t=.2, seat_r=.03, arm_w=.2, arm_h=.64, arm_r=.04,
              arm_kind="track", back_top=.62, back_d=.24, back_r=.05, seat_pipe=.004, sag=.004,
              seat_puff=((.0, .0), (.006, .002), (0, .01)),
              bc=dict(t=.22, top=.89, r=.08, puff=((.006, .006), (.035, .012), (0, .02)), wr=.0045, lean=10))
    xl, xr = -w / 2 + S.arm_w, w / 2 - S.arm_w
    # eurobook seat: one wide slab split lengthwise (the sliding front part + the fixed rear part)
    m = module(S, "s", w, d, back=("back",), arms=("left", "right"), seats=1, seed=14, bc_n=3)
    seat = m["seats"].pop()
    bpy.data.objects.remove(seat, do_unlink=True)
    yf, yb = -d / 2, d / 2 - S.back_d
    split = yf + (yb - yf) * .58
    sw = xr - xl - .004
    for i, (a, b) in enumerate(((yf - .012, split - .003), (split + .003, yb))):
        sd = b - a
        m["seats"].append(soft_box(f"seat{i}", (sw, sd, S.seat_t), (0, (a + b) / 2, S.base_top + S.seat_t / 2 + .001), F, r=S.seat_r,
                                   spacing=S.spacing, puff=((0, 0), (.006 if i == 0 else .002, .002), (0, .008)), wrinkle=.002, seed=40 + i,
                                   piping=.004, pipe_axes=((2, (1,)),)))
    # front panel of the sliding base with a reveal line above the plinth
    m["frame"].append(soft_box("front_panel", (sw, .03, S.base_top - S.leg_h - .015), (0, yf + .004, (S.leg_h + .012 + S.base_top) / 2 - .002), F,
                               r=.012, spacing=.04, puff=((0, 0), (.003, 0), (0, 0)), wrinkle=.0008, seed=46))
    pa = fab("knit", "#c7b79b", nstr=1.1, size=256, name="pillow_knit")
    pb = fab("velvet", "#b2774a", nstr=.8, sheen=.5, size=256, name="pillow_velvet")
    pil = std_pillows(S, w, d, [pa, pb], [xl + .3, xr - .3], seed=15, size=.44, y_off=-.02)
    META.update(name="Диван-кровать «еврокнижка»", tags=["диван-кровать", "еврокнижка", "раскладной", "велюр", "на цоколе"], style="contemporary",
                description_ru="Прямой диван-кровать с механизмом «еврокнижка»: выкатное сиденье с видимым швом, три большие подушки спинки, прямые подлокотники, цоколь. Спальное место ≈ 190×140 см.",
                inspiration="Straight eurobook-mechanism sofa bed: sliding seat with a visible split line, large back pillows, box arms, plinth",
                type_proposed="sofa-bed", clearance_mm=1100,
                variants=var(("original", "Графитовый велюр", F["orig"], .85), ("beige", "Бежевый", "#b9a78e", .88), ("mocha", "Мокко", "#6f5848", .86),
                             ("emerald", "Изумрудный", "#2f5446", .85), ("light_grey", "Светло-серый", "#a8a7a3", .88), ("blue", "Синий", "#344863", .85)))
    return assemble("sofa-bed-eurobook", m, pil)


def corner_l(side):
    """L-shaped corner sofa with a chaise (оттоманка) on `side` ("left" = -X as seen from the front)."""
    W, D, dm = 2.72, 1.66, .95
    F = fab("herringbone", "#c2ae93", nstr=1.6, scale=2.2, contrast=1.6)
    S = Style(fab=F, leg_kind="block", leg_h=.07, leg_mat=LB.wood("legs", "oak", "#8a6440", size=256), base_top=.29, seat_t=.17, arm_w=.17,
              arm_h=.6, arm_r=.07, arm_kind="round", back_top=.66,
              bc=dict(t=.2, top=.85, r=.065, puff=((.004, .004), (.028, .008), (0, .016)), wr=.0035, lean=13))
    cw = .92
    sgn = -1 if side == "left" else 1
    main_w = W - cw
    # main 2-seat run, arm on the far side only
    main = module(S, "main", main_w, dm, back=("back",), arms=(("right",) if side == "left" else ("left",)), seats=2, seed=20,
                  legs=("fr", "br") if side == "left" else ("fl", "bl"))
    place(main, Matrix.Translation(Vector((-sgn * cw / 2, D / 2 - dm / 2, 0))))
    ch = module(S, "chaise", cw, D, back=("back",), arms=((side,)), seats=1, seed=24, bc_n=1)
    place(ch, Matrix.Translation(Vector((sgn * (W / 2 - cw / 2), 0, 0))))
    m = merge_mods([main, ch])
    pa = fab("boucle", "#ece3d4", nstr=1.2, sheen=.3, size=256, name="pillow_boucle")
    pb = fab("velvet", "#9a5530", nstr=.8, sheen=.5, size=256, name="pillow_rust")
    yb = D / 2 - S.back_d - S.bc["t"] - .02
    z = S.base_top + S.seat_t + .17
    far = -sgn * (W / 2 - S.arm_w - .3)
    pil = [pillow_at("pillow_1", pa, far, yb, z, .46, .2 * sgn, seed=21), pillow_at("pillow_2", pb, sgn * (W / 2 - cw / 2), yb, z, .46, -.25 * sgn, seed=22)]
    knit = fab("knit", "#a7754c", nstr=1.2, name="throw")
    arm = [o for o in m["frame"] if "arm" in o.name]
    th = throw_on(m["frame"] + m["seats"], -sgn * (W / 2 - S.arm_w / 2 - .02), D / 2 - dm / 2 - .08, S.arm_h + .035, knit, tw=.5,
                  tl=.95, along="x", seed=4, pin_w=.03)
    side_ru = "левый" if side == "left" else "правый"
    META.update(name=f"Диван угловой {side_ru} с оттоманкой", tags=["угловой", side_ru + " угол", "оттоманка", "г-образный", "ёлочка"],
                style="scandinavian",
                description_ru=f"Г-образный угловой диван с оттоманкой ({side_ru} угол — если смотреть на диван спереди). Мягкие съёмные подушки, деревянные ножки, обивка — шерстяная ёлочка.",
                inspiration="L-shaped sectional with a chaise lounge end, rounded arms, loose cushions, short wooden legs",
                clearance_mm=600, corner_side=side,
                variants=var(("original", "Песочная ёлочка", F["orig"], .92), ("oat", "Овсяный", "#d3c7b0", .92), ("graphite", "Графит", "#55585c", .9),
                             ("forest", "Лесной зелёный", "#4c5d4c", .9), ("blue_grey", "Серо-голубой", "#7a8a96", .9), ("walnut", "Тёплый орех", "#8b6c50", .92)))
    return assemble(f"sofa-corner-{side}", m, pil + [th])


def m_u():
    """U-shaped modular sofa (П-образный): 2 corners + 2 middle seats along the back, a wing with an arm on each side."""
    F = fab("jersey", "#d5cfc3", nstr=1.4, scale=1.4, contrast=1.2, sheen=.25)
    S = Style(fab=F, plinth_mat=powder("plinth", "#2a2724", .6), leg_h=.04, plinth_inset=.05, base_top=.27, seat_t=.17, seat_r=.06,
              arm_w=.2, arm_h=.56, arm_r=.09, arm_kind="round", back_top=.6, back_d=.22, back_r=.08, gap=.008, sag=.007,
              seat_puff=((.006, .006), (.012, .006), (0, .022)), seat_pipe=0.0,
              bc=dict(t=.22, top=.8, r=.09, puff=((.008, .008), (.035, .01), (0, .02)), wr=.0045, lean=12))
    c, s, wl = 1.0, .85, .85
    W = 2 * c + 2 * s
    D = c + wl + S.arm_w
    mods = []
    yback = D / 2 - c / 2
    m1 = module(S, "cl", c, c, back=("back", "left"), seats=1, seed=30)
    place(m1, Matrix.Translation(Vector((-W / 2 + c / 2, yback, 0))))
    m2 = module(S, "cr", c, c, back=("back", "right"), seats=1, seed=31)
    place(m2, Matrix.Translation(Vector((W / 2 - c / 2, yback, 0))))
    mods += [m1, m2]
    for k in range(2):
        mm = module(S, f"mid{k}", s, c, back=("back",), seats=1, seed=32 + k)
        place(mm, Matrix.Translation(Vector((-W / 2 + c + s / 2 + k * s, yback, 0))))
        mods.append(mm)
    wd = wl + S.arm_w
    yw = D / 2 - c - wd / 2
    mw = module(S, "wl", wd, c, back=("back",), arms=("left",), seats=1, seed=36,
                seat_ranges=[(-wd / 2 + S.arm_w, wd / 2)])
    place(mw, Matrix.Translation(Vector((-W / 2 + c / 2, yw, 0))) @ rotz(90))
    mw2 = module(S, "wr", wd, c, back=("back",), arms=("right",), seats=1, seed=37,
                 seat_ranges=[(-wd / 2, wd / 2 - S.arm_w)])
    place(mw2, Matrix.Translation(Vector((W / 2 - c / 2, yw, 0))) @ rotz(-90))
    mods += [mw, mw2]
    m = merge_mods(mods)
    pa = fab("velvet", "#7d8a6a", nstr=.8, sheen=.5, size=256, name="pillow_sage")
    pb = fab("linen", "#b98d62", nstr=1.2, size=256, name="pillow_linen")
    pc = fab("boucle", "#f0e9de", nstr=1.2, sheen=.3, size=256, name="pillow_boucle")
    yb = D / 2 - S.back_d - S.bc["t"] - .03
    z = S.base_top + S.seat_t + .17
    pil = [pillow_at("pillow_1", pa, -W / 2 + c * .55, yb - .05, z, .5, .5, seed=31),
           pillow_at("pillow_2", pc, -.25, yb, z, .46, .1, seed=32),
           pillow_at("pillow_3", pb, .3, yb, z, .46, -.15, seed=33),
           pillow_at("pillow_4", pa, W / 2 - c * .55, yb - .05, z, .5, -.5, seed=34)]
    META.update(name="Диван П-образный модульный", tags=["п-образный", "модульный", "большой", "на цоколе", "трикотаж"], style="contemporary",
                description_ru="Большой П-образный модульный диван: два угловых модуля, два прямых и две боковые секции с подлокотниками. Глубокие мягкие подушки, низкий цоколь.",
                inspiration="Large U-shaped modular lounge sofa: corner, middle and armed end modules with deep pillowy cushions on a recessed plinth",
                clearance_mm=700,
                variants=var(("original", "Светлый грейж", F["orig"], .92), ("ivory", "Слоновая кость", "#e6e0d3", .92), ("taupe", "Тауп", "#8f8073", .9),
                             ("charcoal", "Угольный", "#3f4042", .88), ("clay", "Глина", "#a87a5f", .9), ("sage", "Шалфей", "#8d9a85", .9)))
    return assemble("sofa-u-modular", m, pil)


def m_modular_chaise():
    """Modular set: corner (left) + 2 armless seats + chaise (right), plus a wing seat with arm on the left."""
    F = fab("linen", "#7f8b93", nstr=1.4, scale=1.7, contrast=1.25)
    S = Style(fab=F, leg_kind="pin", leg_h=.09, leg_mat=powder("metal_black", "#1e1e1f", .45), base_top=.3, seat_t=.15, seat_r=.035,
              arm_w=.16, arm_h=.56, arm_r=.04, arm_kind="slim", back_top=.58, back_d=.18, back_r=.04, gap=.008,
              seat_puff=((.002, .002), (.006, .002), (0, .012)), seat_pipe=.004,
              bc=dict(t=.18, top=.76, r=.045, puff=((.003, .003), (.02, .005), (0, .012)), wr=.003, lean=11, pipe=.004))
    c, s, chw, chd, wl = .95, .8, .85, 1.6, .8
    W = c + 2 * s + chw
    yb_edge = chd / 2
    mods = []
    m1 = module(S, "c", c, c, back=("back", "left"), seats=1, seed=50)
    place(m1, Matrix.Translation(Vector((-W / 2 + c / 2, yb_edge - c / 2, 0))))
    mods.append(m1)
    for k in range(2):
        mm = module(S, f"s{k}", s, c, back=("back",), seats=1, seed=51 + k)
        place(mm, Matrix.Translation(Vector((-W / 2 + c + s / 2 + k * s, yb_edge - c / 2, 0))))
        mods.append(mm)
    ch = module(S, "ch", chw, chd, back=("back",), arms=("right",), seats=1, seed=54)
    place(ch, Matrix.Translation(Vector((W / 2 - chw / 2, 0, 0))))
    mods.append(ch)
    wd = wl + S.arm_w
    mw = module(S, "w", wd, c, back=("back",), arms=("left",), seats=1, seed=55, seat_ranges=[(-wd / 2 + S.arm_w, wd / 2)])
    place(mw, Matrix.Translation(Vector((-W / 2 + c / 2, yb_edge - c - wd / 2, 0))) @ rotz(90))
    mods.append(mw)
    m = merge_mods(mods)
    pa = fab("velvet", "#c9a35f", nstr=.8, sheen=.5, size=256, name="pillow_ochre")
    pb = fab("knit", "#e3dccd", nstr=1.1, size=256, name="pillow_knit")
    yb = yb_edge - S.back_d - S.bc["t"] - .03
    z = S.base_top + S.seat_t + .17
    pil = [pillow_at("pillow_1", pb, -W / 2 + c * .5, yb - .05, z, .46, .5, seed=51),
           pillow_at("pillow_2", pa, -W / 2 + c + s * .5, yb, z, .44, .05, seed=52),
           pillow_at("pillow_3", pb, W / 2 - chw / 2, yb, z, .46, -.2, seed=53)]
    D = chd
    META.update(name="Диван модульный с углом и оттоманкой", tags=["модульный", "угловой", "оттоманка", "лён", "без подлокотников"], style="minimal",
                description_ru="Модульный набор: угловой модуль, два прямых модуля без подлокотников, оттоманка и боковая секция. Модули с видимыми стыками на тонких металлических ножках.",
                inspiration="Modular sectional set: corner unit, armless seat units, chaise unit and an armed end unit on slim metal legs",
                clearance_mm=650,
                variants=var(("original", "Серо-голубой лён", F["orig"], .92), ("natural", "Натуральный лён", "#c4b59c", .92), ("anthracite", "Антрацит", "#3d3f43", .9),
                             ("terracotta", "Терракота", "#a5654a", .92), ("white", "Белый", "#e5e1d8", .92), ("olive", "Олива", "#6e7050", .9)))
    return assemble("sofa-modular-chaise", m, pil)


def m_chesterfield():
    w, d = 2.16, .92
    F = leather("brown_leather", "#6b3b22", rough=.75, nstr=.9, coat=.25, scale=.6)
    S = Style(fab=F, leg_kind="bun", leg_h=.07, leg_mat=LB.wood("legs", "walnut", "#3a281c", size=256, coat=.4),
              base_top=.31, seat_t=.14, seat_r=.04, arm_w=.24, arm_h=.73, arm_r=.1, arm_kind="roll", back_top=.77, back_d=.26, back_r=.075,
              rake=7.0, seat_pipe=.0045, seat_wr=.0018, sag=.004, spacing=.03,
              seat_puff=((.003, .003), (.006, .002), (0, .012)),
              tuft=dict(dx=.15, dz=.095, depth=.024, rows=3))
    m = module(S, "s", w, d, back=("back",), arms=("left", "right"), seats=3, back_cush=False, seed=60)
    META.update(name="Диван «честерфилд», кожа", tags=["классический", "каретная стяжка", "кожа", "трёхместный"], style="classic",
                description_ru="Классический трёхместный диван с каретной стяжкой на спинке и подлокотниках одной высоты, скруглёнными подлокотниками-валиками и точёными ножками. Обивка — кожа.",
                inspiration="Generic chesterfield archetype: deep-buttoned back and rolled arms of equal height, loose seat cushions, bun feet",
                clearance_mm=600,
                variants=var(("original", "Коньячная кожа", F["orig"], .7), ("oxblood", "Бордо", "#5a1f1c", .65), ("black", "Чёрная", "#262321", .6),
                             ("tan", "Светло-коричневая", "#9a6a40", .7), ("bottle", "Бутылочный зелёный", "#2c4a3a", .65), ("ivory", "Слоновая кость", "#d9cfbd", .7)))
    return assemble("sofa-chesterfield", m, [])


def m_midcentury():
    w, d = 2.0, .86
    F = fab("caban", "#b8893a", nstr=1.8, scale=.7, contrast=1.7, sheen=.25)
    S = Style(fab=F, leg_kind="taper", leg_h=.2, leg_mat=LB.wood("legs", "walnut", "#4a3426", size=256, coat=.2),
              base_top=.33, seat_t=.12, seat_r=.03, arm_w=.1, arm_h=.6, arm_r=.035, arm_kind="slope", back_top=.66, back_d=.15, back_r=.04,
              base_r=.02, seat_pipe=.0042, seat_puff=((.002, .002), (.005, .002), (0, .01)), sag=.005,
              bc=dict(t=.15, top=.84, r=.045, puff=((.003, .003), (.02, .005), (0, .01)), wr=.0028, lean=14, pipe=.004, buttons=2))
    m = straight(S, "s", w, d, 1, bc_n=2, seed=70)
    pa = fab("velvet", "#2f4f4a", nstr=.8, sheen=.5, size=256, name="pillow_teal")
    pil = std_pillows(S, w, d, [pa], [-w / 2 + .38], seed=71, size=.42)
    META.update(name="Диван в стиле mid-century", tags=["середина века", "ретро", "на ножках", "трёхместный"], style="mid-century",
                description_ru="Лёгкий диван в стиле середины XX века: тонкие подлокотники, цельная подушка сиденья, две спинки с пуговицами, высокие наклонные ножки из ореха.",
                inspiration="Mid-century modern sofa: slim tight arms, bench seat, two buttoned back cushions, tall splayed tapered wooden legs",
                clearance_mm=600,
                variants=var(("original", "Горчичный", F["orig"], .9), ("teal", "Бирюзовый", "#2f5a5a", .88), ("rust", "Ржавый оранжевый", "#a4532c", .9),
                             ("grey", "Серый твид", "#7d7b78", .9), ("olive", "Оливковый", "#6b6a3e", .9), ("navy", "Тёмно-синий", "#2f3b55", .88)))
    return assemble("sofa-mid-century", m, pil)


def m_curved():
    """Curved boucle sofa: a straight build bent around an axis in front of it; back wave lowers into the arms."""
    L, d = 2.5, .92
    R0 = 1.75
    F = fab("boucle", "#e8dfd0", nstr=1.4, scale=1.0, contrast=1.0, sheen=.3)
    S = Style(fab=F, plinth_mat=powder("plinth", "#cfc6b6", .7), leg_h=.03, plinth_inset=.07, base_top=.28, seat_t=.16, seat_r=.07,
              arm_w=.0, back_top=.74, back_d=.26, back_r=.12, rake=9.0, seat_pipe=0.0, spacing=.04, sag=.0,
              seat_puff=((.01, .01), (.02, .004), (0, .02)), seat_wr=.002)
    seat_top = S.base_top + S.seat_t
    m = module(S, "s", L, d, back=("back",), arms=(), seats=1, back_cush=False, seed=80)
    # replace the back with a continuous wall that wraps forward into rounded arms (wave in height)
    for o in [o for o in m["frame"] if "back" in o.name]:
        m["frame"].remove(o)
        bpy.data.objects.remove(o, do_unlink=True)
    zb = S.leg_h
    zt = S.back_top
    cz = (zb + zt) / 2
    rk = raked(seat_top - .04, 9)

    def wave(P, N, H):
        D = rk(P, N, H, cz)
        x = np.clip(np.abs(P[:, 0]) / H[0], 0, 1)
        drop = .2 * np.clip((x - .55) / .45, 0, 1) ** 1.6
        hz = (P[:, 2] + H[2]) / (2 * H[2])
        D[:, 2] -= drop * hz ** 1.5 * (2 * H[2])
        return D
    back = soft_box("back_wall", (L, S.back_d, zt - zb), (0, d / 2 - S.back_d / 2, cz), F, r=.12, spacing=.035, puff=((.01, .01), (.01, .006), (0, .012)),
                    wrinkle=.0015, seed=81, extra=wave)
    m["frame"].append(back)
    # rounded arm ends: wall returns along the sides (low)
    for sx in (-1, 1):
        a = soft_box(f"arm{sx}", (.22, d - .04, .5), (sx * (L / 2 - .11), .0, zb + .25), F, r=.1, spacing=.035, puff=((.01, .01), (.005, .005), (0, .015)),
                     wrinkle=.0015, seed=82 + sx)
        m["frame"].append(a)
    # seat between the arms
    for o in m["seats"]:
        bpy.data.objects.remove(o, do_unlink=True)
    m["seats"] = [soft_box("seat", (L - .4, d - S.back_d + .012, S.seat_t), (0, -d / 2 + (d - S.back_d) / 2 - .006, S.base_top + S.seat_t / 2), F, r=.07,
                           spacing=.035, puff=S.seat_puff, wrinkle=.002, wfreq=5, seed=84,
                           sag=[(-.45, -.1, .006, .25), (.45, -.1, .006, .25)])]
    deck = [o for o in m["frame"] if "deck" in o.name][0]
    m["frame"].remove(deck)
    bpy.data.objects.remove(deck, do_unlink=True)
    m["frame"].append(soft_box("deck", (L - .3, d - .05, S.base_top - zb), (0, .0, (zb + S.base_top) / 2), F, r=.05, spacing=.05,
                               puff=((0, 0), (.01, 0), (0, 0)), wrinkle=.001, seed=85))
    pa = fab("velvet", "#b77b4f", nstr=.8, sheen=.5, size=256, name="pillow_velvet")
    pil = [pillow_at("pillow_1", pa, -.55, d / 2 - S.back_d - .12, seat_top + .19, .42, .25, seed=86, t=.14)]
    m["legs"] = [o for o in m["legs"]]
    allo = m["frame"] + m["seats"] + m["legs"] + pil
    bend(allo, R0)
    META.update(name="Диван полукруглый, букле", tags=["полукруглый", "изогнутый", "букле", "дизайнерский"], style="contemporary",
                description_ru="Изогнутый диван из букле: цельная спинка плавно переходит в округлые подлокотники, одна длинная подушка сиденья, скрытый цоколь.",
                inspiration="Curved crescent sofa in boucle: continuous rounded back flowing into the arms, one long seat cushion, hidden plinth",
                clearance_mm=700,
                variants=var(("original", "Молочное букле", F["orig"], .95), ("oat", "Овсяное", "#cdbfa5", .95), ("cloud_grey", "Облачно-серое", "#b7b4ad", .95),
                             ("caramel", "Карамель", "#b08356", .95), ("chocolate", "Шоколад", "#5a4234", .93)))
    return assemble("sofa-curved-boucle", m, pil)


def m_daybed():
    """Daybed / chaise longue (кушетка): long upholstered seat on tapered legs, raked headrest at -X, half back, bolster."""
    L, d = 1.86, .78
    F = fab("velvet", "#7c8c74", nstr=1.0, scale=.9, contrast=1.3, sheen=.6)
    wd = LB.wood("frame_wood", "oak", "#8a6440", size=256, coat=.15)
    S = Style(fab=F, leg_kind="taper", leg_h=.16, leg_mat=wd, base_top=.3, seat_t=.12, seat_r=.035, base_r=.02, seat_pipe=.004,
              seat_puff=((.002, .002), (.004, .004), (0, .012)), sag=.0, spacing=.035)
    m = module(S, "s", L, d, back=(), arms=(), seats=1, back_cush=False, seed=90)
    # wooden apron around the deck
    zb = S.leg_h
    for o in [o for o in m["frame"] if "deck" in o.name]:
        m["frame"].remove(o)
        bpy.data.objects.remove(o, do_unlink=True)
    m["frame"].append(soft_box("deck", (L - .02, d - .02, S.base_top - zb - .03), (0, 0, (zb + .03 + S.base_top) / 2), F, r=.02, spacing=.05,
                               puff=((0, 0), (.004, .004), (0, 0)), wrinkle=.0008, seed=91))
    apron = [LB.rbox("apron", (L, d, .045), (0, 0, zb + .0225), wd, r=.006, grain=0)]
    m["legs"] += apron
    seat_top = S.base_top + S.seat_t
    # raked headrest at -X: a soft slab leaning outward
    hr_h = .5
    head = soft_box("headrest", (.13, d - .02, hr_h), (0, 0, 0), F, r=.05, spacing=.03, puff=((.004, .016), (.004, .004), (0, .01)),
                    wrinkle=.0018, seed=92, piping=.0042, pipe_axes=((0, (1,)),))
    head.data.transform(Matrix.Translation(Vector((-L / 2 + .085, 0, seat_top - .08))) @ roty(-22) @ Matrix.Translation(Vector((0, 0, hr_h / 2))))
    m["frame"].append(head)
    # low half back along the rear edge from the head end
    hb = soft_box("half_back", (.85, .11, .26), (-L / 2 + .5, d / 2 - .06, seat_top + .1), F, r=.045, spacing=.03,
                  puff=((0, 0), (.012, .004), (0, .008)), wrinkle=.0015, seed=93,
                  extra=lambda P, N, H: np.stack((np.zeros(len(P)), np.zeros(len(P)), -np.clip((P[:, 0] / H[0] + .2) / 1.2, 0, 1) ** 2 * .16 * ((P[:, 2] + H[2]) / (2 * H[2]))), 1))
    m["frame"].append(hb)
    # bolster (lathe, pleated ends)
    prof = [(0, -.32)]
    for t in np.linspace(0, 1, 6):
        prof.append((.03 + .065 * math.sin(t * math.pi / 2), -.32 + .02 * t))
    prof += [(.095, .3)]
    for t in np.linspace(1, 0, 6):
        prof.append((.03 + .065 * math.sin(t * math.pi / 2), .32 - .02 * (1 - t) + .02 * 0))
    prof.append((0, .32))
    pa = fab("linen", "#d7cbb3", nstr=1.2, size=256, name="bolster_linen")
    bol = LB.lathe("bolster", prof, pa, segs=40, smooth="smooth")
    bol.data.transform(Matrix.Translation(Vector((-L / 2 + .27, .02, seat_top + .085))) @ rotx(90))
    pb = fab("boucle", "#efe8dc", nstr=1.2, sheen=.3, size=256, name="pillow_boucle")
    pil = [bol, pillow_at("pillow_1", pb, -L / 2 + .55, d / 2 - .2, seat_top + .2, .44, .3, seed=94, t=.14)]
    META.update(name="Кушетка (дейбед)", tags=["кушетка", "софа", "оттоманка", "бархат", "на ножках"], style="neoclassic",
                description_ru="Кушетка с наклонным изголовьем, низкой полуспинкой и валиком. Бархатная обивка, деревянная царга и наклонные ножки.",
                inspiration="Daybed / chaise longue with a raked head end, a low half back, a round bolster, wooden apron and splayed legs",
                type_proposed="daybed", clearance_mm=600,
                variants=var(("original", "Шалфейный бархат", F["orig"], .85), ("dusty_pink", "Пыльная роза", "#b88a86", .85), ("ink", "Чернильный", "#2c3550", .82),
                             ("champagne", "Шампань", "#cdb994", .85), ("bordeaux", "Бордо", "#5e2430", .82)))
    return assemble("sofa-daybed", m, pil)


MODELS = {
    "sofa-2-seat-classic": m_2seat,
    "sofa-3-seat-slim": m_3seat_slim,
    "sofa-3-seat-track": m_3seat_track,
    "sofa-loveseat-compact": m_loveseat,
    "sofa-bed-eurobook": m_sofabed,
    "sofa-corner-left": lambda: corner_l("left"),
    "sofa-corner-right": lambda: corner_l("right"),
    "sofa-u-modular": m_u,
    "sofa-modular-chaise": m_modular_chaise,
    "sofa-chesterfield": m_chesterfield,
    "sofa-mid-century": m_midcentury,
    "sofa-curved-boucle": m_curved,
    "sofa-daybed": m_daybed,
}


# =========================================================================== export
def ground(roots):
    lo, hi = LB.bounds(roots)
    shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    xform(roots, Matrix.Translation(shift))
    return LB.bounds(roots)


def export(asset_id, roots, out):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/sofas/sofas_blender.py"
    for o in [root] + roots:
        o.select_set(True)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92,
                              export_apply=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(MODELS)
    for asset_id in only:
        LB.reset()
        META.clear()
        LB.TILE.clear()
        roots = MODELS[asset_id]()
        # drop anything not part of the model (helpers)
        keep = set(roots)
        for o in list(bpy.data.objects):
            if o.type == "MESH" and o not in keep:
                bpy.data.objects.remove(o, do_unlink=True)
        lo, hi = ground(roots)
        meta = dict(META)
        meta["textures"] = LB.used_textures()
        meta["raw_dims_mm"] = [round((hi[i] - lo[i]) * 1000) for i in range(3)]
        meta["nodes"] = [o.name for o in roots]
        export(asset_id, roots, out / f"{asset_id}.glb")
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("SOFA_BUILT", asset_id, meta["raw_dims_mm"], flush=True)


if __name__ == "__main__":
    main()

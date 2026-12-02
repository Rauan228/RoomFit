"""RoomFit catalog v2 - BEDS category (Blender side).

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/beds/blender_beds.py -- <raw_dir> [--only id,id]

Writes <raw_dir>/<id>.glb (unoptimised) + <id>.meta.json. Driven by build.py.
Reuses the helpers of asset_factory/landing_build_v2.py (imported as a module: Poly Haven
CC0 scan materials, rounded boxes, pillows, cloth simulation).

Authoring axes (Blender): X = right, -Y = FRONT (glTF +Z), Z = up, metres. Ordinary beds
have the headboard at +Y (back, against the wall) and the foot toward the front. Bunk,
loft and crib are authored with their long axis along Y and the access side (ladder /
long side) at +X, then rotated -90 deg about Z so that side faces the front.
"""
import sys, math, json
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
sys.path.insert(0, str(FACTORY))
import landing_build_v2 as LB  # noqa: E402

LP = LB.LP
rbox, prism, pillow, leg, tube, join, finish = LB.rbox, LB.prism, LB.pillow, LB.leg, LB.tube, LB.join, LB.finish
RNG = np.random.default_rng(7)
META = {}


# =========================================================================== materials
def wood_primary(kind="oak", color=None):
    return LB.wood("primary", kind, color, slot="primary", size=1024)


def fab_primary(kind, color, **kw):
    return LB.fabric("primary", kind, color, slot="primary", size=1024, **kw)


def sheet_mat(color="#f2efe9", name="sheet"):
    return LB.fabric(name, "jersey", color, nstr=.9, sheen=.15)


def metal(name="metal", color="#2a2a2b", rough=.38):
    return LB.plain(name, color, rough, metal=1.0)


def brass():
    return LB.plain("brass", "#b08a4e", .3, metal=1.0)


WOOD_VARIANTS = [("whitewash", "Беленый", "#e6ded2", .6), ("walnut", "Орех", "#6a4a34", .55),
                 ("black", "Чёрный", "#2b2826", .5), ("honey", "Медовый", "#b57f45", .55), ("white", "Белый", "#f1eee8", .5)]
FAB_VARIANTS = [("sand", "Песочный", "#c9b696", .95), ("graphite", "Графит", "#55585c", .92), ("sage", "Шалфей", "#8d9a80", .93),
                ("terracotta", "Терракота", "#a2593a", .92), ("navy", "Тёмно-синий", "#2f3a4f", .9)]


def variants(orig, pool, name="Оригинальный", rough=.85, skip=()):
    out = [{"id": "original", "name": name, "color": orig, "roughness": rough}]
    for vid, vn, c, r in pool:
        if vid not in skip and len(out) < 6:
            out.append({"id": vid, "name": vn, "color": c, "roughness": r})
    return out


# =========================================================================== geometry helpers
def flip_if(o, want_axis, want_sign):
    """Make an open grid face `want_sign` along `want_axis` (by mean normal)."""
    me = o.data
    n = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("normal", n)
    if np.sign(n.reshape(-1, 3)[:, want_axis].mean()) != want_sign:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.to_mesh(me)
        bm.free()
        me.update()


def tufted_panel(name, w, h, t, mat, nx, ny, loc, depth=.022, res=.016, margin=.11, buttons_mat=None, seed=0):
    """Capitonne (diamond buttoned) soft panel in the XZ plane, bulging toward -Y from y = 0.
    Open shell: its border lies on y = 0 (put a board behind it). Returns [panel, buttons]."""
    nu, nv = int(w / res) + 1, int(h / res) + 1
    u = np.linspace(-w / 2, w / 2, nu)
    v = np.linspace(-h / 2, h / 2, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    e = np.minimum(w / 2 - np.abs(U), h / 2 - np.abs(V)) / t
    prof = np.sqrt(np.clip(1 - (1 - np.clip(e, 0, 1)) ** 2, 0, 1))
    sx = (w - 2 * margin) / max(1, nx - 1)
    sy = (h - 2 * margin) / max(1, ny - 1)
    pts = []
    for j in range(ny):
        z = -h / 2 + margin + j * sy
        xs = [-w / 2 + margin + i * sx for i in range(nx)] if j % 2 == 0 else [-w / 2 + margin + (i + .5) * sx for i in range(nx - 1)]
        pts += [(x, z, j) for x in xs]
    dim = np.zeros_like(U)
    for x, z, _ in pts:
        dim = np.maximum(dim, np.exp(-np.sqrt((U - x) ** 2 + (V - z) ** 2) / .028))
    cre = np.zeros_like(U)
    P = np.array([(x, z) for x, z, _ in pts])
    for a in range(len(P)):
        for b in range(len(P)):
            d = P[b] - P[a]
            if not (abs(abs(d[0]) - sx / 2) < 1e-6 and abs(d[1] - sy) < 1e-6):
                continue
            L2 = d @ d
            tt = np.clip(((U - P[a][0]) * d[0] + (V - P[a][1]) * d[1]) / L2, 0, 1)
            ds = np.hypot(U - P[a][0] - tt * d[0], V - P[a][1] - tt * d[1])
            cre = np.maximum(cre, np.exp(-(ds / .007) ** 2) * np.sin(tt * math.pi) ** .5)
    Q = np.stack((U, V, np.zeros_like(U)), axis=-1).reshape(-1, 3)
    puff = LB.fbm(Q, 6.0, 2, seed).reshape(U.shape) * .002
    Y = -(t * prof) + (depth * dim + depth * .55 * cre + puff) * prof
    G = np.stack((U, Y, V), axis=-1)
    tile = LB.TILE.get(mat.name, .3)
    o = LB.grid_obj(name, G, uv=np.stack((U / tile, V / tile), axis=-1))
    flip_if(o, 1, -1)
    finish(o, mat, loc=loc, smooth="smooth", uv=False)
    out = [o]
    if buttons_mat is not None:
        bl = []
        for k, (x, z, _) in enumerate(pts):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=.011)
            bmesh.ops.scale(bm, vec=(1, .55, 1), verts=bm.verts)
            b = LB.bm_obj(f"{name}_btn{k}", bm)
            yb = -(t * 1.0) + depth + .002
            finish(b, buttons_mat, loc=(loc[0] + x, loc[1] + yb, loc[2] + z), smooth="smooth", uv=False)
            bl.append(b)
        out.append(join(f"{name}_buttons", bl))
    return out


def channels(prefix, w, z0, z1, y, mat, n, t=.08, vertical=True, board=True, seed=0):
    """Channel-quilted panel (vertical or horizontal flutes) whose back is at y."""
    parts = []
    if board:
        parts.append(rbox(f"{prefix}_board", (w, .05, z1 - z0), (0, y + .025, (z0 + z1) / 2), mat, r=.02, seg=3, subd=1))
    if vertical:
        cw = w / n
        for i in range(n):
            cx = -w / 2 + cw * (i + .5)
            parts.append(rbox(f"{prefix}_ch{i}", (cw - .004, t, z1 - z0 - .02), (cx, y - t / 2 + .006, (z0 + z1) / 2), mat, r=.03, seg=4, subd=2,
                              puff=(.002, .012, .004), wrinkle=.0012, seed=seed + i))
    else:
        ch = (z1 - z0) / n
        for i in range(n):
            cz = z0 + ch * (i + .5)
            parts.append(rbox(f"{prefix}_ch{i}", (w - .02, t, ch - .004), (0, y - t / 2 + .006, cz), mat, r=.03, seg=4, subd=2,
                              puff=(.004, .012, .002), wrinkle=.0012, seed=seed + i))
    return parts


def mattress(w, l, t, x, y, z0, mat, name="mattress", seam=True):
    """Mattress in a fitted sheet: soft box with a gentle crown."""
    return rbox(name, (w, l, t), (x, y, z0 + t / 2), mat, r=min(.06, t * .35), seg=4, subd=2, puff=(.004, .004, .012), wrinkle=.0012, seed=3)


def rumple(o, amp=.006, freq=4.0, seed=0):
    P = LB.verts_np(o)
    N = LB.vnormals(o)
    LB.set_verts(o, P + N * (amp * LB.fbm(P, freq, 3, seed))[:, None])


def soft_limit(v, lim, k=.15):
    e = v - lim
    return np.where(e > 0, lim + e * k, v)


def duvet_cloth(name, w, y_head, y_foot, z, colliders, mat, side=.22, foot=.2, res=.04, seed=0, t=.034, fold=.3,
                box=None, runner=None):
    """Simulated duvet (pinned along its head edge) + a turned-down top band built from the
    same simulated surface (so it follows every crease) and a rolled fold edge."""
    W = w + 2 * side
    nu, nv = int(W / res) + 1, int((y_head - y_foot + foot) / res) + 1
    u = np.linspace(-W / 2, W / 2, nu)
    v = np.linspace(y_foot - foot, y_head, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    rng = np.random.default_rng(seed)
    G = np.stack((U, V, z + rng.normal(0, .002, U.shape) + .008 * (1 + np.sin(U * 5 + V * 3 + seed))), axis=-1)
    tile = LB.TILE[mat.name]
    o = LB.grid_obj(name, G, uv=np.stack((U / tile, V / tile), axis=-1))
    o.data.materials.append(mat)
    pin = ((np.abs(V - y_head) < res * .6) & (np.abs(U) <= w / 2 + .01)).reshape(-1)
    LB.cloth_sim(o, colliders, frames=60, pin=pin, mass=.35, tension=10, bending=.5, dist=.006, friction=15)
    flip_if(o, 2, 1)
    if box is not None:
        # keep the drape inside the frame footprint (outer surface <= frame + ~1 cm)
        (x0, y0), (x1, y1) = box
        P = LB.verts_np(o)
        P[:, 0] = soft_limit(P[:, 0], x1 - t + .01)
        P[:, 0] = -soft_limit(-P[:, 0], -(x0 + t - .01))
        P[:, 1] = -soft_limit(-P[:, 1], -(y0 + t - .01))
        LB.set_verts(o, P)
    # crumples: low-frequency rolls + finer creases, weaker near the pinned edge
    P = LB.verts_np(o)
    N = LB.vnormals(o)
    amp = .012 * LB.fbm(P, 3.0, 2, seed) + .005 * LB.fbm(P * np.array((1, 2.5, 1)), 9.0, 2, seed + 3)
    LB.set_verts(o, P + N * amp[:, None])
    P = LB.verts_np(o).reshape(nu, nv, 3)
    N = LB.vnormals(o).reshape(nu, nv, 3)
    out = [o]
    if fold:
        k = max(2, int(fold / res))
        band = P[:, -k:] + N[:, -k:] * (t + .004)
        uvb = np.stack((U[:, -k:] / tile + .37, V[:, -k:] / tile + .21), axis=-1)
        fb = LB.grid_obj(name + "_fold", band, uv=uvb)
        fb.data.materials.append(mat)
        flip_if(fb, 2, 1)
        LB.thicken(fb, .02, 1, offset=1)
        r = (t + .024) / 2
        edge = P[:, -1] + N[:, -1] * r + np.array((0, .006, 0))
        roll = tube(name + "_roll", [tuple(p) for p in edge], r, mat, segs=12)
        out += [fb, roll]
    if runner is not None:
        rm, ra, rb = runner
        j = np.nonzero((v >= ra) & (v <= rb))[0]
        band = P[:, j] + N[:, j] * (t + .003)
        rt = LB.TILE[rm.name]
        rn = LB.grid_obj(name + "_runner", band, uv=np.stack((U[:, j] / rt, V[:, j] / rt), axis=-1))
        rn.data.materials.append(rm)
        flip_if(rn, 2, 1)
        rumple(rn, .003, 8.0, seed + 5)
        LB.thicken(rn, .012, 1, offset=1)
        rn.name = "throw"
        out.append(rn)
    LB.thicken(o, t, 1, offset=1)
    return join(name, out)


def throw_sim(name, W, y0, width, z, colliders, mat, res=.035, seed=0):
    nu, nv = int(W / res) + 1, int(width / res) + 1
    u = np.linspace(-W / 2, W / 2, nu)
    v = np.linspace(y0, y0 + width, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    G = np.stack((U, V + .03 * np.sin(U * 2.3), z + RNG.normal(0, .004, U.shape)), axis=-1)
    tile = LB.TILE[mat.name]
    th = LB.grid_obj(name, G, uv=np.stack((U / tile, V / tile), axis=-1))
    th.data.materials.append(mat)
    LB.cloth_sim(th, colliders, frames=50, mass=.4, tension=8, bending=.5, dist=.008, quality=10)
    LB.thicken(th, .01, 1, offset=1)
    return th


def bedding(mw, ml, m_z0, head_y, colliders, sheet, cover, x=0.0, mt=.22, pillows=None, fold=True, throw=None,
            pillow_tilt=-55, cover_from=.5, drop=.22, seed=0, foot_gap=.0, res=.04, foot_drop=None, frame_box=None):
    """Mattress + pillows + simulated duvet (+ turn-down, + throw). Returns object list.
    pillows: list of (w, h, t, mat, dx, dy, tilt_deg, yaw) relative to (x, head_y, top)."""
    m = mattress(mw, ml, mt, x, head_y - ml / 2, m_z0, sheet)
    top = m_z0 + mt
    out = [m]
    cols, proxies = [m], []
    flo, fhi = LB.bounds(list(colliders))
    if frame_box is not None:
        flo, fhi = frame_box
    for c in colliders:
        lo, hi = LB.bounds([c])
        if c.name.startswith("base"):
            # piped / soft boxes: collide with a clean rounded proxy (piping tubes trap cloth)
            p_ = rbox("_proxy", tuple(hi - lo + .004), tuple((lo + hi) / 2), c.data.materials[0], r=.02, seg=2)
            proxies.append(p_)
            cols.append(p_)
        elif max(hi - lo) > .12:
            cols.append(c)
    if pillows is None:
        if mw >= 1.15:
            pw = min(.7, mw / 2 - .05)
            pillows = [(pw, .48, .17, sheet, -mw / 4, -.22, pillow_tilt, .04), (pw, .48, .17, sheet, mw / 4, -.22, pillow_tilt, -.04)]
        else:
            pillows = [(min(.66, mw - .14), .46, .16, sheet, 0, -.24, pillow_tilt, .03)]
    for k, (pw, ph, pt, pm, dx, dy, tilt, yaw) in enumerate(pillows):
        a = math.radians(tilt)
        zc = top + abs(math.cos(a)) * pt / 2 + abs(math.sin(a)) * ph / 2 - .035
        out.append(pillow(f"pillow_{k}", pw, ph, pt, pm, (x + dx, head_y + dy, zc), (a, 0, yaw), seed=seed + 50 + k))
    if cover is not None:
        yh = head_y - cover_from
        dv = duvet_cloth("duvet", mw, yh, head_y - ml + foot_gap, top + .025, cols, cover, side=drop, foot=foot_drop if foot_drop is not None else min(drop, .1),
                         res=res, seed=seed, fold=.3 if fold else 0, box=((flo[0], flo[1]), (fhi[0], fhi[1])),
                         runner=(throw[0], head_y - ml + .2, head_y - ml + .2 + throw[1]) if throw is not None else None)
        out.append(dv)
    for p_ in proxies:
        bpy.data.objects.remove(p_, do_unlink=True)
    return out


def shift(objs, dx=0.0, dy=0.0, dz=0.0):
    for o in objs:
        o.data.transform(Matrix.Translation((dx, dy, dz)))
        o.data.update()
    return objs


def sq_leg(name, x, y, h, s, mat, r=.004):
    return rbox(name, (s, s, h), (x, y, h / 2), mat, r=r, grain=2)


def frame_rect(prefix, w, l, z0, z1, mat, t=.03, r=.004):
    """Four rails forming a rectangular bed frame (outer w x l)."""
    hz = (z0 + z1) / 2
    hh = z1 - z0
    return [rbox(f"{prefix}_sl", (t, l, hh), (-w / 2 + t / 2, 0, hz), mat, r=r, grain=1),
            rbox(f"{prefix}_sr", (t, l, hh), (w / 2 - t / 2, 0, hz), mat, r=r, grain=1),
            rbox(f"{prefix}_ef", (w - 2 * t, t, hh), (0, -l / 2 + t / 2, hz), mat, r=r, grain=0),
            rbox(f"{prefix}_eb", (w - 2 * t, t, hh), (0, l / 2 - t / 2, hz), mat, r=r, grain=0)]


def slats(prefix, w, l, z, mat, n=None, t=.018, sw=.065):
    n = n or int(l / .1)
    out = [rbox(f"{prefix}_rail_{s}", (.025, l, .04), (s * (w / 2 - .0125), 0, z - .02), mat, r=.003, grain=1) for s in (-1, 1)]
    for i in range(n):
        y = -l / 2 + (i + .5) * l / n
        out.append(rbox(f"{prefix}_{i}", (w, sw, t), (0, y, z + t / 2), mat, r=.003, grain=0))
    return out


def spindle_panel(prefix, w, z0, z1, y, mat, n, bar=.03, frame=.05, t=.03, r=.004):
    """Framed panel with vertical spindles (rails top/bottom), in the XZ plane at y."""
    parts = [rbox(f"{prefix}_top", (w, t + .006, frame), (0, y, z1 - frame / 2), mat, r=r * 1.5, grain=0),
             rbox(f"{prefix}_bot", (w, t, frame * .8), (0, y, z0 + frame * .4), mat, r=r, grain=0)]
    inner = z1 - frame - (z0 + frame * .8)
    zc = (z1 - frame + z0 + frame * .8) / 2
    for i in range(n):
        x = -w / 2 + (i + .5) * w / n
        parts.append(rbox(f"{prefix}_sp{i}", (bar, t * .6, inner + .004), (x, y, zc), mat, r=r * .8, grain=2))
    return parts


def ladder(prefix, x, y0, y1, z0, z1, mat, rung=.28, rail=(.04, .055), rr=.014):
    """Vertical ladder in the YZ plane at x, between y0 and y1."""
    parts = []
    for y in (y0, y1):
        parts.append(rbox(f"{prefix}_rail{y:+.2f}", (rail[0], rail[1], z1 - z0), (x, y, (z0 + z1) / 2), mat, r=.006, grain=2))
    n = int((z1 - z0 - .15) / rung)
    for i in range(n):
        z = z0 + .25 + i * rung
        parts.append(leg(f"{prefix}_rung{i}", (x, y1, z), (x, y0, z), rr, rr, mat, segs=12, grain=1))
    return parts


def guard_rail(prefix, x0, x1, y, z0, z1, mat, bars=0, t=.025, h=.06, axis=0):
    """Horizontal guard rail(s) between x0 and x1 (axis 0 = along X at y, axis 1 = along Y at x=y)."""
    parts = []
    L = abs(x1 - x0)
    c = (x0 + x1) / 2
    for k, z in enumerate((z1 - h / 2,) + ((z0 + h / 2,) if z0 is not None else ())):
        size = (L, t, h) if axis == 0 else (t, L, h)
        loc = (c, y, z) if axis == 0 else (y, c, z)
        parts.append(rbox(f"{prefix}_r{k}", size, loc, mat, r=.005, grain=axis))
    return parts


# =========================================================================== models
def m_single_wood():
    """90 x 200 solid-wood bed: spindle headboard, low spindle footboard."""
    oak = wood_primary("oak")
    sheet, cover = sheet_mat(), LB.fabric("cover", "linen", "#a9b4bc", nstr=1.0)
    W, L = .98, 2.06
    mw, ml = .9, 2.0
    post = .055
    parts = []
    for sy, hh in ((1, .84), (-1, .64)):
        for sx in (-1, 1):
            parts.append(rbox(f"post_{sx}_{sy}", (post, post, hh), (sx * (W / 2 - post / 2), sy * (L / 2 - post / 2), hh / 2), oak, r=.006))
            parts.append(rbox(f"cap_{sx}_{sy}", (post + .008, post + .008, .018), (sx * (W / 2 - post / 2), sy * (L / 2 - post / 2), hh - .009 + .009), oak, r=.006))
    parts += spindle_panel("head", W - 2 * post, .3, .8, L / 2 - post / 2, oak, 9)
    parts += spindle_panel("foot", W - 2 * post, .3, .6, -L / 2 + post / 2, oak, 9)
    for sx in (-1, 1):
        parts.append(rbox(f"rail_{sx}", (.028, L - 2 * post, .15), (sx * (W / 2 - .014 - .006), 0, .3), oak, r=.005, grain=1))
    parts += slats("slat", mw - .01, L - 2 * post - .01, .25, oak, n=14)
    bd = bedding(mw, ml, .268, L / 2 - post, parts, sheet, cover, mt=.18, drop=.2, pillow_tilt=-70, throw=None, seed=1, foot_drop=.02, foot_gap=.03)
    META.update(name="Кровать односпальная 90×200, массив дуба", style="scandinavian",
                tags=["односпальная", "90×200", "массив", "дерево", "реечное изголовье"],
                description_ru="Односпальная кровать из массива дуба с реечными спинками, ортопедическим основанием, матрасом и постельным бельём.",
                inspiration="classic four-post solid-wood single bed with spindle head- and footboard",
                variants=variants(oak["orig"], WOOD_VARIANTS, "Натуральный дуб", .6), clearance=600)
    return [join("bed", parts + bd)]


def m_single_120():
    """120 x 200 upholstered bed with an arched (rounded) headboard and piping."""
    fab = fab_primary("boucle", "#e2dacb", nstr=1.0, sheen=.2)
    sheet, cover = sheet_mat(), LB.fabric("cover", "linen", "#d6c6ae", nstr=1.0)
    throw = LB.fabric("throw", "knit", "#9b7a5c", nstr=1.2, size=256)
    legm = wood_dark()
    W, L = 1.32, 2.12
    mw, ml = 1.2, 2.0
    hb_t = .1
    parts = [rbox("base", (W - .02, L - hb_t - .01, .24), (0, -hb_t / 2, .1 + .12), fab, r=.04, seg=4, subd=1, puff=(.004, .004, .005), piping=.006)]
    outline = LP.fillet_poly([(W / 2, 0), (W / 2, .98), (-W / 2, .98), (-W / 2, 0)], [0, .42, .42, 0], 14)
    hb = prism("headboard", outline, -hb_t / 2, hb_t / 2, fab, r=.04, seg=5, grain=0, loc=(0, L / 2 - hb_t / 2, 0), rot=(math.pi / 2, 0, 0))
    parts.append(hb)
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(leg(f"leg_{sx}_{sy}", (sx * (W / 2 - .1), sy * (L / 2 - .2) - .03, .1), (sx * (W / 2 - .1), sy * (L / 2 - .2) - .03, 0), .022, .016, legm, segs=16))
    bd = bedding(mw, ml, .34, L / 2 - hb_t, parts, sheet, cover, mt=.2, throw=(throw, .55), seed=2)
    META.update(name="Кровать полутороспальная 120×200, мягкая", style="modern",
                tags=["полутороспальная", "120×200", "мягкая", "букле", "арочное изголовье"],
                description_ru="Полутороспальная мягкая кровать в ткани букле с арочным изголовьем и кантом, на деревянных ножках.",
                inspiration="soft upholstered bed with an arched headboard, piped base and tapered wooden legs",
                variants=variants(fab["orig"], FAB_VARIANTS, rough=.95), clearance=600)
    return [join("bed", parts + bd)]


def wood_dark():
    return LB.wood("legs", "walnut", "#3e2c21")


def m_double_140():
    """140 x 200 upholstered bed with a diamond-buttoned (capitonne) headboard."""
    fab = fab_primary("velvet", "#8c8f84", nstr=.8, sheen=.55)
    sheet, cover = sheet_mat("#f4f1ec"), LB.fabric("cover", "waffle", "#e9e4da", nstr=1.1)
    deco = LB.fabric("pillow_deco", "velvet", "#6d4f3a", nstr=.8, sheen=.5, size=256)
    legm = metal("legs", "#b08a4e", .3)
    W, L = 1.56, 2.14
    mw, ml = 1.4, 2.0
    hb_t = .09
    hb_y = L / 2 - hb_t
    parts = [rbox("base", (W - .04, L - hb_t - .02, .26), (0, -hb_t / 2, .1 + .13), fab, r=.03, seg=4, subd=1, puff=(.003, .003, .004), piping=.005)]
    parts.append(rbox("hb_board", (W, .05, 1.08), (0, L / 2 - .025, .54), fab, r=.02, seg=3, subd=1))
    panel = tufted_panel("hb_tuft", W - .04, .66, .08, fab, 7, 4, (0, L / 2 - .05, .7), depth=.07, res=.012, buttons_mat=fab, seed=4)
    parts += panel
    parts.append(rbox("hb_skirt", (W - .04, .04, .2), (0, L / 2 - .07, .27), fab, r=.015, seg=3, subd=1))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(leg(f"leg_{sx}_{sy}", (sx * (W / 2 - .12), sy * (L / 2 - .25), .1), (sx * (W / 2 - .12), sy * (L / 2 - .25), 0), .015, .011, legm, segs=14))
    pls = [(.62, .46, .17, sheet, -.34, -.2, -58, .04), (.62, .46, .17, sheet, .34, -.2, -58, -.04),
           (.42, .42, .13, deco, -.2, -.36, -40, .12), (.42, .42, .13, deco, .2, -.36, -40, -.1)]
    bd = bedding(mw, ml, .36, hb_y - .01, parts, sheet, cover, mt=.2, pillows=pls, seed=3)
    META.update(name="Кровать двуспальная 140×200, каретная стяжка", style="classic",
                tags=["двуспальная", "140×200", "мягкая", "велюр", "каретная стяжка"],
                description_ru="Двуспальная мягкая кровать в велюре с изголовьем в каретной стяжке на латунных ножках.",
                inspiration="upholstered bed with a diamond-buttoned (capitonne) headboard on slim metal legs",
                variants=variants(fab["orig"], [("graphite", "Графит", "#4c4f54", .8), ("sand", "Песочный", "#c4ad8c", .85),
                                                ("emerald", "Изумрудный", "#2f5a4b", .8), ("blush", "Пудровый", "#c49a92", .85),
                                                ("navy", "Тёмно-синий", "#2c3550", .8)], rough=.8), clearance=700)
    return [join("bed", parts + bd)]


def m_double_160():
    """160 x 200 bed with a tall channel-tufted headboard (wall panel look)."""
    fab = fab_primary("herringbone", "#c9bba7", nstr=1.1)
    sheet, cover = sheet_mat(), sheet_mat("#f6f4f0", "cover")
    pl2 = LB.fabric("pillow_linen", "linen", "#d8c7ae", nstr=1.0, size=256)
    pl3 = LB.fabric("pillow_rust", "velvet", "#9a5530", nstr=.8, sheen=.5, size=256)
    throw = LB.fabric("throw", "knit", "#8f6040", nstr=1.3, size=256)
    plinth = LB.plain("plinth", "#2a2522", .6)
    W, L = 1.8, 2.18
    mw, ml = 1.6, 2.0
    hb_y = L / 2 - .05
    parts = [rbox("base", (W - .08, L - .1, .26), (0, -.05, .06 + .13), fab, r=.03, seg=3, subd=1, puff=(.004, .004, .004), piping=.005)]
    parts.append(rbox("plinth", (W - .3, L - .5, .07), (0, -.05, .035), plinth, r=.005))
    parts += channels("head", W, .02, 1.3, hb_y, fab, 10, t=.09, seed=5)
    pls = [(.66, .46, .17, sheet, -.4, -.24, -55, .04), (.66, .46, .17, sheet, .4, -.24, -55, -.04),
           (.5, .38, .14, pl2, -.33, -.4, -35, .1), (.5, .38, .14, pl2, .33, -.4, -35, -.1), (.45, .27, .12, pl3, 0, -.52, -25, .02)]
    bd = bedding(mw, ml, .32, hb_y - .09, parts, sheet, cover, mt=.24, pillows=pls, throw=(throw, .6), cover_from=.55, drop=.26, seed=4)
    META.update(name="Кровать двуспальная 160×200, высокое изголовье", style="modern",
                tags=["двуспальная", "160×200", "мягкая", "высокое изголовье", "вертикальная стёжка"],
                description_ru="Мягкая кровать 160×200 с высоким изголовьем во всю ширину с вертикальной стёжкой, на скрытом цоколе.",
                inspiration="hotel-style upholstered bed with a tall vertically channelled headboard and a recessed plinth",
                variants=variants(fab["orig"], FAB_VARIANTS, rough=.92, skip=("sand",)) + [], clearance=700)
    return [join("bed", parts + bd)]


def m_king_wingback():
    """180 x 200 king bed with a wingback headboard and horizontal channels."""
    fab = fab_primary("velvet", "#5d6b72", nstr=.8, sheen=.6)
    sheet = sheet_mat("#f3f0ea")
    cover = LB.fabric("cover", "linen", "#cfc7bb", nstr=1.0)
    pl = LB.fabric("pillow_deco", "boucle", "#ebe5da", nstr=1.0, size=256)
    throw = LB.fabric("throw", "jute", "#7d6a52", nstr=1.0, size=256)
    plinth = LB.plain("plinth", "#1e1c1b", .6)
    W, L = 2.02, 2.24
    mw, ml = 1.8, 2.0
    hb_t = .12
    hb_y = L / 2 - hb_t
    wing = .2
    parts = [rbox("base", (mw + .1, L - hb_t - .02, .3), (0, -hb_t / 2, .06 + .15), fab, r=.035, seg=4, subd=1, puff=(.004, .004, .004), piping=.006)]
    parts.append(rbox("plinth", (mw - .2, L - .6, .07), (0, -.1, .035), plinth, r=.005))
    cw = mw + .1
    parts.append(rbox("hb_back", (cw, .06, 1.36), (0, L / 2 - .03, .68), fab, r=.03, seg=4, subd=1))
    parts += channels("hb", cw - .02, .4, 1.3, L / 2 - .06, fab, 6, t=.07, vertical=False, board=False, seed=6)
    parts.append(rbox("hb_low", (cw - .02, .07, .4), (0, L / 2 - .095, .2), fab, r=.025, seg=3, subd=1))
    for sx in (-1, 1):
        # wings hinged at the back corners of the headboard, opened 18 degrees
        wl = wing + .1
        wing_o = rbox(f"wing_{sx}", (.1, wl, 1.36), (sx * .05, -wl / 2, .68), fab, r=.045, seg=5, subd=1, puff=(.01, .004, .006))
        wing_o.data.transform(Matrix.Translation((sx * (cw / 2 - .045), L / 2, 0)) @ Matrix.Rotation(math.radians(18) * sx, 4, "Z"))
        parts.append(wing_o)
    bd = bedding(mw, ml, .36, hb_y, parts, sheet, cover, mt=.24, pillows=[
        (.7, .48, .18, sheet, -.45, -.22, -56, .04), (.7, .48, .18, sheet, .45, -.22, -56, -.04),
        (.5, .5, .15, pl, -.32, -.42, -38, .1), (.5, .5, .15, pl, .32, -.42, -38, -.08)], throw=(throw, .5), seed=5, drop=.26,
        frame_box=((-cw / 2, -L / 2), (cw / 2, L / 2)))
    allp = join("bed", parts + bd)
    lo, hi = LB.bounds([allp])
    META.update(name="Кровать 180×200 «кинг» с изголовьем-крыльями", style="contemporary",
                tags=["двуспальная", "180×200", "king size", "мягкая", "велюр", "крылья"],
                description_ru="Большая мягкая кровать 180×200 с высоким изголовьем-«крыльями» и горизонтальной стёжкой, на скрытом цоколе.",
                inspiration="wingback upholstered king bed with horizontally channelled headboard",
                variants=variants(fab["orig"], [("graphite", "Графит", "#45484c", .8), ("sand", "Песочный", "#c2ab8b", .85),
                                                ("emerald", "Изумрудный", "#2d5747", .8), ("mustard", "Горчичный", "#b38a3a", .8),
                                                ("ivory", "Молочный", "#e4dccd", .85)], rough=.8), clearance=700)
    return [allp]


def m_200_walnut():
    """200 x 200 walnut bed: floating frame, slatted panel headboard with a ledge."""
    wal = wood_primary("walnut", "#6a4730")
    sheet = sheet_mat("#efece6")
    cover = LB.fabric("cover", "linen", "#6f7a6a", nstr=1.0)
    pl = LB.fabric("pillow_deco", "linen", "#c9b79c", nstr=1.0, size=256)
    plinth = LB.plain("plinth", "#1c1a19", .6)
    W, L = 2.18, 2.18
    mw, ml = 2.0, 2.0
    hb_t = .07
    parts = []
    parts += frame_rect("frame", W, L - hb_t, .14, .32, wal, t=.035)
    shift(parts, dy=-hb_t / 2)
    parts.append(rbox("plinth", (W - .5, L - .6, .14), (0, -.1, .07), plinth, r=.004))
    parts += slats("slat", mw, L - hb_t - .08, .26, wal, n=16)
    shift(parts[-18:], dy=-hb_t / 2)
    parts.append(rbox("hb_board", (W, .03, .96), (0, L / 2 - .015, .48), wal, r=.004, grain=2))
    n = 26
    for i in range(n):
        x = -W / 2 + (i + .5) * W / n
        parts.append(rbox(f"hb_slat{i}", (W / n - .018, .03, .9), (x, L / 2 - .045, .48), wal, r=.006, grain=2))
    parts.append(rbox("hb_ledge", (W, .07, .03), (0, L / 2 - .035, .965), wal, r=.004, grain=0))
    bd = bedding(mw, ml, .28, L / 2 - hb_t - .01, parts, sheet, cover, mt=.24, pillows=[
        (.7, .48, .17, sheet, -.5, -.22, -56, .04), (.7, .48, .17, sheet, .5, -.22, -56, -.04),
        (.5, .4, .14, pl, -.28, -.4, -36, .1), (.5, .4, .14, pl, .28, -.4, -36, -.1)], seed=6, drop=.22)
    META.update(name="Кровать 200×200, орех, реечное изголовье", style="modern",
                tags=["двуспальная", "200×200", "дерево", "орех", "парящая", "рейки"],
                description_ru="Широкая кровать 200×200 из шпона ореха с «парящим» каркасом и изголовьем из вертикальных реек с полкой.",
                inspiration="floating wooden bed frame with a fluted slat headboard and a top ledge",
                variants=variants(wal["orig"], [("oak", "Дуб", "#b48d62", .6), ("whitewash", "Беленый", "#e3dbcf", .6),
                                                ("black", "Чёрный", "#2b2826", .5), ("ash", "Ясень серый", "#8d8579", .6),
                                                ("cherry", "Вишня", "#8a4f35", .55)], "Орех", .55), clearance=700)
    return [join("bed", parts + bd)]


def m_platform_low():
    """Japanese-style low platform bed 160 x 200: wide oak deck, low panel headboard."""
    oak = wood_primary("white_oak")
    sheet = sheet_mat("#ece7de")
    cover = LB.fabric("cover", "linen", "#3f4443", nstr=1.0)
    pl = LB.fabric("pillow_deco", "jute", "#b9a17d", nstr=1.0, size=256)
    W, L = 2.0, 2.3
    mw, ml = 1.6, 2.0
    deck_z = .2
    parts = [rbox("deck", (W, L - .06, .035), (0, -.03, deck_z - .0175), oak, r=.006, grain=1)]
    parts.append(rbox("apron", (W - .3, L - .4, deck_z - .035), (0, -.03, (deck_z - .035) / 2), oak, r=.004, grain=1))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"foot_{sx}_{sy}", (.09, .09, deck_z - .035), (sx * (W / 2 - .3), sy * (L / 2 - .4), (deck_z - .035) / 2), oak, r=.006))
    hz = .56
    parts.append(rbox("hb", (W, .05, hz - deck_z), (0, L / 2 - .025, deck_z + (hz - deck_z) / 2), oak, r=.006, grain=0))
    parts.append(rbox("hb_cap", (W + .02, .1, .028), (0, L / 2 - .05, hz + .014), oak, r=.006, grain=0))
    # mattress frame lip so the mattress sits in a shallow tray
    yc = L / 2 - .1 - (ml + .08) / 2
    lip = frame_rect("lip", mw + .08, ml + .08, deck_z, deck_z + .045, oak, t=.035)
    shift(lip, dy=yc)
    parts += lip
    bd = bedding(mw, ml, deck_z + .002, yc + ml / 2, parts, sheet, cover, mt=.18, pillows=[
        (.66, .4, .12, sheet, -.4, -.22, -78, .03), (.66, .4, .12, sheet, .4, -.22, -78, -.03),
        (.5, .32, .11, pl, 0, -.42, -40, 0)], drop=.12, seed=7, cover_from=.62, fold=True)
    META.update(name="Кровать-платформа низкая 160×200, японский стиль", style="japandi",
                tags=["двуспальная", "160×200", "низкая", "платформа", "японский стиль", "дерево"],
                description_ru="Низкая кровать-подиум из светлого дуба в японском стиле: широкая платформа, бортик под матрас и низкое изголовье с полкой.",
                inspiration="low japandi platform bed with a wide deck border and a low headboard with a ledge",
                variants=variants(oak["orig"], WOOD_VARIANTS, "Светлый дуб", .6, skip=("white",)), clearance=600)
    return [join("bed", parts + bd)]


def m_storage_160():
    """160 x 200 upholstered bed with four side drawers (named nodes drawer_*)."""
    fab = fab_primary("linen", "#b9ad9b", nstr=1.0)
    inner = LB.wood("drawer_wood", "oak", "#c8b08c")
    dark = LB.plain("inner_dark", "#1f1d1b", .8)
    br = brass()
    sheet = sheet_mat("#f1eee8")
    cover = LB.fabric("cover", "waffle", "#c5cbc1", nstr=1.1)
    W, L = 1.72, 2.16
    mw, ml = 1.6, 2.0
    hb_t = .13
    bl = L - hb_t            # base length
    by = -hb_t / 2           # base centre y
    z0, z1 = .03, .38
    parts = [rbox("plinth", (W - .1, bl - .1, z0 + .01), (0, by, (z0 + .01) / 2), dark, r=.003)]
    parts.append(rbox("base_top", (W, bl, .06), (0, by, z1 - .03), fab, r=.025, seg=3, subd=1, puff=(.002, .002, .003), piping=.005))
    parts.append(rbox("base_core", (W - 1.16, bl - .08, z1 - .06 - z0), (0, by, (z0 + z1 - .06) / 2), dark, r=.003))
    dz0, dz1 = z0 + .02, z1 - .07
    ys = [by - bl / 2, by - bl / 2 + .14]
    dl = (bl - .26) / 2
    d_starts = [by - bl / 2 + .14, by - bl / 2 + .14 + dl + .02]
    # end panels (foot / head) and stiles on the long sides
    parts.append(rbox("base_foot", (W, .14, dz1 - z0 + .02), (0, by - bl / 2 + .07, (z0 + dz1 + .02) / 2), fab, r=.025, seg=3, subd=1))
    parts.append(rbox("base_head", (W, .1, dz1 - z0 + .02), (0, by + bl / 2 - .05, (z0 + dz1 + .02) / 2), fab, r=.02, seg=3, subd=1))
    for sx in (-1, 1):
        parts.append(rbox(f"stile_{sx}", (.04, .02, dz1 - z0), (sx * (W / 2 - .02), d_starts[0] + dl + .01, (z0 + dz1) / 2), fab, r=.004))
        parts.append(rbox(f"bottom_{sx}", (.56, bl - .24, .015), (sx * (W / 2 - .28), by - .02, z0 + .0075), dark, r=.002))
    drawers = []
    dd = .54
    for sx, side in ((-1, "left"), (1, "right")):
        for k, ys0 in enumerate(d_starts):
            cy = ys0 + dl / 2
            xf = sx * (W / 2)
            fr = rbox("front", (.03, dl - .006, dz1 - dz0), (xf - sx * .012, cy, (dz0 + dz1) / 2), fab, r=.012, seg=3, subd=1, puff=(.004, 0, 0))
            box = [rbox("bx_side_a", (dd, .015, dz1 - dz0 - .06), (xf - sx * (.03 + dd / 2), cy - dl / 2 + .03, (dz0 + dz1) / 2 - .02), inner, r=.002, grain=0),
                   rbox("bx_side_b", (dd, .015, dz1 - dz0 - .06), (xf - sx * (.03 + dd / 2), cy + dl / 2 - .03, (dz0 + dz1) / 2 - .02), inner, r=.002, grain=0),
                   rbox("bx_back", (.015, dl - .06, dz1 - dz0 - .06), (xf - sx * (.03 + dd), cy, (dz0 + dz1) / 2 - .02), inner, r=.002, grain=1),
                   rbox("bx_bot", (dd, dl - .06, .012), (xf - sx * (.03 + dd / 2), cy, dz0 + .012), inner, r=.002, grain=1)]
            pull = rbox("pull", (.012, .22, .014), (xf + sx * .006, cy, dz1 - .05), br, r=.004, grain=1)
            o = join(f"drawer_{side}_{k + 1}", [fr, pull] + box, origin=(xf, cy, (dz0 + dz1) / 2))
            drawers.append(o)
    parts += channels("head", W, z0 + .1, 1.1, L / 2 - .05, fab, 5, t=.08, vertical=False, board=True, seed=8)
    parts.append(rbox("head_low", (W, .12, .1), (0, L / 2 - .06, z0 + .05), fab, r=.02, seg=3, subd=1))
    col = rbox("base_collider", (W, bl, z1 - z0), (0, by, (z0 + z1) / 2), fab, r=.02, seg=2)
    bd = bedding(mw, ml, z1, L / 2 - hb_t - .01, parts + [col], sheet, cover, mt=.22, seed=8, drop=.2)
    bpy.data.objects.remove(col, do_unlink=True)
    META.update(name="Кровать 160×200 с ящиками для хранения", style="modern",
                tags=["двуспальная", "160×200", "мягкая", "с ящиками", "система хранения"],
                description_ru="Мягкая кровать 160×200 со стёганым изголовьем и четырьмя выдвижными ящиками по бокам для белья.",
                inspiration="upholstered storage bed with pull-out side drawers and a horizontally quilted headboard",
                variants=variants(fab["orig"], FAB_VARIANTS, rough=.95), clearance=800, named=True)
    return [join("bed", parts + bd)] + drawers


def m_bunk():
    """Bunk bed 2 x (90 x 200), pine, ladder on the access side (front)."""
    pine = wood_primary("oak", "#c9a57a")
    sheet = sheet_mat("#f2f0ea")
    c1 = LB.fabric("cover", "waffle", "#9fb3c4", nstr=1.1)
    c2 = LB.fabric("cover_b", "waffle", "#d9b8a0", nstr=1.1)
    D, L = .98, 2.08          # authored: X = depth (ladder side +X), Y = length
    mw, ml = .9, 2.0
    post = .065
    H = 1.62
    z_lo, z_hi = .2, 1.12
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"post_{sx}_{sy}", (post, post, H), (sx * (D / 2 - post / 2), sy * (L / 2 - post / 2), H / 2), pine, r=.008))
    for z in (z_lo, z_hi):
        for sx in (-1, 1):
            parts.append(rbox(f"rail_{sx}_{z}", (.03, L - 2 * post, .14), (sx * (D / 2 - .025), 0, z + .02), pine, r=.005, grain=1))
        for sy in (-1, 1):
            parts.append(rbox(f"end_{sy}_{z}", (D - 2 * post, .03, .14), (0, sy * (L / 2 - .03), z + .02), pine, r=.005, grain=0))
        parts += shift(slats(f"slat{z}", mw - .02, L - 2 * post - .01, z - .03, pine, n=13), dz=0)
    # end panels: three horizontal boards between the posts at the head and foot (upper and lower)
    for sy in (-1, 1):
        for z in (.48, .62, 1.42, 1.55):
            parts.append(rbox(f"endb_{sy}_{z}", (D - 2 * post, .024, .09), (0, sy * (L / 2 - post / 2), z), pine, r=.005, grain=0))
    # upper guard rails: back full, front with a ladder gap
    parts += guard_rail("grd_back", -L / 2 + post, L / 2 - post, -(D / 2 - .025), None, 1.52, pine, axis=1, h=.08)
    lad0, lad1 = L / 2 - post - .48, L / 2 - post - .02
    parts += guard_rail("grd_front", -L / 2 + post, lad0 - .03, D / 2 - .025, None, 1.52, pine, axis=1, h=.08)
    parts.append(rbox("grd_post", (.04, .05, 1.55 - z_hi), (D / 2 - .025, lad0 - .055, (1.55 + z_hi) / 2), pine, r=.006))
    parts += ladder("ladder", D / 2 + .01, lad0, lad1, 0, 1.6, pine, rung=.27)
    # bedding (authored along Y)
    bd_lo = bedding(mw, ml - .04, z_lo - .01, L / 2 - post, parts, sheet, c1, mt=.15, pillow_tilt=-74, drop=.05, frame_box=((-D / 2, -L / 2), (D / 2, L / 2)), seed=9, fold=True, cover_from=.48, foot_drop=.02, foot_gap=.03)
    for o in bd_lo:
        o.name = "lo_" + o.name
    bd_hi = bedding(mw, ml - .04, z_hi - .01, L / 2 - post, parts, sheet, c2, mt=.15, pillow_tilt=-74, drop=.05, frame_box=((-D / 2, -L / 2), (D / 2, L / 2)), seed=10, fold=True, cover_from=.48, foot_drop=.02, foot_gap=.03)
    META.update(name="Кровать двухъярусная 90×200 с лестницей", style="scandinavian",
                tags=["двухъярусная", "90×200", "детская", "массив", "лестница"],
                description_ru="Двухъярусная кровать из массива сосны для двух спальных мест 90×200 с вертикальной лестницей и бортиками верхнего яруса.",
                inspiration="classic solid-pine bunk bed with a vertical side ladder and guard rails",
                variants=variants(pine["orig"], WOOD_VARIANTS, "Сосна", .6), clearance=800, rot=-90, type_proposed="bunk-bed")
    return [join("bed", parts + bd_lo + bd_hi)]


def m_kids_house():
    """Kids bed 80 x 160 with a house frame (gable roof) and safety rails."""
    wood = wood_primary("white_oak", "#efe9df")
    sheet = sheet_mat("#f6f3ee")
    cover = LB.fabric("cover", "waffle", "#e3c7b8", nstr=1.1)
    pl = LB.fabric("pillow_deco", "knit", "#a9b9a3", nstr=1.1, size=256)
    W, L = .9, 1.7
    mw, ml = .8, 1.6
    p = .045
    zb = .14
    H = 1.5
    roof_z = 1.12
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"post_{sx}_{sy}", (p, p, roof_z), (sx * (W / 2 - p / 2), sy * (L / 2 - p / 2), roof_z / 2), wood, r=.006))
    for sy in (-1, 1):
        # gable rafters
        for sx in (-1, 1):
            a = (sx * (W / 2 - p / 2), roof_z - .02)
            b = (0, H - .03)
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            ln = math.hypot(b[0] - a[0], b[1] - a[1]) + .05
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            r_ = rbox(f"rafter_{sx}_{sy}", (ln, p, p), (0, 0, 0), wood, r=.006, grain=0)
            r_.data.transform(Matrix.Translation((mid[0], sy * (L / 2 - p / 2), mid[1])) @ Matrix.Rotation(ang, 4, "Y").inverted())
            parts.append(r_)
        parts.append(rbox(f"tie_{sy}", (W - 2 * p, p * .8, p * .8), (0, sy * (L / 2 - p / 2), roof_z - .02), wood, r=.006, grain=0))
    parts.append(rbox("ridge", (p, L, p), (0, 0, H - p / 2 - .005), wood, r=.006, grain=1))
    # low frame and slats
    for sx in (-1, 1):
        parts.append(rbox(f"side_{sx}", (.03, L - 2 * p, .12), (sx * (W / 2 - .02), 0, zb + .02), wood, r=.005, grain=1))
    for sy in (-1, 1):
        parts.append(rbox(f"endrail_{sy}", (W - 2 * p, .03, .12), (0, sy * (L / 2 - .02), zb + .02), wood, r=.005, grain=0))
    parts += slats("slat", mw - .01, L - 2 * p - .01, zb + .02, wood, n=12)
    # safety rails: full at the head end and back side, partial on the front side (entry gap)
    def rails_x(prefix, y0, y1, x):
        out = []
        for z in (.36, .5):
            out.append(rbox(f"{prefix}_{z}", (.03, abs(y1 - y0), .05), (x, (y0 + y1) / 2, z), wood, r=.008, grain=1))
        return out
    parts += rails_x("rail_l", -L / 2 + p, L / 2 - p, -(W / 2 - .02))
    parts += rails_x("rail_r1", L / 2 - p - .62, L / 2 - p, W / 2 - .02)
    parts += rails_x("rail_r2", -L / 2 + p, -L / 2 + p + .28, W / 2 - .02)
    for sy in (-1, 1):
        for z in (.36, .5):
            parts.append(rbox(f"endr_{sy}_{z}", (W - 2 * p, .03, .05), (0, sy * (L / 2 - .02), z), wood, r=.008, grain=0))
    for y in (L / 2 - p - .62, -L / 2 + p + .28):
        parts.append(rbox(f"railpost_{y:+.2f}", (.035, .035, .44), (W / 2 - .02, y, .3), wood, r=.006))
    bd = bedding(mw, ml, zb + .04, L / 2 - p, parts, sheet, cover, mt=.14, pillows=[
        (.5, .34, .13, sheet, 0, -.22, -72, .03), (.32, .3, .1, pl, .12, -.38, -45, -.25)], drop=.1, seed=11, cover_from=.45, foot_drop=.02, foot_gap=.03)
    META.update(name="Кровать детская «домик» 80×160 с бортиками", style="scandinavian",
                tags=["детская", "80×160", "домик", "бортики", "монтессори", "дерево"],
                description_ru="Детская кровать-домик 80×160 из дерева с крышей-каркасом и защитными бортиками, низкая посадка для самостоятельного подъёма.",
                inspiration="Montessori-style house-frame kids bed with low safety rails",
                variants=variants(wood["orig"], [("natural", "Натуральный", "#c7a479", .6), ("grey", "Серый", "#a3a3a0", .55),
                                                  ("sage", "Шалфей", "#a8b59c", .55), ("pink", "Пудровый", "#dcb8b0", .55),
                                                  ("walnut", "Орех", "#6a4a34", .55)], "Белый", .55), clearance=600)
    return [join("bed", parts + bd)]


def m_crib():
    """Baby cot 120 x 60 with slatted sides, on castors-free legs, long side to the front."""
    beech = wood_primary("oak", "#d9bd96")
    sheet = sheet_mat("#f7f4ee")
    blanket = LB.fabric("blanket", "knit", "#cfd9df", nstr=1.2)
    D, L = .66, 1.26          # authored: X = depth (front +X), Y = length
    mw, ml = .6, 1.2
    p = .045
    H = .92
    zb = .32
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"post_{sx}_{sy}", (p, p, H), (sx * (D / 2 - p / 2), sy * (L / 2 - p / 2), H / 2), beech, r=.008))
    # ends: solid panels with a soft top curve
    for sy in (-1, 1):
        out = LP.fillet_poly([(D / 2 - p, .2), (D / 2 - p, H - .04), (-(D / 2 - p), H - .04), (-(D / 2 - p), .2)], [0, .1, .1, 0], 10)
        parts.append(prism(f"end_{sy}", out, -.009, .009, beech, r=.004, grain=0, loc=(0, sy * (L / 2 - p / 2), 0), rot=(math.pi / 2, 0, 0)))
    # long sides: rails + round slats (gap <= 6 cm)
    for sx in (-1, 1):
        x = sx * (D / 2 - p / 2)
        top = H - .06 if sx < 0 else H - .12   # front side lower (drop side look)
        for z in (.24, top):
            parts.append(rbox(f"srail_{sx}_{z}", (.035, L - 2 * p, .045), (x, 0, z), beech, r=.008, grain=1))
        n = 19
        for i in range(n):
            y = -L / 2 + p + (i + .5) * (L - 2 * p) / n
            parts.append(leg(f"bar_{sx}_{i}", (x, y, top - .02), (x, y, .26), .011, .011, beech, segs=10))
    parts.append(rbox("base_board", (mw, ml, .016), (0, 0, zb - .008), beech, r=.003, grain=1))
    # mattress + blanket
    m = mattress(mw - .01, ml - .01, .1, 0, 0, zb, sheet)
    nu, nv = int(.75 / .03), int(.7 / .03)
    u = np.linspace(-.375, .375, nu)
    v = np.linspace(-.55, .15, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    G = np.stack((U * .8, V, zb + .2 + .02 * np.sin(U * 9) + RNG.normal(0, .003, U.shape)), axis=-1)
    bl = LB.grid_obj("blanket", G, uv=np.stack((U / .27, V / .27), axis=-1))
    bl.data.materials.append(blanket)
    LB.cloth_sim(bl, [m] + parts, frames=40, mass=.3, tension=8, bending=.4, dist=.005)
    rumple(bl, .003, 7, 3)
    LB.thicken(bl, .012, 1, offset=1)
    pil = pillow("pillow", .38, .26, .07, sheet, (0, .4, zb + .1 + .035), (math.radians(-88), 0, .02), seed=91)
    META.update(name="Кроватка детская 120×60", style="scandinavian",
                tags=["детская", "для новорождённых", "120×60", "кроватка", "дерево"],
                description_ru="Деревянная кроватка для новорождённого под матрас 120×60: решётчатые борта, фигурные спинки, вязаный плед.",
                inspiration="classic slatted wooden baby cot with shaped end panels and a lower front rail",
                variants=variants(beech["orig"], [("white", "Белый", "#f1eee8", .5), ("grey", "Серый", "#a19f9a", .55),
                                                   ("walnut", "Орех", "#6a4a34", .55), ("ivory", "Слоновая кость", "#e9dfcc", .55),
                                                   ("sage", "Шалфей", "#a8b59c", .55)], "Бук", .6), clearance=600, rot=-90,
                type_proposed="crib")
    return [join("bed", parts + [m, bl, pil])]


def m_loft():
    """Loft bed 90 x 200 with a desk and shelves underneath, ladder at the right end."""
    wood = wood_primary("white_oak", "#efebe4")
    top = LB.wood("desk_top", "oak", None)
    sheet = sheet_mat("#f2f0ea")
    cover = LB.fabric("cover", "linen", "#5d6f80", nstr=1.0)
    D, L = 1.0, 2.08          # authored: X = depth (desk / ladder side +X), Y = length
    mw, ml = .9, 2.0
    p = .06
    H = 1.86
    zd = 1.4                  # sleeping deck
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"post_{sx}_{sy}", (p, p, H), (sx * (D / 2 - p / 2), sy * (L / 2 - p / 2), H / 2), wood, r=.008))
    for sx in (-1, 1):
        parts.append(rbox(f"rail_{sx}", (.03, L - 2 * p, .16), (sx * (D / 2 - .025), 0, zd), wood, r=.005, grain=1))
    for sy in (-1, 1):
        parts.append(rbox(f"end_{sy}", (D - 2 * p, .03, .16), (0, sy * (L / 2 - .03), zd), wood, r=.005, grain=0))
        for z in (1.66, 1.78):
            parts.append(rbox(f"endb_{sy}_{z}", (D - 2 * p, .024, .08), (0, sy * (L / 2 - p / 2), z), wood, r=.005, grain=0))
        parts.append(rbox(f"lowbar_{sy}", (D - 2 * p, .03, .06), (0, sy * (L / 2 - p / 2), .12), wood, r=.005, grain=0))
    parts += slats("slat", mw - .02, L - 2 * p - .01, zd - .04, wood, n=13)
    parts += guard_rail("grd_back", -L / 2 + p, L / 2 - p, -(D / 2 - .025), None, 1.74, wood, axis=1, h=.08)
    lad0, lad1 = L / 2 - p - .46, L / 2 - p - .02
    parts += guard_rail("grd_front", -L / 2 + p, lad0 - .03, D / 2 - .025, None, 1.74, wood, axis=1, h=.08)
    parts.append(rbox("grd_post", (.04, .05, 1.78 - zd), (D / 2 - .025, lad0 - .055, (1.78 + zd) / 2), wood, r=.006))
    parts += ladder("ladder", D / 2 + .01, lad0, lad1, 0, 1.84, wood, rung=.28)
    # desk: top spanning from the shelf unit to the right posts, modesty panel at the back
    sh_w = .42
    parts.append(rbox("desk_leg", (dd_ := .62, .03, .73), (D / 2 - dd_ / 2 - .01, lad0 - .095, .365), wood, r=.004, grain=2))
    y0 = -L / 2 + p + sh_w
    y1 = lad0 - .08
    dd = .62
    parts.append(rbox("desk_top", (dd, y1 - y0, .028), (D / 2 - dd / 2 - .01, (y0 + y1) / 2, .75), top, r=.004, grain=1))
    parts.append(rbox("desk_back", (.018, y1 - y0, .5), (-(D / 2 - p) + .02, (y0 + y1) / 2, .48), wood, r=.003, grain=1))
    parts.append(rbox("desk_rail", (.03, y1 - y0, .07), (D / 2 - .025, (y0 + y1) / 2, .7), wood, r=.004, grain=1))
    # shelf unit at the left end (open toward +X)
    sx0 = -L / 2 + p
    for k, z in enumerate((.02, .38, .75)):
        parts.append(rbox(f"shelf_{k}", (D - 2 * p - .01, sh_w, .022), (0, sx0 + sh_w / 2, z + .011), wood, r=.003, grain=0))
    parts.append(rbox("shelf_side", (D - 2 * p - .01, .022, .78), (0, sx0 + sh_w - .011, .39), wood, r=.003, grain=2))
    parts.append(rbox("shelf_back", (.012, sh_w, .76), (-(D / 2 - p) + .006, sx0 + sh_w / 2, .39), wood, r=.002))
    books = LB.book_mats(6, seed=2)
    # a few books on the shelf (simple blocks), rotated so spines face +X
    bx = []
    yb = sx0 + .03
    for i, (bw, bh, m) in enumerate(((.03, .26, books[0]), (.025, .24, books[1]), (.035, .27, books[2]), (.022, .22, books[3]), (.03, .25, books[4]))):
        bx.append(rbox(f"book{i}", (.2, bw, bh), (.15, yb + bw / 2, .402 + bh / 2), m, r=.002))
        yb += bw + .003
    bd = bedding(mw, ml - .04, zd - .02, L / 2 - p, parts, sheet, cover, mt=.15, pillow_tilt=-74, drop=.05, frame_box=((-D / 2, -L / 2), (D / 2, L / 2)), seed=12, cover_from=.48, foot_drop=.02, foot_gap=.03)
    META.update(name="Кровать-чердак 90×200 со столом", style="modern",
                tags=["чердак", "90×200", "детская", "подростковая", "со столом", "лестница"],
                description_ru="Кровать-чердак 90×200 с рабочим столом и открытым стеллажом под спальным местом, лестница сбоку.",
                inspiration="loft bed with a full-length desk and open shelving underneath",
                variants=variants(wood["orig"], [("oak", "Дуб", "#b48d62", .6), ("grey", "Серый", "#8f8f8c", .55),
                                                 ("black", "Чёрный", "#2b2826", .5), ("sage", "Шалфей", "#9caa90", .55),
                                                 ("walnut", "Орех", "#6a4a34", .55)], "Белый", .55), clearance=800, rot=-90,
                type_proposed="loft-bed")
    return [join("bed", parts + bx + bd)]


def m_metal_140():
    """140 x 200 black metal-tube bed (loft / industrial), headboard with vertical bars."""
    met = LB.plain("primary", "#262626", .42, metal=.85, slot="primary")
    met["orig"] = "#262626"
    sheet = sheet_mat("#efebe4")
    cover = LB.fabric("cover", "linen", "#b9876a", nstr=1.0)
    throw = LB.fabric("throw", "knit", "#e2dccf", nstr=1.2, size=256)
    W, L = 1.48, 2.06
    mw, ml = 1.4, 2.0
    r = .019
    parts = []
    xs = W / 2 - r
    for sy, h in ((1, 1.02), (-1, .52)):
        y = sy * (L / 2 - r)
        for sx in (-1, 1):
            parts.append(tube(f"post_{sx}_{sy}", [(sx * xs, y, 0), (sx * xs, y, h - r * 3)], r, met, segs=14))
            parts.append(LB.lathe(f"cap_{sx}_{sy}", [(0, 0), (r * 1.2, 0), (r * 1.25, .01), (r * .6, .03), (0, .035)], met,
                                  loc=(sx * xs, y, h - r * 3), segs=16))
            parts.append(LB.lathe(f"foot_{sx}_{sy}", [(0, 0), (r * 1.4, 0), (r * 1.4, .008), (r, .015), (0, .015)], met, loc=(sx * xs, y, 0), segs=16))
        zt = h - .07
        zb = .3 if sy > 0 else .32
        parts.append(tube(f"top_{sy}", [(-xs, y, zt), (xs, y, zt)], r * .8, met, segs=12))
        parts.append(tube(f"mid_{sy}", [(-xs, y, zb), (xs, y, zb)], r * .7, met, segs=12))
        n = 13 if sy > 0 else 9
        for i in range(n):
            x = -xs + (i + 1) * 2 * xs / (n + 1)
            parts.append(tube(f"bar_{sy}_{i}", [(x, y, zb), (x, y, zt)], .007, met, segs=8))
    for sx in (-1, 1):
        parts.append(rbox(f"rail_{sx}", (.04, L - 2 * r, .03), (sx * (xs - .005), 0, .27), met, r=.003, grain=1))
    parts += slats("slat", mw, L - .08, .275, LB.wood("slat_wood", "oak"), n=14)
    bd = bedding(mw, ml, .295, L / 2 - r * 2, parts, sheet, cover, mt=.22, throw=(throw, .45), seed=13, drop=.24)
    META.update(name="Кровать металлическая 140×200, лофт", style="industrial",
                tags=["двуспальная", "140×200", "металл", "лофт", "кованая"],
                description_ru="Металлическая кровать 140×200 в стиле лофт: каркас из чёрных труб, решётчатые спинки, деревянные ламели.",
                inspiration="black tubular steel bed with vertical-bar head- and footboard",
                variants=variants("#262626", [("white", "Белый", "#ecebe7", .45), ("bronze", "Бронза", "#6b5440", .4),
                                              ("gold", "Золото", "#b08a4e", .3), ("graphite", "Графит", "#4f5357", .4),
                                              ("sage", "Шалфей", "#8b9783", .5)], "Чёрный", .42), clearance=600)
    return [join("bed", parts + bd)]


MODELS = {
    "bed-single-90-oak": m_single_wood,
    "bed-120-arched-boucle": m_single_120,
    "bed-140-capitone": m_double_140,
    "bed-140-metal-loft": m_metal_140,
    "bed-160-channel-tall": m_double_160,
    "bed-160-storage-drawers": m_storage_160,
    "bed-160-platform-japandi": m_platform_low,
    "bed-180-king-wingback": m_king_wingback,
    "bed-200-walnut-slatted": m_200_walnut,
    "bed-bunk-90": m_bunk,
    "bed-kids-house-80": m_kids_house,
    "bed-crib-120x60": m_crib,
    "bed-loft-90-desk": m_loft,
}


# =========================================================================== export
def export(asset_id, roots, out):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/beds/blender_beds.py"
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
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(MODELS)
    for asset_id in only:
        LB.reset()
        META.clear()
        roots = MODELS[asset_id]()
        rot = META.pop("rot", 0)
        if rot:
            R = Matrix.Rotation(math.radians(rot), 4, "Z")
            for o in roots:
                o.data.transform(R)
                o.location = R @ o.location
        lo, hi = LB.bounds(roots)
        sh = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
        for o in roots:
            o.location += sh
        meta = dict(META)
        meta["textures"] = LB.used_textures()
        export(asset_id, roots, out / f"{asset_id}.glb")
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("BEDS_BUILT", asset_id, [round((hi[i] - lo[i]) * 1000) for i in range(3)], flush=True)


if __name__ == "__main__":
    main()

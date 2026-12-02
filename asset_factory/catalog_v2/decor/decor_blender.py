"""RoomFit catalog v2 — DECOR (Декор): Blender builds of plants, rugs, lighting, mirrors, curtains, TVs, art, pouf, vase.

    asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/decor/decor_blender.py -- <raw_dir> [--only id,id]

Normally run by build.py next to this file. Writes <raw_dir>/<id>.glb (unoptimised) and <id>.meta.json.

Authoring axes = Blender: X right, -Y = FRONT (glTF +Z), Z up, metres.
Pivots: floor items = bottom centre of the footprint; wall items = bottom centre of the BACK face
(back face on y = 0, the item extends toward -Y); ceiling items = top centre (ceiling attachment at z = 0,
geometry hangs below). Helpers (materials from Poly Haven CC0 scans, lathe / tube / rbox, cloth) are reused
from asset_factory/landing_build_v2.py; leaf, rug and art textures are procedural (numpy), so every texture is
original and CC0.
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

PH = LB.PH
META = {}
SRC = set()          # Poly Haven ids used by the current build
rng = np.random.default_rng(7)
GEN = "asset_factory/catalog_v2/decor/decor_blender.py"


# =========================================================================== small utils
def srgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def mesh_from(name, verts, faces, uvs=None, mat=None, smooth=True):
    """Mesh from numpy verts (N,3), faces (list of tuples), per-vertex uvs (N,2)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    me.update()
    if uvs is not None:
        me.uv_layers.new(name="UVMap")
        vi = np.empty(len(me.loops), int)
        me.loops.foreach_get("vertex_index", vi)
        me.uv_layers[0].data.foreach_set("uv", np.asarray(uvs, float)[vi].reshape(-1))
    o = LB.new_obj(name, me)
    if mat is not None:
        me.materials.append(mat)
    if smooth:
        me.shade_smooth()
    return o


class Acc:
    """Accumulates quads/tris (+uvs) for one material, then emits one object."""
    def __init__(self):
        self.V, self.F, self.U, self.n = [], [], [], 0

    def add(self, V, F, U):
        V = np.asarray(V, float)
        self.V.append(V)
        self.U.append(np.asarray(U, float))
        self.F += [tuple(int(i) + self.n for i in f) for f in F]
        self.n += len(V)

    def obj(self, name, mat, smooth=True):
        if not self.V:
            return None
        return mesh_from(name, np.concatenate(self.V), self.F, np.concatenate(self.U), mat, smooth)


def grid_faces(nu, nv, close_u=False):
    F = []
    for i in range(nu if close_u else nu - 1):
        i2 = (i + 1) % nu
        for j in range(nv - 1):
            F.append((i * nv + j, i2 * nv + j, i2 * nv + j + 1, i * nv + j + 1))
    return F


def blur(a, r):
    """Cheap separable box blur (wraps)."""
    out = a.copy()
    for ax in (0, 1):
        acc = np.zeros_like(out)
        for k in range(-r, r + 1):
            acc += np.roll(out, k, axis=ax)
        out = acc / (2 * r + 1)
    return out


def value_noise(h, w, cell, seed, octaves=3):
    """Smooth value noise (h, w) in ~[-1, 1], `cell` = feature size in px."""
    g = np.random.default_rng(seed)
    out = np.zeros((h, w))
    amp, total = 1.0, 0.0
    for _ in range(octaves):
        gh, gw = int(h / cell) + 3, int(w / cell) + 3
        G = g.normal(0, 1, (gh, gw))
        ys, xs = np.arange(h) / cell, np.arange(w) / cell
        A = np.array([np.interp(xs, np.arange(gw), r) for r in G])
        A = np.array([np.interp(ys, np.arange(gh), c) for c in A.T]).T
        out += amp * A
        total += amp
        amp *= .5
        cell = max(1.0, cell / 2)
    return out / total


def normal_from_height(Hm, k):
    gy, gx = np.gradient(Hm)
    n = np.stack([-gx * k, -gy * k, np.ones_like(Hm)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return np.concatenate([n * .5 + .5, np.ones_like(Hm)[..., None]], -1).astype(np.float32)


def rgba(rgb, a=None):
    a = np.ones(rgb.shape[:2]) if a is None else a
    return np.concatenate([np.clip(rgb, 0, 1), a[..., None]], -1).astype(np.float32)


def tex_mat(name, alb, nrm=None, rough=.6, metal=0.0, nstr=1.0, tint=None, slot=None, alpha_clip=False, two_sided=False,
            sheen=0.0, coat=0.0, emit=0.0):
    """Material from generated images (row 0 = v 0). `tint` -> multiply (baseColorFactor) so the albedo acts as a
    neutral detail map (primary materials)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = slot or name
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    link = nt.links.new
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = LB.image_from(name + "_alb", alb)
    if alpha_clip:
        ta.image.alpha_mode = "STRAIGHT"
    if tint:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        mix.inputs[6].default_value = LB.lin(tint)
        link(ta.outputs["Color"], mix.inputs[7])
        link(mix.outputs[2], b.inputs["Base Color"])
        mat["orig"] = tint
    else:
        link(ta.outputs["Color"], b.inputs["Base Color"])
    if alpha_clip:
        # keep the alpha channel in the packed image
        img = ta.image
        h, w = alb.shape[:2]
        im2 = bpy.data.images.new(name + "_albA", w, h, alpha=True)
        im2.pixels.foreach_set(np.ascontiguousarray(alb, np.float32).reshape(-1))
        im2.pack()
        ta.image = im2
        bpy.data.images.remove(img)
        r = nt.nodes.new("ShaderNodeMath")
        r.operation = "ROUND"
        link(ta.outputs["Alpha"], r.inputs[0])
        link(r.outputs[0], b.inputs["Alpha"])
        try:
            mat.surface_render_method = "DITHERED"
        except AttributeError:
            pass
    if nrm is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = LB.image_from(name + "_nrm", nrm, "Non-Color")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nstr
        link(tn.outputs["Color"], nm.inputs["Color"])
        link(nm.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if sheen:
        b.inputs["Sheen Weight"].default_value = 1
        b.inputs["Sheen Tint"].default_value = (sheen, sheen, sheen, 1)
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = .08
    if emit:
        link(ta.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    mat.use_backface_culling = not two_sided
    return mat


def ph_tex(*ids):
    SRC.update(ids)


def ceramic_mat(name, color, rough=.55, slot=None, coat=.15):
    """Matte glazed ceramic: Poly Haven plaster scan as a faint detail map (re-colourable)."""
    ph_tex("plaster_grey_04")
    m = LB.pbr(name, "plaster_grey_04", color, rough=rough / .8, nstr=.25, size=512, slot=slot, coat=coat, contrast=.35)
    LB.TILE[m.name] = .6
    return m


def concrete_mat(name, color, slot=None):
    ph_tex("concrete_floor_01")
    m = LB.pbr(name, "concrete_floor_01", color, rough=1.0, nstr=.6, size=512, slot=slot, contrast=.7)
    LB.TILE[m.name] = .8
    return m


def fabric(name, kind, color, slot=None, **kw):
    ph_tex(LB.FAB[kind][0])
    return LB.fabric(name, kind, color, slot=slot, **kw)


def wood(name, kind, color=None, slot=None, **kw):
    ph_tex(LB.WOOD[kind][0])
    return LB.wood(name, kind, color, slot=slot, **kw)


def metal(name, color, rough=.3, slot=None):
    return LB.plain(name, color, rough, 1, slot=slot)


def variants(*items):
    """items: (id, name_ru, color, roughness); first must be `original`."""
    return [{"id": i, "name": n, "color": c, "roughness": r} for i, n, c, r in items]


def soil_mat():
    alb = np.ones((256, 256, 3)) * srgb("#3a2c22")
    n = value_noise(256, 256, 6, 3, 3)
    alb *= (1 + .35 * n)[..., None]
    peb = (value_noise(256, 256, 3, 5, 1) > .55)
    alb[peb] = srgb("#8d7f70") * (1 + .2 * n[peb, None])
    Hm = n * 2 + peb * 1.5
    return tex_mat("soil", rgba(alb), normal_from_height(Hm, 3), rough=.95)


def pot_lathe(name, profile_out, wall, mat, soil_z, segs=64, soil=True, inner_mat=None):
    """Planter: outer profile (r, z) bottom->rim, wall thickness; returns objects (pot + soil disc)."""
    prof = [(0, 0)] + list(profile_out)
    r_rim, z_rim = profile_out[-1]
    inner = [(r_rim - wall, z_rim - .002), (r_rim - wall, soil_z)]
    pts = prof + [(r_rim - wall * .5, z_rim + .003)] + inner + [(0, soil_z)]
    o = LB.lathe(name, pts, mat, segs=segs, smooth="sharp", sharp=40)
    out = [o]
    if soil:
        sm = soil_mat()
        out.append(LB.lathe(name + "_soil", [(0, soil_z + .006), (r_rim - wall - .002, soil_z + .001), (r_rim - wall - .002, soil_z - .01)],
                            sm, segs=segs, smooth="smooth"))
        LB.box_uv(out[-1], .25, 2)
    return out


# =========================================================================== leaves
def leaf_tex(kind, H=1024, W=512, seed=0):
    """Procedural leaf albedo (RGBA, alpha = shape) + normal. Leaf axis = image v (0 = base), x across."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    y = (yy + .5) / H
    x = ((xx + .5) / W - .5) * 2
    ax = np.abs(x)
    n1 = value_noise(H, W, 40, seed + 1, 3)
    n2 = value_noise(H, W, 6, seed + 2, 2)
    vein = np.zeros_like(x)
    alpha = np.zeros_like(x, bool)
    if kind == "monstera":
        a = .97 * np.clip(1 - ((y - .5) / .5) ** 2, 0, 1) ** .42
        a *= np.clip(1 - np.maximum(0, y - .82) * 2.2, 0, 1)
        inside = ax < a
        notch = (y < .17) & (ax < (.17 - y) * 1.3)
        t = (y - .16) - .3 * ax
        N = 9
        k = (t + .2) / .95 * N
        f = k - np.floor(k)
        rel = ax / np.maximum(a, 1e-3)
        slit_w = .05 + .1 * np.clip(rel - .45, 0, 1) + .015 * n1
        slit = (rel > .46 + .08 * n1) & (np.abs(f - .5) < slit_w) & (t > -.15) & (t < .66)
        holes = (((rel - .26) / .06) ** 2 + ((f - .5) / .14) ** 2 < 1) & (np.floor(k) % 2 == 1) & (t > -.05) & (t < .55)
        alpha = inside & ~notch & ~slit & ~holes
        mid = np.exp(-(x / (.016 * (1.2 - y))) ** 2) * (y > .14)
        rib = np.exp(-(np.minimum(f, 1 - f) / .025) ** 2) * (t > -.18) * (rel < .95)
        vein = mid + .55 * rib
        base, vcol = srgb("#24461d"), srgb("#5c7a37")
    elif kind == "fiddle":
        a = .96 * np.sin(np.pi * np.clip(y, 0, 1)) ** .55 * (.55 + .6 * y) / 1.05
        a *= 1 + .035 * np.sin(y * 42 + n1 * 3) * (y > .25)
        a *= np.clip(1 - np.maximum(0, y - .93) * 9, 0, 1)
        alpha = ax < np.clip(a, 0, .97)
        t = y - .3 * ax
        k = t * 11
        f = k - np.floor(k)
        mid = np.exp(-(x / (.022 * (1.3 - y))) ** 2)
        rib = np.exp(-(np.minimum(f, 1 - f) / .03) ** 2) * (ax > .02)
        net = np.exp(-(np.abs(n2) / .05) ** 2) * .3
        vein = mid * 1.2 + .6 * rib + net
        base, vcol = srgb("#2a4a1c"), srgb("#a8b56a")
    elif kind == "heart":     # pothos: cordate, golden variegation
        a = .92 * np.clip(np.sin(np.pi * np.clip(y, 0, 1) ** .8), 0, 1) ** .75
        a *= np.clip(1 - np.maximum(0, y - .85) * 3.5, 0, 1)
        notch = (y < .12) & (ax < (.12 - y) * 1.6)
        alpha = (ax < a) & ~notch
        t = y - .35 * ax
        k = t * 5
        f = k - np.floor(k)
        mid = np.exp(-(x / .018) ** 2) * (y > .1)
        rib = np.exp(-(np.minimum(f, 1 - f) / .035) ** 2)
        vein = mid + .35 * rib
        base, vcol = srgb("#3d6a24"), srgb("#c9c46a")
    elif kind == "round":     # eucalyptus: round, glaucous
        r = np.hypot(x, (y - .5) * 2)
        alpha = r < .96 + .02 * n1
        mid = np.exp(-(x / .02) ** 2) * (y > .05) * (y < .95) * .6
        vein = mid
        base, vcol = srgb("#5f7a68"), srgb("#8fa393")
    elif kind == "oval":      # rubber plant / generic glossy ovate
        a = .95 * np.clip(np.sin(np.pi * np.clip(y, 0, 1)), 0, 1) ** .7
        a *= np.clip(1 - np.maximum(0, y - .9) * 6, 0, 1)
        alpha = ax < a
        t = y - .12 * ax
        k = t * 22
        f = k - np.floor(k)
        mid = np.exp(-(x / .02) ** 2)
        rib = np.exp(-(np.minimum(f, 1 - f) / .06) ** 2) * .25
        vein = mid + rib
        base, vcol = srgb("#1f3a1a"), srgb("#8f6b4a")
    tone = 1 + .12 * n1 + .05 * n2 + .08 * (y - .5)
    edge = np.clip(ax / np.maximum(np.max(ax * alpha, axis=1, keepdims=True), 1e-3), 0, 1) ** 4
    rgb = base[None, None, :] * tone[..., None] * (1 + .15 * edge[..., None])
    if kind == "heart":
        varieg = np.clip((value_noise(H, W, 14, seed + 9, 3) * 2.5 - .4), 0, 1) * np.clip(1 - np.abs(np.sin((t * 9 + .3 * n1) * np.pi)) * 1.2, 0, 1)
        rgb = rgb * (1 - .75 * varieg[..., None]) + srgb("#d8cf7a") * .75 * varieg[..., None]
    v = np.clip(vein, 0, 1)[..., None]
    rgb = rgb * (1 - .5 * v) + vcol * .5 * v
    Hm = -np.clip(vein, 0, 1.5) * 1.2 + .15 * n2
    return rgba(rgb, alpha.astype(np.float64)), normal_from_height(blur(Hm, 1), 6)


def leaf_material(name, kind, seed=0, rough=.42, size=(1024, 512)):
    alb, nrm = leaf_tex(kind, *size, seed=seed)
    return tex_mat(name, alb, nrm, rough=max(rough, .5), nstr=.6, alpha_clip=True, two_sided=True, coat=0)


def leaf_quads(acc, base, axis, up, L, W, droop=.15, fold=.1, curl=0.0, twist=0.0, nu=5, nv=8):
    """One leaf grid into `acc`: base = petiole attach, axis = leaf direction, up = approx leaf normal."""
    e1 = Vector(axis).normalized()
    e3 = Vector(up)
    e3 = (e3 - e1 * e3.dot(e1)).normalized()
    e2 = e3.cross(e1)
    us = np.linspace(-1, 1, nu)
    vs = np.linspace(0, 1, nv)
    V, U = [], []
    for u in us:
        for v in vs:
            z = -droop * v * v * L + fold * abs(u) * W / 2 * (.4 + .6 * math.sin(math.pi * min(1, v * 1.1))) + twist * u * v * W / 2
            z += curl * (v ** 3) * L
            p = Vector(base) + e1 * (v * L) + e2 * (u * W / 2) + e3 * z
            V.append(tuple(p))
            U.append(((u + 1) / 2, v))
    acc.add(V, grid_faces(nu, nv), U)


# =========================================================================== plants
def build_plant_monstera():
    pot_c = "#e8e2d6"
    pot = ceramic_mat("primary", pot_c, .6, "primary")
    R, Hp = .2, .40
    prof = [(R * .86, 0), (R * .9, .006), (R * .97, .05), (R, .12), (R, Hp - .01), (R - .004, Hp)]
    objs = pot_lathe("pot", prof, .012, pot, Hp - .045)
    # foot ring (oak) under the pot
    oak = wood("oak", "oak", None)
    objs.append(LB.lathe("foot", [(0, -.03), (R * .72, -.03), (R * .74, -.026), (R * .74, -.004), (R * .72, 0), (0, 0)], oak, segs=48))
    stem_m = LB.plain("stem", "#4f6a32", .6)
    leaf_m = leaf_material("leaf_monstera", "monstera", 3)
    acc = Acc()
    stems = []
    soil = Hp - .04
    n = 11
    for i in range(n):
        ang = i * 2.39996 + rng.uniform(-.2, .2)
        tall = .45 + .6 * (i / n) + rng.uniform(-.06, .06)
        lean = .12 + .22 * rng.uniform(.4, 1) * (1 - i / n * .6)
        d = Vector((math.cos(ang), math.sin(ang), 0))
        p0 = Vector((d.x * .03, d.y * .03, soil))
        tip = p0 + d * lean * tall * 1.2 + Vector((0, 0, tall))
        ctrl = p0 + Vector((0, 0, tall * .55)) + d * lean * .2
        pts = []
        for t in np.linspace(0, 1, 10):
            q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * ctrl + t * t * tip
            pts.append(tuple(q))
        stems.append(LB.tube(f"petiole_{i}", pts, .0065 - .002 * (i / n), stem_m, segs=8))
        L = .44 + .16 * (1 - abs(i / n - .5) * 2) + rng.uniform(-.04, .04)
        axis = d * .85 + Vector((0, 0, .1 + .25 * (i / n) + rng.uniform(-.1, .1)))
        up = Vector((0, 0, 1)) - d * .4
        base = Vector(tip) - axis.normalized() * (.16 * L)
        leaf_quads(acc, base, axis, up, L, L * .92, droop=.3, fold=.14, twist=rng.uniform(-.12, .12), nu=9, nv=11)
    objs += stems
    objs.append(acc.obj("leaves", leaf_m))
    META.update(name="Монстера в напольном кашпо", type="plant", tags=["растение", "крупное", "монстера", "напольное"],
                style="modern", clearance_mm=0,
                description_ru="Крупная монстера (~1,2 м) с резными листьями в керамическом кашпо Ø40 см на дубовой подставке.",
                inspiration="Large split-leaf floor plant in a cylindrical matte ceramic planter on a low wooden foot ring",
                variants=variants(("original", "Молочная керамика", pot_c, .6), ("terracotta", "Терракота", "#b86a48", .75),
                                  ("graphite", "Графит", "#45474a", .55), ("sage", "Шалфей", "#9aa58e", .6), ("sand", "Песочный", "#cdb89a", .65)))
    return objs


def build_plant_fiddle():
    pot_c = "#9d9a94"
    pot = concrete_mat("primary", pot_c, "primary")
    R, Hp = .21, .42
    prof = [(R * .78, 0), (R * .8, .004), (R * .97, Hp - .03), (R, Hp - .008), (R - .003, Hp)]
    objs = pot_lathe("pot", prof, .016, pot, Hp - .05)
    bark = LB.pbr("bark", None, "#6b5a47", .85)
    leaf_m = leaf_material("leaf_fiddle", "fiddle", 5, rough=.35)
    acc = Acc()
    soil = Hp - .045
    # trunk: gently S-curved, then three branches
    trunk = [(0, 0, soil - .02)]
    top_h = 1.05
    for t in np.linspace(0, 1, 12)[1:]:
        trunk.append((.025 * math.sin(t * 2.4), .015 * math.sin(t * 3.1), soil + top_h * t))
    parts = [LB.tube("trunk", trunk, .018, bark, segs=10)]
    branches = [trunk]
    for k, (ang, ln) in enumerate(((0.3, .38), (2.4, .42), (4.3, .34))):
        p0 = Vector(trunk[-3 - k])
        d = Vector((math.cos(ang), math.sin(ang), 1.6)).normalized()
        pts = [tuple(p0 + d * ln * t + Vector((0, 0, -.06 * t * t))) for t in np.linspace(0, 1, 7)]
        parts.append(LB.tube(f"branch_{k}", pts, .011, bark, segs=8))
        branches.append(pts)
    # leaves along the upper trunk and branches (alternate, spiralling, larger at the bottom)
    count = 0
    for bi, br in enumerate(branches):
        P = np.array(br)
        seglen = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        Ltot = seglen[-1]
        start = .45 if bi == 0 else .1
        nleaf = 14 if bi == 0 else 9
        for j in range(nleaf):
            s = (start + (1 - start) * (j + .5) / nleaf) * Ltot
            idx = np.searchsorted(seglen, s)
            idx = min(max(idx, 1), len(P) - 1)
            tt = (s - seglen[idx - 1]) / max(1e-6, seglen[idx] - seglen[idx - 1])
            p = Vector(P[idx - 1] + (P[idx] - P[idx - 1]) * tt)
            ang = count * 2.39996
            count += 1
            d = Vector((math.cos(ang), math.sin(ang), 0))
            frac = j / nleaf
            L = (.34 - .1 * frac) * rng.uniform(.88, 1.08)
            axis = d + Vector((0, 0, .55 + .5 * frac + rng.uniform(-.15, .15)))
            up = Vector((0, 0, 1)) - d * .5
            leaf_quads(acc, p + d * .012, axis, up, L, L * .78, droop=.18, fold=.1, curl=.05, twist=rng.uniform(-.12, .12), nu=6, nv=8)
    objs += parts
    objs.append(acc.obj("leaves", leaf_m))
    META.update(name="Фикус лировидный в бетонном кашпо", type="plant", tags=["растение", "крупное", "фикус", "дерево", "напольное"],
                style="modern", clearance_mm=0,
                description_ru="Деревце фикуса лировидного ~1,5 м с крупными глянцевыми листьями в конусном кашпо под бетон Ø42 см.",
                inspiration="Fiddle-leaf fig standard tree in a tapered concrete-look planter",
                variants=variants(("original", "Серый бетон", pot_c, .9), ("white", "Белый", "#e9e6df", .8),
                                  ("anthracite", "Антрацит", "#3d3f42", .85), ("clay", "Глина", "#b98a6a", .9)))
    return objs


def ph_foliage(mid, drop=("pot", "ground"), dirt_ratio=.08):
    objs = LB.import_ph(mid)
    ph_tex()
    SRC.add(mid)
    keep, dirt = [], None
    for o in objs:
        if o.name.split('.')[0].rsplit('_', 1)[-1] in drop:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        if "dirt" in o.name or "pebbles" in o.name:
            if len(o.data.polygons) > 4000:
                m = o.modifiers.new("dec", "DECIMATE")
                m.ratio = dirt_ratio
                LB.apply_mods(o)
            dirt = o
        keep.append(o)
    return keep, dirt


def fit_into_pot(objs, dirt, inner_r, soil_z, scale=None):
    lo, hi = LB.bounds([dirt])
    r = max(hi[0] - lo[0], hi[1] - lo[1]) / 2
    s = scale or inner_r / r
    c = np.array(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2]))
    M = Matrix.Translation((0, 0, soil_z)) @ Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation(Vector(-c))
    for o in objs:
        o.data.transform(M)
        o.data.update()
    return s


def build_plant_medium():
    """Arrowhead vine (Poly Haven scan foliage) re-potted in a ribbed ceramic pot on a mid-century plant stand."""
    pot_c = "#d9d3c7"
    pot = ceramic_mat("primary", pot_c, .5, "primary")
    oak = wood("oak", "oak", None)
    leg_h = .30
    R, Hp = .135, .23
    prof = [(R * .7, 0), (R * .74, .004), (R * .95, .06), (R, .12), (R * .98, Hp - .01), (R * .96, Hp)]
    pot_objs = pot_lathe("pot", prof, .01, pot, Hp - .03, soil=False)
    # vertical ribs on the pot (fluted ceramic)
    o = pot_objs[0]
    P = LB.verts_np(o)
    rr = np.hypot(P[:, 0], P[:, 1])
    th = np.arctan2(P[:, 1], P[:, 0])
    outer = rr > (R * .6)
    k = 1 + .025 * np.abs(np.sin(th * 16)) ** .5 * outer * (P[:, 2] > .01) * (P[:, 2] < Hp - .012)
    P[:, 0] *= k
    P[:, 1] *= k
    LB.set_verts(o, P)
    o.data.transform(Matrix.Translation((0, 0, leg_h)))
    parts = [o]
    # stand: ring + 4 splayed legs
    parts.append(LB.lathe("ring", [(R * .78, leg_h - .02), (R * .9, leg_h - .02), (R * .9, leg_h), (R * .78, leg_h)], oak, segs=48))
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        top = (math.cos(a) * R * .84, math.sin(a) * R * .84, leg_h + .05)
        bot = (math.cos(a) * (R + .06), math.sin(a) * (R + .06), 0)
        parts.append(LB.leg(f"leg_{i}", top, bot, .011, .008, oak))
    leaves, dirt = ph_foliage("potted_plant_02")
    s = fit_into_pot(leaves, dirt, R - .012, leg_h + Hp - .03)
    lo, hi = LB.bounds(leaves)
    META.update(name="Растение среднее на подставке", type="plant", tags=["растение", "среднее", "подставка", "сингониум"],
                style="mid-century", clearance_mm=0,
                description_ru="Сингониум в рифлёном керамическом горшке на дубовой подставке на ножках; высота около 1 м.",
                inspiration="Medium leafy houseplant in a fluted ceramic pot on a four-legged wooden plant stand",
                variants=variants(("original", "Слоновая кость", pot_c, .5), ("black", "Чёрный матовый", "#2c2c2e", .6),
                                  ("terracotta", "Терракота", "#b5694a", .7), ("blue", "Синий глазурь", "#4a6080", .35), ("olive", "Олива", "#7c7d58", .55)),
                notes=f"Poly Haven foliage scaled x{s:.2f}")
    return parts + leaves


def build_plant_succulent():
    pot_c = "#efece6"
    pot = ceramic_mat("primary", pot_c, .45, "primary")
    R, Hp = .07, .11
    prof = [(R * .8, 0), (R * .86, .004), (R, .02), (R, Hp - .004), (R - .002, Hp)]
    parts = pot_lathe("pot", prof, .006, pot, Hp - .016, soil=True)
    # saucer
    parts.append(LB.lathe("saucer", [(0, 0), (R * 1.05, 0), (R * 1.18, .002), (R * 1.22, .014), (R * 1.18, .016), (R * 1.05, .006), (0, .006)], pot, segs=64))
    for o in parts[:2]:
        o.data.transform(Matrix.Translation((0, 0, .006)))
    leaves, dirt = ph_foliage("potted_plant_04")
    s = fit_into_pot(leaves, dirt, R - .007, .006 + Hp - .006)
    s2 = 1.25
    rim = .006 + Hp
    for o in leaves:
        o.data.transform(Matrix.Translation((0, 0, .006 + Hp - .016)) @ Matrix.Diagonal((s2, s2, s2, 1)) @ Matrix.Translation((0, 0, -(.006 + Hp - .006))))
        if o is dirt:
            continue
        P = LB.verts_np(o)       # keep the lowest leaves inside the pot wall (no clipping through the ceramic)
        r_ = np.hypot(P[:, 0], P[:, 1])
        lim = np.where(P[:, 2] < rim + .004, R - .009, np.inf)
        k = np.minimum(1, lim / np.maximum(r_, 1e-6))
        P[:, 0] *= k
        P[:, 1] *= k
        LB.set_verts(o, P)
    leaves = [o for o in leaves if o is not dirt]
    bpy.data.objects.remove(dirt, do_unlink=True)
    s *= s2
    META.update(name="Суккулент в горшке", type="plant", tags=["растение", "маленькое", "суккулент", "настольное"],
                style="minimal", clearance_mm=0,
                description_ru="Хавортия в маленьком керамическом горшке с поддоном — для полки, подоконника или стола.",
                inspiration="Small striped succulent in a straight-sided ceramic pot with a saucer",
                variants=variants(("original", "Белый", pot_c, .45), ("pink", "Пудровый", "#d9b8aa", .5), ("black", "Чёрный", "#2d2d2f", .5),
                                  ("speckle", "Песочный", "#cbbfa8", .6), ("green", "Шалфей", "#9ba893", .5)),
                notes=f"Poly Haven haworthia scan scaled x{s:.2f}")
    return parts + leaves


def build_plant_hanging():
    """Pothos in a ceramic bowl hung from the ceiling on three cords. Pivot = ceiling point (top centre)."""
    pot_c = "#e6ddd0"
    pot = ceramic_mat("primary", pot_c, .55, "primary")
    cord = fabric("cord", "jute", "#cdb995", nstr=.6)
    brass = metal("brass", "#c3a06a", .3)
    drop_pot = .78
    R, Hp = .11, .12
    z0 = -drop_pot - Hp
    prof = [(R * .4, 0), (R * .65, .006), (R * .9, .035), (R, .075), (R * .99, Hp)]
    parts = pot_lathe("pot", prof, .008, pot, Hp - .02)
    for o in parts:
        o.data.transform(Matrix.Translation((0, 0, z0)))
    parts.append(LB.lathe("hook", [(0, -.012), (.035, -.012), (.037, -.008), (.035, 0), (0, 0)], brass, segs=32))
    parts.append(LB.tube("hook_ring", [(.015 * math.cos(a), 0, -.03 + .015 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)], .003, brass, segs=6, closed=True))
    parts.append(LB.lathe("knot", [(0, -.07), (.012, -.068), (.014, -.055), (.008, -.045), (0, -.044)], cord, segs=16))
    for i in range(3):
        a = i * 2 * math.pi / 3 + .3
        bot = (math.cos(a) * (R + .004), math.sin(a) * (R + .004), z0 + Hp * .8)
        mid = (math.cos(a) * R * .55, math.sin(a) * R * .55, z0 + Hp + .25)
        parts.append(LB.tube(f"cord_{i}", [(0, 0, -.06), mid, bot, (math.cos(a) * R * .9, math.sin(a) * R * .9, z0 + .02)], .0035, cord, segs=6))
    # trailing vines with heart leaves
    vine_m = LB.plain("vine", "#5d7a35", .6)
    leaf_m = leaf_material("leaf_pothos", "heart", 8, rough=.45, size=(512, 512))
    acc = Acc()
    soil = z0 + Hp - .015
    for v in range(9):
        a = v * 2 * math.pi / 9 + rng.uniform(-.2, .2)
        d = Vector((math.cos(a), math.sin(a), 0))
        length = rng.uniform(.25, .85)
        pts = [Vector((d.x * .03, d.y * .03, soil + .02))]
        pts.append(Vector((d.x * (R - .01), d.y * (R - .01), soil + .06)))
        pts.append(Vector((d.x * (R + .05), d.y * (R + .05), soil + .02)))
        n = 8
        for k in range(1, n + 1):
            t = k / n
            side = Vector((-d.y, d.x, 0)) * math.sin(t * 5 + v) * .03
            pts.append(Vector((d.x * (R + .06 + .04 * t), d.y * (R + .06 + .04 * t), soil - length * t)) + side)
        parts.append(LB.tube(f"vine_{v}", [tuple(p) for p in pts], .0025, vine_m, segs=5))
        P = [np.array(p) for p in pts]
        for k in range(1, len(P) - 1):
            for side in (-1, 1):
                if rng.uniform() < .25:
                    continue
                p = Vector(P[k])
                tdir = Vector(P[k + 1] - P[k - 1]).normalized()
                outw = Vector((d.x, d.y, 0))
                lat = tdir.cross(outw).normalized() * side
                axis = outw * .9 + lat * .5 + Vector((0, 0, rng.uniform(-.4, .2)))
                L = rng.uniform(.06, .095) * (1.15 if k < 4 else 1)
                leaf_quads(acc, p, axis, outw * -.2 + Vector((0, 0, 1)), L, L * .85, droop=.2, fold=.15, nu=4, nv=5)
    parts.append(acc.obj("leaves", leaf_m))
    META.update(name="Подвесное растение (сциндапсус)", type="plant", installation="ceiling", elevation_mm=0, pivot="top_center",
                tags=["растение", "подвесное", "кашпо", "потолок"], style="boho", clearance_mm=0,
                description_ru="Сциндапсус со свисающими плетями в керамической чаше на джутовых шнурах с латунным потолочным крюком.",
                inspiration="Trailing golden pothos in a ceramic bowl hanging on three natural cords",
                variants=variants(("original", "Кремовый", pot_c, .55), ("terracotta", "Терракота", "#b86d4c", .7), ("white", "Белый", "#f1efea", .45),
                                  ("charcoal", "Графит", "#3c3d40", .55)))
    return parts


# =========================================================================== rugs
def rug_texture(kind, w, d, px=1024, seed=5):
    """Albedo (neutral detail, tinted by baseColorFactor) and normal for a rug field, row 0 = v 0 (front edge)."""
    g = np.random.default_rng(seed)
    if w >= d:
        pw, ph = px, max(64, int(round(px * d / w / 8)) * 8)
    else:
        ph, pw = px, max(64, int(round(px * w / d / 8)) * 8)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float64)
    X, Y = (xx + .5) / pw * w, (yy + .5) / ph * d
    E = np.minimum(np.minimum(X, w - X), np.minimum(Y, d - Y))     # distance to edge (m)
    heather = value_noise(ph, pw, 3, seed, 2) * .05 + value_noise(ph, pw, 60, seed + 1, 2) * .035
    tuft = g.normal(0, 1, (ph, pw))
    tone = np.ones((ph, pw)) * .9 + heather
    col = np.ones((ph, pw, 3))
    Hm = blur(tuft, 1) * .6
    if kind == "border":       # low-pile wool, tonal double border + abrash
        abrash = np.sin(Y / d * 7 + value_noise(ph, pw, 80, seed + 3, 1) * 2) * .025
        tone += abrash
        b1 = (E > .1) & (E < .16)
        b2 = (E > .2) & (E < .215)
        tone = tone * np.where(b1, .78, 1) * np.where(b2, .72, 1)
        Hm += b1 * -.6 + b2 * -.8           # carved border (high-low pile)
        hue = np.where(b1[..., None], srgb("#c8b8a0") / srgb("#d8ccb8"), 1)
        col = col * hue
    elif kind == "lattice":    # Berber-style: cream field with irregular dark diamond lattice
        cx, cy = X - w / 2, Y - d / 2
        sx, sy = .36, .5
        jit = value_noise(ph, pw, 140, seed + 4, 2) * .05
        jit2 = value_noise(ph, pw, 140, seed + 7, 2) * .05
        u = (cx / sx + cy / sy) + jit
        v = (cx / sx - cy / sy) + jit2
        du = np.abs(u - np.round(u))
        dv = np.abs(v - np.round(v))
        wid = .024 + .004 * value_noise(ph, pw, 50, seed + 5, 2)
        line = np.clip((wid - np.minimum(du, dv)) / .008, 0, 1) * (E > .1)
        frame = (np.abs(E - .085) < .006).astype(float)
        line = np.maximum(line, frame)
        line *= .85 + .15 * value_noise(ph, pw, 4, seed + 6, 1)
        tone = tone * (1 - .68 * line)
        Hm -= line * .5
        col = col * (1 - line[..., None] * (1 - srgb("#3a3330") / srgb("#d7cfc2")) * .0)
        ends = (np.minimum(Y, d - Y) < .04)
        tone = tone * np.where(ends, .93, 1)
    elif kind == "jute":       # braided spiral (round)
        cx, cy = X - w / 2, Y - d / 2
        r = np.hypot(cx, cy)
        th = np.arctan2(cy, cx)
        pitch = .028
        s = r / pitch + th / (2 * np.pi)
        f = s - np.floor(s)
        strand = .5 + .5 * np.cos(2 * np.pi * (th * r / .013 + np.abs(f - .5) * 1.6 * np.where(np.floor(s) % 2 == 0, 1, -1)))
        Hm = np.sin(np.pi * f) ** .5 * (.55 + .45 * strand) + .1 * tuft
        tone = .8 + .32 * (Hm - .5) + heather * 1.5 + g.normal(0, .03, (ph, pw))
        col = col * (srgb("#d1b48a") / srgb("#c9ac83"))
    elif kind == "kilim":      # flat-weave runner: stripe bands along the length
        weft = np.sin(Y / .0035 * np.pi) ** 2
        warp = np.sin(X / .004 * np.pi) ** 2
        Hm = weft * .7 + warp * .2 + .2 * tuft
        band = np.floor(Y / d * 25)
        pal = [1.0, .62, 1.0, .85, 1.0, .5, .9]
        bt = np.array([pal[int(b) % len(pal)] for b in range(26)])[band.astype(int).clip(0, 25)]
        stripe = (np.abs(((Y / d * 25) % 1) - .5) < .08) * .25
        mid = np.abs(X - w / 2) < w * .22
        dots = (np.abs(((Y / .09) % 1) - .5) < .18) & (np.abs(((X / .09) % 1) - .5) < .18) & mid & (band % 4 == 0)
        tone = (.92 + heather) * bt * (1 - stripe) * np.where(dots, .55, 1)
        edge = E < .012
        tone = tone * np.where(edge, .7, 1)
    elif kind == "shag":       # high pile: clumpy, soft
        cl = value_noise(ph, pw, 7, seed + 6, 2)
        strands = blur(tuft, 1)
        Hm = cl * 1.2 + strands * .5
        tone = .86 + .1 * np.clip(cl, -1, 1) + .03 * strands + heather * .6
    alb = np.clip(col * tone[..., None], 0, 1)
    return rgba(alb), normal_from_height(Hm, 4.0 if kind != "shag" else 6.0)


def rug_material(kind, w, d, color, nstr=1.0, sheen=.25, rough=.95, seed=5):
    alb, nrm = rug_texture(kind, w, d, seed=seed)
    return tex_mat("primary", alb, nrm, rough=rough, nstr=nstr, tint=color, slot="primary", sheen=sheen)


def edge_ticks(L, r, n):
    """Coordinates 0..L, dense near both ends (rounded edges), n interior cells."""
    edge = r * (1 - np.cos(np.linspace(0, np.pi / 2, 6)))
    inner = np.linspace(r * 1.6, L - r * 1.6, n)
    xs = np.concatenate([edge, inner, L - edge[::-1]])
    return np.unique(np.round(xs, 6))


def rug_rect(name, w, d, t, mat, r=.007, n=(60, 90), bump=.0, bind_mat=None, bind_w=.0, fuzzy=0.0, seed=0, uv_tile=None):
    xs = edge_ticks(w, r, n[0]) - w / 2
    ys = edge_ticks(d, r, n[1]) - d / 2
    Xg, Yg = np.meshgrid(xs, ys, indexing="ij")
    E = np.minimum(w / 2 - np.abs(Xg), d / 2 - np.abs(Yg))
    q = np.clip(E / r, 0, 1)
    Z = t * np.sqrt(1 - (1 - q) ** 2)
    if bump:
        P = np.stack([Xg, Yg, np.zeros_like(Xg)], -1).reshape(-1, 3)
        Z = Z + (bump * LB.fbm(P, 9.0, 3, seed)).reshape(Z.shape) * q
        Z = np.maximum(Z, 0)
    Xo, Yo = Xg.copy(), Yg.copy()
    if fuzzy:
        P = np.stack([Xg, Yg, np.zeros_like(Xg)], -1).reshape(-1, 3)
        wob = (fuzzy * LB.fbm(P, 14.0, 2, seed + 3)).reshape(Z.shape) * (1 - q)
        Xo = Xg + np.sign(Xg) * wob * (np.abs(Xg) > w / 2 - r * 1.01)
        Yo = Yg + np.sign(Yg) * wob * (np.abs(Yg) > d / 2 - r * 1.01)
    V = np.stack([Xo, Yo, Z], -1)
    nu, nv = V.shape[:2]
    U = (np.stack([(Xg + w / 2) / w, (Yg + d / 2) / d], -1) if uv_tile is None else np.stack([Xg / uv_tile, Yg / uv_tile], -1)).reshape(-1, 2)
    F = grid_faces(nu, nv)
    o = mesh_from(name, V.reshape(-1, 3), F, U, mat)
    # bottom (one quad, faces down)
    if bind_mat is not None and bind_w:
        o.data.materials.append(bind_mat)
        me = o.data
        cen = np.empty(len(me.polygons) * 3)
        me.polygons.foreach_get("center", cen)
        cen = cen.reshape(-1, 3)
        Ec = np.minimum(w / 2 - np.abs(cen[:, 0]), d / 2 - np.abs(cen[:, 1]))
        mi = (Ec < bind_w).astype(int)
        me.polygons.foreach_set("material_index", mi)
        LB.box_uv(o, .25, 0, mat_index=[1])
    return o


def fringe(prefix, w, d, mat, side="y", n=70, L=.06, r=.0022, z=.004):
    """Fringe tassels on the two short ends (side 'y' = ends at +-d/2)."""
    parts = []
    span = w if side == "y" else d
    for s in (-1, 1):
        for i in range(n):
            c = -span / 2 + .02 + (span - .04) * (i + .5) / n
            Lr = L * rng.uniform(.85, 1.12)
            e = d / 2 if side == "y" else w / 2
            pts = [(-.004, z), (Lr * .4, z * .6), (Lr, .0019)]
            P = []
            j = rng.uniform(-.008, .008)
            for k, (a, zz) in enumerate(pts):
                along = s * (e - .004 + a) if k else s * (e - .006)
                lat = c + (j * k / 2)
                P.append((lat, along, zz) if side == "y" else (along, lat, zz))
            parts.append(LB.tube(f"{prefix}_{s}_{i}", P, r, mat, segs=4))
    return LB.join(prefix, parts)


def build_rug_200x300():
    w, d, t = 2.0, 3.0, .012
    c = "#d8ccb8"
    mat = rug_material("border", w, d, c, nstr=.9)
    bind = fabric("binding", "jersey", "#a89a86", nstr=.8)
    o = rug_rect("rug", w, d, t, mat, r=.008, n=(64, 96), bump=.0008, bind_mat=bind, bind_w=.012)
    # rug lies with its long side along X (sofa-facing): rotate so width 3000 runs left-right
    o.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
    META.update(name="Ковёр шерстяной 200×300", type="rug", tags=["ковёр", "шерсть", "короткий ворс", "200x300", "кайма"], style="modern",
                clearance_mm=0, description_ru="Шерстяной ковёр с коротким ворсом 12 мм, вырезанной тональной двойной каймой и обшитым краем.",
                inspiration="Plain low-pile wool area rug with a carved tonal double border and a bound edge",
                variants=variants(("original", "Натуральный", c, .95), ("grey", "Серый меланж", "#a9a7a2", .95), ("sand", "Песок", "#cdb48f", .95),
                                  ("charcoal", "Уголь", "#55575a", .95), ("terracotta", "Терракота", "#b67a5e", .95), ("sage", "Шалфей", "#a3ad98", .95)))
    return [o]


def build_rug_160x230():
    w, d, t = 1.6, 2.3, .02
    c = "#dcd3c4"
    mat = rug_material("lattice", w, d, c, nstr=1.0, seed=8)
    o = rug_rect("rug", w, d, t, mat, r=.012, n=(56, 80), bump=.0015)
    fr = LB.plain("fringe", "#e1d7c6", .95)
    f = fringe("fringe", w, d, fr, "y", n=80, L=.07)
    o = LB.join("rug", [o, f])
    o.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
    META.update(name="Ковёр берберский 160×230", type="rug", tags=["ковёр", "бербер", "ромбы", "бахрома", "160x230"], style="boho",
                clearance_mm=0, description_ru="Ковёр 160×230 в берберском стиле: кремовый ворс 20 мм с неровной ромбической сеткой и бахромой.",
                inspiration="Berber-style wool rug, cream field with a hand-drawn diamond lattice, fringe on the short ends",
                variants=variants(("original", "Кремовый", c, .95), ("oat", "Овсяный", "#cbbca4", .95), ("grey", "Светло-серый", "#bdbbb6", .95),
                                  ("blush", "Пудровый", "#d8bcae", .95)))
    return [o]


def build_rug_round():
    R, t = 1.0, .012
    c = "#c9ac83"
    ph_tex()
    mat = rug_material("jute", 2 * R, 2 * R, c, nstr=2.0, sheen=0, rough=1.0, seed=9)
    nr, na = 40, 160
    rad = np.concatenate([np.linspace(.0, R - .03, nr), R - .02 * (1 - np.sin(np.linspace(0, np.pi / 2, 7)))])
    rad = np.unique(np.concatenate([rad, [R]]))
    rad = rad[rad > 0]
    th = np.linspace(0, 2 * np.pi, na, endpoint=False)
    V, U = [(0, 0, t)], [(.5, .5)]
    for th_ in th:
        for r_ in rad:
            e = R - r_
            q = min(1, e / .012)
            z = t * math.sqrt(max(0, 1 - (1 - q) ** 2))
            V.append((r_ * math.cos(th_), r_ * math.sin(th_), z))
            U.append((.5 + r_ * math.cos(th_) / (2 * R), .5 + r_ * math.sin(th_) / (2 * R)))
    nrad = len(rad)
    F = []
    for i in range(na):
        i2 = (i + 1) % na
        F.append((0, 1 + i * nrad, 1 + i2 * nrad))
        for j in range(nrad - 1):
            a, b = 1 + i * nrad + j, 1 + i2 * nrad + j
            F.append((a, a + 1, b + 1, b))
    o = mesh_from("rug", V, F, U, mat)
    # make normals point up
    o.data.update()
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if sum(f.normal.z for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free()
    META.update(name="Ковёр круглый джутовый Ø200", type="rug", tags=["ковёр", "круглый", "джут", "плетёный", "Ø200"], style="natural",
                clearance_mm=0, description_ru="Круглый плетёный ковёр из джута Ø200 см, спиральная коса, высота 12 мм.",
                inspiration="Round braided natural-jute rug with a continuous spiral braid",
                variants=variants(("original", "Натуральный джут", c, 1.0), ("bleached", "Выбеленный", "#ddcfb6", 1.0),
                                  ("grey", "Серый", "#9c968b", 1.0), ("dark", "Тёмный", "#6d5a45", 1.0)))
    return [o]


def build_rug_runner():
    w, d, t = .8, 2.5, .006
    c = "#cfc2ae"
    mat = rug_material("kilim", w, d, c, nstr=1.0, sheen=.1, seed=11)
    o = rug_rect("rug", w, d, t, mat, r=.004, n=(28, 100), bump=.0004)
    fr = LB.plain("fringe", "#ddd2bf", .95)
    f = fringe("fringe", w, d, fr, "y", n=40, L=.05, r=.0018, z=.003)
    o = LB.join("rug", [o, f])
    META.update(name="Дорожка безворсовая 80×250", type="rug", tags=["дорожка", "безворсовый", "килим", "полосы", "80x250"], style="scandinavian",
                clearance_mm=0, description_ru="Безворсовая тканая дорожка 80×250 для прихожей или кухни: тональные полосы, бахрома на торцах.",
                inspiration="Flat-woven cotton/wool runner with tonal stripe bands and short fringe",
                variants=variants(("original", "Натуральный", c, .95), ("grey", "Серый", "#a5a39e", .95), ("blue", "Индиго", "#5d6b80", .95),
                                  ("rust", "Ржавый", "#b0714f", .95), ("olive", "Олива", "#8d8c66", .95)))
    return [o]


def build_rug_shaggy():
    w, d, t = 1.6, 2.3, .042
    c = "#e7e1d6"
    mat = rug_material("shag", w, d, c, nstr=.9, sheen=.7, rough=1.0, seed=13)
    o = rug_rect("rug", w, d, t, mat, r=.04, n=(80, 115), bump=.007, fuzzy=.008, seed=3)
    o.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
    META.update(name="Ковёр шегги 160×230", type="rug", tags=["ковёр", "шегги", "длинный ворс", "мягкий", "160x230"], style="modern",
                clearance_mm=0, description_ru="Мягкий ковёр шегги с длинным ворсом 40 мм и скруглённым пушистым краем.",
                inspiration="Plain high-pile shaggy rug with a soft rounded, slightly irregular edge",
                variants=variants(("original", "Молочный", c, 1.0), ("grey", "Серый", "#a9a8a6", 1.0), ("beige", "Бежевый", "#cdb99b", 1.0),
                                  ("graphite", "Графит", "#4e5054", 1.0), ("blush", "Розовый", "#dbb8b0", 1.0)))
    return [o]


# =========================================================================== lighting
def bulb_mat(name="bulb_warm", strength=6.0):
    return LB.plain(name, "#ffe0b0", .2, emit=strength)


def opal_mat(name="opal", strength=1.2):
    m = LB.plain(name, "#f6f1e8", .25, emit=strength)
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = LB.lin("#ffe6c2")
    return m


def shade_fabric(name, color, slot=None):
    return fabric(name, "linen", color, slot=slot, nstr=.8, sheen=.15)


def build_lamp_arc():
    c = "#2b2b2d"
    shade_m = LB.pbr("primary", None, c, .45, 1.0, slot="primary")
    marble_m = LB.marble("base_marble")
    ph_tex("marble_01")
    inner = LB.plain("shade_inner", "#f2ece2", .6)
    steel = metal("steel", "#bdbcb8", .25)
    parts = [LB.lathe("base", [(0, 0), (.15, 0), (.155, .004), (.155, .046), (.15, .05), (0, .05)], marble_m, segs=64)]
    parts.append(LB.lathe("collar", [(0, .05), (.02, .05), (.017, .085), (0, .085)], steel, segs=24))
    reach, top = 1.45, 1.95
    pts = []
    for t in np.linspace(0, 1, 40):
        a = t * math.pi * .78
        x = -.15 * t + 0  # keep base centred
        y = -reach * (1 - math.cos(a)) / (1 - math.cos(math.pi * .78))
        z = .07 + (top - .07) * math.sin(min(a, math.pi / 2)) ** .85 - (.18 * (a - math.pi / 2) ** 2 if a > math.pi / 2 else 0)
        pts.append((0, y, z))
    parts.append(LB.tube("arc", pts, .012, steel, segs=12))
    ex, ey, ez = pts[-1]
    R, sh = .21, .2
    sz = ez - .05
    parts.append(LB.tube("hanger", [(0, ey, ez), (0, ey - .01, ez - .03), (0, ey - .01, sz + .005)], .007, steel, segs=8))
    cy = ey - .01
    prof = [(.025, 0), (.05, -.005), (.11, -.03), (.165, -.08), (.198, -.14), (R, -sh)]
    outer = [(r_, sz + z) for r_, z in prof]
    parts.append(LB.lathe("shade", [(0, sz + .012), (.025, sz + .012)] + outer + [(R + .003, sz - sh - .003)], shade_m, (0, cy, 0), 64, smooth="smooth"))
    innerp = [(R - .003, sz - sh + .001)] + [(max(0, r_ - .003), z - .003) for r_, z in outer[::-1]] + [(0, sz - .006)]
    parts.append(LB.lathe("shade_in", innerp, inner, (0, cy, 0), 64, smooth="smooth"))
    bz = sz - .11
    parts.append(LB.lathe("bulb", [(0, bz - .04), (.03, bz - .025), (.034, bz), (.02, bz + .03), (0, bz + .035)], bulb_mat(), (0, cy, 0), 24, smooth="smooth"))
    # base sits at the back; the shade reaches toward the front (-Y)
    META.update(light_b=[0, cy, bz], name="Торшер дуговой", type="lamp", tags=["торшер", "дуговой", "мрамор", "напольный"], style="modern",
                clearance_mm=0, description_ru="Дуговой торшер высотой ~2 м с вылетом 1,5 м: мраморное основание, стальная дуга, металлический купол Ø42 см.",
                inspiration="Arc floor lamp with a round marble base, steel arc and a large metal dome shade",
                variants=variants(("original", "Чёрный", c, .45), ("brass", "Латунь", "#c4a06b", .3), ("white", "Белый", "#eeece8", .4),
                                  ("chrome", "Хром", "#d5d6d8", .12), ("green", "Тёмно-зелёный", "#2f4a3c", .45)))
    return parts


def build_lamp_tripod():
    c = "#e6dccb"
    shade = shade_fabric("primary", c, "primary")
    oak = wood("oak", "oak", None)
    brass = metal("brass", "#c3a06a", .3)
    H, Rs, hs = 1.56, .23, .30
    hub = 1.2
    parts = []
    for i in range(3):
        a = math.pi / 2 + i * 2 * math.pi / 3
        bot = (math.cos(a) * .33, math.sin(a) * .33, 0)
        top = (math.cos(a) * .02, math.sin(a) * .02, hub + .02)
        parts.append(LB.leg(f"leg_{i}", top, bot, .014, .01, oak))
    parts.append(LB.lathe("hub", [(0, hub - .02), (.03, hub - .02), (.032, hub), (.03, hub + .03), (0, hub + .03)], brass, segs=24))
    parts.append(LB.lathe("stem", [(0, hub), (.008, hub), (.008, H - hs + .02), (0, H - hs + .02)], brass, segs=16))
    z0 = H - hs
    o = LB.lathe("shade", [(Rs - .004, z0 + .002), (Rs, z0), (Rs, z0 + hs), (Rs - .004, z0 + hs - .002), (Rs - .007, z0 + hs - .006),
                            (Rs - .007, z0 + .006), (Rs - .004, z0 + .002)], shade, segs=72, smooth="sharp", sharp=60)
    LB.box_uv(o, LB.TILE.get(shade.name, .27) * .4, 2)
    parts.append(o)
    trim = LB.plain("trim", "#f4efe6", .7)
    for z in (z0, z0 + hs):
        parts.append(LB.tube(f"trim_{z:.2f}", [(Rs * math.cos(a), Rs * math.sin(a), z) for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)], .003, trim, segs=6, closed=True))
    bz = z0 + hs * .45
    parts.append(LB.lathe("bulb", [(0, bz - .05), (.032, bz - .03), (.036, bz), (.02, bz + .035), (0, bz + .04)], bulb_mat(), segs=24, smooth="smooth"))
    for i in range(3):
        a = i * 2 * math.pi / 3
        parts.append(LB.tube(f"spider_{i}", [(0, 0, bz + .045), (Rs * .95 * math.cos(a), Rs * .95 * math.sin(a), z0 + hs - .01)], .002, brass, segs=4))
    META.update(light_b=[0, 0, bz], name="Торшер-тренога", type="lamp", tags=["торшер", "тренога", "дуб", "абажур"], style="scandinavian",
                clearance_mm=0, description_ru="Торшер на трёх дубовых ножках с льняным абажуром-цилиндром Ø46 см, высота 156 см.",
                inspiration="Tripod floor lamp with solid wood legs, brass hub and a linen drum shade",
                variants=variants(("original", "Лён натуральный", c, .95), ("white", "Белый", "#f1eee8", .95), ("grey", "Серый", "#a3a19c", .95),
                                  ("terracotta", "Терракота", "#b9785a", .95), ("black", "Чёрный", "#2d2d2f", .95)))
    return parts


def build_lamp_table():
    c = "#ded6c8"
    base = ceramic_mat("primary", c, .4, "primary", coat=.4)
    shade = shade_fabric("shade", "#efe7d8")
    brass = metal("brass", "#c3a06a", .3)
    prof = [(0, 0), (.055, 0), (.06, .004), (.085, .05), (.105, .12), (.1, .2), (.07, .255), (.03, .285), (.024, .3), (0, .3)]
    o = LB.lathe("base", prof, base, segs=64, smooth="smooth")
    # ribbed ceramic
    P = LB.verts_np(o)
    th = np.arctan2(P[:, 1], P[:, 0])
    rr = np.hypot(P[:, 0], P[:, 1])
    k = 1 + .03 * np.cos(th * 20) * np.clip((P[:, 2] - .01) / .05, 0, 1) * np.clip((.27 - P[:, 2]) / .05, 0, 1)
    P[:, 0] *= k
    P[:, 1] *= k
    LB.set_verts(o, P)
    parts = [o, LB.lathe("neck", [(0, .3), (.014, .3), (.012, .36), (.01, .36), (0, .36)], brass, segs=20)]
    z0, hs, r0, r1 = .34, .23, .19, .12
    sh = LB.lathe("shade", [(r0 - .003, z0 + .002), (r0, z0), (r1, z0 + hs), (r1 - .003, z0 + hs - .002), (r1 - .006, z0 + hs - .004),
                             (r0 - .006, z0 + .004), (r0 - .003, z0 + .002)], shade, segs=192, smooth="sharp", sharp=60)
    # soft pleats on the shade
    P = LB.verts_np(sh)
    th = np.arctan2(P[:, 1], P[:, 0])
    k = 1 + .012 * np.sin(th * 48)
    P[:, 0] *= k
    P[:, 1] *= k
    LB.set_verts(sh, P)
    LB.box_uv(sh, LB.TILE.get(shade.name, .27) * .4, 2)
    parts.append(sh)
    bz = .43
    parts.append(LB.lathe("bulb", [(0, bz - .05), (.028, bz - .03), (.032, bz), (.018, bz + .03), (0, bz + .034)], bulb_mat(), segs=24, smooth="smooth"))
    parts.append(LB.tube("harp", [(-r1 * .9, 0, z0 + hs - .01), (0, 0, bz + .04), (r1 * .9, 0, z0 + hs - .01)], .0018, brass, segs=4))
    META.update(light_b=[0, 0, bz], name="Лампа настольная керамическая", type="lamp", tags=["настольная лампа", "керамика", "абажур", "прикроватная"],
                style="modern", clearance_mm=0,
                description_ru="Настольная лампа 57 см: рифлёное керамическое основание-ваза и плиссированный льняной абажур-конус.",
                inspiration="Table lamp with a fluted ceramic gourd base and a pleated tapered fabric shade",
                variants=variants(("original", "Слоновая кость", c, .4), ("sage", "Шалфей", "#9caa94", .45), ("terracotta", "Терракота", "#bb7352", .5),
                                  ("black", "Чёрный глянец", "#262628", .25), ("blue", "Синий", "#56708c", .35)))
    return parts


def canopy(brass, r=.06, segs=48):
    return LB.lathe("canopy", [(0, -.03), (r - .004, -.03), (r, -.027), (r, -.003), (r - .002, 0), (0, 0)], brass, segs=segs)


def build_pendant_dome():
    c = "#2d2e30"
    shade_m = LB.pbr("primary", None, c, .5, 1.0, slot="primary")
    inner = LB.plain("shade_inner", "#f3eee6", .55)
    brass = metal("brass", "#c3a06a", .3)
    cord = LB.plain("cord", "#1e1e1f", .7)
    drop = .75
    R, sh = .2, .2
    parts = [canopy(shade_m, .06)]
    parts.append(LB.lathe("cord", [(0, -drop), (.0028, -drop), (.0028, -.03), (0, -.03)], cord, segs=10))
    top = -drop
    parts.append(LB.lathe("cap", [(0, top - .045), (.02, top - .045), (.02, top), (0, top)], brass, segs=32))
    n = 20
    outer = [(.02 + (R - .02) * math.sin(a) ** .9, top - .03 - (sh - .03) * (1 - math.cos(a))) for a in np.linspace(0, math.pi / 2, n)]
    rim_z = outer[-1][1]
    parts.append(LB.lathe("shade", [(R + .002, rim_z - .003)] + outer[::-1] + [(0, top - .03)], shade_m, segs=72, smooth="smooth"))
    parts[-1].data.flip_normals()
    parts.append(LB.lathe("shade_in", [(0, top - .034)] + [(r_ - .002, z - .0015) for r_, z in outer] + [(R - .001, rim_z - .002)], inner, segs=72, smooth="smooth"))
    parts[-1].data.flip_normals()
    bz = top - .12
    parts.append(LB.lathe("bulb", [(0, bz - .045), (.03, bz - .03), (.034, bz), (.02, bz + .03), (0, bz + .034)], bulb_mat(), segs=24, smooth="smooth"))
    META.update(light_b=[0, 0, bz], name="Подвесной светильник купол", type="lamp", installation="ceiling", elevation_mm=0, pivot="top_center",
                tags=["подвесной", "люстра", "купол", "над столом"], style="modern", clearance_mm=0,
                description_ru="Подвесной светильник-купол Ø40 см на шнуре 75 см с круглой потолочной чашкой — над столом или островом.",
                inspiration="Spun-metal dome pendant with a white interior, cord suspension and round canopy",
                variants=variants(("original", "Графит", c, .5), ("white", "Белый", "#efede9", .45), ("brass", "Латунь", "#c4a06b", .3),
                                  ("sage", "Шалфей", "#8e9c88", .5), ("terracotta", "Терракота", "#b5694a", .5)))
    return parts


def build_pendant_cluster():
    c = "#c4a06b"
    brass = LB.pbr("primary", None, c, .3, 1.0, slot="primary")
    cord = LB.plain("cord", "#1e1e1f", .7)
    opal = opal_mat("opal", 1.6)
    parts = [LB.lathe("canopy", [(0, -.025), (.16, -.025), (.165, -.02), (.165, -.004), (.16, 0), (0, 0)], brass, segs=64)]
    spec = [(0, 0, .45, .1), (.12, .03, .78, .08), (-.07, .11, .62, .075), (-.09, -.1, .98, .09), (.07, -.12, .3, .07)]
    lights = []
    for i, (x, y, drop, r) in enumerate(spec):
        parts.append(LB.lathe(f"cord_{i}", [(0, -drop), (.0022, -drop), (.0022, -.025), (0, -.025)], cord, (x, y, 0), segs=8))
        parts.append(LB.lathe(f"cap_{i}", [(0, -drop - .03), (.018, -drop - .03), (.016, -drop), (0, -drop)], brass, (x, y, 0), segs=24))
        zc = -drop - .03 - r * .97
        prof = [(math.sin(a) * r, zc - math.cos(a) * r) for a in np.linspace(0, math.pi * .93, 24)]
        prof = [(0, zc - r)] + prof[1:] + [(.016, prof[-1][1]), (0, prof[-1][1])]
        g = LB.lathe(f"globe_{i}", prof, opal, (x, y, 0), segs=48, smooth="smooth")
        parts.append(g)
        lights.append([x, y, zc])
    META.update(light_b=[0, 0, float(np.mean([l[2] for l in lights]))], name="Подвесной светильник каскад", type="lamp", installation="ceiling",
                elevation_mm=0, pivot="top_center", tags=["подвесной", "каскад", "шары", "опаловое стекло"], style="modern", clearance_mm=0,
                description_ru="Каскадная люстра из пяти опаловых шаров Ø14–20 см на разной высоте с круглой потолочной планкой Ø33 см.",
                inspiration="Cluster pendant of five opal-glass globes at staggered drops from one round canopy",
                variants=variants(("original", "Латунь", c, .3), ("black", "Чёрный", "#252527", .45), ("chrome", "Хром", "#d5d6d8", .12),
                                  ("white", "Белый", "#eeece8", .45)))
    return parts


def build_sconce():
    c = "#c4a06b"
    brass = LB.pbr("primary", None, c, .3, 1.0, slot="primary")
    opal = opal_mat("opal", 1.8)
    plate = LB.lathe("plate", [(0, 0), (.06, 0), (.062, .003), (.062, .015), (.058, .018), (0, .018)], brass, segs=48, rot=(math.pi / 2, 0, 0))
    # plate is centred at z = .06 so the bottom of the back face is z = 0
    plate.data.transform(Matrix.Translation((0, 0, .062)))
    parts = [plate]
    arm = [(0, -.018, .062), (0, -.09, .062), (0, -.16, .1), (0, -.2, .17)]
    parts.append(LB.tube("arm", arm, .007, brass, segs=10))
    parts.append(LB.lathe("cup", [(0, .165), (.026, .165), (.03, .17), (.03, .195), (0, .195)], brass, (0, -.2, 0), segs=32))
    r = .085
    zc = .19 + r * .95
    prof = [(0, zc - r)] + [(math.sin(a) * r, zc - math.cos(a) * r) for a in np.linspace(.35, math.pi, 24)]
    prof = [(.026, .19)] + [(max(.026, p[0]), p[1]) for p in prof[1:]]
    parts.append(LB.lathe("globe", prof, opal, (0, -.2, 0), segs=48, smooth="smooth"))
    META.update(light_b=[0, -.2, zc], name="Бра с опаловым шаром", type="lamp", installation="wall", elevation_mm=1500, pivot="wall_bottom_center",
                tags=["бра", "настенный", "шар", "латунь"], style="modern", clearance_mm=0,
                description_ru="Настенное бра: круглое латунное основание, изогнутый кронштейн и опаловый шар Ø17 см. Рекомендуемая высота низа 1,5 м.",
                inspiration="Wall sconce with a round backplate, curved arm and an opal glass globe",
                variants=variants(("original", "Латунь", c, .3), ("black", "Чёрный", "#252527", .45), ("chrome", "Хром", "#d5d6d8", .12),
                                  ("white", "Белый", "#eeece8", .45)))
    return parts


# =========================================================================== mirrors
def mirror_mat():
    m = LB.plain("mirror", "#e6ebea", .02, 1)
    m["slot"] = "mirror"
    return m


def arch_outline(w, h, n=24):
    r = w / 2
    pts = [(w / 2, 0), (w / 2, h - r)]
    for a in np.linspace(0, math.pi, n)[1:-1]:
        pts.append((r * math.cos(a), h - r + r * math.sin(a)))
    pts += [(-w / 2, h - r), (-w / 2, 0)]
    return pts


def build_mirror_floor():
    c = "#b89468"
    frame_m = wood("primary", "oak", c, "primary")
    W, H, T, fw = .6, 1.7, .03, .035
    lean = math.radians(7)
    outer = arch_outline(W, H)
    inner = arch_outline(W - 2 * fw, H - 2 * fw)
    inner = [(x, y + fw) for x, y in inner]
    # frame as extruded ring (in XZ plane, thickness along Y)
    fr = frame_ring("frame", outer, inner, T, frame_m)
    gl = flat_poly("glass", [(x, y) for x, y in arch_outline(W - 2 * fw + .01, H - 2 * fw + .01)], -.008, mirror_mat(), yoff=fw - .005)
    back = flat_poly("back", outer, -.001, LB.plain("backing", "#3b3632", .9), flip=True, yoff=0)
    parts = [fr, gl, back]
    # lean back against the wall: rotate about the bottom front edge, pivot = bottom centre of footprint
    R = Matrix.Rotation(-lean, 4, "X")
    for o in parts:
        o.data.transform(Matrix.Translation((0, -T, 0)))
        o.data.transform(R)
    # felt feet
    META.update(name="Зеркало напольное арочное", type="wall-shelf", type_proposed="mirror", tags=["зеркало", "напольное", "в полный рост", "арка"],
                style="modern", clearance_mm=600, description_ru="Напольное зеркало в полный рост 60×170 см с арочным верхом в дубовой раме; ставится с наклоном к стене.",
                inspiration="Full-length arched floor mirror in a slim wooden frame, leaning against the wall",
                variants=variants(("original", "Дуб", c, .6), ("black", "Чёрный", "#2a2a2c", .5), ("white", "Белый", "#ece9e3", .5),
                                  ("walnut", "Орех", "#6b4a33", .55)))
    return parts


def frame_ring(name, outer, inner, T, mat, bevel=.004):
    """Extruded frame between two outlines (XZ plane, x, z), from y = 0 (back) to y = -T (front)."""
    bm = bmesh.new()
    def ring(pts, y):
        return [bm.verts.new((x, y, z)) for x, z in pts]
    ob, of = ring(outer, 0), ring(outer, -T)
    ib, if_ = ring(inner, 0), ring(inner, -T)
    n, m = len(outer), len(inner)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ob[i], ob[j], of[j], of[i]))
    for i in range(m):
        j = (i + 1) % m
        bm.faces.new((if_[i], if_[j], ib[j], ib[i]))
    # front / back faces between the rings (outlines have matching topology when made from the same generator)
    if n == m:
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((of[i], of[j], if_[j], if_[i]))
            bm.faces.new((ob[j], ob[i], ib[i], ib[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    edges = [e for e in bm.edges if all(abs(v.co.y) < 1e-6 for v in e.verts) or all(abs(v.co.y + T) < 1e-6 for v in e.verts)]
    edges = [e for e in edges if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < .5]
    bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, profile=.5, affect="EDGES", clamp_overlap=True)
    o = LB.bm_obj(name, bm)
    return LB.finish(o, mat, 2, smooth="weighted")


def flat_poly(name, pts, y, mat, flip=False, yoff=0.0):
    """Flat polygon (x, z) at depth y, fan triangulated from its centroid, UV 0..1 over bbox."""
    P = np.array(pts, float)
    c = P.mean(axis=0)
    V = [(c[0], y, c[1] + yoff)] + [(x, y, z + yoff) for x, z in P]
    x0, z0 = P.min(axis=0)
    x1, z1 = P.max(axis=0)
    U = [((v[0] - x0) / (x1 - x0), (v[2] - yoff - z0) / (z1 - z0)) for v in V]
    n = len(P)
    F = [((0, 1 + (i + 1) % n, 1 + i) if not flip else (0, 1 + i, 1 + (i + 1) % n)) for i in range(n)]
    o = mesh_from(name, V, F, U, mat, smooth=False)
    o.data.update()
    # front faces must face -Y
    nz = o.data.polygons[0].normal.y
    if (nz > 0) != flip:
        o.data.flip_normals()
    return o


def build_mirror_round():
    c = "#c4a06b"
    frame_m = LB.pbr("primary", None, c, .3, 1.0, slot="primary")
    D, fw, T = .8, .018, .028
    R = D / 2
    o = LB.lathe("frame", [(R - fw, 0), (R - .003, 0), (R, .003), (R, T - .007), (R - .004, T - .001), (R - .009, T), (R - fw + .003, T - .002), (R - fw, T - .006), (R - fw, 0)],
                 frame_m, segs=96, smooth="sharp", sharp=40)
    # lathe around Z -> rotate so the axis is Y (wall normal); back on y = 0, front toward -Y
    rot = Matrix.Rotation(math.pi / 2, 4, "X")
    o.data.transform(rot)
    gl = LB.lathe("glass", [(0, .006), (R - fw + .004, .006), (R - fw + .004, .012), (0, .012)], mirror_mat(), segs=96, smooth="sharp", sharp=40)
    gl.data.transform(rot)
    back = LB.lathe("back", [(0, 0), (R - .006, 0), (R - .006, .006), (0, .006)], LB.plain("backing", "#3b3632", .9), segs=64)
    back.data.transform(rot)
    parts = [o, gl, back]
    lo, hi = LB.bounds(parts)
    for p in parts:
        p.data.transform(Matrix.Translation((0, -hi[1], R)))
    META.update(name="Зеркало круглое настенное Ø80", type="wall-shelf", type_proposed="mirror", installation="wall", elevation_mm=1150, pivot="wall_bottom_center",
                tags=["зеркало", "круглое", "настенное", "латунь"], style="modern", clearance_mm=0,
                description_ru="Круглое настенное зеркало Ø80 см в тонкой металлической раме — над консолью, комодом или раковиной.",
                inspiration="Round wall mirror with a slim rolled metal frame",
                variants=variants(("original", "Латунь", c, .3), ("black", "Чёрный", "#262628", .45), ("chrome", "Хром", "#d5d6d8", .12),
                                  ("white", "Белый", "#eeece8", .45)))
    return parts


# =========================================================================== curtains
def curtain_panel(sx, x_out, x_in, top_z, hem_z, rod_y, seed=4):
    """One linen panel as a grid; noise is evaluated in panel (U, V) space so sx = +-1 gives exact mirror twins."""
    nu, nv = 104, 50
    U, V = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    g = np.random.default_rng(seed)
    ph0, ph1, ph2 = g.uniform(0, 2 * math.pi, 3)
    width = abs(x_in - x_out)
    pleats = 6.5
    def n1d(freqs, seed_):
        gg = np.random.default_rng(seed_)
        return sum(np.sin(2 * math.pi * f * U + gg.uniform(0, 2 * math.pi)) / (k + 1) for k, f in enumerate(freqs)) / 1.5
    phase = 2 * math.pi * pleats * U + 1.1 * n1d((1.1, 2.3, 3.7), seed) + V * 1.4 * n1d((.7, 1.6), seed + 1)
    wave = np.sin(phase) + .12 * np.sin(2 * phase + .5)
    amp = (.022 + .018 * V ** 1.2) * (1 + .45 * n1d((1.7, 3.1), seed + 2))
    amp *= np.clip(U / .05, 0, 1) * .5 + .5
    amp *= 1 - .35 * np.clip((U - .9) / .1, 0, 1)
    P2 = np.stack([U * 5, V * 1.4, np.zeros_like(U)], -1).reshape(-1, 3)
    amp *= (1 + .45 * LB.fbm(P2, 1.0, 2, seed + 11)).reshape(U.shape)
    flare = .07 * V ** 2.0 * U                         # leading edge swings toward the opening at the hem
    Xl = x_out + (x_in - x_out) * U + flare * np.sign(x_in - x_out) * .0
    X = x_out + (x_in - x_out) * (U + flare / width)
    Zc = top_z + (hem_z - top_z) * V + .01 * V ** 4 * np.sin(phase)
    P = np.stack([U, V, np.zeros_like(U)], -1).reshape(-1, 3)
    sway = (LB.fbm(P * np.array((1, 1.2, 1)), 1.6, 2, 5)).reshape(U.shape) * .025 * V ** 1.5
    crease = (LB.fbm(P * np.array((3, .5, 1)), 6.0, 2, 9)).reshape(U.shape) * .004
    fold_lines = sum(.0035 * np.exp(-((V - c) / .012) ** 2) * np.sin(2 * math.pi * (U * 2 + k)) for k, c in enumerate((.34, .67)))
    Y = rod_y + amp * wave + sway + crease + .03 * V ** 2 + fold_lines
    S = np.stack([X, Y, Zc], -1)
    arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(S[:, 0, :2], axis=0), axis=1))])
    uv = np.stack([arc[:, None] * np.ones((1, nv)), (top_z - Zc)], -1)
    return S, uv


def build_curtains():
    c = "#e2d8c6"
    linen = fabric("primary", "linen", c, "primary", nstr=1.0, sheen=.3)
    tile = .1
    brass = metal("rod_metal", "#2c2c2e", .4)
    L = 3.0
    rod_z, rod_y = 2.62, -.12
    hem = .01
    top = rod_z - .045
    parts_rod = [LB.lathe("rod_tube", [(0, -L / 2 + .04), (.0125, -L / 2 + .04), (.0125, L / 2 - .04), (0, L / 2 - .04)], brass, segs=24, rot=(0, math.pi / 2, 0))]
    parts_rod[0].data.transform(Matrix.Translation((0, rod_y, rod_z)))
    for sx in (-1, 1):
        fin = LB.lathe(f"rod_finial_{sx}", [(0, 0), (.016, 0), (.02, .008), (.025, .025), (.018, .038), (0, .04)], brass, segs=24)
        fin.data.transform(Matrix.Translation((sx * (L / 2 - .04), rod_y, rod_z)) @ Matrix.Rotation(sx * math.pi / 2, 4, "Y"))
        parts_rod.append(fin)
        bx = sx * (L / 2 - .2)
        parts_rod.append(LB.lathe(f"rod_rose_{sx}", [(0, 0), (.03, 0), (.032, -.004), (.03, -.01), (0, -.011)], brass, (bx, 0, rod_z), segs=24, rot=(-math.pi / 2, 0, 0)))
        parts_rod.append(LB.tube(f"rod_arm_{sx}", [(bx, -.01, rod_z), (bx, rod_y + .01, rod_z), (bx, rod_y, rod_z - .014)], .007, brass, segs=8))
    rod = LB.join("rod", parts_rod)
    curtains = []
    for side, sx in (("left", -1), ("right", 1)):
        x_out, x_in = sx * (L / 2 - .1), sx * (L / 2 - .86)
        S, uv = curtain_panel(sx, x_out, x_in, top, hem, rod_y - .005)
        nu, nv = S.shape[:2]
        F = grid_faces(nu, nv)
        if sx > 0:
            F = [f[::-1] for f in F]
        o = mesh_from(f"curtain_{side}_cloth", S.reshape(-1, 3), F, (uv / tile).reshape(-1, 2), linen)
        LB.thicken(o, .003, subd=0, offset=0)
        ring_parts = [o]
        for k in range(8):
            t = (k + .1) / 7.5
            if t > 1:
                break
            x = x_out + (x_in - x_out) * t
            ring_parts.append(LB.tube(f"ring_{side}_{k}", [(x, rod_y + .02 * math.cos(a), rod_z + .02 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)],
                                      .003, brass, segs=6, closed=True))
            ring_parts.append(LB.tube(f"clip_{side}_{k}", [(x, rod_y, rod_z - .02), (x, rod_y, top + .01)], .0018, brass, segs=4))
        curtains.append(LB.join(f"curtain_{side}", ring_parts))
    # wall-mounted: back face on y = 0 already (rod roses); bottom = hem
    META.update(name="Шторы льняные на карнизе (пара)", type="wall-shelf", type_proposed="curtains", installation="wall", elevation_mm=0,
                pivot="wall_bottom_center", tags=["шторы", "лён", "карниз", "пара", "на кольцах"], style="scandinavian", clearance_mm=0,
                description_ru="Пара льняных штор 270 см на кольцах и металлическом карнизе 3 м; полотна раздвинуты, мягкие волны складок, низ в 1 см от пола.",
                inspiration="Pair of natural linen curtain panels on rings on a 3 m wall rod, drawn open, soft wave folds",
                variants=variants(("original", "Натуральный лён", c, .95), ("white", "Белый", "#f1eee8", .95), ("grey", "Серый", "#a7a59f", .95),
                                  ("sage", "Шалфей", "#a2ab94", .95), ("terracotta", "Терракота", "#bc8a6c", .95), ("navy", "Тёмно-синий", "#3e4a5e", .95)),
                nodes_keep=True)
    return [rod] + curtains


# =========================================================================== TVs
def screen_mat():
    m = LB.plain("screen", "#08090b", .08, coat=1.0)
    return m


def tv_panel(W, H, T, body_m, bezel=.006):
    """TV panel: back at y = 0 .. front glass at y = -T, bottom at z = 0, centred on x."""
    parts = [LB.rbox("body", (W, T, H), (0, -T / 2, H / 2), body_m, r=.004, grain=0)]
    parts.append(LB.rbox("screen", (W - 2 * bezel, .002, H - 2 * bezel - .008), (0, -T - .0005, H / 2 + .004), screen_mat(), r=.0008, grain=0))
    # rear bulge for electronics
    parts.append(LB.rbox("back_box", (W * .62, .03, H * .55), (0, .015, H * .42), body_m, r=.012, grain=0))
    return parts


def build_tv55():
    c = "#2a2b2e"
    body = LB.pbr("primary", None, c, .45, .6, slot="primary")
    W, H, T = 1.231, .708, .012
    lift = .072
    parts = tv_panel(W, H, T, body)
    for p in parts:
        p.data.transform(Matrix.Translation((0, 0, lift)))
    stand = metal("stand", "#3a3b3e", .35)
    parts.append(LB.rbox("stand_plate", (.46, .24, .012), (0, -.005, .006), stand, r=.004, grain=0))
    parts.append(LB.rbox("stand_neck", (.08, .02, .16), (0, .035, .11), stand, r=.004, grain=0, rot=(.12, 0, 0)))
    # centre everything on the footprint later (ground handles it)
    META.update(name="Телевизор 55\" на подставке", type="shelf", type_proposed="tv", tags=["телевизор", "55 дюймов", "ТВ", "на подставке"],
                style="modern", clearance_mm=1800,
                description_ru="Телевизор 55\" (123×71 см) на центральной подставке — ставится на тумбу; общая высота 78 см.",
                inspiration="Generic 55-inch thin-bezel flat TV on a central pedestal stand",
                variants=variants(("original", "Чёрный", c, .45), ("silver", "Серебристый", "#a9abae", .35), ("white", "Белый", "#e9e9e7", .4)))
    return parts


def build_tv65():
    c = "#2a2b2e"
    body = LB.pbr("primary", None, c, .45, .6, slot="primary")
    W, H, T = 1.446, .83, .025
    parts = tv_panel(W, H, T, body)
    # move: back box sits against the wall bracket
    stand = metal("bracket", "#2f3033", .5)
    parts.append(LB.rbox("bracket", (.42, .028, .3), (0, .044, .42), stand, r=.003, grain=0))
    lo, hi = LB.bounds(parts)
    for p in parts:
        p.data.transform(Matrix.Translation((0, -hi[1], -lo[2])))
    META.update(name="Телевизор 65\" настенный", type="wall-shelf", type_proposed="tv", installation="wall", elevation_mm=900, pivot="wall_bottom_center",
                tags=["телевизор", "65 дюймов", "ТВ", "настенный", "кронштейн"], style="modern", clearance_mm=2400,
                description_ru="Телевизор 65\" (145×83 см) на плоском настенном кронштейне, глубина от стены 7 см. Низ на высоте ~90 см.",
                inspiration="Generic 65-inch slim TV on a low-profile fixed wall bracket",
                variants=variants(("original", "Чёрный", c, .45), ("silver", "Серебристый", "#a9abae", .35), ("white", "Белый", "#e9e9e7", .4)),
                nodes_keep=True)
    return parts


# =========================================================================== wall art
def print_texture(kind, w, h, seed):
    g = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    u, v = (xx + .5) / w, (yy + .5) / h
    paper = srgb("#f1ebe0")
    img = np.ones((h, w, 3)) * paper
    asp = h / w
    soft = lambda d, e=.003: np.clip(.5 - d / e, 0, 1)
    def paint(mask, col, a=1.0):
        nonlocal img
        m = np.clip(mask, 0, 1)[..., None] * a
        img = img * (1 - m) + srgb(col) * m
    if kind == "arcs":           # stacked rainbow arcs, muted
        cx, cy = .5, .28
        r = np.hypot(u - cx, (v - cy) * asp)
        for k, col in enumerate(("#c98d6b", "#e2c29c", "#8f9a83", "#d9b09a")):
            r0 = .36 - k * .075
            paint(soft(np.abs(r - r0) - .03) * (v > cy), col)
        paint(soft(np.abs(v - cy) - .002) * (np.abs(u - .5) < .4), "#3a3633", .8)
    elif kind == "line":         # single-line botanical / face-like continuous stroke
        t = np.linspace(0, 1, 3000)
        px = .5 + .22 * np.sin(2 * np.pi * t * 2.1 + 1) * np.cos(2 * np.pi * t * .5) + .05 * np.sin(2 * np.pi * t * 7)
        py = .15 + .7 * t + .04 * np.sin(2 * np.pi * t * 3)
        mask = np.zeros((h, w))
        ix = (px * w).astype(int).clip(0, w - 1)
        iy = (py * h).astype(int).clip(0, h - 1)
        mask[iy, ix] = 1
        mask = blur(mask, 2) * 6
        paint(np.clip(mask, 0, 1), "#2f2b28", .9)
        paint(soft(np.hypot(u - .62, (v - .66) * asp) - .1), "#d6a98a", .85)
    elif kind == "blocks":       # colour field blocks
        paint(soft(np.maximum(np.abs(u - .5) - .3, np.abs(v - .62) - .2)), "#a7b0a0")
        paint(soft(np.maximum(np.abs(u - .42) - .22, np.abs(v - .3) - .12)), "#c6825f")
        paint(soft(np.hypot(u - .66, (v - .42) * asp) - .12), "#e7cfa6", .95)
    margin = (u < .08) | (u > .92) | (v < .07) | (v > .93)
    img[margin] = paper
    img *= (1 + .02 * value_noise(h, w, 3, seed, 1))[..., None]
    return rgba(np.clip(img, 0, 1))


def picture(prefix, W, H, x, z0, frame_m, kind, seed, D=.025, fw=.02):
    outer = [(W / 2, 0), (W / 2, H), (-W / 2, H), (-W / 2, 0)]
    inner = [(W / 2 - fw, fw), (W / 2 - fw, H - fw), (-W / 2 + fw, H - fw), (-W / 2 + fw, fw)]
    outer = [(px + x, pz + z0) for px, pz in outer]
    inner = [(px + x, pz + z0) for px, pz in inner]
    fr = frame_ring(f"{prefix}_frame", outer, inner, D, frame_m, bevel=.002)
    mount = LB.plain(f"{prefix}_mount", "#f6f3ee", .9)
    mo = flat_poly(f"{prefix}_mat", [(px, pz) for px, pz in inner], -D + .009, mount)
    pw, ph = W - 2 * fw - .1, H - 2 * fw - .1
    res = 512
    tex = print_texture(kind, res, int(res * ph / pw) // 8 * 8, seed)
    pm = tex_mat(f"{prefix}_print", tex, rough=.85)
    pr = flat_poly(f"{prefix}_print", [(x + pw / 2, z0 + H / 2 - ph / 2), (x + pw / 2, z0 + H / 2 + ph / 2), (x - pw / 2, z0 + H / 2 + ph / 2), (x - pw / 2, z0 + H / 2 - ph / 2)],
                   -D + .0075, pm)
    back = flat_poly(f"{prefix}_back", outer, -.001, LB.plain("felt_back", "#4a433c", .95), flip=True)
    return [fr, mo, pr, back]


def build_art_set():
    c = "#b58e64"
    frame_m = wood("primary", "oak", c, "primary")
    parts = []
    gap = .08
    parts += picture("art_a", .4, .5, -.5 - gap, .15, frame_m, "arcs", 1)
    parts += picture("art_b", .6, .8, 0, 0, frame_m, "line", 2)
    parts += picture("art_c", .4, .5, .5 + gap, .15, frame_m, "blocks", 3)
    META.update(name="Набор постеров в рамах (3 шт.)", type="wall-shelf", type_proposed="art", installation="wall", elevation_mm=1200, pivot="wall_bottom_center",
                tags=["картины", "постеры", "галерея", "рамы", "набор"], style="scandinavian", clearance_mm=0,
                description_ru="Галерея из трёх оригинальных абстрактных постеров в деревянных рамах с паспарту: 60×80 и 2×40×50 см.",
                inspiration="Gallery wall of three framed abstract prints (mid-century arcs, single-line drawing, colour blocks) with white mounts",
                variants=variants(("original", "Дуб", c, .6), ("black", "Чёрный", "#262628", .5), ("white", "Белый", "#eceae5", .5),
                                  ("walnut", "Орех", "#6b4a33", .55)))
    return parts


# =========================================================================== pouf, vase
def knit_texture(n=8, px=64, seed=3):
    """Chunky stockinette: n x n stitch cells (each a 'V' of two leaning loops), albedo detail + normal."""
    g = np.random.default_rng(seed)
    N = n * px
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    s = (xx + .5) / px
    t = (yy + .5) / px
    fs, ft = s - np.floor(s), t - np.floor(t)
    Hm = np.zeros((N, N))
    for cx, ang in ((.27, .45), (.73, -.45)):
        dx, dy = fs - cx, ft - .55
        u = dx * math.cos(ang) - dy * math.sin(ang)
        v = dx * math.sin(ang) + dy * math.cos(ang)
        d = (u / .25) ** 2 + (v / .52) ** 2
        Hm = np.maximum(Hm, np.sqrt(np.clip(1 - d, 0, 1)))
        # loop continues into the next row (stitches interlock)
        dy2 = ft + .45
        u2 = dx * math.cos(ang) - dy2 * math.sin(ang)
        v2 = dx * math.sin(ang) + dy2 * math.cos(ang)
        Hm = np.maximum(Hm, np.sqrt(np.clip(1 - ((u2 / .25) ** 2 + (v2 / .52) ** 2), 0, 1)))
    fib = value_noise(N, N, 2, seed, 2)
    Hm = Hm + .06 * fib
    ao = np.clip(Hm * 1.4, 0, 1) ** .6
    tone = (.74 + .26 * ao) * (1 + .04 * value_noise(N, N, 40, seed + 1, 2)) * (1 + .05 * fib)
    return rgba(np.repeat(np.clip(tone, 0, 1)[..., None] * .98, 3, -1)), normal_from_height(blur(Hm, 1), 5)


def build_pouf():
    c = "#d9d0c1"
    alb, nrm = knit_texture()
    knit = tex_mat("primary", alb, nrm, rough=.95, nstr=1.0, tint=c, slot="primary", sheen=.3)
    R, H = .25, .4
    prof = [(0, 0), (R * .86, 0), (R * .96, .02), (R, .08), (R, H - .08), (R * .96, H - .02), (R * .86, H), (0, H)]
    prof = LB.LP.catmull(prof, 6)
    o = LB.lathe("pouf", prof, knit, segs=160, smooth="smooth")
    LB.merge_doubles(o, 1e-4)
    P = LB.verts_np(o)
    th = np.arctan2(P[:, 1], P[:, 0])
    rr = np.hypot(P[:, 0], P[:, 1])
    cols = 40                                   # stitch columns around
    f = th * cols / (2 * np.pi)
    f = f - np.floor(f)
    rib = np.sin(np.pi * f) ** .8
    side = np.clip((rr - R * .6) / (R * .4), 0, 1)
    d = (.006 * rib - .003) * side
    P[:, 0] += np.cos(th) * d
    P[:, 1] += np.sin(th) * d
    top = P[:, 2] > H * .5
    P[top, 2] += .012 * np.clip(1 - rr[top] / R, 0, 1) ** .5 * (P[top, 2] > H - .02)     # slightly domed, sat-on top
    LB.set_verts(o, P)
    # UVs: sides = cylindrical (40 stitches around, rows 3 cm); top / bottom = polar (columns continue radially)
    me = o.data
    vi = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", vi)
    Q = LB.verts_np(o)[vi]
    th_l = np.arctan2(Q[:, 1], Q[:, 0])
    # fix the seam: polygons spanning -pi/pi get unwrapped per polygon
    lt = np.empty(len(me.polygons), int)
    me.polygons.foreach_get("loop_total", lt)
    ls = np.empty(len(me.polygons), int)
    me.polygons.foreach_get("loop_start", ls)
    for st, n_ in zip(ls, lt):
        seg = th_l[st:st + n_]
        if seg.max() - seg.min() > np.pi:
            seg[seg < 0] += 2 * np.pi
            th_l[st:st + n_] = seg
    rq = np.hypot(Q[:, 0], Q[:, 1])
    # arc length along the profile: side height + distance in from the rim on the caps
    zq = Q[:, 2]
    along = np.where(zq > H - .03, H + (R - rq), np.where(zq < .03, -(R - rq), zq))
    u = th_l / (2 * np.pi) * cols / 8
    v = along / .03 / 8
    me.uv_layers[0].data.foreach_set("uv", np.stack([u, v], -1).reshape(-1))
    META.update(name="Пуф вязаный", type="chair", type_proposed="pouf", tags=["пуф", "вязаный", "крупная вязка", "круглый"], style="scandinavian",
                clearance_mm=300, description_ru="Круглый пуф Ø50 см, высота 40 см, в чехле крупной вязки «косами».",
                inspiration="Round chunky cable-knit pouf",
                variants=variants(("original", "Молочный", c, .95), ("grey", "Серый", "#a7a6a2", .95), ("mustard", "Горчичный", "#c49a4a", .95),
                                  ("sage", "Шалфей", "#9ea791", .95), ("blush", "Пудровый", "#d6b3a8", .95), ("graphite", "Графит", "#4c4e52", .95)))
    return [o]


def build_floor_vase():
    c = "#d8cfc0"
    ceramic = ceramic_mat("primary", c, .7, "primary", coat=.05)
    prof = [(0, 0), (.1, 0), (.105, .005), (.15, .08), (.18, .24), (.17, .38), (.12, .5), (.075, .57), (.068, .61), (.075, .64), (.07, .645),
            (.06, .64), (.058, .6), (0, .6)]
    vase = LB.lathe("vase", prof, ceramic, segs=72, smooth="smooth")
    stem = LB.plain("stem", "#6a5a48", .8)
    leaf_m = leaf_material("leaf_euca", "round", 21, rough=.6, size=(256, 256))
    acc = Acc()
    parts = [vase]
    neck = Vector((0, 0, .62))
    for b in range(9):
        a = b * 2.39996 + rng.uniform(-.3, .3)
        lean = rng.uniform(.18, .55)
        ln = rng.uniform(.55, .85)
        d = Vector((math.cos(a) * lean, math.sin(a) * lean, 1)).normalized()
        pts = [neck - d * .25]
        for t in np.linspace(0, 1, 9)[1:]:
            pts.append(neck + d * ln * t + Vector((math.cos(a), math.sin(a), 0)) * .12 * t * t + Vector((0, 0, -.05 * t * t)))
        parts.append(LB.tube(f"branch_{b}", [tuple(p) for p in pts], .0035, stem, segs=5))
        for k in range(2, len(pts)):
            p = pts[k]
            tdir = (pts[k] - pts[k - 1]).normalized()
            for s in (-1, 1):
                side = tdir.cross(Vector((0, 0, 1)))
                if side.length < 1e-3:
                    side = Vector((1, 0, 0))
                side = side.normalized() * s
                rot_side = (side + tdir * .3 + Vector((0, 0, rng.uniform(-.3, .3)))).normalized()
                L = rng.uniform(.05, .075) * (1.2 - .4 * k / len(pts))
                leaf_quads(acc, p, rot_side, Vector((0, 0, 1)) - side * .3, L, L, droop=.1, fold=.05, nu=3, nv=4)
    parts.append(acc.obj("leaves", leaf_m))
    META.update(name="Напольная ваза с ветками эвкалипта", type="plant", type_proposed="vase", tags=["ваза", "напольная", "эвкалипт", "ветки"],
                style="modern", clearance_mm=0,
                description_ru="Напольная керамическая ваза 62 см с ветками эвкалипта; общая высота около 1,3 м.",
                inspiration="Tall matte ceramic floor vase with eucalyptus stems",
                variants=variants(("original", "Песочный", c, .7), ("white", "Белый", "#efece6", .6), ("terracotta", "Терракота", "#b5704f", .75),
                                  ("black", "Чёрный", "#2b2b2d", .6), ("sage", "Шалфей", "#9aa38d", .7)))
    return parts


# =========================================================================== registry / export
BUILDERS = {
    "plant-monstera-floor": build_plant_monstera,
    "plant-fiddle-leaf-floor": build_plant_fiddle,
    "plant-medium-stand": build_plant_medium,
    "plant-succulent-small": build_plant_succulent,
    "plant-hanging-pothos": build_plant_hanging,
    "rug-wool-200x300": build_rug_200x300,
    "rug-berber-160x230": build_rug_160x230,
    "rug-jute-round-200": build_rug_round,
    "rug-runner-80x250": build_rug_runner,
    "rug-shaggy-160x230": build_rug_shaggy,
    "lamp-floor-arc": build_lamp_arc,
    "lamp-floor-tripod": build_lamp_tripod,
    "lamp-table-ceramic": build_lamp_table,
    "lamp-pendant-dome": build_pendant_dome,
    "lamp-pendant-cluster": build_pendant_cluster,
    "lamp-wall-sconce": build_sconce,
    "mirror-floor-arch": build_mirror_floor,
    "mirror-wall-round": build_mirror_round,
    "curtains-linen-pair": build_curtains,
    "tv-55-stand": build_tv55,
    "tv-65-wall": build_tv65,
    "art-set-gallery": build_art_set,
    "pouf-knit-round": build_pouf,
    "vase-floor-eucalyptus": build_floor_vase,
}


def place(objs, pivot):
    """Pivot: floor -> bottom centre of bbox; wall -> x centre, back face (max y) at 0, bottom at 0; ceiling -> top centre."""
    meshes = [o for o in objs if o.type == "MESH"]
    lo, hi = LB.bounds(meshes)
    if pivot == "top_center":
        t = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -hi[2]))
    elif pivot == "wall_bottom_center":
        t = Vector((-(lo[0] + hi[0]) / 2, -hi[1], -lo[2]))
    else:
        t = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in meshes:
        o.data.transform(Matrix.Translation(t))
        o.data.update()
    return t


def export(asset_id, roots, out):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        if o.parent is None and o != root:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = GEN
    for o in bpy.data.objects:
        o.select_set(True)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="AUTO", export_apply=True)


def main():
    global rng
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(BUILDERS)
    for asset_id in only:
        LB.reset()
        META.clear()
        SRC.clear()
        rng = np.random.default_rng(sum(map(ord, asset_id)))
        objs = BUILDERS[asset_id]()
        objs = [o for o in objs if o is not None]
        pivot = META.get("pivot", "bottom_center")
        t = place([o for o in bpy.data.objects if o.type == "MESH"], pivot)
        meta = dict(META)
        if "light_b" in meta:
            lb = Vector(meta.pop("light_b")) + t
            meta["light_mm"] = [round(lb.x * 1000), round(lb.z * 1000), round(-lb.y * 1000)]
        meta["pivot"] = pivot
        meta["sources"] = sorted(f"polyhaven:{s}" for s in SRC | set(k[0] for k in LB.TEX)) + ["procedural"]
        # only top-level parts become nodes
        roots = [o for o in bpy.data.objects if o.type == "MESH" and o.parent is None]
        export(asset_id, roots, out / f"{asset_id}.glb")
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("DECOR_BUILT", asset_id, flush=True)


if __name__ == "__main__":
    main()

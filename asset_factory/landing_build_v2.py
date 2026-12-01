"""RoomFit landing pack v2: photoreal models (Poly Haven CC0 scans + detailed Blender builds).

    blender -b --python-exit-code 1 -P asset_factory/landing_build_v2.py -- <out_dir> [--only id,id]

Normally run through asset_factory/landing_pack_v2.py, which downloads the sources first
(asset_factory/polyhaven_fetch.py -> .local/polyhaven), then optimises / renders / writes
the manifest. Writes <out_dir>/<id>.glb (raw, unoptimised) and <out_dir>/<id>.meta.json
(source, licence, material variants, notes).

Coordinates are authored directly in Blender axes: X = right, -Y = FRONT (glTF +Z),
Z = up, metres; pivot = bottom centre unless the README says otherwise. Every tiling
material uses a Poly Haven CC0 scan (diffuse / normal / roughness, 1k sources). Primary
(re-colourable) materials use a *detail* albedo: the scan divided by its mean colour, so
`baseColorFactor` carries the colour and the landing's variants (material.color) work.
"""
import sys, math, json
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler, noise as mnoise

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
PH = ROOT / ".local" / "polyhaven"
sys.path.insert(0, str(FACTORY))
import landing_props as LP  # noqa: E402  (also loads blender_generate / blender_studio)
S, C = LP.S, LP.C

PH_URL = "https://polyhaven.com/a/"
META = {}
TEX = {}
RNG = np.random.default_rng(11)


# =========================================================================== basics
def hexs(rgb):
    return "#" + "".join(f"{int(round(float(np.clip(c, 0, 1)) * 255)):02x}" for c in rgb[:3])


def lin(h):
    return C.rgb(h)


def reset():
    LP.reset()
    for coll in (bpy.data.images, bpy.data.cameras, bpy.data.lights):
        for it in list(coll):
            coll.remove(it)
    TEX.clear()
    S.IMAGES.clear()
    META.clear()
    sc = bpy.context.scene
    sc.frame_set(1)


def new_obj(name, me):
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def activate(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def apply_mods(o):
    activate(o)
    for m in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def verts_np(o):
    co = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def set_verts(o, P):
    o.data.vertices.foreach_set("co", np.ascontiguousarray(P, dtype=np.float64).reshape(-1))
    o.data.update()


def vnormals(o):
    n = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("normal", n)
    return n.reshape(-1, 3)


def fbm(P, freq, octaves=3, seed=0):
    out = np.zeros(len(P))
    amp, f = 1.0, freq
    off = Vector((seed * 13.7, seed * 7.1, seed * 3.3))
    for _ in range(octaves):
        out += amp * np.array([mnoise.noise(Vector(p) * f + off) for p in P])
        amp *= .5
        f *= 2.03
    return out


# =========================================================================== textures / materials
def _resize(px, size):
    h, w, c = px.shape
    if w == size:
        return px
    f = w // size
    return px.reshape(size, f, size, f, c).mean(axis=(1, 3))


def ph_image(tid, kind, size, detail=False, gain=.9, folder=None, contrast=1.0):
    key = (tid, kind, size, detail, gain, contrast)
    if key in TEX:
        return TEX[key]
    path = (folder or PH / "tex" / tid) / f"{tid}_{kind}_1k.jpg"
    src = bpy.data.images.load(str(path), check_existing=False)
    if tuple(src.size) != (size, size):
        src.scale(size, size)
    px = np.empty(size * size * 4, np.float32)
    src.pixels.foreach_get(px)
    bpy.data.images.remove(src)
    px = px.reshape(size, size, 4)
    mean = None
    if detail:
        rgb = px[..., :3]
        mean = rgb.reshape(-1, 3).mean(axis=0)
        px[..., :3] = np.clip(gain * (1 + contrast * (rgb / mean - 1)), 0, 1)
    img = bpy.data.images.new(f"{tid}_{kind}{'_detail' if detail else ''}", size, size, alpha=False)
    img.colorspace_settings.name = "sRGB" if kind == "diff" else "Non-Color"
    img.pixels.foreach_set(px.reshape(-1))
    img.pack()
    TEX[key] = (img, mean)
    return TEX[key]


def pbr(name, tex=None, color=None, rough=1.0, metal=0.0, nstr=1.0, size=512, detail=True, gain=.88, sheen=0.0,
        sheen_tint=None, coat=0.0, coat_rough=.08, emit=0.0, slot=None, rmap=True, contrast=1.0):
    """Principled material. With `tex` (Poly Haven id) the scan's maps are used; `rough`
    is then a multiplier of the roughness map. `color` tints a detail albedo (None = the
    scan's own mean colour, i.e. the original look)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = slot or name
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    link = nt.links.new
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    orig = color
    if tex:
        img, mean = ph_image(tex, "diff", size, detail, gain, contrast=contrast)
        if detail and orig is None:
            orig = hexs(mean / gain)
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        if detail:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1
            mix.inputs[6].default_value = lin(orig)
            link(t.outputs["Color"], mix.inputs[7])
            link(mix.outputs[2], b.inputs["Base Color"])
        else:
            link(t.outputs["Color"], b.inputs["Base Color"])
        if rmap and (PH / "tex" / tex / f"{tex}_rough_1k.jpg").exists():
            r = nt.nodes.new("ShaderNodeTexImage")
            r.image = ph_image(tex, "rough", max(128, size // 2))[0]
            m = nt.nodes.new("ShaderNodeMath")
            m.operation = "MULTIPLY"
            m.inputs[1].default_value = rough
            link(r.outputs["Color"], m.inputs[0])
            link(m.outputs[0], b.inputs["Roughness"])
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = ph_image(tex, "nor_gl", size)[0]
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nstr
        link(n.outputs["Color"], nm.inputs["Color"])
        link(nm.outputs["Normal"], b.inputs["Normal"])
    else:
        b.inputs["Base Color"].default_value = lin(color or "#ffffff")
    if sheen:
        b.inputs["Sheen Weight"].default_value = 1
        tint = sheen_tint or (sheen, sheen, sheen)
        b.inputs["Sheen Tint"].default_value = (*tint, 1)
        b.inputs["Sheen Roughness"].default_value = .45
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = coat_rough
    if emit:
        b.inputs["Emission Color"].default_value = lin(color or "#ffe2b0")
        b.inputs["Emission Strength"].default_value = emit
    mat["orig"] = orig or ""
    return mat


def plain(name, color, rough=.5, metal=0.0, coat=0.0, emit=0.0, slot=None):
    return pbr(name, None, color, rough, metal, coat=coat, emit=emit, slot=slot)


def glass(name="glass", color="#e4ecea", alpha=.18):
    return LP.glass_material(name, color, alpha)


# Fabric / wood presets (Poly Haven ids, real-world tile size in metres)
FAB = {"herringbone": ("poly_wool_herringbone", .27), "velvet": ("velour_velvet", .28), "boucle": ("curly_teddy_natural", .30),
       "linen": ("rough_linen", .27), "jute": ("hessian_380", .27), "jersey": ("cotton_jersey", .26), "knit": ("knitted_fleece", .27),
       "waffle": ("waffle_pique_cotton", .28), "leather": ("fabric_leather_02", .5)}
WOOD = {"oak": ("oak_veneer_01", 1.83), "walnut": ("walnut_veneer", 1.8), "white_oak": ("white_oak_veneer", .5)}
TILE = {}


def fabric(name, kind, color, slot=None, nstr=1.0, sheen=.25, rough=1.0, size=512, scale=1.0, contrast=1.0):
    tid, tile = FAB[kind]
    m = pbr(name, tid, color, rough=rough, nstr=nstr, size=size, sheen=sheen, slot=slot, contrast=contrast)
    TILE[m.name] = tile * scale
    return m


WOOD_COLOR = {"walnut": "#6a4730"}


def wood(name, kind="oak", color=None, slot=None, size=512, coat=.0, rough=1.0, nstr=.6, contrast=1.15):
    tid, tile = WOOD[kind]
    m = pbr(name, tid, color or WOOD_COLOR.get(kind), rough=rough, nstr=nstr, size=size, slot=slot, coat=coat, contrast=contrast)
    TILE[m.name] = tile
    return m


def marble(name="marble", size=512):
    m = pbr(name, "marble_01", None, rough=.6, nstr=.3, size=size, detail=False, coat=.3)
    TILE[m.name] = 1.5
    return m


# =========================================================================== geometry helpers
def mesh_obj(name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    return new_obj(name, me)


def bm_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return new_obj(name, me)


def merge_doubles(o, dist=1e-5):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def box_uv(o, tile, grain=2, off=None, mat_index=None):
    """World-scale box projection; `grain` axis (0 x, 1 y, 2 z) runs along texture V."""
    me = o.data
    if tile is None:
        return
    off = off if off is not None else RNG.uniform(0, 1, 2)
    n = len(me.loops)
    vi = np.empty(n, int)
    me.loops.foreach_get("vertex_index", vi)
    P = verts_np(o)[vi]
    np_ = len(me.polygons)
    pn = np.empty(np_ * 3)
    me.polygons.foreach_get("normal", pn)
    lt = np.empty(np_, int)
    me.polygons.foreach_get("loop_total", lt)
    pol = np.repeat(np.arange(np_), lt)
    dom = np.abs(pn.reshape(-1, 3)).argmax(axis=1)[pol]
    U, V = np.empty(n), np.empty(n)
    for a in range(3):
        oth = [b for b in range(3) if b != a]
        if grain in oth:
            v_ax, u_ax = grain, [b for b in oth if b != grain][0]
        else:
            u_ax, v_ax = oth
        m = dom == a
        U[m], V[m] = P[m, u_ax], P[m, v_ax]
    uv = np.stack((U / tile + off[0], V / tile + off[1]), axis=1)
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    layer = me.uv_layers[0]
    if mat_index is not None:
        old = np.empty(n * 2)
        layer.data.foreach_get("uv", old)
        mi = np.empty(np_, int)
        me.polygons.foreach_get("material_index", mi)
        keep = ~np.isin(mi[pol], mat_index)
        uv[keep] = old.reshape(-1, 2)[keep]
    layer.data.foreach_set("uv", uv.reshape(-1))


def finish(o, mat, grain=2, loc=(0, 0, 0), rot=None, smooth="weighted", uv=True, tile=None, sharp=35):
    """Material + UVs (authored in local space), then the transform is baked into the mesh."""
    me = o.data
    me.materials.clear()
    me.materials.append(mat)
    if uv and not me.uv_layers:
        box_uv(o, tile or TILE.get(mat.name, .5), grain)
    M = Matrix.Translation(Vector(loc))
    if rot is not None:
        M = M @ Euler(rot, "XYZ").to_matrix().to_4x4()
    me.transform(M)
    me.update()
    if smooth:
        me.shade_smooth()
        if smooth == "weighted":
            me.set_sharp_from_angle(angle=math.radians(sharp))
            m = o.modifiers.new("wn", "WEIGHTED_NORMAL")
            m.keep_sharp = True
            m.weight = 100
            apply_mods(o)
        elif smooth == "sharp":
            me.set_sharp_from_angle(angle=math.radians(sharp))
    else:
        me.shade_flat()
    return o


def rbox(name, size, loc, mat, r=.004, seg=3, rot=None, grain=2, subd=0, puff=None, wrinkle=0.0, wfreq=9.0, cuts=0,
         taper=None, smooth=None, seed=0, piping=0.0):
    """Rounded box centred on `loc`. subd > 0 -> soft (subdivided) object, `puff` = bulge
    per axis (m), `wrinkle` = amplitude of fabric creases along the normal."""
    sx, sy, sz = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    if cuts:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    if r > 0:
        bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=min(r, min(size) / 2 * .97), segments=seg, profile=.5,
                        affect="EDGES", clamp_overlap=True)
    o = bm_obj(name, bm)
    if subd:
        m = o.modifiers.new("sub", "SUBSURF")
        m.levels = m.render_levels = subd
        apply_mods(o)
    P = verts_np(o)
    h = np.array(size) / 2
    if taper is not None:      # (scale_x_top, scale_y_top) relative, linear along z
        t = (P[:, 2] + h[2]) / (2 * h[2])
        P[:, 0] *= 1 + (taper[0] - 1) * t
        P[:, 1] *= 1 + (taper[1] - 1) * t
    if puff is not None:
        q = np.clip(np.abs(P) / h, 0, 1)
        D = np.zeros_like(P)
        for a in range(3):
            if not puff[a]:
                continue
            w = np.ones(len(P))
            for b in range(3):
                if b != a:
                    w *= np.clip(1 - q[:, b] ** 2.5, 0, 1)
            D[:, a] = np.sign(P[:, a]) * puff[a] * w * q[:, a] ** 3
        P = P + D
    if wrinkle:
        set_verts(o, P)
        N = vnormals(o)
        P = P + N * (wrinkle * fbm(P, wfreq, 3, seed))[:, None]
    set_verts(o, P)
    soft = subd > 0
    if piping:
        # welt seams along the top and bottom edges (tailored upholstery)
        box_uv(o, TILE.get(mat.name, .5), grain)
        k = 1 - math.sqrt(.5)
        rr = min(r, min(size) / 2 * .97)
        pw = []
        for sz_ in (-1, 1):
            ring = rrect(size[0] - 2 * rr * k, size[1] - 2 * rr * k, rr * (1 - k) + .002, 6)
            pts = [(x, y, sz_ * (size[2] / 2 - rr * k) + (puff[2] * .15 * sz_ if puff is not None else 0)) for x, y in ring]
            t = tube(f"{name}_pipe_{sz_}", pts, piping, mat, segs=6, closed=True)
            pw.append(t)
        o = join(name, [o] + pw)
        return finish(o, mat, grain, loc, rot, smooth or ("smooth" if soft else "weighted"), uv=False)
    return finish(o, mat, grain, loc, rot, smooth or ("smooth" if soft else "weighted"))


def prism(name, outline, z0, z1, mat, r=.003, seg=3, grain=0, loc=(0, 0, 0), rot=None):
    """Extruded closed 2D outline (XY, CCW) from z0 to z1 with rounded edges."""
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in outline]
    hi = [bm.verts.new((x, y, z1)) for x, y in outline]
    n = len(outline)
    bot = bm.faces.new(lo[::-1])
    top = bm.faces.new(hi)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.normal_update()
    if r > 0:
        edges = [e for e in bm.edges if (bot in e.link_faces) or (top in e.link_faces)]
        bmesh.ops.bevel(bm, geom=edges + list({v for e in edges for v in e.verts}), offset=min(r, abs(z1 - z0) / 2 * .97),
                        segments=seg, profile=.5, affect="EDGES", clamp_overlap=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    o = bm_obj(name, bm)
    return finish(o, mat, grain, loc, rot, "weighted")


def superellipse(a, b, n=2.5, k=64):
    out = []
    for t in np.linspace(0, 2 * math.pi, k, endpoint=False):
        c, s = math.cos(t), math.sin(t)
        out.append((a * np.sign(c) * abs(c) ** (2 / n), b * np.sign(s) * abs(s) ** (2 / n)))
    return out


def rrect(w, d, r, n=8, cx=0.0, cy=0.0):
    return [(cx + x, cy + y) for x, y in LP.rrect(w, d, r, n)]


def grid_obj(name, P, close_u=False, uv=None, flip=False):
    nu, nv = P.shape[:2]
    verts = P.reshape(-1, 3)
    faces = []
    for i in range(nu if close_u else nu - 1):
        i2 = (i + 1) % nu
        for j in range(nv - 1):
            f = (i * nv + j, i2 * nv + j, i2 * nv + j + 1, i * nv + j + 1)
            faces.append(f[::-1] if flip else f)
    o = mesh_obj(name, verts, faces)
    if uv is not None:
        me = o.data
        me.uv_layers.new(name="UVMap")
        vi = np.empty(len(me.loops), int)
        me.loops.foreach_get("vertex_index", vi)
        me.uv_layers[0].data.foreach_set("uv", uv.reshape(-1, 2)[vi].reshape(-1))
    return o


def lathe(name, profile, mat, loc=(0, 0, 0), segs=48, rot=None, grain=2, smooth="sharp", sharp=50):
    """Surface of revolution of (r, z) profile points (bottom -> top) around local Z."""
    th = np.linspace(0, 2 * math.pi, segs, endpoint=False)
    pr = np.array(profile, float)
    P = np.zeros((segs, len(pr), 3))
    P[..., 0] = np.cos(th)[:, None] * pr[None, :, 0]
    P[..., 1] = np.sin(th)[:, None] * pr[None, :, 0]
    P[..., 2] = pr[None, :, 1]
    o = grid_obj(name, P, close_u=True)
    merge_doubles(o)
    return finish(o, mat, grain, loc, rot, smooth, sharp=sharp)


def tube(name, pts, r, mat, segs=12, caps=True, smooth="smooth", grain=2, closed=False):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    sp.use_cyclic_u = closed
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1)
    cu.bevel_depth = r
    cu.bevel_resolution = max(1, segs // 4 - 1)
    cu.use_fill_caps = caps
    co = new_obj(name + "_c", cu)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(co.evaluated_get(dg))
    bpy.data.objects.remove(co)
    o = new_obj(name, me)
    return finish(o, mat, grain, smooth=smooth, sharp=60)


def leg(name, top, bottom, r_top, r_bot, mat, segs=16, grain=2):
    """Tapered round leg between two points."""
    a, b = Vector(bottom), Vector(top)
    L = (b - a).length
    o = lathe(name, [(0, 0), (r_bot, 0), (r_bot, .002), (r_top, L - .001), (r_top * .9, L), (0, L)], mat, segs=segs, smooth="sharp", sharp=50)
    q = (b - a).normalized().to_track_quat("Z", "Y")
    o.data.transform(Matrix.Translation(a) @ q.to_matrix().to_4x4())
    o.data.update()
    return o


def pillow(name, w, hgt, t, mat, loc, rot, seed=0, pinch=.07, nu=26, nv=26, wr=.0035, corner=.6):
    """Throw pillow in the XZ plane (thickness along Y) with pinched seams and creases."""
    u = np.linspace(-1, 1, nu)
    v = np.linspace(-1, 1, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    X = U * w / 2 * (1 - pinch * (1 - V ** 2))
    Z = V * hgt / 2 * (1 - pinch * (1 - U ** 2))
    prof = np.clip((1 - np.abs(U) ** 2.2) * (1 - np.abs(V) ** 2.2), 0, 1) ** corner
    parts = []
    for s in (-1, 1):
        T = t / 2 * prof
        Q = np.stack((X, np.zeros_like(X), Z), axis=-1).reshape(-1, 3)
        cre = fbm(Q * np.array((1, 1, 1)) + s * .37, 7.0, 3, seed) * wr * prof.reshape(-1) ** .5
        Y = (s * T).reshape(-1) + cre
        G = np.stack((X.reshape(-1), Y, Z.reshape(-1)), axis=-1).reshape(nu, nv, 3)
        uvg = np.stack((X / TILE.get(mat.name, .3), Z / TILE.get(mat.name, .3)), axis=-1)
        parts.append(grid_obj(f"{name}_{s}", G, uv=uvg, flip=(s > 0)))
    o = join(name, parts)
    merge_doubles(o, 1e-6)
    return finish(o, mat, loc=loc, rot=rot, smooth="smooth", uv=False)


def join(name, objs, origin=(0, 0, 0)):
    objs = [o for o in objs if o is not None]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    o.data.name = name
    o.data.transform(Matrix.Translation(-Vector(origin)))
    o.location = Vector(origin)
    return o


def cloth_sim(o, colliders, frames=40, pin=None, mass=.3, tension=12, bending=.4, quality=6, dist=.004, self_col=False,
              shrink=0.0, gravity=None, friction=8, floor=True):
    """Cloth simulation of a grid object onto colliders (+ a floor at z = 0); the result is applied."""
    sc = bpy.context.scene
    tmp = []
    if floor:
        f = mesh_obj("_floor", [(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)], [(0, 1, 2, 3)])
        colliders = list(colliders) + [f]
        tmp.append(f)
    if pin is not None:
        vg = o.vertex_groups.new(name="pin")
        vg.add([int(i) for i in np.nonzero(pin)[0]], 1.0, "REPLACE")
    mod = o.modifiers.new("cloth", "CLOTH")
    st = mod.settings
    st.quality = quality
    st.mass = mass
    st.tension_stiffness = st.compression_stiffness = tension
    st.shear_stiffness = tension * .5
    st.bending_stiffness = bending
    st.air_damping = 1.5
    st.shrink_min = shrink
    if pin is not None:
        st.vertex_group_mass = "pin"
    if gravity is not None:
        sc.gravity = gravity
    cs = mod.collision_settings
    cs.use_collision = True
    cs.distance_min = dist
    cs.use_self_collision = self_col
    cs.self_distance_min = dist
    mod.point_cache.frame_start = 1
    mod.point_cache.frame_end = frames
    for c in colliders:
        cm = c.modifiers.new("col", "COLLISION")
        c.collision.thickness_outer = dist
        c.collision.cloth_friction = friction
        c.collision.damping = .8
    sc.frame_start, sc.frame_end = 1, frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    old = o.data
    o.data = me
    bpy.data.meshes.remove(old)
    for c in colliders:
        for m in [m for m in c.modifiers if m.type == "COLLISION"]:
            c.modifiers.remove(m)
    sc.frame_set(1)
    sc.gravity = (0, 0, -9.81)
    for t in tmp:
        bpy.data.objects.remove(t, do_unlink=True)
    return o


def thicken(o, t, subd=1, offset=-1):
    m = o.modifiers.new("solid", "SOLIDIFY")
    m.thickness = t
    m.offset = offset
    m.use_even_offset = True
    if subd:
        s = o.modifiers.new("sub", "SUBSURF")
        s.levels = s.render_levels = subd
    apply_mods(o)
    o.data.shade_smooth()
    return o


def import_ph(mid, keep=None):
    """Import a Poly Haven model (glTF 1k) -> list of mesh objects (transforms applied)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(PH / mid / f"{mid}_1k.gltf"))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = []
    for o in new:
        if o.type == "MESH":
            M = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
            o.data.transform(M)
            o.data.update()
            meshes.append(o)
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    for m in bpy.data.materials:   # imported texture images are referenced from disk: pack them
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and not n.image.packed_file:
                    n.image.pack()
    return meshes


def bounds(objs):
    P = np.concatenate([verts_np(o) @ np.array(o.matrix_world)[:3, :3].T + np.array(o.matrix_world)[:3, 3] for o in objs])
    return P.min(axis=0), P.max(axis=0)


def normalize(objs, rot_z=0.0, target=None, mode="uniform", ground=True):
    """Rotate about Z, scale (uniform to fit `target` (w, d, h) by height or per axis), pivot bottom centre."""
    R = Matrix.Rotation(rot_z, 4, "Z")
    for o in objs:
        o.data.transform(R)
    lo, hi = bounds(objs)
    size = hi - lo
    s = np.ones(3)
    if target is not None:
        t = np.array(target, float)
        if mode == "uniform":
            s[:] = t[2] / size[2]
        elif mode == "height":
            s[:] = t[2] / size[2]
        else:
            s = np.array([t[i] / size[i] if t[i] else 1 for i in range(3)])
    c = np.array(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2] if ground else 0))
    M = Matrix.Diagonal((*s, 1)) @ Matrix.Translation(Vector(-c))
    for o in objs:
        o.data.transform(M)
        o.data.update()
    return bounds(objs)


def ph_material(objs, name):
    for o in objs:
        for m in o.data.materials:
            if m and m.name.startswith(name):
                return m


def make_detail(mat, color, slot="primary", gain=.9, new_name="primary", tile_uv=None, contrast=1.0):
    """Turn an imported (scan) material into a re-colourable one: albedo / mean colour
    (detail map) x baseColorFactor = `color` (None -> keeps the scan's mean colour)."""
    nt = mat.node_tree
    b = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    link = b.inputs["Base Color"].links[0]
    tex = link.from_node
    img = tex.image
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(-1, 4)
    mean = px[:, :3].mean(axis=0)
    px[:, :3] = np.clip(gain * (1 + contrast * (px[:, :3] / mean - 1)), 0, 1)
    out = bpy.data.images.new(img.name + "_detail", w, h, alpha=False)
    out.pixels.foreach_set(px.reshape(-1))
    out.pack()
    tex.image = out
    orig = color or hexs(mean / gain)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    mix.inputs[6].default_value = lin(orig)
    nt.links.new(tex.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    mat.name = new_name
    mat["slot"] = slot
    mat["orig"] = orig
    return orig


def variants(orig, name="Оригинальный", kind="fabric"):
    """Same four swatches as the studio catalogue; `original` = the model's own colour."""
    base = [{"id": "original", "name": name, "color": orig, "roughness": .9 if kind == "fabric" else .6},
            {"id": "sand", "name": "Песочный", "color": "#c9b696", "roughness": .95 if kind == "fabric" else .6},
            {"id": "graphite", "name": "Графитовый", "color": "#5a5e62", "roughness": .93 if kind == "fabric" else .55},
            {"id": "walnut", "name": "Тёплый орех", "color": "#8b6c50", "roughness": .94 if kind == "fabric" else .55}]
    return base


def ph_source(*ids, extra=None):
    src = {"license": "CC0-1.0", "polyhaven": [{"id": i, "url": PH_URL + i} for i in ids]}
    if extra:
        src.update(extra)
    return src


def blender_source(textures):
    return {"generator": "asset_factory/landing_build_v2.py", "license": "CC0-1.0",
            "textures": [{"id": t, "url": PH_URL + t, "license": "CC0-1.0"} for t in textures]}


def used_textures():
    return sorted({k[0] for k in TEX})


# =========================================================================== upholstered seating
def legs4(prefix, w, d, h, mat, inset=.06, r_top=.02, r_bot=.013, splay=.012):
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - inset), sy * (d / 2 - inset)
            out.append(leg(f"{prefix}_{sx}_{sy}", (x, y, h), (x + sx * splay, y + sy * splay, 0), r_top, r_bot, mat))
    return out


def sofa_parts(w, d, h, seats, fab, pil_a, pil_b, legmat, arm_w=.2, chaise=None, left_arm=True, right_arm=True, seed=0, pillows=True):
    """Modern deep sofa: plinth, rounded arms, back, soft seat / back cushions, throw pillows.
    chaise = (depth_total, width) adds a chaise lounge on the right (sofa-corner)."""
    parts = []
    leg_h, base_top, seat_t = .07, .40, .17
    back_d = .21
    xl = -w / 2 + (arm_w if left_arm else 0)
    xr = w / 2 - (arm_w if right_arm else 0)
    inner = xr - xl
    # plinth under the cushions
    parts.append(rbox("base", (inner + .04, d - .03, base_top - leg_h - .01), ((xl + xr) / 2, -.01, leg_h + (base_top - leg_h) / 2), fab, r=.025, seg=3, subd=1, puff=(0, .004, 0)))
    for k, (on, x) in enumerate(((left_arm, -w / 2 + arm_w / 2), (right_arm, w / 2 - arm_w / 2))):
        if on:
            parts.append(rbox(f"arm_{k}", (arm_w, d, .62 - leg_h), (x, 0, leg_h + (.62 - leg_h) / 2), fab, r=.075, seg=4, subd=1, puff=(.008, .004, .012), wrinkle=.0012, seed=seed + k))
    back_top = h - .16
    parts.append(rbox("back", (w - (arm_w * .5 if left_arm else 0) - (arm_w * .5 if right_arm else 0), back_d, back_top - leg_h), (((-w / 2 + (arm_w / 2 if left_arm else 0)) + (w / 2 - (arm_w / 2 if right_arm else 0))) / 2, d / 2 - back_d / 2, leg_h + (back_top - leg_h) / 2), fab, r=.06, seg=4, subd=1, puff=(0, .006, .008)))
    cw = inner / seats
    sd = d - back_d - .005
    st = base_top + seat_t
    for i in range(seats):
        cx = xl + cw * (i + .5)
        parts.append(rbox(f"seat_{i}", (cw - .006, sd, seat_t), (cx, -d / 2 + sd / 2 - .012, base_top + seat_t / 2), fab, r=.045, seg=4, subd=2, puff=(.004, .008, .014), wrinkle=.003, wfreq=6, seed=seed + 10 + i, piping=.0045))
        bh = h - st + .02
        lean = math.radians(13)
        bt = .2
        yb = d / 2 - back_d - bt / 2 + .07
        parts.append(rbox(f"backc_{i}", (cw - .008, bt, bh), (cx, yb, st - .02 + bh / 2 - .015), fab, r=.055, seg=4, subd=2, puff=(.006, .022, .01), wrinkle=.0035, wfreq=5, seed=seed + 20 + i, rot=(-lean, 0, 0)))
    if chaise:
        cd_total, cwid = chaise
        cx = w / 2 - cwid / 2
        ext = cd_total - d          # how far the chaise reaches in front of the sofa
        yc = -d / 2 - ext / 2
        parts.append(rbox("chaise_base", (cwid, ext + .03, base_top - leg_h - .01), (cx, yc + .01, leg_h + (base_top - leg_h) / 2), fab, r=.025, seg=3, subd=1))
        L = ext + sd
        parts.append(rbox("chaise_seat", (cwid - .006, L, seat_t), (cx, -d / 2 - ext + L / 2 - .012, base_top + seat_t / 2), fab, r=.045, seg=4, subd=2, puff=(.006, .01, .016), wrinkle=.003, wfreq=6, seed=seed + 31, piping=.0045))
    if pillows:
        for k, (x, yaw, m) in enumerate(((xl + .3, .2, pil_a), (xr - .3, -.24, pil_b))):
            parts.append(pillow(f"pillow_{k}", .48, .48, .16, m, (x, d / 2 - back_d - .24, st + .2), (math.radians(-20), yaw * .3, yaw), seed=seed + 40 + k))
    ls = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            ls.append(rbox(f"leg_{sx}_{sy}", (.045, .045, leg_h), (sx * (w / 2 - .09), sy * (d / 2 - .09), leg_h / 2), legmat, r=.006, taper=(.75, .75), grain=2))
    if chaise:
        cx = w / 2 - chaise[1] / 2
        for sx in (-1, 1):
            ls.append(rbox(f"leg_ch_{sx}", (.045, .045, leg_h), (cx + sx * (chaise[1] / 2 - .09), -chaise[0] + d / 2 + .09, leg_h / 2), legmat, r=.006, taper=(.75, .75), grain=2))
    return parts + ls


def build_sofa():
    fab = fabric("primary", "herringbone", "#c2ae93", slot="primary", nstr=1.6, scale=2.2, contrast=1.6)
    pa = fabric("pillow_boucle", "boucle", "#ece3d4", nstr=1.2, sheen=.3, size=256)
    pb = fabric("pillow_rust", "velvet", "#9a5530", nstr=.8, sheen=.5, size=256)
    legm = wood("legs", "walnut", "#4a3426", size=256)
    parts = sofa_parts(2.2, .95, .85, 3, fab, pa, pb, legm, seed=1)
    META.update(variants=variants(fab["orig"]), notes="Modern deep three-seater: soft seat and back cushions, two throw pillows (boucle, rust velvet). Upholstery = material `primary`.")
    return [join("sofa", parts)]


def build_sofa_corner():
    fab = fabric("primary", "herringbone", "#c2ae93", slot="primary", nstr=1.6, scale=2.2, contrast=1.6)
    pa = fabric("pillow_boucle", "boucle", "#ece3d4", nstr=1.2, sheen=.3, size=256)
    pb = fabric("pillow_rust", "velvet", "#9a5530", nstr=.8, sheen=.5, size=256)
    legm = wood("legs", "walnut", "#4a3426", size=256)
    parts = sofa_parts(2.8, .95, .85, 3, fab, pa, pb, legm, chaise=(1.8, .85), right_arm=False, seed=5)
    # throw blanket over the left arm
    knit = fabric("throw", "knit", "#a7754c", nstr=1.2)
    arms = [p for p in parts if p.name.startswith("arm")]
    tw, tl = .55, 1.0
    nu, nv = 22, 38
    u = np.linspace(-tw / 2, tw / 2, nu)
    v = np.linspace(-tl / 2, tl / 2, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    ax = -2.8 / 2 + .1
    G = np.stack((ax + V, U - .08, .655 + RNG.normal(0, .002, U.shape)), axis=-1)
    th = grid_obj("throw", G, uv=np.stack((U / .27, V / .27), axis=-1))
    th.data.materials.append(knit)
    seat = [p for p in parts if p.name.startswith(("seat", "base", "back"))]
    pin = (np.abs(V) < .035).reshape(-1)
    cloth_sim(th, arms + seat, frames=60, pin=pin, mass=.4, tension=8, bending=.3, dist=.005, friction=15)
    thicken(th, .008, 1)
    parts.append(th)
    META.update(variants=variants(fab["orig"]), notes="Corner sofa 2.8 x 1.8 m, chaise on the right (+X, toward the front), knit throw on the left arm. Upholstery = `primary`.")
    return [join("sofa-corner", parts)]


def soft_armchair(fab, legm, pil=None, seed=3):
    w, d, h = .82, .84, .86
    arm_w = .17
    parts = sofa_parts(w, d, h, 1, fab, fab, fab, legm, arm_w=arm_w, seed=seed, pillows=False)
    if pil is not None:
        parts.append(pillow("pillow", .42, .36, .14, pil, (0, d / 2 - .21 - .2, .57 + .17), (math.radians(-20), 0, .08), seed=seed + 5))
    return parts


def build_armchair_velvet():
    fab = pbr("primary", "velour_velvet", "#1f4a33", nstr=.8, sheen=.5, sheen_tint=(.16, .3, .2), slot="primary")
    TILE["primary"] = .28
    legm = wood("walnut", "walnut", "#4a3426")
    parts = soft_armchair(fab, legm, seed=4)
    v = [{"id": "emerald", "name": "Изумрудный бархат", "color": fab["orig"], "roughness": .8}] + variants(fab["orig"], "Изумрудный бархат")
    META.update(variants=v, notes="Soft lounge armchair (same family as `sofa`), deep emerald velvet (`primary`), walnut legs. `armchair-wire` is its quad-cage twin.")
    return [join("armchair-velvet", parts)]


def build_armchair():
    objs = import_ph("modern_arm_chair_01")
    normalize(objs, 0.0, (.78, 0, .98), "uniform")
    o = join("armchair", objs)
    cush = ph_material([o], "modern_arm_chair_01_pillow")
    orig = make_detail(cush, "#a2562f", gain=.82)
    for m in o.data.materials:
        if m.name.startswith("modern_arm_chair_01_legs"):
            m.name = "oak_frame"
            m["slot"] = "oak_frame"
    META.update(variants=variants(orig, "Терракота"), source=ph_source("modern_arm_chair_01"),
                notes="Poly Haven scan, mid-century oak frame; leather cushions re-coloured terracotta (detail albedo, `primary`).")
    return [o]


def build_chair():
    objs = import_ph("dining_chair_02")
    normalize(objs, 0.0, (0, 0, .92), "uniform")
    o = join("chair", objs)
    m = o.data.materials[0]
    orig = make_detail(m, "#a8927a", gain=.85, contrast=.4)
    META.update(variants=variants(orig, "Кремовый"), source=ph_source("dining_chair_02"),
                notes="Poly Haven scan, tufted dining chair; upholstery and legs share one scan material, re-coloured cream (`primary`). Seat front = +Z.")
    return [o]


# =========================================================================== tables & case goods
def build_coffee():
    top = wood("primary", "walnut", None, slot="primary", size=1024, coat=.25)
    w, d, h, t = .9, .6, .42, .035
    parts = [prism("top", superellipse(w / 2, d / 2, 2.4, 72), h - t, h, top, r=.008, seg=3, grain=0)]
    parts.append(prism("apron", superellipse(w / 2 - .085, d / 2 - .075, 2.4, 64), h - t - .06, h - t, top, r=.006, seg=2, grain=0))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - .14), sy * (d / 2 - .12)
            parts.append(leg(f"leg_{sx}_{sy}", (x, y, h - t), (x + sx * .03, y + sy * .02, 0), .022, .014, top))
    META.update(variants=variants(top["orig"], "Орех", "wood"), notes="Soft-oval walnut coffee table on splayed tapered legs (`primary` = walnut).")
    return [join("coffee", parts)]


def build_table():
    top = wood("primary", "oak", None, slot="primary", size=1024, coat=.2)
    w, d, h, t = 1.4, .8, .75, .032
    parts = [prism("top", rrect(w, d, .06, 10), h - t, h, top, r=.007, seg=3, grain=0)]
    ins = .09
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"leg_{sx}_{sy}", (.055, .055, h - t), (sx * (w / 2 - ins), sy * (d / 2 - ins), (h - t) / 2), top, r=.012, seg=3, taper=(1.0, 1.0)))
    for sy in (-1, 1):
        parts.append(rbox(f"apron_x_{sy}", (w - 2 * ins - .04, .022, .08), (0, sy * (d / 2 - ins), h - t - .04), top, r=.003, grain=0))
    for sx in (-1, 1):
        parts.append(rbox(f"apron_y_{sx}", (.022, d - 2 * ins - .04, .08), (sx * (w / 2 - ins), 0, h - t - .04), top, r=.003, grain=1))
    META.update(variants=variants(top["orig"], "Дуб", "wood"), notes="Solid-oak dining table, rounded corners, aprons (`primary` = oak).")
    return [join("table", parts)]


def drawer_front(name, w, h, cx, cz, y_front, mat, t=.019, gap=.003):
    return rbox(name, (w - gap, t, h - gap), (cx, y_front + t / 2, cz), mat, r=.0025, seg=2, grain=0)


def bar_pull(name, cx, cz, y_front, length, mat, vertical=False, r=.006, stand=.03):
    a = (cx - (0 if vertical else length / 2), y_front, cz - (length / 2 if vertical else 0))
    b = (cx + (0 if vertical else length / 2), y_front, cz + (length / 2 if vertical else 0))
    pts = []
    n = 10
    for i in range(n + 1):
        t = i / n
        p = np.array(a) + (np.array(b) - np.array(a)) * t
        bend = min(1, min(t, 1 - t) / .08)
        p[1] -= stand * (1 - (1 - bend) ** 2)
        pts.append(tuple(p))
    return tube(name, pts, r, mat, segs=10)


def case_body(prefix, w, d, z0, z1, mat, side_t=.02, back=True, top_over=.0):
    parts = [rbox(f"{prefix}_top", (w + 2 * top_over, d + top_over, side_t), (0, -top_over / 2, z1 - side_t / 2), mat, r=.003, grain=0),
             rbox(f"{prefix}_bottom", (w - 2 * side_t, d - .01, side_t), (0, .005, z0 + side_t / 2), mat, r=.002, grain=0)]
    for sx in (-1, 1):
        parts.append(rbox(f"{prefix}_side_{sx}", (side_t, d, z1 - z0 - side_t), (sx * (w / 2 - side_t / 2), 0, z0 + (z1 - z0 - side_t) / 2), mat, r=.003, grain=2))
    if back:
        parts.append(rbox(f"{prefix}_back", (w - 2 * side_t, .008, z1 - z0 - 2 * side_t), (0, d / 2 - .004, (z0 + z1) / 2), mat, r=.001, grain=2))
    return parts


def build_nightstand():
    wm = wood("primary", "walnut", None, slot="primary", size=512, coat=.2)
    brass = plain("brass", "#c9a56b", .28, 1)
    w, d, h, leg_h = .5, .4, .52, .15
    parts = case_body("case", w, d, leg_h, h, wm, top_over=.01)
    parts.append(rbox("shelf", (w - .04, d - .02, .016), (0, .01, leg_h + .16), wm, r=.002, grain=0))
    dz0, dz1 = leg_h + .17, h - .02
    yf = -d / 2 - .001
    parts.append(drawer_front("drawer", w - .04, dz1 - dz0, 0, (dz0 + dz1) / 2, yf - .019, wm))
    parts.append(lathe("knob", [(0, 0), (.012, 0), (.013, .004), (.009, .012), (.016, .02), (.015, .026), (0, .027)], brass, (0, yf - .019, (dz0 + dz1) / 2), 24, rot=(math.pi / 2, 0, 0)))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - .05), sy * (d / 2 - .05)
            parts.append(leg(f"leg_{sx}_{sy}", (x, y, leg_h + .001), (x + sx * .02, y + sy * .015, 0), .018, .011, wm))
    META.update(variants=variants(wm["orig"], "Орех", "wood"), notes="Walnut bedside table: drawer with brass knob, open shelf, tapered legs (`primary` = walnut).")
    return [join("nightstand", parts)]


def build_dresser():
    wm = wood("primary", "walnut", None, slot="primary", size=1024, coat=.2)
    brass = plain("brass", "#c9a56b", .28, 1)
    w, d, h, leg_h = 1.0, .45, .86, .14
    parts = case_body("case", w, d, leg_h, h, wm, top_over=.008)
    yf = -d / 2 - .001
    rows = 3
    z0, z1 = leg_h + .02, h - .02
    rh = (z1 - z0) / rows
    for r_ in range(rows):
        for c in (-1, 1):
            cx = c * (w - .04) / 4
            cz = z0 + rh * (r_ + .5)
            parts.append(drawer_front(f"drawer_{r_}_{c}", (w - .04) / 2, rh, cx, cz, yf - .019, wm))
            parts.append(bar_pull(f"pull_{r_}_{c}", cx, cz + rh * .28, yf - .019, .16, brass, r=.005, stand=.022))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - .06), sy * (d / 2 - .06)
            parts.append(leg(f"leg_{sx}_{sy}", (x, y, leg_h + .001), (x + sx * .02, y + sy * .015, 0), .02, .012, wm))
    META.update(variants=variants(wm["orig"], "Орех", "wood"), notes="Walnut chest of six drawers with brass bar pulls and tapered legs (`primary` = walnut).")
    return [join("dresser", parts)]


def build_wardrobe():
    oak = wood("primary", "oak", None, slot="primary", size=1024)
    dark = plain("plinth", "#2a2522", .6)
    metal = plain("handle", "#b8935e", .3, 1)
    w, d, h = 1.8, .6, 2.2
    plinth = .07
    parts = [rbox("plinth", (w - .06, d - .08, plinth), (0, .02, plinth / 2), dark, r=.002)]
    parts += case_body("case", w, d - .02, plinth, h, oak, side_t=.022)
    nd = 3
    dw = (w - .044) / nd
    yf = -(d - .02) / 2 - .001
    for i in range(nd):
        cx = -w / 2 + .022 + dw * (i + .5)
        parts.append(rbox(f"door_{i}", (dw - .004, .02, h - plinth - .03), (cx, yf - .01, plinth + .01 + (h - plinth - .03) / 2), oak, r=.002, seg=2, grain=2))
        hx = cx + (dw / 2 - .05) * (1 if i == 0 else -1 if i == 2 else 1)
        parts.append(bar_pull(f"handle_{i}", hx, 1.05, yf - .02, .42, metal, vertical=True, r=.0065, stand=.028))
    META.update(variants=variants(oak["orig"], "Дуб", "wood"), notes="Flat-front oak wardrobe: three doors with 4 mm shadow gaps, slim brass bar handles, recessed dark plinth (`primary` = oak).")
    return [join("wardrobe", parts)]


def build_desk():
    oak = wood("primary", "oak", None, slot="primary", size=1024, coat=.15)
    black = plain("steel_black", "#1d1d1f", .45, 1)
    brass = plain("brass", "#c9a56b", .28, 1)
    w, d, h, t = 1.2, .6, .75, .03
    parts = [prism("top", rrect(w, d, .012, 4), h - t, h, oak, r=.005, grain=0)]
    pw = .4
    px = -w / 2 + pw / 2 + .01
    parts += [rbox(f"ped_{n}", s, l, oak, r=.002, grain=g) for n, s, l, g in (
        ("side_l", (.018, d - .04, h - t), (px - pw / 2 + .009, 0, (h - t) / 2), 2),
        ("side_r", (.018, d - .04, h - t), (px + pw / 2 - .009, 0, (h - t) / 2), 2),
        ("back", (pw - .036, .012, h - t - .04), (px, d / 2 - .03, (h - t) / 2 + .02), 2),
        ("bottom", (pw - .036, d - .06, .018), (px, 0, .03), 0))]
    for k, (z0, z1) in enumerate(((.04, .38), (.385, h - t - .005))):
        parts.append(drawer_front(f"drawer_{k}", pw - .04, z1 - z0, px, (z0 + z1) / 2, -(d - .04) / 2 - .02, oak))
        parts.append(bar_pull(f"pull_{k}", px, z1 - .045, -(d - .04) / 2 - .02, .14, brass, r=.005, stand=.02))
    for sy in (-1, 1):
        x, y = w / 2 - .05, sy * (d / 2 - .05)
        parts.append(rbox(f"leg_{sy}", (.035, .035, h - t), (x, y, (h - t) / 2), black, r=.004))
    parts.append(rbox("rail", (w - pw - .08, .02, .05), (px + pw / 2 + (w - pw - .08) / 2 - .005 + .02, d / 2 - .05, h - t - .025), black, r=.003))
    META.update(variants=variants(oak["orig"], "Дуб", "wood"), notes="Oak writing desk with a two-drawer pedestal (left) and slim black steel legs (`primary` = oak).")
    return [join("desk", parts)]


BOOK_COLORS = ["#d9cdb8", "#a4553a", "#6d7a64", "#2f3a4a", "#c9a46a", "#3b3632", "#e8e1d3", "#8c6b4f", "#b99a7a", "#556b6f"]


def books_row(prefix, x0, x1, z, y, depth_max, h_max, mats, seed=0, lean_last=True):
    rng = np.random.default_rng(seed)
    parts = []
    x = x0
    k = 0
    while x < x1 - .03:
        bt = rng.uniform(.018, .042)
        bh = rng.uniform(.17, h_max)
        bd = rng.uniform(.13, depth_max)
        if x + bt > x1:
            break
        m = mats[rng.integers(len(mats))]
        parts.append(rbox(f"{prefix}_{k}", (bt, bd, bh), (x + bt / 2, y + (depth_max - bd) / 2 * 0 - .0, z + bh / 2), m, r=.002, seg=2))
        x += bt + .001
        k += 1
    return parts


def book_mats(n=6, seed=0):
    rng = np.random.default_rng(seed)
    cols = rng.choice(BOOK_COLORS, n, replace=False)
    return [plain(f"book_{i}", c, .7) for i, c in enumerate(cols)]


def ceramic(name="ceramic", color="#e9e2d6"):
    return plain(name, color, .45, coat=.2)


def vase_obj(name, loc, hgt, mat, style=0):
    profiles = [
        [(0, 0), (.04, 0), (.06, .03), (.065, .08), (.05, .13), (.03, .16), (.028, .19), (.033, .2), (.027, .2), (.022, .19), (0, .18)],
        [(0, 0), (.05, 0), (.055, .02), (.052, .12), (.045, .15), (.047, .155), (.04, .155), (0, .145)],
        [(0, 0), (.06, 0), (.08, .05), (.085, .09), (.07, .12), (.072, .125), (.064, .125), (0, .11)],
    ]
    pr = profiles[style]
    hmax = max(p[1] for p in pr)
    pr = [(r * hgt / hmax, z * hgt / hmax) for r, z in pr]
    return lathe(name, pr, mat, loc, 40, smooth="smooth")


def build_shelf():
    wm = wood("primary", "walnut", None, slot="primary", size=512)
    w, d, h = .8, .35, 1.8
    t = .022
    parts = case_body("case", w, d, 0.0, h, wm, side_t=t)
    parts.append(rbox("kick", (w - 2 * t, .018, .06), (0, -d / 2 + .03, .03), wm, r=.002, grain=0))
    levels = [.06, .43, .8, 1.17, 1.49]
    for i, z in enumerate(levels[1:]):
        parts.append(rbox(f"board_{i}", (w - 2 * t, d - .012, t), (0, .004, z), wm, r=.002, grain=0))
    bm = book_mats(7, 2)
    cer = ceramic()
    cer2 = ceramic("ceramic_clay", "#b57452")
    zs = [z + t / 2 for z in levels]
    parts += books_row("bk0", -w / 2 + t + .01, .05, zs[0] + .0, -.02, .24, .31, bm, 1)
    parts.append(vase_obj("vase0", (.2, -.02, zs[0]), .22, cer2, 0))
    parts += books_row("bk1", .02, w / 2 - t - .01, zs[1], -.02, .23, .28, bm, 2)
    parts.append(vase_obj("vase1", (-.2, -.03, zs[1]), .12, cer, 2))
    parts += books_row("bk2", -w / 2 + t + .01, -.1, zs[2], -.02, .24, .3, bm, 3)
    stack_z = zs[2]
    for k in range(4):
        th = .03 + .008 * (k % 2)
        parts.append(rbox(f"stack_{k}", (.24 - .02 * k, .17 - .01 * k, th), (.17, -.03, stack_z + th / 2), bm[k % len(bm)], r=.002, rot=(0, 0, .05 * (k - 1.5))))
        stack_z += th
    parts.append(vase_obj("vase2", (.17, -.03, stack_z), .1, cer, 1))
    parts += books_row("bk3", -.05, w / 2 - t - .01, zs[3], -.02, .22, .27, bm, 4)
    parts.append(vase_obj("vase3", (-.22, -.03, zs[3]), .16, cer, 0))
    META.update(variants=variants(wm["orig"], "Орех", "wood"), notes="Open walnut bookcase styled with books and ceramics (`primary` = walnut frame).")
    return [join("shelf", parts)]


def build_wall_shelf():
    wm = wood("primary", "walnut", None, slot="primary", size=512)
    w, d = 1.0, .24
    parts = [rbox("board", (w, d, .035), (0, 0, .0175), wm, r=.003, grain=0)]
    bm = book_mats(6, 7)
    parts += books_row("bk", -.46, -.12, .035, -.01, .2, .22, bm, 9)
    stack_z = .035
    for k in range(3):
        th = .028 + .01 * (k % 2)
        parts.append(rbox(f"stack_{k}", (.21 - .02 * k, .15, th), (.2, -.01, stack_z + th / 2), bm[k], r=.002, rot=(0, 0, .06 * (k - 1))))
        stack_z += th
    parts.append(vase_obj("vase", (.2, -.01, stack_z), .1, ceramic(), 1))
    parts.append(vase_obj("vase_b", (.02, 0, .035), .2, ceramic("ceramic_clay", "#b57452"), 0))
    META.update(variants=variants(wm["orig"], "Орех", "wood"), notes="Floating walnut wall shelf (board 1.0 x 0.24 m) styled with books and vases; back face at +Y = wall (glTF -Z).")
    return [join("wall-shelf", parts)]


# =========================================================================== beds
def headboard_channels(prefix, w, z0, z1, y, fab, n, t=.09):
    parts = [rbox(f"{prefix}_board", (w, .06, z1 - z0), (0, y + .03, (z0 + z1) / 2), fab, r=.02, seg=3, subd=1)]
    cw = w / n
    for i in range(n):
        cx = -w / 2 + cw * (i + .5)
        parts.append(rbox(f"{prefix}_ch_{i}", (cw - .004, t, z1 - z0 - .03), (cx, y - t / 2 + .01, (z0 + z1) / 2 - .005), fab, r=.035, seg=4, subd=2, puff=(.002, .012, .004), wrinkle=.0012, seed=i))
    return parts


def duvet(name, w, length, z, y_head, colliders, mat, seed=0, res=.035, drop=.2):
    nu, nv = int((w + 2 * drop) / res) + 1, int((length + drop) / res) + 1
    u = np.linspace(-(w / 2 + drop), w / 2 + drop, nu)
    v = np.linspace(y_head - length - drop, y_head, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    rng = np.random.default_rng(seed)
    G = np.stack((U, V, z + rng.normal(0, .002, U.shape) + .006 * (1 + np.sin(U * 5 + V * 3))), axis=-1)
    o = grid_obj(name, G, uv=np.stack((U / TILE[mat.name], V / TILE[mat.name]), axis=-1))
    o.data.materials.append(mat)
    pin = (np.abs(V - y_head) < res * .6).reshape(-1)
    return cloth_sim(o, colliders, frames=60, pin=pin, mass=.35, tension=10, bending=.6, dist=.006, friction=15)


def build_bed_double():
    fab = fabric("primary", "herringbone", "#c9bba7", slot="primary", nstr=1.1)
    sheet = fabric("bedding", "jersey", "#f1ede6", nstr=.9, sheen=.15)
    pil2 = fabric("pillow_linen", "linen", "#d8c7ae", nstr=1.0, size=256)
    pil3 = fabric("pillow_rust", "velvet", "#9a5530", nstr=.8, sheen=.5, size=256)
    throw = fabric("throw", "knit", "#8f6040", nstr=1.3, size=256)
    legm = wood("legs", "walnut", "#3e2c21")
    W, L = 1.8, 2.2
    mw, ml = 1.6, 2.0
    base_z0, base_z1 = .06, .32
    hb_y = L / 2 - .05
    parts = [rbox("base", (W, L - .1, base_z1 - base_z0), (0, -.05, (base_z0 + base_z1) / 2), fab, r=.03, seg=3, subd=1, puff=(.004, .004, .004))]
    parts += headboard_channels("head", W + .04, base_z0, 1.1, hb_y, fab, 9)
    mat_top = base_z1 + .22
    mattress = rbox("mattress", (mw, ml, .24), (0, hb_y - .09 - ml / 2, base_z1 + .11), sheet, r=.06, seg=4, subd=2, puff=(.004, .004, .012), wrinkle=.001)
    pillows = []
    for k, x in enumerate((-.4, .4)):
        pillows.append(pillow(f"pillow_big_{k}", .66, .46, .17, sheet, (x, hb_y - .24, mat_top + .17), (math.radians(-55), 0, (-1) ** k * .04), seed=60 + k))
    for k, (x, m) in enumerate(((-.33, pil2), (.33, pil2))):
        pillows.append(pillow(f"pillow_deco_{k}", .5, .38, .14, m, (x, hb_y - .4, mat_top + .16), (math.radians(-35), 0, (-1) ** k * .1), seed=70 + k))
    pillows.append(pillow("pillow_lumbar", .45, .27, .12, pil3, (0, hb_y - .52, mat_top + .12), (math.radians(-25), 0, .02), seed=77))
    dv = duvet("duvet", mw, 1.55, mat_top + .02, hb_y - .55, [mattress, parts[0]], sheet, seed=4, drop=.26)
    thicken(dv, .03, 1, offset=1)
    # throw across the foot
    tw = .6
    nu, nv = int((W + .5) / .03), int(tw / .03)
    u = np.linspace(-(W + .5) / 2, (W + .5) / 2, nu)
    v = np.linspace(-L / 2 + .15, -L / 2 + .15 + tw, nv)
    U, V = np.meshgrid(u, v, indexing="ij")
    G = np.stack((U, V, mat_top + .17 + RNG.normal(0, .004, U.shape)), axis=-1)
    th = grid_obj("throw", G, uv=np.stack((U / .27, V / .27), axis=-1))
    th.data.materials.append(throw)
    cloth_sim(th, [dv, mattress, parts[0]], frames=45, mass=.4, tension=8, bending=.5, dist=.006)
    thicken(th, .01, 1, offset=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(rbox(f"leg_{sx}_{sy}", (.05, .05, base_z0), (sx * (W / 2 - .1), sy * (L / 2 - .15), base_z0 / 2), legm, r=.005))
    META.update(variants=variants(fab["orig"]), notes="Upholstered double bed (mattress 160 x 200): channel-tufted headboard, draped duvet (cloth simulation), four pillows, knit throw. Frame / headboard = `primary`.")
    return [join("bed-double", parts + [mattress, dv, th] + pillows)]


def build_bed_kids():
    oak = wood("primary", "white_oak", None, slot="primary", size=512)
    sheet = fabric("bedding", "jersey", "#f1ede6", nstr=.9)
    cover = fabric("duvet", "waffle", "#b9c4b0", nstr=1.1)
    W, L = .9, 1.7
    mw, ml = .8, 1.6
    parts = []
    for sy, hh in ((1, .66), (-1, .46)):
        y = sy * (L / 2 - .015)
        parts.append(prism(f"end_{sy}", LP.fillet_poly([(W / 2, 0), (W / 2, hh), (-W / 2, hh), (-W / 2, 0)], [0, .12, .12, 0], 10), -.015, .015, oak, r=.006, grain=1, loc=(0, y, 0), rot=(math.pi / 2, 0, 0)))
    for sx in (-1, 1):
        parts.append(rbox(f"rail_{sx}", (.03, L - .03, .12), (sx * (W / 2 - .015), 0, .2), oak, r=.006, grain=1))
    mattress = rbox("mattress", (mw, ml, .16), (0, 0, .2 + .06 + .08), sheet, r=.05, seg=4, subd=2, puff=(.003, .003, .01))
    top = .2 + .06 + .16
    pil = pillow("pillow", .5, .34, .13, sheet, (0, L / 2 - .25, top + .06), (math.radians(-75), 0, .03), seed=81)
    dv = duvet("duvet", mw, 1.15, top + .02, L / 2 - .45, [mattress] + parts, cover, seed=6, drop=.16, res=.03)
    thicken(dv, .025, 1, offset=1)
    parts.append(rbox("slats", (W - .06, L - .06, .03), (0, 0, .245), oak, r=.003, grain=1))
    META.update(variants=variants(oak["orig"], "Светлый дуб", "wood"), notes="Kids' single bed (mattress 80 x 160) in light oak with a side guard, waffle duvet (cloth simulation) and pillow (`primary` = oak).")
    return [join("bed-kids", parts + [mattress, pil, dv])]


# =========================================================================== rug, lamp, plants, decor
def rug_maps(w, d, px_w=1024, pitch=.028, border=.065, seed=5):
    """Procedural hand-loomed wool/jute weave: chevron rows, heathered tone, darker border.
    Returns (albedo detail rgba, normal rgba) with row 0 = v = 0 (Blender order)."""
    rng = np.random.default_rng(seed)
    px_h = int(round(px_w * d / w / 4)) * 4
    yy, xx = np.mgrid[0:px_h, 0:px_w].astype(np.float32)
    X, Y = xx / px_w * w, yy / px_h * d
    row = Y / pitch
    fr = row - np.floor(row)
    sgn = np.where(np.floor(row) % 2 == 0, 1.0, -1.0)
    yarn = .5 + .5 * np.cos(2 * math.pi * (X / pitch + sgn * fr * .9))
    groove = np.sin(math.pi * fr) ** .7
    H = groove * (.55 + .45 * yarn)
    H += rng.normal(0, .06, H.shape)
    def blur_noise(scale, amp):
        gh, gw = int(px_h / scale) + 2, int(px_w / scale) + 2
        g = rng.normal(0, 1, (gh, gw))
        ys, xs = np.arange(px_h) / scale, np.arange(px_w) / scale
        g = np.array([np.interp(xs, np.arange(gw), r) for r in g])           # rows -> full width
        g = np.array([np.interp(ys, np.arange(gh), c) for c in g.T]).T       # columns -> full height
        return g * amp
    row_tone = rng.normal(0, .01, int(d / pitch) + 2)[np.floor(row).astype(int)]
    tone = .88 + .16 * (H - .5) + row_tone + blur_noise(60, .025) + blur_noise(8, .012) + rng.normal(0, .02, H.shape)
    edge = np.minimum(np.minimum(X, w - X), np.minimum(Y, d - Y))
    band = (edge < border).astype(np.float32)
    line = ((edge > border + .012) & (edge < border + .02)).astype(np.float32)
    tone = tone * (1 - .45 * band) * (1 - .25 * line)
    alb = np.clip(np.stack([tone, tone * .985, tone * .96, np.ones_like(tone)], -1), 0, 1)
    gy, gx = np.gradient(H)
    k = 2.6
    n = np.stack([-gx * k, -gy * k, np.ones_like(H)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    nrm = np.concatenate([n * .5 + .5, np.ones_like(H)[..., None]], -1)
    return alb.astype(np.float32), nrm.astype(np.float32)


def image_from(name, arr, colorspace="sRGB"):
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).reshape(-1))
    img.pack()
    return img


def build_rug():
    w, d, t = 2.0, 1.4, .013
    alb, nrm = rug_maps(w, d)
    mat = bpy.data.materials.new("primary")
    mat.use_nodes = True
    mat["slot"] = "primary"
    orig = "#cbb597"
    mat["orig"] = orig
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = image_from("rug_albedo", alb)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    mix.inputs[6].default_value = lin(orig)
    nt.links.new(ta.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = image_from("rug_normal", nrm, "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 1.0
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = .95
    b.inputs["Sheen Weight"].default_value = 1
    b.inputs["Sheen Tint"].default_value = (.2, .2, .2, 1)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(w, d, t), verts=bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6], cuts=16, use_grid_fill=True)
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6 and (abs(abs(e.verts[0].co.x) - w / 2) < 1e-6 and abs(abs(e.verts[1].co.x) - w / 2) < 1e-6 or abs(abs(e.verts[0].co.y) - d / 2) < 1e-6 and abs(abs(e.verts[1].co.y) - d / 2) < 1e-6)],
                    offset=.004, segments=2, profile=.5, affect="EDGES", clamp_overlap=True)
    o = bm_obj("field", bm)
    P = verts_np(o)
    P[:, 2] += t / 2 + np.maximum(0, fbm(P * np.array((1, 1, 0)), 1.1, 2, 3)) * .002 * (P[:, 2] > 0)
    set_verts(o, P)
    me = o.data
    me.uv_layers.new(name="UVMap")
    vi = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", vi)
    Q = verts_np(o)[vi]
    uv = np.stack(((Q[:, 0] + w / 2) / w, (Q[:, 1] + d / 2) / d), axis=1)
    me.uv_layers[0].data.foreach_set("uv", uv.reshape(-1))
    parts = [finish(o, mat, uv=False)]
    fr = plain("fringe", "#d9c9ad", .95)
    for sx in (-1, 1):
        n = 64
        for i in range(n):
            y = -d / 2 + .03 + (d - .06) * (i + .5) / n
            L = .055 + RNG.uniform(-.008, .008)
            x0 = sx * w / 2
            pts = [(x0 - sx * .006, y, .006), (x0 + sx * L * .45, y + RNG.uniform(-.004, .004), .003), (x0 + sx * L, y + RNG.uniform(-.01, .01), .0018)]
            parts.append(tube(f"fr_{sx}_{i}", pts, .0026, fr, segs=4))
    o = join("rug", parts)
    META.update(variants=variants(orig, "Натуральный"), source=blender_source([]) | {"textures": []},
                notes="Hand-loomed wool/jute rug 2.0 x 1.4 m (procedural chevron weave albedo + normal, unique UVs), darker border band, fringe on the short ends (`primary`).")
    return [o]


def build_lamp():
    brass = plain("brass", "#c8a064", .25, 1)
    marble_m = marble("base_marble")
    inner = plain("shade_inner", "#f3e7d3", .6)
    bulb = plain("bulb_warm", "#ffdcaa", .3, emit=4.0)
    h = 1.85
    reach = .62
    parts = [prism("base", superellipse(.15, .15, 2, 48), 0, .035, marble_m, r=.008, grain=0)]
    parts.append(lathe("collar", [(0, .035), (.025, .035), (.022, .07), (0, .07)], brass, segs=24))
    # pole: straight then a smooth arc forward (-Y) ending above the shade
    pts = [(0, 0, .05), (0, 0, 1.2)]
    r_ = .42
    for a in np.linspace(0, math.pi * .62, 18)[1:]:
        pts.append((0, -r_ * (1 - math.cos(a)), 1.2 + r_ * math.sin(a)))
    end = pts[-1]
    parts.append(tube("pole", pts, .011, brass, segs=12))
    sx, sy, sz = end
    drop = [(sx, sy, sz), (sx, sy - .05, sz - .03), (sx, sy - .1, sz - .1), (sx, sy - .12, sz - .18)]
    parts.append(tube("hook", drop, .008, brass, segs=10))
    shade_top = sz - .18
    cy = sy - .12
    R, sh = .2, .17
    prof = [(.02, 0), (.05, -.006), (.1, -.03), (.15, -.07), (.185, -.12), (.2, -sh)]
    outer = [(r_, shade_top + z) for r_, z in prof]
    parts.append(lathe("shade", [(0, shade_top + .01), (.02, shade_top + .01)] + outer + [(R + .003, shade_top - sh - .002)], brass, (0, cy, 0), 64, smooth="smooth"))
    innerp = [(R - .003, shade_top - sh + .002)] + [(max(0, r_ - .003), z - .003) for r_, z in outer[::-1]] + [(0, shade_top - .006)]
    parts.append(lathe("shade_in", innerp, inner, (0, cy, 0), 64, smooth="smooth"))
    parts.append(lathe("bulb", [(0, shade_top - .14), (.03, shade_top - .12), (.035, shade_top - .09), (.02, shade_top - .06), (0, shade_top - .055)], bulb, (0, cy, 0), 24, smooth="smooth"))
    o = join("lamp", parts)
    lo, hi = bounds([o])
    META.update(light_b=[0, cy, shade_top - .1],
                notes="Arc floor lamp: marble base, brass arc and dome shade (warm emissive bulb `bulb_warm`). The shade hangs toward +Z (front); pivot = bottom centre of the bounding box; `light_mm` = bulb position (glTF axes, mm, relative to the pivot) for a point light.")
    return [o]


def build_plant(mid="potted_plant_02", name="plant", height=1.0, dirt_ratio=.06):
    objs = import_ph(mid)
    for o in objs:
        if "dirt" in o.name and len(o.data.polygons) > 4000:
            m = o.modifiers.new("dec", "DECIMATE")
            m.ratio = dirt_ratio
            apply_mods(o)
    normalize(objs, 0.0, (0, 0, height), "uniform")
    o = join(name, objs)
    META.update(source=ph_source(mid), notes=f"Poly Haven scan `{mid}` scaled to {height:.2f} m.")
    return [o]


def build_plant_small():
    return build_plant("potted_plant_04", "plant-small", .42)


def build_decor_set():
    LP.reset()
    roots = LP.decor_set()
    for o in list(bpy.data.objects):
        if o.name == "vase":
            bpy.data.objects.remove(o, do_unlink=True)
    vase = import_ph("ceramic_vase_01")
    normalize(vase, 0.0, (0, 0, .2), "uniform")
    v = join("vase", vase)
    v.data.transform(Matrix.Translation((.095, -.03, 0)))
    v.data.update()
    roots = [o for o in bpy.data.objects if o.type == "MESH"]
    swap_lp_materials(roots)
    META.update(source=ph_source("ceramic_vase_01", extra={"generator": "asset_factory/landing_props.py (books, branches)"}),
                notes="Three stacked books, Poly Haven ceramic vase with dry branches; for the coffee table.")
    return roots


# =========================================================================== kitchen & bath appliances
def build_kitchen():
    front = pbr("primary", None, "#d9cdbb", .55, slot="primary")
    oak = wood("oak", "oak", None, size=512)
    top = marble("worktop", 1024)
    dark = plain("plinth", "#2a2522", .6)
    steel = plain("steel", "#c9c9c6", .25, 1)
    black_glass = plain("glass_black", "#0c0c0d", .08, coat=1)
    brass = plain("brass", "#c9a56b", .25, 1)
    w, d, h = 2.4, .6, .9
    plinth = .1
    wt = .03
    body_h = h - wt
    parts = [rbox("plinth", (w - .02, d - .1, plinth), (0, .03, plinth / 2), dark, r=.002)]
    parts.append(rbox("carcass", (w - .01, d - .04, body_h - plinth), (0, .02, plinth + (body_h - plinth) / 2), front, r=.002))
    parts.append(prism("worktop", rrect(w, d + .02, .004, 2), body_h, h, top, r=.004, grain=0, loc=(0, -.01, 0)))
    units = 4
    uw = w / units
    yf = -(d - .04) / 2 + .02 - .001
    for i in range(units):
        cx = -w / 2 + uw * (i + .5)
        z0, z1 = plinth + .003, body_h - .003
        if i == 1:     # oven column under the hob
            parts.append(drawer_front("drawer_oven", uw, .16, cx, z1 - .08, yf - .02, front))
            parts.append(rbox("oven", (uw - .02, .02, z1 - .16 - z0 - .01), (cx, yf - .01, z0 + (z1 - .16 - z0) / 2), black_glass, r=.004))
            parts.append(bar_pull("oven_bar", cx, z1 - .2, yf - .022, uw - .12, steel, r=.007, stand=.03))
            parts.append(rbox("oven_panel", (uw - .02, .021, .06), (cx, yf - .01, z1 - .16 - .035), steel, r=.003))
        elif i == 3:   # three drawers
            hs = [.18, .28, (z1 - z0) - .46]
            z = z1
            for k, hh in enumerate(hs):
                parts.append(drawer_front(f"drawer_{i}_{k}", uw, hh, cx, z - hh / 2, yf - .02, front))
                parts.append(bar_pull(f"pull_{i}_{k}", cx, z - .04, yf - .02, .2, brass, r=.005, stand=.02))
                z -= hh
        else:
            parts.append(drawer_front(f"door_{i}", uw, z1 - z0, cx, (z0 + z1) / 2, yf - .02, front))
            parts.append(bar_pull(f"pull_{i}", cx + uw * .38 * (1 if i == 0 else -1), z1 - .12, yf - .02, .16, brass, vertical=True, r=.005, stand=.02))
    # hob over unit 1, sink over unit 2
    hx = -w / 2 + uw * 1.5
    parts.append(rbox("hob", (.56, .5, .006), (hx, 0, h + .002), black_glass, r=.004))
    zm = plain("zone_mark", "#3a3a3c", .4)
    for k, (dx, dy, r_) in enumerate(((-.13, -.1, .1), (.13, -.1, .08), (-.13, .12, .08), (.13, .12, .1))):
        parts.append(lathe(f"zone_{k}", [(r_ - .003, 0), (r_, 0), (r_, .0005), (r_ - .003, .0005)], zm, (hx + dx, dy, h + .0051), 40))
    sx = -w / 2 + uw * 2.5
    sink = plain("sink_steel", "#b9b9b6", .3, 1)
    parts.append(rbox("sink_rim", (.5, .42, .004), (sx, -.02, h + .002), sink, r=.003))
    parts.append(rbox("sink_basin", (.44, .36, .004), (sx, -.02, h + .0045), plain("sink_shadow", "#3a3a38", .35, 1), r=.04, seg=6))
    tap = [(sx, .2, h), (sx, .2, h + .28), (sx, .17, h + .34), (sx, .1, h + .35), (sx, .06, h + .33)]
    parts.append(lathe("tap_base", [(0, 0), (.026, 0), (.024, .03), (0, .03)], brass, (sx, .2, h), 24))
    parts.append(tube("tap", tap, .012, brass, segs=12))
    parts.append(rbox("tap_lever", (.012, .07, .012), (sx + .035, .2, h + .16), brass, r=.004))
    # backsplash and wall cabinets (separate node)
    parts.append(rbox("splash", (w, .012, .5), (0, d / 2 - .006, h + .25), top, r=.002, grain=0))
    base = join("kitchen", parts)
    wall = []
    wz0, wz1, wd = 1.5, 2.2, .35
    wall.append(rbox("wc_body", (w - .01, wd - .02, wz1 - wz0), (0, d / 2 - wd / 2, (wz0 + wz1) / 2), front, r=.002))
    for i in range(units):
        cx = -w / 2 + uw * (i + .5)
        wall.append(drawer_front(f"wc_door_{i}", uw, wz1 - wz0 - .006, cx, (wz0 + wz1) / 2, d / 2 - wd - .019 + .01, front))
    wall.append(rbox("wc_led", (w - .04, wd - .06, .012), (0, d / 2 - wd / 2, wz0 - .006), plain("led_warm", "#ffe6c0", .3, emit=3.0), r=.002))
    wall.append(rbox("wc_shelf", (w, wd - .02, .03), (0, d / 2 - wd / 2, wz0 - .03), oak, r=.003, grain=0))
    wc = join("wall_cabinets", wall)
    wc.parent = base
    META.update(variants=variants(front["orig"], "Кашемир", "paint"),
                notes="Kitchen run 2.4 m: matt cashmere fronts (`primary`), marble worktop and splash, oven + induction hob, sink with brass tap, brass pulls. Node `wall_cabinets` (z 1.47-2.2 m, under-cabinet LED strip `led_warm`) can be hidden.")
    return [base]


def build_bath():
    cer = plain("ceramic", "#f4f1ec", .12, coat=.6)
    brass = plain("brass", "#c9a56b", .25, 1)
    w, d, h = 1.7, .78, .58
    rings = []
    def ring(a, b, z, n=3.2):
        return [(x, y, z) for x, y in superellipse(a, b, n, 72)]
    # outer shell bottom -> rim, then inner surface rim -> bottom
    prof_out = [(.42, .3, 0.0), (.45, .33, .02), (.5, .36, .15), (.53, .375, .4), (.55, .385, h - .02), (.548, .384, h)]
    prof_in = [(.515, .35, h), (.5, .335, h - .03), (.47, .3, .3), (.4, .24, .1), (.33, .18, .06)]
    P = []
    for a, b, z in prof_out + prof_in:
        P.append(ring(a * w / 1.1, b * d / .77, z))
    P = np.array(P).transpose(1, 0, 2)
    o = grid_obj("bath_shell", P, close_u=True)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    for ring_i in (0, len(prof_out) + len(prof_in) - 1):
        vs = [v for v in bm.verts if v.index % P.shape[1] == ring_i]
        bm.faces.new(sorted(vs, key=lambda v: math.atan2(v.co.y, v.co.x)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    m = o.modifiers.new("sub", "SUBSURF")
    m.levels = 2
    apply_mods(o)
    finish(o, cer, smooth="smooth")
    parts = [o]
    tx = -w / 2 + .12
    parts.append(lathe("drain", [(0, .061), (.03, .061), (.03, .063), (0, .063)], brass, (w * .12, 0, 0), 24))
    tap = [(tx - .02, 0, h), (tx - .02, 0, h + .12), (tx + .04, 0, h + .16), (tx + .1, 0, h + .12)]
    parts.append(lathe("tap_base", [(0, 0), (.028, 0), (.026, .02), (0, .02)], brass, (tx - .02, 0, h - .004), 24))
    parts.append(tube("tap", tap, .011, brass, segs=12))
    META.update(variants=[], notes="Freestanding soft-rectangle bathtub, glossy white ceramic, brass deck tap at the -X end.")
    return [join("bath", parts)]


def build_washer():
    body = plain("primary", "#f2f0ec", .3, coat=.4, slot="primary")
    chrome = plain("chrome", "#d8d8d8", .15, 1)
    glass_d = plain("glass_dark", "#1a1c1f", .05, coat=1)
    panel = plain("panel", "#e3e1dc", .35)
    disp = plain("display", "#101214", .2, emit=0)
    w, d, h = .6, .6, .85
    parts = [rbox("body", (w, d, h - .01), (0, 0, .01 + (h - .01) / 2), body, r=.02, seg=3)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(lathe(f"foot_{sx}_{sy}", [(0, 0), (.02, 0), (.02, .012), (0, .012)], panel, (sx * .24, sy * .24, 0), 16))
    yf = -d / 2
    parts.append(rbox("panel", (w - .02, .01, .12), (0, yf - .003, h - .07), panel, r=.004))
    parts.append(rbox("drawer", (.17, .012, .08), (-.19, yf - .008, h - .07), body, r=.004))
    parts.append(rbox("display", (.16, .005, .05), (.03, yf - .009, h - .07), disp, r=.004))
    parts.append(lathe("knob", [(0, 0), (.028, 0), (.03, .004), (.028, .022), (0, .024)], chrome, (.2, yf - .007, h - .07), 32, rot=(math.pi / 2, 0, 0)))
    cz = .42
    parts.append(lathe("door_ring", [(.19, 0), (.2, .004), (.205, .018), (.2, .034), (.16, .04), (.145, .038), (.14, .03)], chrome, (0, yf, cz), 64, rot=(math.pi / 2, 0, 0), smooth="smooth"))
    parts.append(lathe("door_glass", [(0, .015), (.142, .03), (.142, .032), (0, .045)], glass_d, (0, yf, cz), 48, rot=(math.pi / 2, 0, 0), smooth="smooth"))
    parts.append(rbox("door_hinge", (.03, .02, .1), (-.2, yf - .02, cz), chrome, r=.006))
    META.update(variants=[{"id": "original", "name": "Белый", "color": "#f2f0ec", "roughness": .3}, {"id": "graphite", "name": "Графитовый", "color": "#4a4d50", "roughness": .35}],
                notes="Front-loading washing machine: chrome door ring with smoked glass, control panel with knob and display.")
    return [join("washer", parts)]


def build_fridge():
    body = plain("primary", "#e9e6e1", .28, .0, coat=.3, slot="primary")
    steel = plain("steel", "#b3b3b0", .3, 1)
    gasket = plain("gasket", "#2a2a2a", .7)
    w, d, h = .6, .65, 1.9
    parts = [rbox("body", (w, d - .05, h), (0, .025, h / 2), body, r=.01)]
    yf = -d / 2 + .05
    split = .72
    for k, (z0, z1) in enumerate(((.01, split - .003), (split + .003, h - .005))):
        parts.append(rbox(f"door_{k}", (w - .004, .05, z1 - z0), (0, yf - .025, (z0 + z1) / 2), body, r=.012, seg=3))
        parts.append(rbox(f"gasket_{k}", (w - .02, .006, z1 - z0 - .02), (0, yf - .002, (z0 + z1) / 2), gasket, r=.002))
    parts.append(bar_pull("handle_0", w / 2 - .05, split - .16, yf - .05, .22, steel, vertical=True, r=.008, stand=.035))
    parts.append(bar_pull("handle_1", w / 2 - .05, split + .2, yf - .05, .34, steel, vertical=True, r=.008, stand=.035))
    META.update(variants=[{"id": "original", "name": "Белый", "color": "#e9e6e1", "roughness": .28}, {"id": "graphite", "name": "Графитовый", "color": "#4a4d50", "roughness": .3}, {"id": "sand", "name": "Песочный", "color": "#c9b696", "roughness": .35}],
                notes="Bottom-freezer fridge 0.6 x 0.65 x 1.9 m, soft-edge doors, steel bar handles (`primary` = body colour).")
    return [join("fridge", parts)]


def build_stove():
    steel = plain("primary", "#c4c3bf", .32, 1, slot="primary")
    black_glass = plain("glass_black", "#0c0c0d", .06, coat=1)
    dark = plain("dark", "#1b1b1c", .5)
    chrome = plain("chrome", "#d8d8d8", .15, 1)
    w, d, h = .6, .6, .85
    parts = [rbox("body", (w, d, h - .06), (0, 0, .06 + (h - .06) / 2 - .003), steel, r=.006)]
    parts.append(rbox("plinth", (w - .02, d - .04, .06), (0, .02, .03), dark, r=.002))
    parts.append(rbox("hob", (w - .01, d - .01, .006), (0, 0, h - .003), black_glass, r=.003))
    zm = plain("zone_mark", "#3a3a3c", .4)
    for k, (dx, dy, r_) in enumerate(((-.14, -.12, .095), (.14, -.12, .075), (-.14, .12, .075), (.14, .12, .095))):
        parts.append(lathe(f"zone_{k}", [(r_ - .003, 0), (r_, 0), (r_, .0005), (r_ - .003, .0005)], zm, (dx, dy, h + .0001), 40))
    yf = -d / 2
    parts.append(rbox("panel", (w - .01, .01, .09), (0, yf - .004, h - .06), black_glass, r=.003))
    for i, x in enumerate((-.22, -.13, .13, .22)):
        parts.append(lathe(f"knob_{i}", [(0, 0), (.02, 0), (.02, .02), (.018, .024), (0, .025)], chrome, (x, yf - .008, h - .06), 32, rot=(math.pi / 2, 0, 0)))
    parts.append(rbox("oven_door", (w - .02, .03, .52), (0, yf - .014, .1 + .26), black_glass, r=.006))
    parts.append(rbox("oven_window", (w - .14, .002, .3), (0, yf - .03, .1 + .24), plain("oven_window", "#262422", .05, coat=1), r=.01))
    parts.append(bar_pull("oven_bar", 0, .58, yf - .03, w - .12, chrome, r=.008, stand=.035))
    META.update(variants=[{"id": "original", "name": "Сталь", "color": "#c4c3bf", "roughness": .32}, {"id": "graphite", "name": "Графитовый", "color": "#4a4d50", "roughness": .35}],
                notes="Freestanding electric cooker: black-glass induction hob, oven with glass door, chrome knobs (`primary` = stainless body).")
    return [join("stove", parts)]


def build_sink():
    oak = wood("primary", "oak", None, slot="primary", size=512)
    cer = plain("ceramic", "#f4f1ec", .1, coat=.6)
    brass = plain("brass", "#c9a56b", .25, 1)
    w, d, h = .6, .5, .85
    top_h = .85
    parts = case_body("case", w, d, .2, top_h - .12, oak, side_t=.018)
    parts.append(drawer_front("drawer", w - .02, top_h - .12 - .2 - .02, 0, (.2 + top_h - .12) / 2, -d / 2 - .02, oak))
    parts.append(bar_pull("pull", 0, top_h - .17, -d / 2 - .02, .2, brass, r=.005, stand=.02))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(leg(f"leg_{sx}_{sy}", (sx * (w / 2 - .04), sy * (d / 2 - .04), .2), (sx * (w / 2 - .035), sy * (d / 2 - .035), 0), .016, .012, brass))
    # ceramic basin top: rounded slab with a soft bowl recess
    parts.append(rbox("basin", (w + .01, d + .01, .12), (0, 0, top_h - .06), cer, r=.02, seg=4))
    parts.append(rbox("bowl", (w - .1, d - .16, .004), (0, -.02, top_h + .0005), plain("bowl_shadow", "#d9d6d0", .15, coat=.5), r=.08, seg=6))
    parts.append(lathe("tap_base", [(0, 0), (.022, 0), (.02, .02), (0, .02)], brass, (0, d / 2 - .07, top_h), 24))
    parts.append(tube("tap", [(0, d / 2 - .07, top_h), (0, d / 2 - .07, top_h + .17), (0, d / 2 - .1, top_h + .2), (0, d / 2 - .16, top_h + .19)], .01, brass, segs=12))
    META.update(variants=variants(oak["orig"], "Дуб", "wood"), notes="Bathroom vanity 0.6 m: oak drawer unit on brass legs, glossy ceramic basin top, brass tap (`primary` = oak).")
    return [join("sink", parts)]


def build_toilet():
    cer = plain("ceramic", "#f4f1ec", .1, coat=.6)
    chrome = plain("chrome", "#d0d0ce", .15, 1)
    w, d, h = .38, .64, .78
    parts = []
    # pedestal + bowl loft (front at -Y)
    P = []
    for a, b, z, cy in ((.1, .14, 0, -.02), (.09, .13, .12, -.02), (.12, .17, .3, -.06), (.17, .25, .38, -.1), (.18, .27, .4, -.1)):
        P.append([(x, y + cy, z) for x, y in superellipse(a, b, 2.3, 56)])
    P = np.array(P).transpose(1, 0, 2)
    bowl = grid_obj("bowl", P, close_u=True)
    m = bowl.modifiers.new("sub", "SUBSURF")
    m.levels = 2
    apply_mods(bowl)
    parts.append(finish(bowl, cer, smooth="smooth"))
    parts.append(rbox("seat", (.36, .44, .025), (0, -.12, .41), cer, r=.012, seg=3, subd=1))
    parts.append(rbox("lid", (.35, .43, .02), (0, -.12, .435), cer, r=.012, seg=3, subd=1))
    parts.append(rbox("tank", (.37, .17, .36), (0, d / 2 - .085, .4 + .18), cer, r=.03, seg=4, subd=1))
    parts.append(rbox("tank_lid", (.38, .18, .025), (0, d / 2 - .085, .78 - .0125), cer, r=.01, seg=3))
    parts.append(lathe("button", [(0, 0), (.022, 0), (.022, .006), (0, .006)], chrome, (0, d / 2 - .085, .78), 24))
    o = join("toilet", parts)
    META.update(variants=[], notes="Close-coupled toilet, glossy white ceramic, chrome flush button; bowl toward +Z (front).")
    return [o]


# =========================================================================== props (landing_props geometry, new materials)
def swap_lp_materials(objs):
    """Replace studio materials of landing_props builds by Poly Haven scans."""
    rep, old = {}, set()
    for o in objs:
        for i, m in enumerate(o.data.materials):
            if m is None:
                continue
            key = m.name.split(".")[0]
            if key in ("oak", "oak_end"):
                if "oak" not in rep:
                    rep["oak"] = wood("oak_scan", "oak", None, size=512)
                old.add(m)
                o.data.materials[i] = rep["oak"]
                box_uv(o, WOOD["oak"][1], 2, mat_index=[i])
            elif key == "linen_curtain":
                if key not in rep:
                    rep[key] = fabric("linen_curtain_scan", "linen", "#dccbb2", nstr=1.0, sheen=.25)
                old.add(m)
                o.data.materials[i] = rep[key]
                rescale_uv(o, i, .06 / FAB["linen"][1])
            elif key == "stone":
                if key not in rep:
                    rep[key] = marble("stone_scan")
                old.add(m)
                o.data.materials[i] = rep[key]
                box_uv(o, 1.5, 0, mat_index=[i])
            elif key == "brass":
                if key not in rep:
                    rep[key] = plain("brass_scan", "#c8a064", .26, 1)
                old.add(m)
                o.data.materials[i] = rep[key]
    for m in old:
        if m.users == 0:
            bpy.data.materials.remove(m)
    for m in rep.values():
        m.name = m.name.replace("_scan", "")
        m["slot"] = m.name


def rescale_uv(o, mat_index, s):
    me = o.data
    if not me.uv_layers:
        return
    n = len(me.loops)
    uv = np.empty(n * 2)
    me.uv_layers[0].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    np_ = len(me.polygons)
    lt = np.empty(np_, int)
    me.polygons.foreach_get("loop_total", lt)
    mi = np.empty(np_, int)
    me.polygons.foreach_get("material_index", mi)
    sel = np.repeat(mi == mat_index, lt)
    uv[sel] *= s
    me.uv_layers[0].data.foreach_set("uv", uv.reshape(-1))


def lp_build(fn, notes):
    LP.reset()
    roots = fn()
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    swap_lp_materials(objs)
    if notes:
        META.update(notes=notes)
    return roots


def curtain_relax(objs):
    """Soften the procedural pleats: low-frequency sway and fine creases on the cloth."""
    for o in objs:
        if not o.name.startswith("curtain"):
            continue
        me = o.data
        P = verts_np(o)
        Mw = np.array(o.matrix_world)
        W = P @ Mw[:3, :3].T + Mw[:3, 3]
        top = W[:, 2].max()
        depth = np.clip((top - W[:, 2]) / 2.4, 0, 1)
        sway = fbm(W * np.array((1, 0, .4)), 1.3, 2, 5) * .02 * depth ** 1.5
        crease = fbm(W * np.array((3, 1, .25)), 4.0, 2, 9) * .004
        W[:, 1] += sway + crease
        P = (W - Mw[:3, 3]) @ np.linalg.inv(Mw[:3, :3]).T
        set_verts(o, P)


def build_window():
    roots = lp_build(LP.window, None)
    curtain_relax([o for o in bpy.data.objects if o.type == "MESH"])
    return roots


def build_door():
    return lp_build(LP.door, None)


def build_wall_art():
    return lp_build(LP.wall_art, None)


def build_phone():
    LP.reset()
    return LP.phone()


def build_pendant():
    return lp_build(LP.pendant_lamp, None)


def build_tape():
    """Poly Haven tape-measure case + a 25 mm cupped steel blade from the slot (+X) with a hook."""
    objs = import_ph("measuring_tape_01")
    o = objs[0]
    # drop the wrist strap (behind the case) and the retracted hook (front bottom)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    seen, kill = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        comp, stack = [], [v]
        seen.add(v.index)
        while stack:
            x = stack.pop()
            comp.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    stack.append(y)
        co = np.array([tuple(x.co) for x in comp])
        lo, hi = co.min(axis=0), co.max(axis=0)
        # glTF import: Blender coords. Strap: y > 0.03; hook pieces: front (y < -0.019) and low (z < 0.016)
        if lo[1] > .03 or (hi[1] < -.0195 and hi[2] < .0155 and lo[2] > .001):
            kill += comp
    bmesh.ops.delete(bm, geom=list(set(kill)), context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    # rotate so the slot (front, -Y) points to +X; bottom at z = 0
    o.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
    lo, hi = bounds([o])
    o.data.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
    o.data.update()
    lo, hi = bounds([o])
    case = join("case", [o])
    front_x = hi[0]
    # blade: origin at the slot, 0.30 m along +X, cupped cross-section, tick texture
    L, bw, y0 = .30, .025, .0045
    x0 = front_x - .004
    nu, nv = 140, 11
    xs = np.linspace(0, L, nu)
    zs = np.linspace(-bw / 2, bw / 2, nv)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    cup = .0022 * (1 - (2 * Z / bw) ** 2)
    sag = -.0012 * np.sin(np.pi * X / L) * 0
    Y = y0 - cup + .001 + sag
    blade_mat = LP.image_material("tape_blade", LP.tape_texture(), rough=.34, coat=(.5, .08))
    parts = []
    for s, off in ((1, 0.0), (-1, -.00035)):
        G = np.stack((X + x0, -Z, Y + off), axis=-1)  # authoring Z (depth) -> Blender -Y
        uv = np.stack((X / L, (-Z + bw / 2) / bw), axis=-1)
        g = grid_obj(f"tape_{s}", G, uv=uv, flip=(s > 0))
        g.data.materials.append(blade_mat)
        g.data.shade_smooth()
        parts.append(g)
    tape = join("tape", parts, origin=(x0, 0, y0))
    steel = plain("steel", "#d6d6d3", .22, 1)
    hx = x0 + L
    hk = [rbox("hook_plate", (.012, .021, .0007), (hx - .006, 0, y0 + .0012), steel, r=.0003),
          rbox("hook_lip", (.0009, .021, y0 + .0016), (hx + .00045, 0, (y0 + .0016) / 2), steel, r=.0003)]
    for zr in (-.005, .005):
        hk.append(lathe(f"hook_rivet_{zr}", [(0, 0), (.0013, 0), (.0013, .0004), (.0008, .0008), (0, .0009)], steel, (hx - .007, zr, y0 + .0015), 12))
    hook = join("hook", hk, origin=(hx, 0, y0))
    for m in case.data.materials:
        m["slot"] = m.name
    META.update(source=ph_source("measuring_tape_01", extra={"generator": "asset_factory/landing_build_v2.py (blade, hook)"}),
                notes="Poly Haven case (slot toward +X, wrist strap removed). Blade 25 mm wide, cupped, along +X from node `tape` (origin at the slot; scale.x 0..1 = 0..0.30 m). `hook` origin = blade end (x = tape.x + 0.30 at scale 1). Pivot = bottom centre of the case.")
    return [case, tape, hook]


# =========================================================================== export
BUILDERS = {
    "sofa": build_sofa, "sofa-corner": build_sofa_corner, "armchair": build_armchair, "armchair-velvet": build_armchair_velvet,
    "coffee": build_coffee, "table": build_table, "chair": build_chair, "bed-double": build_bed_double, "bed-kids": build_bed_kids,
    "nightstand": build_nightstand, "wardrobe": build_wardrobe, "dresser": build_dresser, "desk": build_desk, "shelf": build_shelf,
    "wall-shelf": build_wall_shelf, "lamp": build_lamp, "plant": build_plant, "plant-small": build_plant_small, "rug": build_rug,
    "kitchen": build_kitchen, "bath": build_bath, "washer": build_washer, "fridge": build_fridge, "stove": build_stove,
    "sink": build_sink, "toilet": build_toilet, "tape-measure": build_tape, "phone": build_phone, "window": build_window,
    "door": build_door, "wall-art": build_wall_art, "decor-set": build_decor_set, "pendant-lamp": build_pendant,
}
NODES = dict(LP.NODES)
NODES.update({"kitchen": ["wall_cabinets"]})


def ground(objs):
    """Bottom-centre pivot for free-standing models (bounding box)."""
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    lo, hi = bounds(meshes)
    shift = Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in objs:
        if o.parent is None:
            o.location += shift
    return shift


def export(asset_id, roots, out):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in roots:
        if o.parent is None and o != root:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/landing_build_v2.py"
    for o in bpy.data.objects:
        o.select_set(True)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_yup=True, export_extras=True,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False,
                              export_lights=False, export_image_format="JPEG", export_jpeg_quality=92, export_image_quality=92,
                              export_apply=True)
    names = {o.name for o in bpy.data.objects}
    missing = [n for n in NODES.get(asset_id, []) if n not in names]
    if missing:
        raise RuntimeError(f"{asset_id}: missing named nodes {missing}")


GROUND = {"sofa", "sofa-corner", "armchair", "armchair-velvet", "coffee", "table", "chair", "bed-double", "bed-kids", "nightstand",
          "wardrobe", "dresser", "desk", "shelf", "lamp", "rug", "kitchen", "bath", "washer", "fridge", "stove", "sink", "toilet",
          "plant", "plant-small"}


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out = Path(args[0])
    LP.OUT_DIR = out
    only = args[args.index("--only") + 1].split(",") if "--only" in args else list(BUILDERS)
    for asset_id in only:
        if asset_id == "armchair-wire":
            continue
        reset()
        roots = BUILDERS[asset_id]()
        shift = ground(roots) if asset_id in GROUND else Vector()
        meta = dict(META)
        if "light_b" in meta:
            lb = Vector(meta.pop("light_b")) + shift
            meta["light_mm"] = [round(lb.x * 1000), round(lb.z * 1000), round(-lb.y * 1000)]
        meta.setdefault("source", blender_source(used_textures()))
        if "polyhaven" in meta["source"] and used_textures():
            meta["source"]["textures"] = [{"id": t, "url": PH_URL + t, "license": "CC0-1.0"} for t in used_textures()]
        export(asset_id, roots, out / f"{asset_id}.glb")
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("LANDING_V2", asset_id, flush=True)
    if "armchair-wire" in only:
        reset()
        roots = LP.armchair_wire(out / "armchair-velvet.glb")
        LP.export("armchair-wire", roots, out / "armchair-wire.glb")
        (out / "armchair-wire.meta.json").write_text(json.dumps({"source": {"generator": "asset_factory/landing_props.py (armchair_wire, refitted to armchair-velvet v2)", "license": "CC0-1.0"},
                                                                 "notes": LP_NOTES_WIRE}, ensure_ascii=False, indent=1))
        print("LANDING_V2 armchair-wire", flush=True)


LP_NOTES_WIRE = "Low-poly quad twin of `armchair-velvet` (same bounds, <= 3k tris). `wire` = triangle mesh, `wire_lines` = glTF LINES of the quad edges (THREE.LineSegments); material `wire` (gold, emissive)."

if __name__ == "__main__":
    main()

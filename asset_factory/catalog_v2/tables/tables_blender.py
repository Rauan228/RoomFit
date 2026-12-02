"""RoomFit catalog v2 — TABLES (Столы): Blender side of the generator.

    blender -b --python-exit-code 1 -P asset_factory/catalog_v2/tables/tables_blender.py -- <raw_dir> [--only id,id]

Normally run through build.py (same folder), which also optimises, renders and writes spec.json.
Writes <raw_dir>/<id>.glb (unoptimised) and <raw_dir>/<id>.meta.json.

Authoring axes (Blender): X = right, -Y = FRONT (glTF +Z), Z = up, metres. Every model is
re-pivoted to the bottom centre of its bounding box before export. Geometry helpers come
from asset_factory/landing_build_v2.py (imported, not modified). Woods are Poly Haven CC0
veneer scans turned into *detail* albedos (scan / mean colour) so `primary` can be
recoloured through baseColorFactor; the marble is procedural (numpy, CC0).
"""
import sys, math, json
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
ROOT = FACTORY.parent
sys.path.insert(0, str(FACTORY))
import landing_build_v2 as LB  # noqa: E402
import landing_props as LP  # noqa: E402

rbox, lathe, tube, join, plain, pbr = LB.rbox, LB.lathe, LB.tube, LB.join, LB.plain, LB.pbr
TILE, META = LB.TILE, LB.META
WORK = ROOT / ".local" / "catalog-v2" / "tables"

# --------------------------------------------------------------------------- materials
# Poly Haven veneers (id, real tile size m). All of these scans have their grain along image U,
# box_uv() puts the requested grain axis on V -> swap U/V for these materials (see box_uv below).
WOODS = {
    "oak": ("oak_veneer_05", 1.0),           # warm cathedral oak
    "ash": ("oak_veneer_03", 1.0),           # pale oak / ash
    "walnut": ("walnut_veneer", 1.8),       # grain along V
    "smoked": ("smoked_walnut_veneer", 1.0),  # figured walnut
    "oak01": ("oak_veneer_01", 1.83),         # grain along V (landing pack oak)
}
GRAIN_U = {"oak_veneer_05", "oak_veneer_03", "smoked_walnut_veneer"}
WOOD_TINT = {"oak": "#b3825a", "ash": "#cfae84", "walnut": "#6b4a33", "smoked": "#7a5a40"}
WOOD_CONTRAST = {"oak": 1.9, "ash": 1.7, "walnut": 1.5, "smoked": 1.0, "oak01": 1.15}
MAT_TEX = {}       # material name -> texture id (for the UV swap)
SOURCES = set()

_box_uv = LB.box_uv


def box_uv(o, tile, grain=2, off=None, mat_index=None):
    _box_uv(o, tile, grain, off, mat_index)
    me = o.data
    if not me.uv_layers or not me.materials or me.materials[0] is None:
        return
    if MAT_TEX.get(me.materials[0].name) in GRAIN_U:
        uv = np.empty(len(me.loops) * 2)
        me.uv_layers[0].data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)[:, ::-1].copy()
        me.uv_layers[0].data.foreach_set("uv", uv.reshape(-1))


LB.box_uv = box_uv   # finish() resolves box_uv from the module globals


def wood(name="primary", kind="oak", color=None, slot=None, coat=.18, rough=.95, nstr=.55, contrast=None, size=1024):
    tid, tile = WOODS[kind]
    contrast = contrast or WOOD_CONTRAST[kind]
    m = pbr(name, tid, color or WOOD_TINT.get(kind), rough=rough, nstr=nstr, size=size, slot=slot or name, coat=coat,
            coat_rough=.25, contrast=contrast)
    TILE[m.name] = tile
    MAT_TEX[m.name] = tid
    SOURCES.add("polyhaven:" + tid)
    return m


def _value_noise(n, cells, rng):
    """Tileable smooth value noise (n x n) with `cells` lattice cells per side."""
    g = rng.random((cells, cells))
    t = np.arange(n) * cells / n
    i0 = np.floor(t).astype(int)
    f = t - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % cells
    a = g[i0][:, i0] * (1 - f)[None, :] + g[i0][:, i1] * f[None, :]
    b = g[i1][:, i0] * (1 - f)[None, :] + g[i1][:, i1] * f[None, :]
    return a * (1 - f)[:, None] + b * f[:, None]


def _fbm(n, base, octaves, rng):
    out, amp, tot = np.zeros((n, n)), 1.0, 0.0
    for k in range(octaves):
        out += amp * _value_noise(n, base * 2 ** k, rng)
        tot += amp
        amp *= .5
    return out / tot


def marble_image(seed=3, n=1024):
    """Procedural white marble (calacatta-like veins), tileable, mean-normalised detail map."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n
    turb = _fbm(n, 3, 6, rng)
    turb2 = _fbm(n, 5, 5, rng)
    cloud = _fbm(n, 4, 5, rng)
    # main veins: diagonal sine bands warped by turbulence (2 periods -> tileable)
    v1 = np.sin(2 * math.pi * (x * 1 + y * 2) + turb * 9.0)
    v2 = np.sin(2 * math.pi * (x * 3 - y * 1) + turb2 * 11.0)
    vein = np.exp(-np.abs(v1) * 26) * (.55 + .45 * _fbm(n, 6, 3, rng))
    fine = np.exp(-np.abs(v2) * 60) * .5
    lum = .93 - .1 * (cloud - .5) - .42 * vein - .22 * fine
    lum = np.clip(lum, 0, 1)
    rgb = np.stack((lum * 1.0, lum * .985, lum * .965), axis=-1)
    rgb[..., 2] -= .03 * vein  # warm grey veins
    mean = rgb.reshape(-1, 3).mean(axis=0)
    det = np.clip(.9 * rgb / mean, 0, 1)
    img = bpy.data.images.new(f"marble_{seed}_detail", n, n, alpha=False)
    px = np.concatenate((det[::-1], np.ones((n, n, 1))), axis=-1).astype(np.float32)
    img.pixels.foreach_set(px.reshape(-1))
    img.pack()
    return img


def marble(name="primary", color="#ece8e1", seed=3, tile=1.1):
    img = marble_image(seed)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["slot"] = name
    mat["orig"] = color
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1
    mix.inputs[6].default_value = LB.lin(color)
    nt.links.new(t.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .16
    b.inputs["Coat Weight"].default_value = .35
    b.inputs["Coat Roughness"].default_value = .05
    TILE[mat.name] = tile
    SOURCES.add("procedural:marble")
    return mat


def steel_black(name="metal"):
    return plain(name, "#1e1e20", .42, .85)


def brass(name="brass"):
    return plain(name, "#c9a46a", .26, 1)


def mirror_mat(name="mirror"):
    return plain(name, "#dfe6e8", .02, 1)


def lacquer(name, color="#ecebe6", rough=.38):
    return plain(name, color, rough, 0, coat=.2)


# --------------------------------------------------------------------------- geometry
def ring_profile(t, edge="knife", r=.003, under=.012):
    """(inset, z) profile from the bottom to the top of a slab of thickness t.
    knife: undercut bottom edge (thin-looking top) + rounded top arris; ease: rounded both;
    round: soft bull-nose."""
    def arc(cz, start, end, rad, inset0, k=3):
        # quarter round: inset = rad*(1-cos), z offset
        return [(inset0 + rad * (1 - math.cos(a)), cz + rad * math.sin(a))
                for a in np.linspace(start, end, k + 1)]
    if edge == "knife":
        pts = [(under, 0.0), (0.0, min(t * .55, under * .9))]
        pts += [(r * (1 - math.cos(a)), t - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 4)]
        return pts
    if edge == "round":
        rr = t / 2 * .95
        return [(rr * (1 - math.cos(a)), t / 2 + rr * math.sin(a)) for a in np.linspace(-math.pi / 2, math.pi / 2, 9)]
    # ease
    pts = [(r * (1 - math.cos(a)), r - r * math.sin(a)) for a in np.linspace(math.pi / 2, 0, 4)]
    pts += [(r * (1 - math.cos(a)), t - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 4)]
    return pts


def slab(name, outline, z0, t, mat, edge="knife", grain=0, r=.003, under=.012):
    """Table top / shelf: closed CCW outline lofted through an edge profile (true bevels)."""
    prof = ring_profile(t, edge, r, under)
    rings = []
    for inset, dz in prof:
        pts = LP.offset_poly(outline, inset) if inset > 1e-7 else outline
        rings.append([(x, y, z0 + dz) for x, y in pts])
    bm = bmesh.new()
    V = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(outline)
    for a, b in zip(V[:-1], V[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(V[0][::-1])
    bm.faces.new(V[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    bm.normal_update()
    o = LB.bm_obj(name, bm)
    return LB.finish(o, mat, grain, smooth="weighted", sharp=40)


def circle(r, k=96, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, k, endpoint=False)]


def rrect(w, d, r, n=6, cx=0.0, cy=0.0):
    return LP.rrect(w, d, r, n, cx, cy)


def renormal(o, sharp=35):
    """Re-derive weighted normals after vertices were moved (tapers / shears)."""
    LB.activate(o)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    o.data.set_sharp_from_angle(angle=math.radians(sharp))
    m = o.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    m.weight = 100
    LB.apply_mods(o)


def sq_leg(name, x, y, sx, sy, w_top, w_bot, z0, z1, mat, r=.004, d_top=None, d_bot=None):
    """Square leg whose OUTER faces stay vertical and inner faces taper (classic table leg)."""
    d_top = d_top or w_top
    d_bot = d_bot or w_bot
    h = z1 - z0
    o = rbox(name, (w_top, d_top, h), (0, 0, 0), mat, r=r, seg=2, grain=2)
    P = LB.verts_np(o)
    t = np.clip((h / 2 - P[:, 2]) / h, 0, 1)          # 0 at the top, 1 at the floor
    ox, oy = sx * w_top / 2, sy * d_top / 2
    P[:, 0] = ox - (ox - P[:, 0]) * (1 - t * (1 - w_bot / w_top))
    P[:, 1] = oy - (oy - P[:, 1]) * (1 - t * (1 - d_bot / d_top))
    P += np.array((x, y, (z0 + z1) / 2))
    LB.set_verts(o, P)
    renormal(o)
    return o


def shear_leg(name, top_xy, bot_xy, size, z0, z1, mat, r=.005):
    """Straight box leg between two points with horizontal (floor-parallel) end cuts."""
    sx_, sy_ = size
    h = z1 - z0
    o = rbox(name, (sx_, sy_, h), (0, 0, 0), mat, r=r, seg=2, grain=2)
    P = LB.verts_np(o)
    t = (P[:, 2] + h / 2) / h          # 0 bottom, 1 top
    P[:, 0] += bot_xy[0] + (top_xy[0] - bot_xy[0]) * t
    P[:, 1] += bot_xy[1] + (top_xy[1] - bot_xy[1]) * t
    P[:, 2] += (z0 + z1) / 2
    LB.set_verts(o, P)
    renormal(o)
    return o


def glide(name, x, y, mat, r=.012, h=.006):
    return lathe(name, [(0, 0), (r * .85, 0), (r, h * .5), (r, h), (0, h)], mat, (x, y, 0), segs=20)


def drawer(name, w, h, cx, cz, y_front, mat, pull_mat=None, pull="bar", t=.019, gap=.003, pull_len=.12):
    """Drawer front (plus its pull) as one named object; y_front = carcass front plane."""
    parts = [rbox(name + "_front", (w - gap, t, h - gap), (cx, y_front - t / 2, cz), mat, r=.0025, seg=2, grain=0)]
    yf = y_front - t
    if pull == "bar":
        parts.append(LB.bar_pull(name + "_pull", cx, cz + (h / 2 - .035 if h > .12 else 0), yf, pull_len, pull_mat, r=.0045, stand=.022))
    elif pull == "knob":
        parts.append(lathe(name + "_knob", [(0, 0), (.009, 0), (.008, .008), (.006, .014), (.013, .02), (.014, .025), (.011, .029), (0, .03)],
                           pull_mat, (cx, yf + .0005, cz), 24, rot=(math.pi / 2, 0, 0)))
    elif pull == "tab":
        parts.append(rbox(name + "_tab", (pull_len, .014, .003), (cx, yf - .006, cz + h / 2 - gap / 2 - .0015), pull_mat, r=.001, seg=1))
    return join(name, parts)


# --------------------------------------------------------------------------- variants
def wood_variants(orig, orig_name="Дуб натуральный", extra=None):
    v = [{"id": "original", "name": orig_name, "color": orig, "roughness": .55},
         {"id": "walnut", "name": "Орех", "color": "#6b4a33", "roughness": .5},
         {"id": "white", "name": "Белый матовый", "color": "#ebe8e2", "roughness": .45},
         {"id": "black", "name": "Чёрный", "color": "#2a2826", "roughness": .45},
         {"id": "bleached", "name": "Беленый дуб", "color": "#d9c9ae", "roughness": .55}]
    if extra:
        v.append(extra)
    return v


def walnut_variants(orig):
    return [{"id": "original", "name": "Орех", "color": orig, "roughness": .5},
            {"id": "oak", "name": "Дуб натуральный", "color": "#b58c5c", "roughness": .55},
            {"id": "white", "name": "Белый матовый", "color": "#ebe8e2", "roughness": .45},
            {"id": "black", "name": "Чёрный", "color": "#2a2826", "roughness": .45},
            {"id": "grey", "name": "Серый дуб", "color": "#8f8a82", "roughness": .55}]


MARBLE_VARIANTS = [{"id": "original", "name": "Мрамор белый", "color": "#ece8e1", "roughness": .18},
                   {"id": "grey", "name": "Мрамор серый", "color": "#a9a7a3", "roughness": .2},
                   {"id": "black", "name": "Мрамор чёрный", "color": "#3a3937", "roughness": .2},
                   {"id": "travertine", "name": "Травертин", "color": "#d8c3a2", "roughness": .4},
                   {"id": "green", "name": "Зелёный мрамор", "color": "#5d7464", "roughness": .2}]


# --------------------------------------------------------------------------- shared constructions
def four_leg_frame(prefix, w, d, h_top_under, mat, leg_w=.05, leg_wb=.034, inset=.04, apron_h=.08, apron_t=.02,
                   setback=.006, apron_grain=True):
    """Legs flush with the apron outer faces minus a small setback: the classic mortise-and-tenon frame."""
    parts = []
    lx, ly = w / 2 - inset - leg_w / 2, d / 2 - inset - leg_w / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(sq_leg(f"{prefix}leg_{sx}_{sy}", sx * (w / 2 - inset - leg_w / 2), sy * (d / 2 - inset - leg_w / 2), sx, sy,
                                leg_w, leg_wb, 0, h_top_under + .001, mat))
    za = h_top_under - apron_h / 2 - .001
    ax = 2 * lx - leg_w + .002   # apron runs between leg inner faces (slightly into them = tenon)
    ay = 2 * ly - leg_w + .002
    for sy in (-1, 1):
        yy = sy * (ly + leg_w / 2 - setback - apron_t / 2)
        parts.append(rbox(f"{prefix}apron_x_{sy}", (ax, apron_t, apron_h), (0, yy, za), mat, r=.0025, seg=2, grain=0))
    for sx in (-1, 1):
        xx = sx * (lx + leg_w / 2 - setback - apron_t / 2)
        parts.append(rbox(f"{prefix}apron_y_{sx}", (apron_t, ay, apron_h), (xx, 0, za), mat, r=.0025, seg=2, grain=1))
    return parts


# =========================================================================== models
def m_dining_120():
    oak = wood("primary", "oak")
    w, d, h, t = 1.2, .8, .75, .028
    parts = [slab("top", rrect(w, d, .012), h - t, t, oak, "knife", grain=0)]
    parts += four_leg_frame("", w, d, h - t, oak, leg_w=.05, leg_wb=.034, inset=.045, apron_h=.085)
    META.update(variants=wood_variants(oak["orig"]), tags=["обеденный", "4 места", "прямоугольный", "массив"], style="scandinavian",
                name="Стол обеденный 120×80, дуб", type="table", clearance=750,
                desc="Обеденный стол на 4 персоны: столешница с подрезанной кромкой, ноги с внутренним сужением, царги на шипах.",
                insp="Generic four-seat Scandinavian dining table: knife-edge top, inner-tapered square legs, set-back aprons.")
    return [join("table", parts)]


def m_dining_180():
    wal = wood("primary", "walnut")
    w, d, h, t = 1.8, .9, .76, .036
    parts = [slab("top", rrect(w, d, .02), h - t, t, wal, "ease", grain=0, r=.006)]
    zt = h - t
    ex = w / 2 - .17          # trestle x position
    lw, ld = .075, .045
    splay = .05
    sxs = ex + splay * (1 - .19 / (zt - .07))   # leg centre x at stretcher height
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(shear_leg(f"leg_{sx}_{sy}", (sx * ex, sy * (d / 2 - .1)), (sx * (ex + splay), sy * (d / 2 - .085)), (ld, lw), 0, zt - .07, wal))
        # end rail (cleat) under the top joining the leg pair, and a lower stretcher
        parts.append(rbox(f"rail_{sx}", (.07, d - .1, .07), (sx * ex, 0, zt - .035), wal, r=.004, grain=1))
        parts.append(rbox(f"stretcher_{sx}", (.042, d - .22, .05), (sx * sxs, 0, .19), wal, r=.004, grain=1))
    # long centre beam, through-tenoned: it passes the stretchers and protrudes 12 mm
    parts.append(rbox("beam", (2 * (sxs + .021 + .012), .04, .04), (0, 0, .19), wal, r=.004, grain=0))
    META.update(variants=walnut_variants(wal["orig"]), tags=["обеденный", "6 мест", "прямоугольный", "на опорах"], style="modern",
                name="Стол обеденный 180×90, орех", type="table", clearance=800,
                desc="Большой обеденный стол на 6 персон: толстая столешница 36 мм, разведённые опоры, царга-перемычка и центральная балка.",
                insp="Generic six-seat trestle-style dining table with splayed rectangular legs, end cleats and a long centre beam.")
    return [join("table", parts)]


def m_dining_round():
    oak = wood("primary", "ash")
    base = plain("base", "#232322", .4, .6)
    D, h, t = 1.0, .75, .026
    parts = [slab("top", circle(D / 2, 128), h - t, t, oak, "knife", grain=0, under=.014)]
    zt = h - t
    prof = [(0, 0), (.25, 0), (.25, .006), (.235, .016), (.17, .035), (.09, .07), (.06, .12), (.048, .25), (.045, .45),
            (.05, zt - .11), (.075, zt - .05), (.15, zt - .02), (.16, zt - .012), (.16, zt), (0, zt)]
    prof[-2:] = [(.16, zt - .001), (0, zt - .001)]
    parts.append(lathe("pedestal", prof, base, segs=64, smooth="sharp", sharp=35))
    META.update(variants=wood_variants(oak["orig"], "Светлый дуб"), tags=["обеденный", "круглый", "4 места", "на опоре"], style="modern",
                name="Стол обеденный круглый Ø100, на опоре", type="table", clearance=750,
                desc="Круглый стол Ø100 см на центральной опоре-«тюльпан»: свободное место для ног, 4 персоны.",
                insp="Generic round pedestal dining table with a flared trumpet base and knife-edge veneer top.")
    return [join("table", parts)]


def m_dining_extendable():
    oak = wood("primary", "oak01")
    metal = steel_black("runner")
    w, d, h, t = 1.4, .85, .76, .03
    seam = .0025
    zt = h - t
    parts = []
    for sx in (-1, 1):   # two halves split at x = 0: the extension seam
        x0, x1 = (seam / 2, w / 2) if sx > 0 else (-w / 2, -seam / 2)
        cx, ww = (x0 + x1) / 2, x1 - x0
        corners = [.0015, .02, .02, .0015] if sx > 0 else [.02, .0015, .0015, .02]
        pts = LP.fillet_poly([(cx - ww / 2, -d / 2), (cx + ww / 2, -d / 2), (cx + ww / 2, d / 2), (cx - ww / 2, d / 2)], corners, 6)
        parts.append(slab(f"top_{sx}", pts, zt, t, oak, "ease", grain=0, r=.004))
    parts += four_leg_frame("", w, d, zt, oak, leg_w=.06, leg_wb=.06, inset=.035, apron_h=.09, apron_t=.022)
    # the long aprons are split at the seam too: cut the two x-aprons into halves by rebuilding them
    drop = [p for p in parts if p.name.startswith("apron_x")]
    parts = [p for p in parts if p not in drop]
    for o in drop:
        bpy.data.objects.remove(o, do_unlink=True)
    lx = w / 2 - .035 - .03
    ly = d / 2 - .035 - .03
    ax = lx - .03 - seam / 2
    for sy in (-1, 1):
        for sx in (-1, 1):
            yy = sy * (ly + .03 - .006 - .011)
            parts.append(rbox(f"apron_{sx}_{sy}", (ax + .001, .022, .09), (sx * (seam / 2 + (ax + .001) / 2), yy, zt - .046), oak, r=.0025, seg=2, grain=0))
    # telescopic runners visible through the seam, under the top
    for sy in (-1, 1):
        parts.append(rbox(f"runner_{sy}", (w - .3, .04, .02), (0, sy * .22, zt - .011), metal, r=.002, grain=0))
    META.update(variants=wood_variants(oak["orig"]), tags=["обеденный", "раздвижной", "140–180 см", "4–6 мест"], style="scandinavian",
                name="Стол обеденный раздвижной 140(180)×85", type="table", clearance=800,
                desc="Раздвижной стол в сложенном виде: виден стык половин столешницы и царг, металлические направляющие; в разложенном виде 180 см.",
                insp="Generic extendable dining table (centre-leaf type) shown closed: split top and aprons, telescopic runners.")
    return [join("table", parts)]


def m_bar():
    oak = wood("primary", "oak")
    metal = steel_black("metal")
    w, d, h, t = 1.2, .6, 1.05, .04
    zt = h - t
    parts = [slab("top", rrect(w, d, .01), zt, t, oak, "ease", grain=0, r=.006)]
    R = .0155
    for sx in (-1, 1):
        x = sx * (w / 2 - .11)
        # sled leg: rounded rectangle tube in the YZ plane, bottom tangent to the floor
        ring = LP.fillet_poly([(-d / 2 + .07, R), (d / 2 - .07, R), (d / 2 - .07, zt - R), (-d / 2 + .07, zt - R)], .05, 6)
        pts = [(x, yy, zz) for yy, zz in ring]
        parts.append(tube(f"sled_{sx}", pts, R, metal, segs=12, closed=True))
        parts.append(rbox(f"plate_{sx}", (.06, d - .16, .006), (x, 0, zt - .003), metal, r=.001))
    # footrest across the front posts + back stretcher
    parts.append(tube("footrest", [(-(w / 2 - .11), -(d / 2 - .07 - R * 0), .3), ((w / 2 - .11), -(d / 2 - .07), .3)], .013, metal, segs=12))
    parts.append(tube("stretcher", [(-(w / 2 - .11), (d / 2 - .07), zt - .15), ((w / 2 - .11), (d / 2 - .07), zt - .15)], .012, metal, segs=12))
    META.update(variants=wood_variants(oak["orig"]), tags=["барный", "кухня", "высота 105 см", "металл"], style="loft",
                name="Стол барный 120×60, h 105", type="table", type_proposed="bar-table", clearance=700,
                desc="Барный стол высотой 105 см для кухни-гостиной: толстая дубовая столешница, санные опоры из трубы, подставка для ног.",
                insp="Generic bar-height kitchen table on two tubular sled frames with a front foot rail.")
    return [join("table", parts)]


def m_coffee_rect():
    oak = wood("primary", "oak")
    w, d, h, t = 1.1, .6, .42, .03
    zt = h - t
    parts = [slab("top", rrect(w, d, .015), zt, t, oak, "ease", grain=0, r=.005)]
    lw, inset = .045, .03
    parts += four_leg_frame("", w, d, zt, oak, leg_w=lw, leg_wb=lw, inset=inset, apron_h=.06, apron_t=.018)
    # lower shelf sitting on two cross rails between the legs
    lx, ly = w / 2 - inset - lw, d / 2 - inset - lw
    for sx in (-1, 1):
        parts.append(rbox(f"rail_{sx}", (.022, 2 * ly + .004, .03), (sx * (lx + lw / 2 - .011 - .006), 0, .104), oak, r=.002, grain=1))
    parts.append(slab("shelf", rrect(2 * lx - .02, 2 * ly - .004, .004), .12, .018, oak, "ease", grain=0, r=.003))
    META.update(variants=wood_variants(oak["orig"]), tags=["журнальный", "прямоугольный", "с полкой", "массив"], style="scandinavian",
                name="Стол журнальный 110×60, дуб, с полкой", type="coffee", clearance=450,
                desc="Прямоугольный журнальный столик из дуба с нижней полкой для журналов и пледов.",
                insp="Generic rectangular solid-wood coffee table with aprons and a lower slatted shelf.")
    return [join("coffee", parts)]


def m_coffee_marble():
    mar = marble("primary", "#ece8e1", seed=3, tile=1.0)
    metal = brass("metal")
    D, h, t = .8, .4, .02
    zt = h - t
    parts = [slab("top", circle(D / 2, 128), zt, t, mar, "ease", grain=0, r=.006)]
    rr, R = D / 2 - .1, .009
    parts.append(tube("ring_top", [(rr * math.cos(a), rr * math.sin(a), zt - R) for a in np.linspace(0, 2 * math.pi, 64, endpoint=False)], R, metal, segs=10, closed=True))
    rl = rr - .03 + .03 * .07 / (zt - R)
    parts.append(tube("ring_low", [(rl * math.cos(a), rl * math.sin(a), .07) for a in np.linspace(0, 2 * math.pi, 64, endpoint=False)], R * .8, metal, segs=10, closed=True))
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        top = (rr * math.cos(a), rr * math.sin(a), zt - R)
        bot = ((rr - .03) * math.cos(a), (rr - .03) * math.sin(a), 0.0)
        parts.append(LB.leg(f"leg_{k}", top, bot, .011, .011, metal, segs=12))
    META.update(variants=MARBLE_VARIANTS, tags=["журнальный", "круглый", "мрамор", "металл"], style="modern",
                name="Стол журнальный круглый Ø80, мрамор", type="coffee", clearance=450,
                desc="Круглый журнальный столик: столешница под мрамор 20 мм на тонком латунном каркасе с двумя кольцами.",
                insp="Generic round marble-top coffee table on a slim brass rod frame with upper and lower rings.")
    return [join("coffee", parts)]


def _nest_table(name, D, h, cx, cy, top_mat, metal, leg_angles, leg_r):
    t = .018
    zt = h - t
    parts = [slab(name + "_top", circle(D / 2, 96, cx, cy), zt, t, top_mat, "ease", grain=0, r=.004)]
    parts.append(tube(name + "_rim", [(cx + (D / 2 - .05) * math.cos(a), cy + (D / 2 - .05) * math.sin(a), zt - .008)
                                       for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)], .008, metal, segs=8, closed=True))
    for k, a in enumerate(leg_angles):
        p = (cx + leg_r * math.cos(a), cy + leg_r * math.sin(a))
        parts.append(LB.leg(f"{name}_leg_{k}", (*p, zt - .008), (cx + (leg_r + .015) * math.cos(a), cy + (leg_r + .015) * math.sin(a), 0), .009, .009, metal, segs=12))
    return join(name, parts)


def m_coffee_nesting():
    top = wood("primary", "smoked", "#7a5a40", contrast=1.0)
    metal = steel_black("metal")
    big = _nest_table("table_large", .7, .45, 0, 0, top, metal, [math.radians(a) for a in (60, 180, 300)], .3)
    small = _nest_table("table_small", .5, .38, .4, 0, top, metal, [math.radians(a) for a in (0, 120, 240)], .2)
    META.update(variants=walnut_variants(top["orig"]), tags=["журнальный", "набор", "2 стола", "вставные"], style="modern",
                name="Столики журнальные вкладные, набор 2 шт.", type="coffee", type_proposed="nesting-tables", clearance=450,
                desc="Набор из двух круглых столиков Ø70 и Ø50 см: малый задвигается под большой. Узлы table_large / table_small.",
                insp="Generic pair of round nesting side tables, figured walnut tops on slim black steel tripods.",
                nodes=["table_large", "table_small"])
    return [big, small]


def m_coffee_lift():
    oak = wood("primary", "oak")
    white = lacquer("body", "#e9e7e2")
    dark = plain("plinth", "#2a2826", .6)
    w, d, h = 1.0, .55, .45
    t = .025
    plinth = .06
    zt = h - t
    parts = [rbox("plinth", (w - .1, d - .1, plinth), (0, 0, plinth / 2), dark, r=.002)]
    # carcass (white), with an open niche at the front bottom
    parts += [rbox(f"side_{sx}", (.02, d, zt - plinth), (sx * (w / 2 - .01), 0, plinth + (zt - plinth) / 2), white, r=.002, grain=2) for sx in (-1, 1)]
    parts.append(rbox("bottom", (w - .04, d, .02), (0, 0, plinth + .01), white, r=.002))
    parts.append(rbox("back", (w - .04, .016, zt - plinth - .02), (0, d / 2 - .008, plinth + .02 + (zt - plinth - .02) / 2), white, r=.002))
    parts.append(rbox("mid_shelf", (w - .04, d - .02, .02), (0, .01, plinth + .17), white, r=.002))
    parts.append(rbox("front_panel", (w - .04, .02, zt - plinth - .19), (0, -d / 2 + .01, plinth + .18 + (zt - plinth - .18) / 2), oak, r=.002, grain=0))
    body = join("body", parts)
    # top: fixed rear strip + lift panel (named node, hinge at its rear edge)
    rear = .12
    fixed = slab("top_fixed", rrect(w, rear, .002, 2, 0, d / 2 - rear / 2), zt, t, oak, "ease", grain=0, r=.004)
    lift = slab("lift_top", LP.fillet_poly([(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2 - rear - .003), (-w / 2, d / 2 - rear - .003)], [.008, .008, .002, .002], 4),
                zt, t, oak, "ease", grain=0, r=.004)
    lift.name = "lift_top"
    body = join("body", [body, fixed])
    META.update(variants=wood_variants(oak["orig"]), tags=["журнальный", "с подъёмной столешницей", "хранение", "трансформер"], style="modern",
                name="Стол журнальный с подъёмной столешницей 100×55", type="coffee", type_proposed="lift-top-coffee-table", clearance=500,
                desc="Журнальный стол-трансформер: подъёмная крышка (узел lift_top) превращает его в рабочее место, внутри — отсек для хранения, внизу открытая ниша.",
                insp="Generic lift-top storage coffee table: lacquered case, wood lid with a rear hinge strip, open niche.",
                nodes=["body", "lift_top"])
    return [body, lift]


def m_side():
    ash = wood("primary", "ash")
    D, h, t = .45, .55, .022
    zt = h - t
    parts = [slab("top", circle(D / 2, 96), zt, t, ash, "ease", grain=0, r=.005)]
    rt, rb = .15, .19
    zs = .17
    for k in range(3):
        a = math.pi / 2 + k * 2 * math.pi / 3
        parts.append(LB.leg(f"leg_{k}", (rt * math.cos(a), rt * math.sin(a), zt + .001), (rb * math.cos(a), rb * math.sin(a), 0), .017, .011, ash, segs=20))
    rs = rb - (rb - rt) * zs / zt
    parts.append(slab("shelf", circle(rs + .004, 72), zs - .009, .016, ash, "ease", grain=0, r=.003))
    META.update(variants=wood_variants(ash["orig"], "Светлый дуб"), tags=["приставной", "круглый", "с полкой", "прикроватный"], style="scandinavian",
                name="Стол приставной круглый Ø45", type="coffee", type_proposed="side-table", clearance=300,
                desc="Небольшой круглый приставной столик на трёх разведённых ножках с нижней полкой — к дивану или кровати.",
                insp="Generic tripod side table with tapered splayed legs and a lower round shelf.")
    return [join("side", parts)]


def m_console():
    wal = wood("primary", "walnut")
    metal = brass("brass")
    w, d, h, t = 1.2, .35, .78, .024
    zt = h - t
    lw, inset = .036, .015
    parts = [slab("top", rrect(w, d, .006), zt, t, wal, "knife", grain=0, under=.008)]
    frame = four_leg_frame("", w, d, zt, wal, leg_w=lw, leg_wb=.026, inset=inset, apron_h=.12, apron_t=.018)
    frame = [p for p in frame if p.name != "apron_x_-1"]    # front apron replaced by drawers
    parts += frame
    ly = d / 2 - inset - lw / 2
    lx = w / 2 - inset - lw / 2
    yfront = -(ly + lw / 2 - .006)
    # drawer rail between the drawers + lower shelf
    parts.append(rbox("divider", (.02, .02, .12), (0, yfront + .01, zt - .061), wal, r=.002, grain=2))
    parts.append(rbox("shelf", (2 * lx - lw + .002, 2 * ly - lw + .002, .016), (0, 0, .16), wal, r=.002, grain=0))
    body = join("body", parts)
    dw = (2 * lx - lw - .02) / 2
    drs = [drawer(f"drawer_{n}", dw, .118, s * (.01 + dw / 2), zt - .061, yfront + .019, wal, metal, "knob")
           for n, s in (("left", -1), ("right", 1))]
    META.update(variants=walnut_variants(wal["orig"]), tags=["консоль", "прихожая", "2 ящика", "узкий"], style="mid-century",
                name="Стол-консоль 120×35, 2 ящика", type="table", type_proposed="console", clearance=600,
                desc="Узкий консольный стол глубиной 35 см для прихожей или за диван: два ящика с латунными ручками, нижняя полка.",
                insp="Generic slim walnut console with two drawers, brass knobs and a lower shelf.",
                nodes=["body", "drawer_left", "drawer_right"])
    return [body] + drs


def m_desk():
    oak = wood("primary", "oak")
    metal = steel_black("metal")
    w, d, h, t = 1.2, .6, .75, .025
    zt = h - t
    parts = [slab("top", rrect(w, d, .008), zt, t, oak, "knife", grain=0, under=.01)]
    # two U-frame legs (rectangular steel tube 50x20), foot + post + top bracket as one sweep
    for sx in (-1, 1):
        x = sx * (w / 2 - .06)
        post = .02
        # closed rectangular frame of 50x20 tube: foot, two posts, top bracket
        parts.append(rbox(f"post_f_{sx}", (.05, post, zt - .04), (x, -(d / 2 - .04), (zt - .04) / 2 + .02), metal, r=.003, grain=2))
        parts.append(rbox(f"post_b_{sx}", (.05, post, zt - .04), (x, (d / 2 - .04), (zt - .04) / 2 + .02), metal, r=.003, grain=2))
        parts.append(rbox(f"bracket_{sx}", (.05, d - .06, .02), (x, 0, zt - .01), metal, r=.003, grain=1))
        parts.append(rbox(f"foot_{sx}", (.05, d - .06, .02), (x, 0, .01), metal, r=.003, grain=1))
    # back modesty rail
    parts.append(rbox("rail", (w - .17, .02, .06), (0, d / 2 - .04, zt - .05), metal, r=.003, grain=0))
    # slim centre drawer box under the top
    parts.append(rbox("drawer_box", (.5, d - .12, .065), (0, .02, zt - .0325), oak, r=.002, grain=0))
    body = join("body", parts)
    dr = drawer("drawer", .5, .065, 0, zt - .0325, -(d - .12) / 2 + .02, oak, metal, "tab", t=.016, pull_len=.16)
    META.update(variants=wood_variants(oak["orig"]), tags=["письменный", "120×60", "металлический каркас", "ящик"], style="loft",
                name="Стол письменный 120×60", type="desk", clearance=800,
                desc="Компактный письменный стол 120×60: дубовая столешница с подрезанной кромкой, П-образные металлические опоры, тонкий центральный ящик.",
                insp="Generic home-office desk: wood top, two U-shaped steel legs, modesty rail, slim centre drawer.",
                nodes=["body", "drawer"])
    return [body, dr]


def m_desk_corner():
    oak = wood("primary", "oak")
    metal = steel_black("metal")
    W, D, dm, dr = 1.4, 1.2, .6, .6     # overall width, overall depth, main depth, return width
    h, t = .75, .025
    zt = h - t
    x0, x1 = -W / 2, W / 2
    y0, y1 = -D / 2, D / 2
    # L outline (CCW): main run along the back wall, return on the left going to the front
    pts = [(x0, y0), (x0 + dr, y0), (x0 + dr, y1 - dm), (x1, y1 - dm), (x1, y1), (x0, y1)]
    outline = LP.fillet_poly(pts, [.012, .012, .12, .012, .012, .012], 10)
    parts = [slab("top", outline, zt, t, oak, "knife", grain=0, under=.01)]
    s = .05
    legs = [(x1 - .05, y1 - .05), (x1 - .05, y1 - dm + .05), (x0 + .05, y1 - .05), (x0 + .05, y0 + .05), (x0 + dr - .05, y0 + .05)]
    for i, (x, y) in enumerate(legs):
        parts.append(rbox(f"leg_{i}", (s, s, zt - .03), (x, y, (zt - .03) / 2), metal, r=.004, grain=2))
    # perimeter frame under the top (40x30 tube)
    fz = zt - .015
    parts.append(rbox("frame_back", (W - .1 + s, .03, .03), (0, y1 - .05, fz), metal, r=.003, grain=0))
    parts.append(rbox("frame_left", (.03, D - .1 + s, .03), (x0 + .05, 0, fz), metal, r=.003, grain=1))
    parts.append(rbox("frame_main_front", (.83, .03, .03), (.25, y1 - dm + .05, fz), metal, r=.003, grain=0))
    parts.append(rbox("frame_ret_front", (dr - .1 + s, .03, .03), (x0 + dr / 2, y0 + .05, fz), metal, r=.003, grain=0))
    parts.append(rbox("frame_right", (.03, dm - .1, .03), (x1 - .05, y1 - dm / 2, fz), metal, r=.003, grain=1))
    parts.append(rbox("frame_ret_inner", (.03, .63, .03), (x0 + dr - .05, -.25, fz), metal, r=.003, grain=1))
    # cable tray along the back, screwed to the underside of the top
    parts.append(rbox("cable_tray", (.7, .1, .06), (.2, y1 - .14, zt - .03), metal, r=.003, grain=0))
    META.update(variants=wood_variants(oak["orig"]), tags=["угловой", "Г-образный", "левый", "140×120"], style="modern",
                name="Стол письменный угловой 140×120, левый", type="desk", type_proposed="corner-desk", clearance=800,
                desc="Г-образный угловой стол: основная часть 140×60 вдоль стены, приставная секция 60 см слева, металлический каркас и кабель-канал. Правое исполнение = зеркальное отражение по X.",
                insp="Generic L-shaped corner desk with a radiused inner corner, black steel leg frame and a cable tray.")
    return [join("desk", parts)]


def m_desk_standing():
    oak = wood("primary", "oak")
    metal = steel_black("metal")
    grey = plain("panel", "#2c2c2e", .5)
    w, d, h, t = 1.4, .7, .74, .025
    zt = h - t
    parts = [slab("top", rrect(w, d, .03), zt, t, oak, "ease", grain=0, r=.006)]
    fx = w / 2 - .2
    for sx in (-1, 1):
        x = sx * fx
        # foot with rounded ends + glides
        parts.append(rbox(f"foot_{sx}", (.07, d - .05, .035), (x, 0, .018), metal, r=.012, seg=3, grain=1))
        # two-stage column: outer (lower) 80x50, inner (upper) 70x40
        parts.append(rbox(f"column_lo_{sx}", (.05, .08, .42), (x, .02, .035 + .21), metal, r=.004, grain=2))
        parts.append(rbox(f"column_hi_{sx}", (.04, .07, zt - .045 - .4), (x, .02, .4 + (zt - .045 - .4) / 2 + .03), metal, r=.004, grain=2))
        parts.append(rbox(f"bracket_{sx}", (.05, d - .1, .03), (x, 0, zt - .015), metal, r=.004, grain=1))
    parts.append(rbox("crossbar", (2 * fx - .05, .05, .03), (0, .02, zt - .045), metal, r=.004, grain=0))
    parts.append(rbox("motor", (.18, .06, .05), (0, .02, zt - .085), metal, r=.006, grain=0))
    # control panel (front right) with buttons
    cx = w / 2 - .32
    parts.append(rbox("handset", (.12, .05, .022), (cx, -d / 2 + .035, zt - .011), grey, r=.006, grain=0))
    for k in range(3):
        parts.append(rbox(f"btn_{k}", (.014, .012, .004), (cx - .03 + k * .022, -d / 2 + .0125, zt - .011), plain("btn", "#9a9a9c", .4) if k == 0 else bpy.data.materials["btn"], r=.0015, seg=1, rot=(math.pi / 2, 0, 0)))
    META.update(variants=wood_variants(oak["orig"]), tags=["регулируемый по высоте", "стоячий", "электропривод", "140×70"], style="modern",
                name="Стол с регулировкой высоты 140×70", type="desk", type_proposed="standing-desk", clearance=800,
                desc="Стол с электроприводом: показан в положении сидя (74 см), диапазон 64–128 см; Т-образные опоры с двухсекционными колоннами, пульт справа.",
                insp="Generic electric sit-stand desk: two-stage telescopic columns, T-feet, crossbar, front-right control panel.")
    return [join("desk", parts)]


def m_dressing():
    white = wood("primary", "ash", "#eeeae3", contrast=.6)
    frame_m = wood("frame", "oak")
    mir = mirror_mat()
    metal = brass("brass")
    w, d, h, t = 1.0, .45, .76, .022
    zt = h - t
    lw, inset = .04, .015
    parts = [slab("top", rrect(w, d, .006), zt, t, white, "ease", grain=0, r=.004)]
    frame = four_leg_frame("", w, d, zt, frame_m, leg_w=lw, leg_wb=.028, inset=inset, apron_h=.14, apron_t=.018)
    parts += [p for p in frame if p.name != "apron_x_-1"]
    ly = d / 2 - inset - lw / 2
    lx = w / 2 - inset - lw / 2
    yfront = -(ly + lw / 2 - .006)
    # drawer case (white) behind the fronts
    parts.append(rbox("case", (2 * lx - lw, 2 * ly - lw - .02, .14), (0, .01, zt - .071), white, r=.002, grain=0))
    # arched mirror standing on the top at the back, in an oak frame on two short feet
    mw, mh = .6, .66
    mz0 = h + .03
    my = d / 2 - .08
    r_arch = mw / 2
    arch = [(-mw / 2, 0), (mw / 2, 0)] + [(r_arch * math.cos(a), mh - r_arch + r_arch * math.sin(a)) for a in np.linspace(0, math.pi, 40)]
    ft = .025
    # backing board (oak) + mirror glass mounted proud of it + oak bead around the glass
    fr = slab("mirror_frame", arch, -ft / 2, ft, frame_m, "ease", grain=1, r=.004)
    inner = LP.offset_poly(arch, .03)
    glass = slab("mirror_glass", inner, ft / 2 - .001, .004, mir, "ease", r=.0008)
    bead = tube("mirror_bead", [(x, z, ft / 2 + .002) for x, z in inner], .006, frame_m, segs=10, closed=True)
    for o in (fr, glass, bead):
        o.data.transform(Matrix.Translation((0, my, mz0)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
        o.data.update()
    parts += [fr, glass, bead]
    for sx in (-1, 1):
        parts.append(rbox(f"mirror_foot_{sx}", (.05, .12, .03), (sx * .22, my, h + .015), frame_m, r=.004, grain=1))
    body = join("body", parts)
    dws = [.26, .36, .26]
    total = 2 * lx - lw
    gap = (total - sum(dws)) / 2
    xc, cx = -total / 2, []
    for k, dw in enumerate(dws):
        cx.append(xc + dw / 2)
        xc += dw + gap
    drs = [drawer(f"drawer_{n}", dws[k], .136, cx[k], zt - .07, yfront + .019, white, metal, "knob")
           for k, n in enumerate(("left", "centre", "right"))]
    META.update(variants=[{"id": "original", "name": "Белый + дуб", "color": white["orig"], "roughness": .45},
                          {"id": "cream", "name": "Кремовый", "color": "#e6dccb", "roughness": .45},
                          {"id": "sage", "name": "Шалфей", "color": "#a7b39f", "roughness": .45},
                          {"id": "grey", "name": "Серый", "color": "#9c9a96", "roughness": .45},
                          {"id": "black", "name": "Чёрный", "color": "#2a2826", "roughness": .45}],
                tags=["туалетный", "с зеркалом", "3 ящика", "спальня"], style="modern-classic",
                name="Туалетный столик с зеркалом 100×45", type="desk", type_proposed="dressing-table", clearance=700,
                desc="Туалетный столик: столешница на высоте 76 см, три ящика с латунными кнопками, арочное зеркало в дубовой раме.",
                insp="Generic dressing table: painted top and drawer fronts, oak legs and aprons, arched freestanding mirror.",
                nodes=["body", "drawer_left", "drawer_centre", "drawer_right"])
    return [body] + drs


def m_tv():
    oak = wood("primary", "oak")
    metal = brass("brass")
    dark = plain("interior", "#3b342e", .7)
    w, d, h = 1.6, .4, .5
    leg_h = .14
    t = .02
    zt = h - t
    parts = [slab("top", rrect(w, d, .004), zt, t, oak, "ease", grain=0, r=.004)]
    parts += [rbox(f"side_{sx}", (t, d, zt - leg_h), (sx * (w / 2 - t / 2), 0, leg_h + (zt - leg_h) / 2), oak, r=.002, grain=2) for sx in (-1, 1)]
    parts.append(rbox("bottom", (w - 2 * t, d - .01, t), (0, .005, leg_h + t / 2), oak, r=.002, grain=0))
    parts.append(rbox("back", (w - 2 * t, .008, zt - leg_h - t), (0, d / 2 - .004, leg_h + t + (zt - leg_h - t) / 2), dark, r=.001, grain=2))
    sec = (w - 2 * t) / 3
    for sx in (-1, 1):
        parts.append(rbox(f"partition_{sx}", (t, d - .02, zt - leg_h - t), (sx * sec / 2, .0, leg_h + t + (zt - leg_h - t) / 2), oak, r=.002, grain=2))
    parts.append(rbox("niche_shelf", (sec - t, d - .04, .018), (0, .01, leg_h + t + (zt - leg_h - t) / 2), oak, r=.002, grain=0))
    parts.append(rbox("niche_back", (sec - t, .004, zt - leg_h - t), (0, d / 2 - .01, leg_h + t + (zt - leg_h - t) / 2), dark, r=.0, grain=2))
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - .06), sy * (d / 2 - .06)
            parts.append(LB.leg(f"leg_{sx}_{sy}", (x, y, leg_h + .001), (x + sx * .015, y + sy * .01, 0), .019, .012, oak, segs=16))
    body = join("body", parts)
    drs = []
    ch = (zt - leg_h - t) / 2
    for side, sx in (("left", -1), ("right", 1)):
        for k in range(2):
            cz = leg_h + t + ch * (k + .5)
            drs.append(drawer(f"drawer_{side}_{k}", sec - t - .004, ch, sx * sec, cz, -d / 2 + .019, oak, metal, "bar", pull_len=.14))
    META.update(variants=wood_variants(oak["orig"]), tags=["ТВ-тумба", "низкая", "4 ящика", "открытая ниша"], style="mid-century",
                name="Тумба под ТВ 160×40, 4 ящика", type="table", type_proposed="tv-stand", clearance=1000,
                desc="Низкая медиа-консоль 160 см: по два ящика слева и справа, открытая ниша с полкой под технику, ножки-конусы.",
                insp="Generic low mid-century media console: drawer stacks, open centre niche with shelf, tapered legs.",
                nodes=["body", "drawer_left_0", "drawer_left_1", "drawer_right_0", "drawer_right_1"])
    return [body] + drs


BUILDERS = {
    "table-dining-120x80": m_dining_120,
    "table-dining-180x90": m_dining_180,
    "table-dining-round-100": m_dining_round,
    "table-dining-extendable-140": m_dining_extendable,
    "table-bar-120x60": m_bar,
    "coffee-table-rect-oak": m_coffee_rect,
    "coffee-table-round-marble": m_coffee_marble,
    "coffee-table-nesting-set": m_coffee_nesting,
    "coffee-table-lift-top": m_coffee_lift,
    "side-table-round-45": m_side,
    "table-console-120": m_console,
    "desk-120x60": m_desk,
    "desk-corner-l-140x120": m_desk_corner,
    "desk-standing-140x70": m_desk_standing,
    "table-dressing-mirror-100": m_dressing,
    "table-tv-stand-160": m_tv,
}


# --------------------------------------------------------------------------- export
def pivot_bottom_centre(objs):
    lo, hi = LB.bounds(objs)
    shift = Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    for o in objs:
        o.data.transform(shift)
        o.data.update()


def export(asset_id, objs, out):
    for o in objs:
        o.location = (0, 0, 0)
    pivot_bottom_centre(objs)
    root = bpy.data.objects.new(asset_id, None)
    bpy.context.collection.objects.link(root)
    for o in objs:
        o.parent = root
    root["asset_id"] = asset_id
    root["generator"] = "asset_factory/catalog_v2/tables/tables_blender.py"
    bpy.ops.object.select_all(action="DESELECT")
    for o in [root] + objs:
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
        MAT_TEX.clear()
        SOURCES.clear()
        objs = BUILDERS[asset_id]()
        # drop any stray helper objects not part of the model
        keep = set(objs)
        for o in list(bpy.data.objects):
            if o not in keep:
                bpy.data.objects.remove(o, do_unlink=True)
        export(asset_id, objs, out / f"{asset_id}.glb")
        meta = dict(META)
        meta["sources"] = sorted(SOURCES) + ["procedural"]
        meta.setdefault("nodes", [])
        (out / f"{asset_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        print("TABLES_BUILT", asset_id, flush=True)


if __name__ == "__main__":
    main()

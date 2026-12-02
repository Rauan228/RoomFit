"""Shared Blender helpers for the appliances category (materials, flat print, slabs, pivots).

Imported by gen.py inside Blender. Authoring axes: X = right, -Y = FRONT (glTF +Z), Z = up, metres.
Builders author the model with its back plane at y = 0 and front toward -y; gen.place() recentres.
"""
import sys, math
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1]
sys.path.insert(0, str(FACTORY))
import landing_build_v2 as LB  # noqa: E402

LP = LB.LP
rbox, lathe, tube, finish, join, plain = LB.rbox, LB.lathe, LB.tube, LB.finish, LB.join, LB.plain
lin, hexs = LB.lin, LB.hexs
TILE = LB.TILE
PROC = {}   # cache of procedural images


# =========================================================================== procedural textures (periodic, CC0 / own)
def _filtered_noise(size, su, sv, seed):
    """Periodic gaussian-filtered noise, unit variance. su/sv = correlation in pixels along u (cols) / v (rows)."""
    rng = np.random.default_rng(seed)
    w = rng.normal(size=(size, size))
    fu = np.fft.fftfreq(size)[None, :]
    fv = np.fft.fftfreq(size)[:, None]
    F = np.exp(-(2 * math.pi * fu * su) ** 2 / 2 - (2 * math.pi * fv * sv) ** 2 / 2)
    n = np.real(np.fft.ifft2(np.fft.fft2(w) * F))
    return (n - n.mean()) / (n.std() + 1e-9)


def image_from(name, arr, colorspace="sRGB"):
    h, w = arr.shape[:2]
    if arr.ndim == 2:
        arr = np.repeat(arr[..., None], 3, axis=2)
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1))], axis=2)
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).reshape(-1))
    img.pack()
    return img


def height_to_normal(h, k):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .5 * k
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .5 * k
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * .5 + .5


def brushed_maps(size=512, seed=3):
    """Brushed stainless: streaks along image V (rows)."""
    key = ("brushed", size, seed)
    if key in PROC:
        return PROC[key]
    fine = _filtered_noise(size, .6, 60, seed)
    mid = _filtered_noise(size, 3, 140, seed + 1)
    blot = _filtered_noise(size, 40, 40, seed + 2)
    s = .8 * fine + .2 * mid + .1 * blot
    alb = np.clip(.94 + .008 * s, 0, 1)
    rough = np.clip(1 + .06 * fine + .015 * mid + .01 * blot, .7, 1.3) / 1.3
    nrm = height_to_normal(.6 * fine + .4 * mid, .35)
    PROC[key] = (image_from(f"brushed_alb_{seed}", alb), image_from(f"brushed_rough_{seed}", rough, "Non-Color"),
                 image_from(f"brushed_nrm_{seed}", nrm, "Non-Color"))
    return PROC[key]


def perforated_maps(size=512, pitch=16, hole=.32, seed=0, hex_grid=True):
    """Perforated sheet / speaker grille: dark holes in a neutral field."""
    key = ("perf", size, pitch, hole, hex_grid)
    if key in PROC:
        return PROC[key]
    y, x = np.mgrid[0:size, 0:size].astype(float)
    row = np.floor(y / pitch)
    xo = x + (row % 2) * pitch / 2 if hex_grid else x
    dx = (xo % pitch) - pitch / 2
    dy = (y % pitch) - pitch / 2
    d = np.sqrt(dx * dx + dy * dy) / pitch
    m = np.clip((hole - d) / .05, 0, 1)            # 1 inside a hole
    alb = 1 - .88 * m
    h = -m
    PROC[key] = (image_from(f"perf_alb_{pitch}", alb), image_from(f"perf_nrm_{pitch}", height_to_normal(h, 2.5), "Non-Color"))
    return PROC[key]


def fine_grain_maps(size=256, seed=5):
    """Faint powder-coat / textured plastic grain."""
    key = ("grain", size, seed)
    if key in PROC:
        return PROC[key]
    n = _filtered_noise(size, 1.2, 1.2, seed)
    PROC[key] = (image_from(f"grain_alb_{seed}", np.clip(.95 + .02 * n, 0, 1)), image_from(f"grain_nrm_{seed}", height_to_normal(n, .25), "Non-Color"))
    return PROC[key]


# =========================================================================== materials
def mat(name, color, rough=.4, metal=0.0, coat=0.0, coat_rough=.05, slot=None, alb=None, rimg=None, nimg=None, nstr=.5, tile=None, emit=0.0,
        ior=None, spec=None):
    """Principled material; `alb` = neutral detail image multiplied by `color` (baseColorFactor carries the colour)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m["slot"] = slot or name
    m["orig"] = color
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    L = nt.links.new
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if alb is not None:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = alb
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        mix.inputs[6].default_value = lin(color)
        L(t.outputs["Color"], mix.inputs[7])
        L(mix.outputs[2], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = lin(color)
    if rimg is not None:
        r = nt.nodes.new("ShaderNodeTexImage")
        r.image = rimg
        mm = nt.nodes.new("ShaderNodeMath")
        mm.operation = "MULTIPLY"
        mm.inputs[1].default_value = rough
        L(r.outputs["Color"], mm.inputs[0])
        L(mm.outputs[0], b.inputs["Roughness"])
    if nimg is not None:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = nimg
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nstr
        L(n.outputs["Color"], nm.inputs["Color"])
        L(nm.outputs["Normal"], b.inputs["Normal"])
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = coat_rough
    if emit:
        b.inputs["Emission Color"].default_value = lin(color)
        b.inputs["Emission Strength"].default_value = emit
    if spec is not None:
        b.inputs["Specular IOR Level"].default_value = spec
    if tile:
        TILE[m.name] = tile
    return m


def inox(name="primary", color="#c9cacb", rough=.34, metal=.85, slot="primary", tile=.12, seed=3):
    """Brushed stainless steel; streak direction follows the UV grain axis of the part."""
    a, r, n = brushed_maps(512, seed)
    return mat(name, color, rough, metal, slot=slot, alb=a, rimg=r, nimg=n, nstr=.15, tile=tile)


def enamel(name="primary", color="#f3f2ee", rough=.22, coat=.6, slot="primary"):
    return mat(name, color, rough, 0.0, coat=coat, coat_rough=.06, slot=slot)


def painted(name, color, rough=.45, metal=0.0, slot=None):
    a, n = fine_grain_maps()
    return mat(name, color, rough, metal, slot=slot or name, alb=a, nimg=n, nstr=.3, tile=.25)


def black_glass(name="black_glass", color="#0b0c0e", rough=.03):
    return mat(name, color, rough, 0.0, coat=1.0, coat_rough=.01)


def tinted_glass(name="glass_tint", color="#20262b", alpha=.55):
    m = LB.glass(name, color, alpha)
    return m


def clear_glass(name="glass", color="#dfe9e7", alpha=.16):
    return LB.glass(name, color, alpha)


def screen_mat(name="screen"):
    return mat(name, "#060708", .12, 0.0, coat=1.0, coat_rough=.02)


def led(name, color="#f2f4f6", strength=2.5):
    return mat(name, color, .4, 0.0, emit=strength)


def chrome(name="chrome", color="#e8e8e8", rough=.08):
    return mat(name, color, rough, 1.0)


def alu(name="alu", color="#c4c6c8", rough=.28):
    a, r, n = brushed_maps(256, 7)
    return mat(name, color, rough, 1.0, alb=a, rimg=r, nimg=n, nstr=.2, tile=.3)


def rubber(name="rubber", color="#1a1b1c", rough=.75):
    return mat(name, color, rough)


def plastic(name, color, rough=.45, coat=0.0, slot=None):
    return mat(name, color, rough, 0.0, coat=coat, slot=slot)


def perforated(name, color, rough=.5, metal=0.0, pitch=16, hole=.32, tile=.05, slot=None):
    a, n = perforated_maps(512, pitch, hole)
    return mat(name, color, rough, metal, alb=a, nimg=n, nstr=.6, tile=tile, slot=slot)


def cast_iron(name="cast_iron", color="#1c1c1d"):
    a, n = fine_grain_maps(256, 9)
    return mat(name, color, .62, .35, alb=a, nimg=n, nstr=.8, tile=.08)


# =========================================================================== geometry
def set_origin(o, p):
    p = Vector(p)
    o.data.transform(Matrix.Translation(-p))
    o.data.update()
    o.location = p
    return o


def xform(o, M):
    o.data.transform(M)
    o.data.update()
    return o


def move(o, d):
    return xform(o, Matrix.Translation(Vector(d)))


def rot(o, angle, axis="Z", about=(0, 0, 0)):
    a = Vector(about)
    return xform(o, Matrix.Translation(a) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-a))


def box(name, x0, x1, y0, y1, z0, z1, m, r=.003, seg=3, grain=2, **kw):
    """Rounded box from extents."""
    return rbox(name, (x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), m, r=r, seg=seg, grain=grain, **kw)


def slab(name, w, h, t, m, cx=0.0, cz=0.0, y_back=0.0, rc=.01, bev=.002, seg=2, n=8, grain=2):
    """Front-facing plate: rounded rectangle (w x h, corner radius rc) in XZ, thickness t toward -Y from y_back."""
    out = LP.rrect(w, h, rc, n) if rc > 1e-5 else [(w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, -h / 2)]
    return LB.prism(name, out, 0, t, m, r=bev, seg=seg, grain=grain, loc=(cx, y_back, cz), rot=(math.pi / 2, 0, 0))


def plate(name, outline, t, m, z0=0.0, bev=.002, seg=2, grain=0, loc=(0, 0, 0)):
    """Horizontal plate: outline in XY extruded from z0 up by t."""
    return LB.prism(name, ccw2(outline), z0, z0 + t, m, r=bev, seg=seg, grain=grain, loc=loc)


def profile_x(name, prof_yz, x0, x1, m, bev=.003, seg=3, grain=0):
    """Extrude a closed CCW (y, z) profile along X from x0 to x1 (bevelled ends)."""
    o = LB.prism(name, ccw2([(y, z) for y, z in prof_yz]), x0, x1, m, r=bev, seg=seg, grain=grain)
    # prism extrudes along Z with outline in XY -> map (x, y, z) -> (z, x, y): outline y -> Y, outline z -> Z, extrusion -> X
    M = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    xform(o, M)
    return o


def disc_front(name, r, t, m, cx, y, cz, segs=48, bev=.0015, dome=0.0):
    """Round button/plate facing -Y, back face at y."""
    prof = [(0, 0), (r, 0), (r, t - bev), (r - bev, t), (r * .5, t + dome * .7), (0, t + dome)]
    return lathe(name, prof, m, (cx, y, cz), segs, rot=(math.pi / 2, 0, 0), smooth="sharp", sharp=40)


def knob(name, r, h, m, cx, y, cz, segs=40, skirt=None, grip=True, face_m=None, ind_m=None):
    """Rotary knob facing -Y (back at y): rounded cylinder, optional skirt, grip bar, indicator line."""
    parts = []
    prof = [(0, 0), (r, 0), (r * 1.01, h * .15), (r * .98, h * .85), (r * .9, h), (0, h)]
    if skirt:
        parts.append(lathe(name + "_skirt", [(0, 0), (skirt, 0), (skirt, .002), (r * 1.02, .004), (0, .004)], face_m or m, (cx, y, cz), segs,
                           rot=(math.pi / 2, 0, 0)))
    parts.append(lathe(name + "_body", prof, m, (cx, y, cz), segs, rot=(math.pi / 2, 0, 0), smooth="sharp", sharp=40))
    if grip:
        g = rbox(name + "_grip", (r * .42, h * .9, r * 1.75), (cx, y - h - h * .35, cz), m, r=min(r * .2, .004), seg=2)
        parts.append(g)
    if ind_m is not None:
        parts.append(flat_obj(name + "_ind", [q_rect(-.0012, r * .45, .0012, r * .9)], front_basis(cx, y - h - (h * .8 if grip else 0) - .0004, cz), ind_m))
    return join(name, parts)


# =========================================================================== flat print (segment digits, icons, zone rings)
def q_rect(u0, v0, u1, v1):
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def q_disc(cu, cv, r, n=24):
    return [(cu + r * math.cos(2 * math.pi * i / n), cv + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def q_ring(cu, cv, ri, ro, n=48, a0=0.0, a1=2 * math.pi):
    """Ring (or arc) as quads."""
    out = []
    full = abs(a1 - a0 - 2 * math.pi) < 1e-6
    for i in range(n):
        t0 = a0 + (a1 - a0) * i / n
        t1 = a0 + (a1 - a0) * (i + 1) / n
        out.append([(cu + ri * math.cos(t0), cv + ri * math.sin(t0)), (cu + ro * math.cos(t0), cv + ro * math.sin(t0)),
                    (cu + ro * math.cos(t1), cv + ro * math.sin(t1)), (cu + ri * math.cos(t1), cv + ri * math.sin(t1))])
    return out


def q_tri(cu, cv, s, angle=0.0):
    return [(cu + s * math.cos(angle + k * 2 * math.pi / 3), cv + s * math.sin(angle + k * 2 * math.pi / 3)) for k in range(3)]


SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg",
       "9": "abcdfg", "-": "g", "C": "afed", "E": "afged", "H": "fbegc", "P": "abefg", "o": "gcde", "°": "abfg", "L": "fed",
       "A": "abcefg", "U": "bcdef", "t": "fged", "r": "eg", "n": "ceg", "h": "fecg", "d": "bcdeg", "b": "fcdeg", " ": ""}


def q_text(text, u, v, h, slant=.12, w_ratio=.55, t_ratio=.13, gap_ratio=.32):
    """Seven-segment text; (u, v) = bottom-left. Returns list of polygons."""
    polys = []
    w = h * w_ratio
    t = h * t_ratio
    x = u
    for ch in text:
        if ch == ":":
            for dv in (.3, .7):
                polys.append(q_rect(x + t * .2, v + h * dv - t / 2, x + t * 1.2, v + h * dv + t / 2))
            x += t * 1.4 + h * gap_ratio * .5
            continue
        if ch == ".":
            polys.append(q_rect(x - h * gap_ratio * .6, v, x - h * gap_ratio * .6 + t, v + t))
            continue
        segs = SEG.get(ch, "")
        hh = h / 2
        g = t * .25
        sz = {"a": (x + g, v + h - t, x + w - g, v + h), "g": (x + g, v + hh - t / 2, x + w - g, v + hh + t / 2), "d": (x + g, v, x + w - g, v + t),
              "f": (x, v + hh + g, x + t, v + h - g), "b": (x + w - t, v + hh + g, x + w, v + h - g),
              "e": (x, v + g, x + t, v + hh - g), "c": (x + w - t, v + g, x + w, v + hh - g)}
        sc = .55 if ch == "°" else 1.0
        for s in segs:
            u0, v0, u1, v1 = sz[s]
            if sc != 1.0:
                u0, u1 = x + (u0 - x) * sc, x + (u1 - x) * sc
                v0, v1 = v + h - (v + h - v0) * sc, v + h - (v + h - v1) * sc
            p = q_rect(u0, v0, u1, v1)
            polys.append([(pu + (pv - v) * slant, pv) for pu, pv in p])
        x += (w * (sc if ch == "°" else 1)) + h * gap_ratio
    return polys


def text_width(text, h, w_ratio=.55, gap_ratio=.32):
    return sum((h * w_ratio + h * gap_ratio) for c in text if c not in ".:") - h * gap_ratio


def front_basis(x, y, z):
    """Plane facing -Y: u -> +X, v -> +Z."""
    return (Vector((x, y, z)), Vector((1, 0, 0)), Vector((0, 0, 1)))


def top_basis(x, y, z):
    """Plane facing +Z: u -> +X, v -> +Y (toward the back)."""
    return (Vector((x, y, z)), Vector((1, 0, 0)), Vector((0, 1, 0)))


def tilted_basis(x, y, z, tilt):
    """Plane facing -Y tilted back by `tilt` rad (top leans toward +Y)."""
    return (Vector((x, y, z)), Vector((1, 0, 0)), Vector((0, math.sin(tilt), math.cos(tilt))))


def flat_obj(name, polys, basis, m):
    o0, U, V = basis
    bm = bmesh.new()
    flat = []
    for p in polys:
        if p and isinstance(p[0][0], (list, tuple)):
            flat.extend(p)
        else:
            flat.append(p)
    for p in flat:
        vs = [bm.verts.new(o0 + U * a + V * b) for a, b in p]
        try:
            bm.faces.new(vs)
        except ValueError:
            pass
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    o = LB.bm_obj(name, bm)
    o.data.materials.append(m)
    o.data.shade_flat()
    return o


def ring_flat(name, cx, cy, z, ri, ro, m, n=64):
    return flat_obj(name, q_ring(0, 0, ri, ro, n), top_basis(cx, cy, z), m)


def slots(name, n, x0, x1, z0, z1, y, m, horizontal=True, depth=.003, r=.0015, gap_ratio=.45):
    """Row of rounded slot recess-boxes (vents) in a front face at y."""
    parts = []
    if horizontal:
        pitch = (z1 - z0) / n
        for i in range(n):
            zc = z0 + pitch * (i + .5)
            parts.append(rbox(f"{name}{i}", (x1 - x0, depth, pitch * (1 - gap_ratio)), ((x0 + x1) / 2, y, zc), m, r=r, seg=1))
    else:
        pitch = (x1 - x0) / n
        for i in range(n):
            xc = x0 + pitch * (i + .5)
            parts.append(rbox(f"{name}{i}", (pitch * (1 - gap_ratio), depth, z1 - z0), (xc, y, (z0 + z1) / 2), m, r=r, seg=1))
    return join(name, parts)


def gasket(name, x0, x1, z0, z1, y, m, t=.012, depth=.01):
    """Rubber door gasket frame (behind a door, visible in the gaps)."""
    w, h = x1 - x0, z1 - z0
    outer = LP.rrect(w, h, .01, 4)
    inner = LP.rrect(w - 2 * t, h - 2 * t, .006, 4)
    parts = [box(name + "_l", x0, x0 + t, y, y + depth, z0, z1, m, r=.003, seg=1), box(name + "_r", x1 - t, x1, y, y + depth, z0, z1, m, r=.003, seg=1),
             box(name + "_b", x0 + t, x1 - t, y, y + depth, z0, z0 + t, m, r=.003, seg=1), box(name + "_t", x0 + t, x1 - t, y, y + depth, z1 - t, z1, m, r=.003, seg=1)]
    return join(name, parts)


def ccw2(P):
    P = [tuple(p) for p in P]
    a = sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))
    return P if a > 0 else P[::-1]


def fillet(P, radii, n=6):
    return LP.fillet_poly(P, radii, n)


def refinish(o, sharp=35):
    """Re-smooth after booleans: smooth shading, sharp by angle, weighted normals."""
    me = o.data
    try:
        bpy.ops.object.select_all(action="DESELECT")
        LB.activate(o)
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    except Exception:
        pass
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(sharp))
    m = o.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    m.weight = 100
    LB.apply_mods(o)
    return o


def cut(o, cutters, inner_mat=None):
    """Exact boolean difference; faces created by a cutter take the cutter's material (inner_mat)."""
    cutters = cutters if isinstance(cutters, (list, tuple)) else [cutters]
    for c in cutters:
        if inner_mat is not None:
            c.data.materials.clear()
            c.data.materials.append(inner_mat)
        m = o.modifiers.new("cut", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.solver = "EXACT"
        m.object = c
        try:
            m.material_mode = "TRANSFER"
        except Exception:
            pass
        LB.apply_mods(o)
        bpy.data.objects.remove(c, do_unlink=True)
    return refinish(o)


def cutter(x0, x1, y0, y1, z0, z1, r=.002, seg=2):
    import bmesh as _bm
    o = rbox("_cutter", (x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), plain("_cut", "#101010", .6), r=r, seg=seg)
    return o

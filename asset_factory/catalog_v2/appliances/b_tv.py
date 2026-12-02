"""TVs and soundbar."""
import math
import numpy as np
from mathutils import Matrix
import lib as L
from lib import box, rbox, lathe, join

B = {}


def reg(i):
    def d(f):
        B[i] = f
        return f
    return d


def art_image(name, w=768, h=432, seed=4):
    """Generic abstract 'artwork' for the picture-frame TV (soft layered landscape, own procedural)."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(float)
    u, v = x / w, 1 - y / h
    sky = np.array([.86, .80, .70]) * (1 - v[..., None] * .2) + np.array([.92, .86, .74]) * v[..., None] * .2
    img = sky.copy()
    cols = [np.array(c) for c in ((.74, .62, .50), (.60, .52, .46), (.47, .45, .42), (.33, .35, .36))]
    for k, c in enumerate(cols):
        base = .62 - k * .14
        ph = rng.uniform(0, 6.28, 3)
        ridge = base + .05 * np.sin(u * 6.28 * 1.1 + ph[0]) + .03 * np.sin(u * 6.28 * 2.7 + ph[1]) + .015 * np.sin(u * 6.28 * 7 + ph[2])
        m = np.clip((ridge - v) / .004, 0, 1)[..., None]
        shade = 1 - .12 * np.clip((ridge - v) / .25, 0, 1)[..., None]
        img = img * (1 - m) + (c * shade) * m
    sun = np.exp(-(((u - .7) / .06) ** 2 + ((v - .7) / .1) ** 2))[..., None]
    img = img + sun * np.array([.10, .07, .03])
    grain = rng.normal(0, .012, (h, w, 1))
    img = np.clip(img + grain, 0, 1)
    img = img[::-1]  # Blender image rows start at the bottom
    return L.image_from(name, img ** 2.2)


def LP_fillet(P, radii, n=5):
    return L.LP.fillet_poly(P, radii, n)


def tv_body(g, prim, back, screen_m):
    W, Hp, Dp = g["panel"]
    lift = g.get("lift", 0.0)
    t_front = g.get("t_front", .012)
    edge = g.get("edge", .004)
    chin = g.get("chin", 0.0)
    zc = lift + Hp / 2
    parts = [L.slab("frame", W, Hp, t_front - .001, prim, cx=0, cz=zc, y_back=-Dp + t_front, rc=.004, bev=.0012, seg=2)]
    sh = Hp - 2 * edge - chin
    scr = L.slab("screen", W - 2 * edge, sh, .0015, screen_m, cx=0, cz=lift + edge + chin + sh / 2, y_back=-Dp + .0015, rc=.002, bev=.0004, seg=1)
    if chin:
        # slim bottom bar in a slightly different finish + tiny status LED
        parts.append(L.flat_obj("led_dot", [L.q_disc(0, 0, .0015, 12)], L.front_basis(0, -Dp + .0009, lift + chin / 2), L.led("standby_led", "#ff3b2f", 1.5)))
    # rear bump (electronics + speakers), tapered toward the back
    bw, bh, bz = g.get("bump", (W * .8, Hp * .6, lift + Hp * .36))
    bd = Dp - t_front + .002
    if bd > .004:
        b = rbox("bump", (bw, bh, bd), (0, 0, 0), back, r=min(.012, bd * .45), seg=3, taper=(.93, .9))
        L.xform(b, Matrix.Rotation(-math.pi / 2, 4, "X"))
        L.move(b, (0, -bd / 2 + .0, bz))
        parts.append(b)
    if Dp - t_front > .02:
        # vents on the bump top
        pass
    return parts, scr


@reg("tv-43-feet")
@reg("tv-55-feet")
@reg("tv-75-feet")
@reg("tv-65-oled")
def build_tv(info, meta):
    g = info["geo"]
    W, Hp, Dp = g["panel"]
    prim = L.mat("primary", g["color"], g.get("rough", .38), g.get("metal", .55), slot="primary", coat=g.get("coat", 0.0))
    back = L.painted("back_plastic", g.get("back", "#2a2b2e"), .55)
    stand_m = prim if g.get("stand_primary", True) else L.mat("stand", g["stand_color"], .35, .6)
    scr_m = L.screen_mat()
    parts, scr = tv_body(g, prim, back, scr_m)
    lift = g.get("lift", 0.0)
    st = g["stand"]
    if st["type"] == "feet":
        sp = st["spacing"]
        yb = -Dp + st.get("y_off", Dp / 2)
        for i, sx in enumerate((-1, 1)):
            parts += foot(f"foot{i}", sx * sp / 2, sx, lift, yb, st, stand_m)
    elif st["type"] == "pedestal":
        bw, bd, bt = st["base"]
        yb = .012 - bd / 2 + .03
        base = L.plate("stand_base", L.LP.rrect(bw, bd, st.get("rc", .03), 8), bt, stand_m, z0=0.0, bev=.003, seg=3, loc=(0, yb, 0))
        nw = st["neck_w"]
        neck = box("stand_neck", -nw / 2, nw / 2, .002, .016, bt - .002, lift + Hp * .3, stand_m, r=.005, seg=2)
        # neck leans back a little and meets the back of the panel
        
        parts += [base, neck]
        parts.append(L.plate("stand_pad", L.LP.rrect(bw - .02, bd - .02, st.get("rc", .03) * .8, 8), .002, L.rubber(), z0=-.0005, bev=.0005, seg=1, loc=(0, yb, 0)))
    body = join("tv", parts)
    meta["notes"] = g.get("notes", "")
    return [body, scr]


def foot(name, x, sx, lift, yb, st, m):
    """Feet near the panel ends. style 'blade' (side-profile trapezoid), 'arc' (front-view crescent),
    'vee' (two slanted legs forming a V seen from the side, Samsung-like slim feet)."""
    style = st.get("style", "blade")
    d = st["depth"]
    th = st.get("thick", .02)
    out = []
    if style == "blade":
        prof = [(yb - d / 2, 0), (yb + d / 2, 0), (yb + d / 2 - .004, .006), (yb + .015, lift + .04), (yb - .012, lift + .04), (yb - d / 2 + .004, .006)]
        prof = LP_fillet(prof, [.003, .003, .03, .004, .004, .03])
        out.append(L.profile_x(name, prof, x - th / 2, x + th / 2, m, bev=.0025, seg=2))
    elif style == "vee":
        # slim leg rising from a toe at front and a toe at back to one point under the panel (side view /\ ), slightly splayed outward
        w = st.get("width", .05)
        prof = [(yb - d / 2, 0), (yb - d / 2 + .02, 0), (yb, lift - .012), (yb + d / 2 - .02, 0), (yb + d / 2, 0), (yb + .01, lift + .045), (yb - .01, lift + .045)]
        prof = LP_fillet(prof, [.004, .004, .02, .004, .004, .006, .006])
        o = L.profile_x(name, prof, x - w / 2, x + w / 2, m, bev=.002, seg=2)
        out.append(o)
    elif style == "arc":
        # crescent seen from the side: a curved blade touching the floor at the front and back toes,
        # rising in an arch to the panel's bottom edge
        w = st.get("width", .05)
        hgt = lift + .045
        n = 16
        outer, inner = [], []
        for i in range(n + 1):
            t = i / n
            a = math.pi * t
            outer.append((yb - d / 2 * math.cos(a), hgt * math.sin(a) ** .8))
            inner.append((yb - (d / 2 - .03) * math.cos(a), max(0.0, (hgt - .028) * math.sin(a) ** .8 - .006)))
        prof = outer + inner[::-1]
        out.append(L.profile_x(name, prof, x - w / 2, x + w / 2, m, bev=.003, seg=2))
    return out


@reg("tv-frame-55")
def build_tv_frame(info, meta):
    """Picture-frame TV: flush wall mount, magnetic square-profile bezel, matte screen in art mode."""
    g = info["geo"]
    W, Hp, Dp = g["panel"]
    bez = g["bezel"]
    prim = L.mat("primary", g["color"], .55, 0.0, slot="primary")
    back = L.painted("back_plastic", "#2b2c2f", .55)
    t = g["bezel_t"]
    parts = []
    # body (thin, uniform) behind the bezel
    parts.append(box("body", -W / 2 + .004, W / 2 - .004, -Dp + t * .5, 0, .004, Hp - .004, back, r=.004, seg=2))
    # bezel: four mitred bars
    zc = Hp / 2
    for nm, (x0, x1, z0, z1) in {"top": (-W / 2, W / 2, Hp - bez, Hp), "bot": (-W / 2, W / 2, 0, bez), "l": (-W / 2, -W / 2 + bez, bez, Hp - bez),
                                   "r": (W / 2 - bez, W / 2, bez, Hp - bez)}.items():
        parts.append(box("bezel_" + nm, x0, x1, -Dp, -Dp + t, z0, z1, prim, r=.0015, seg=2, grain=0 if nm in ("top", "bot") else 2))
    # thin black inner lip + art screen (matte, not emissive)
    art = art_image("art")
    import bpy
    sm = bpy.data.materials.new("screen")
    sm.use_nodes = True
    sm["slot"] = "screen"
    nt = sm.node_tree
    bs = nt.nodes["Principled BSDF"]
    ti = nt.nodes.new("ShaderNodeTexImage")
    ti.image = art
    nt.links.new(ti.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = .62
    sw, sh = W - 2 * bez, Hp - 2 * bez
    scr = L.slab("screen", sw, sh, .0015, sm, cx=0, cz=zc, y_back=-Dp + t * .4, rc=0, bev=.0003, seg=1)
    # UVs 0..1 across the screen (front face)
    me = scr.data
    uv = me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")
    vi = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", vi)
    P = L.LB.verts_np(scr)[vi]
    U = (P[:, 0] + sw / 2) / sw
    V = (P[:, 2] - (zc - sh / 2)) / sh
    uv.data.foreach_set("uv", np.stack([U, V], 1).reshape(-1))
    # passe-partout (digital mat) is part of the art image area: draw a light border ring in front of the art edges
    mat_m = L.mat("passepartout", "#efede8", .7)
    mw = .06
    pp = []
    for nm, (x0, x1, z0, z1) in {"t": (-sw / 2, sw / 2, zc + sh / 2 - mw, zc + sh / 2), "b": (-sw / 2, sw / 2, zc - sh / 2, zc - sh / 2 + mw),
                                   "l": (-sw / 2, -sw / 2 + mw * 1.2, zc - sh / 2 + mw, zc + sh / 2 - mw), "r": (sw / 2 - mw * 1.2, sw / 2, zc - sh / 2 + mw, zc + sh / 2 - mw)}.items():
        pp.append(L.q_rect(x0, z0, x1, z1))
    ppo = L.flat_obj("pp", pp, (L.Vector((0, -Dp + t * .4 - .0016, 0)), L.Vector((1, 0, 0)), L.Vector((0, 0, 1))), mat_m)
    scr = join("screen", [scr, ppo])
    body = join("tv", parts)
    meta["notes"] = g.get("notes", "")
    return [body, scr]


@reg("soundbar")
def build_soundbar(info, meta):
    g = info["geo"]
    W, D, H = g["size"]
    prim = L.painted("primary", g["color"], .5, slot="primary")
    grille = L.perforated("grille", "#2c2d30", .45, .7, pitch=12, hole=.3, tile=.03)
    top_m = L.mat("top_gloss", "#151618", .25, coat=.5)
    btn = L.mat("buttons", "#5d5f63", .35, .3)
    r = min(H, D) * .32
    # cross-section: rounded rectangle in (y, z); front grille wraps the front face
    prof = L.LP.fillet_poly([(-D, 0), (0, 0), (0, H), (-D, H)], [r, r * .6, r * .6, r], 6)
    parts = [L.profile_x("body", [(y, z) for y, z in prof], -W / 2 + .012, W / 2 - .012, prim, bev=.0, seg=1)]
    # end caps
    for sx in (-1, 1):
        cap = L.profile_x(f"cap{sx}", [(y, z) for y, z in prof], -.006, .006, prim, bev=.004, seg=3)
        L.move(cap, (sx * (W / 2 - .006), 0, 0))
        parts.append(cap)
    # front grille panel (slightly proud, curved corners approximated by a slab)
    gr = L.slab("grille", W - .03, H - r * 1.1, .002, grille, cx=0, cz=H / 2 - r * .05, y_back=-D + .0012, rc=.003, bev=.0008, seg=1, grain=0)
    parts.append(gr)
    # top: glossy insert + 4 buttons
    parts.append(L.plate("top_insert", L.LP.rrect(W * .5, D * .5, .01, 6), .0012, top_m, z0=H - .0006, bev=.0004, seg=1, loc=(0, -D / 2, 0)))
    for i in range(4):
        parts.append(lathe(f"btn{i}", [(0, 0), (.006, 0), (.006, .0012), (0, .0016)], btn, (-.03 + i * .02, -D * .5, H + .0006), 20))
    # small LED status display visible through the grille (right)
    parts.append(L.flat_obj("disp", L.q_text("HDMI", 0, 0, .009) if False else L.q_text("88", 0, 0, .008), L.front_basis(W / 2 - .09, -D - .001, H / 2 - .004),
                            L.led("display", "#f6f7f8", 1.2)))
    # rubber feet
    for sx in (-1, 1):
        parts.append(box(f"foot{sx}", sx * W * .38 - .03, sx * W * .38 + .03, -D * .8, -D * .2, -.003, .001, L.rubber(), r=.001, seg=1))
    meta["notes"] = g.get("notes", "")
    return [join("soundbar", parts)]

"""Shared Blender helpers: palette, toon materials, mesh builders, armatures, cut-aware keyframing."""
import bisect, math, os
import bpy, bmesh
from mathutils import Vector, Matrix, Euler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = math.radians

PAL = dict(bit="#3CC8F0", cursor="#FF8A3D", sunny="#FFD23F", pink="#FF6FA5", leaf="#5BD18B",
           grape="#9B7BFF", ink="#1F2340", cream="#FFF8EC", floor="#F3E3C3", skin="#C68B59",
           hair="#2B1E16", space="#1E2A5A", earth="#4AA8FF", potato="#C9925A", spot="#A8743F",
           white="#FFFFFF", orange="#FF8A3D", hill="#7BD88F", drop="#BDEBFF")

M = {}
FONT = None


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def col(h, a=1.0):
    h = h.lstrip("#")
    return tuple(lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (a,)


def coll():
    return bpy.context.scene.collection


# ---------------------------------------------------------------- node building
class NB:
    """Tiny node-graph builder: numbers become default values, sockets become links."""

    def __init__(self, nt):
        self.nt, self.N, self.L = nt, nt.nodes, nt.links

    def new(self, kind, **props):
        n = self.N.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def feed(self, sock, v):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v
        else:
            self.L.new(v, sock)

    def math(self, op, a, b=None, clamp=False):
        n = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        n = self.new("ShaderNodeVectorMath", operation=op)
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        if scale is not None:
            self.feed(n.inputs["Scale"], scale)
        return n.outputs[0]

    def value(self, v):
        n = self.new("ShaderNodeValue")
        n.outputs[0].default_value = v
        return n.outputs[0]


def _mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, NB(m.node_tree)


def toon_core(b, base):
    """Two-band cel shade of `base` (socket or colour tuple); returns the shaded colour socket."""
    dif = b.new("ShaderNodeBsdfDiffuse")
    s2r = b.new("ShaderNodeShaderToRGB")
    ramp = b.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "CONSTANT"
    cr.elements[0].position, cr.elements[0].color = 0.0, (0.64, 0.62, 0.80, 1)
    cr.elements[1].position, cr.elements[1].color = 0.12, (1, 1, 1, 1)
    b.L.new(dif.outputs[0], s2r.inputs[0])
    b.L.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    return b.vmath("MULTIPLY", ramp.outputs["Color"], base)


def emit_out(b, color):
    em = b.new("ShaderNodeEmission")
    b.feed(em.inputs["Color"], color)
    b.L.new(em.outputs[0], b.new("ShaderNodeOutputMaterial").inputs["Surface"])


def toon(name, hexc):
    m, b = _mat(name)
    rgb = b.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = col(hexc)
    emit_out(b, toon_core(b, rgb.outputs[0]))
    return m, rgb.outputs[0]


def toon_earth(name):
    m, b = _mat(name)
    noise = b.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.4
    r2 = b.new("ShaderNodeValToRGB")
    r2.color_ramp.interpolation = "CONSTANT"
    r2.color_ramp.elements[0].color = col(PAL["earth"])
    r2.color_ramp.elements[1].position, r2.color_ramp.elements[1].color = 0.52, col(PAL["leaf"])
    b.L.new(noise.outputs["Fac"], r2.inputs["Fac"])
    emit_out(b, toon_core(b, r2.outputs["Color"]))
    return m


def flat(name, hexc, strength=1.0):
    m, b = _mat(name)
    em = b.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = col(hexc)
    em.inputs["Strength"].default_value = strength
    b.L.new(em.outputs[0], b.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return m


def blended(m):
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(m, attr, val)
            return
        except Exception:
            pass


def glow_mat(name, hexc):
    m, b = _mat(name)
    lw = b.new("ShaderNodeLayerWeight")
    k = b.value(0.35)
    a = b.math("MULTIPLY", b.math("POWER", b.math("SUBTRACT", 1.0, lw.outputs["Facing"]), 2.5), k, clamp=True)
    mix = b.new("ShaderNodeMixShader")
    em = b.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = col(hexc)
    b.L.new(a, mix.inputs[0])
    b.L.new(b.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    b.L.new(em.outputs[0], mix.inputs[2])
    b.L.new(mix.outputs[0], b.new("ShaderNodeOutputMaterial").inputs["Surface"])
    m.use_backface_culling = True
    blended(m)
    return m, k


def init(fps=24, res=(1080, 1920)):
    """Fresh scene with the shared materials."""
    global FONT
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    fp = "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf"
    FONT = bpy.data.fonts.load(fp) if os.path.exists(fp) else None
    M.clear()
    for key in ("sunny", "pink", "leaf", "grape", "floor", "potato", "spot", "orange", "hill", "white", "hair", "drop"):
        M[key], _ = toon(f"toon_{key}", PAL[key])
    M["earth"] = toon_earth("toon_earth")
    for key in ("ink", "white", "pink", "sunny", "orange"):
        M[f"{key}_f"] = flat(f"flat_{key}", PAL[key])
    M["star"] = flat("flat_star", PAL["white"], 1.4)
    M["outline"] = flat("outline_ink", PAL["ink"])
    M["outline"].use_backface_culling = True
    r = scn.render
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            r.engine = eng
            break
        except TypeError:
            pass
    r.resolution_x, r.resolution_y = res
    r.fps = fps
    scn.view_settings.view_transform = "Standard"
    scn.view_settings.look = "None"
    try:
        scn.eevee.taa_render_samples = 16
    except Exception:
        pass
    r.image_settings.file_format = "PNG"
    return scn


def world(bg_hex):
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    b = NB(nt)
    amb = b.new("ShaderNodeBackground"); amb.inputs["Color"].default_value = (0.03, 0.03, 0.04, 1)
    bg = b.new("ShaderNodeBackground"); bg.inputs["Color"].default_value = col(bg_hex)
    mix = b.new("ShaderNodeMixShader")
    b.L.new(b.new("ShaderNodeLightPath").outputs["Is Camera Ray"], mix.inputs[0])
    b.L.new(amb.outputs[0], mix.inputs[1])
    b.L.new(bg.outputs[0], mix.inputs[2])
    b.L.new(mix.outputs[0], b.new("ShaderNodeOutputWorld").inputs["Surface"])
    sun_data = bpy.data.lights.new("Sun", "SUN")
    sun_data.energy, sun_data.angle = 3.5, math.radians(2)
    mk("Sun", sun_data, rot=(R(52), 0, R(-38)))
    return bg.inputs["Color"]


# ---------------------------------------------------------------- meshes
def _finish(bm, name, smooth=True):
    for f in bm.faces:
        f.smooth = smooth
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def m_sphere(name, r, seg=40, offset=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(8, seg // 2), radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(r), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(offset), verts=bm.verts)
    return _finish(bm, name)


def m_box(name, d, offset=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(d), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(offset), verts=bm.verts)
    return _finish(bm, name, smooth=False)


def m_cone(name, r1, r2, depth, seg=32, offset=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=depth)
    bmesh.ops.translate(bm, vec=Vector(offset), verts=bm.verts)
    return _finish(bm, name)


def m_lathe(name, profile, seg=64, depth_scale=1.0):
    """Revolve a (radius, z) profile running from the top pole to the bottom pole."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r < 1e-4:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(a), r * math.sin(a) * depth_scale, z))
                          for a in (2 * math.pi * i / seg for i in range(seg))])
    for ra, rb in zip(rings, rings[1:]):
        if len(ra) == 1:
            for i in range(seg):
                bm.faces.new((ra[0], rb[(i + 1) % seg], rb[i]))
        elif len(rb) == 1:
            for i in range(seg):
                bm.faces.new((ra[i], ra[(i + 1) % seg], rb[0]))
        else:
            for i in range(seg):
                bm.faces.new((ra[i], ra[(i + 1) % seg], rb[(i + 1) % seg], rb[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _finish(bm, name)


def m_tube(name, pts, r, seg=14, cap=4):
    """Tube along points with rounded ends. Returns (mesh, per-vertex t along the length)."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    lens = [0.0]
    for a, b_ in zip(pts, pts[1:]):
        lens.append(lens[-1] + (b_ - a).length)
    total = lens[-1]
    bm = bmesh.new()
    ts, rings = [], []
    prevN = None

    def frame(i):
        nonlocal prevN
        T = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        Nn = (T.cross(Vector((0, 1, 0))) if prevN is None else prevN - T * prevN.dot(T))
        if Nn.length < 1e-6:
            Nn = T.cross(Vector((1, 0, 0)))
        Nn.normalize()
        prevN = Nn
        return T, Nn, T.cross(Nn)

    def ring(c, Nn, Bn, rr, t):
        vs = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            vs.append(bm.verts.new(c + (Nn * math.cos(a) + Bn * math.sin(a)) * rr))
            ts.append(t)
        rings.append(vs)

    T0, N0, B0 = frame(0)
    tip0 = bm.verts.new(pts[0] - T0 * r); ts.append(0.0)
    for j in range(cap, 0, -1):
        a = (math.pi / 2) * j / (cap + 1)
        ring(pts[0] - T0 * r * math.sin(a), N0, B0, r * math.cos(a), 0.0)
    for i in range(n):
        T, Nn, Bn = frame(i)
        ring(pts[i], Nn, Bn, r, lens[i] / total)
    T1, N1, B1 = T, Nn, Bn
    for j in range(1, cap + 1):
        a = (math.pi / 2) * j / (cap + 1)
        ring(pts[-1] + T1 * r * math.sin(a), N1, B1, r * math.cos(a), 1.0)
    tip1 = bm.verts.new(pts[-1] + T1 * r); ts.append(1.0)
    for k in range(seg):
        bm.faces.new((tip0, rings[0][(k + 1) % seg], rings[0][k]))
        bm.faces.new((tip1, rings[-1][k], rings[-1][(k + 1) % seg]))
    for ra, rb in zip(rings, rings[1:]):
        for k in range(seg):
            bm.faces.new((ra[k], ra[(k + 1) % seg], rb[(k + 1) % seg], rb[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.index_update()
    order = [v.index for v in bm.verts]
    me = _finish(bm, name)
    return me, ts


def m_stars(name, n=320, seed=7):
    import random
    rnd = random.Random(seed)
    bm = bmesh.new()
    for _ in range(n):
        x, z = rnd.uniform(-30, 30), rnd.uniform(-40, 50)
        s = rnd.choice((0.06, 0.08, 0.1, 0.14))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=s, matrix=Matrix.Translation((x, 46, z)))
    return _finish(bm, name, smooth=False)


def qbez(p0, p1, p2, n=20):
    p0, p1, p2 = Vector(p0), Vector(p1), Vector(p2)
    return [(1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2 for t in (i / (n - 1) for i in range(n))]


# ---------------------------------------------------------------- objects
def mk(name, data, mat=None, loc=(0, 0, 0), rot=(0, 0, 0), parent=None, outline=0.0, bevel=0.0,
       shadow=True, arm=None, group=None):
    o = bpy.data.objects.new(name, data)
    coll().objects.link(o)
    o.location, o.rotation_euler = loc, rot
    if parent:
        o.parent = parent
    if data is not None and mat is not None:
        data.materials.append(mat)
    if arm is not None:
        a = o.modifiers.new("Armature", "ARMATURE")
        a.object = arm
        if group:
            vg = o.vertex_groups.new(name=group)
            vg.add(list(range(len(data.vertices))), 1.0, "REPLACE")
    if bevel:
        b = o.modifiers.new("Bevel", "BEVEL")
        b.width, b.segments, b.limit_method = bevel, 4, "NONE"
    if outline and data is not None:
        data.materials.append(M["outline"])
        s = o.modifiers.new("Outline", "SOLIDIFY")
        s.thickness, s.offset = outline, 1.0
        s.use_flip_normals, s.use_rim = True, False
        s.material_offset = 1
    if not shadow:
        try:
            o.visible_shadow = False
        except Exception:
            pass
    return o


def empty(name, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    return mk(name, None, loc=loc, parent=parent, rot=rot)


def text(name, body, size, mat, parent=None, loc=(0, 0, 0), rot=(R(90), 0, 0), extrude=0.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body, cu.size, cu.extrude = body, size, extrude
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    if FONT:
        cu.font = FONT
    o = mk(name, cu, None, loc=loc, rot=rot, parent=parent, shadow=False)
    cu.materials.append(mat)
    return o


def curve_poly(name, pts, depth, mat, parent=None):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", depth, 3
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (*c, 1)
    o = mk(name, cu, None, parent=parent)
    cu.materials.append(mat)
    return o


def descendants(o):
    out = [o]
    for c in o.children:
        out += descendants(c)
    return out


def armature(name, parent, bones):
    """bones: [(name, head, tail, parent_name or None)] in the armature's own space."""
    ad = bpy.data.armatures.new(name)
    ad.display_type = "STICK"
    ao = mk(name, ad, parent=parent)
    ao.show_in_front = True
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    vl.objects.active = ao
    ao.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for n, h, t, p in bones:
        eb = ad.edit_bones.new(n)
        eb.head, eb.tail = h, t
        if p:
            eb.parent = ad.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    return ao


def ik(ao, bone, target, chain=2, stretch=0.0):
    c = ao.pose.bones[bone].constraints.new("IK")
    c.target, c.chain_count = target, chain
    c.use_stretch = stretch > 0
    pb = ao.pose.bones[bone]
    for _ in range(chain):
        pb.ik_stretch = stretch
        pb = pb.parent
        if pb is None:
            break
    return c


def weight_tube(o, ts, upper, lower, lo=0.38, hi=0.62):
    vu, vl_ = o.vertex_groups.new(name=upper), o.vertex_groups.new(name=lower)
    for i, t in enumerate(ts):
        w = min(1.0, max(0.0, (t - lo) / (hi - lo)))
        w = w * w * (3 - 2 * w)
        vl_.add([i], w, "REPLACE")
        vu.add([i], 1 - w, "REPLACE")


# ---------------------------------------------------------------- keyframes
class Anim:
    """Collects keys, then writes them. A key whose next key lies in a later shot becomes CONSTANT,
    so every cut is hard and nothing eases across it."""

    def __init__(self, cuts=()):
        self.tracks = {}
        self.cuts = list(cuts)

    def shot_index(self, f):
        return bisect.bisect_right(self.cuts, f) - 1

    def key(self, owner, path, f, v, interp="BEZIER"):
        k = (owner.as_pointer(), path)
        self.tracks.setdefault(k, [owner, path, {}])[2][int(f)] = (v, interp)

    def show(self, o, f, on):
        for d in descendants(o):
            self.key(d, "hide_render", f, not on)
            self.key(d, "hide_viewport", f, not on)

    def write(self):
        n = 0
        for owner, path, keys in self.tracks.values():
            frames = sorted(keys)
            want = {}
            for i, f in enumerate(frames):
                v, interp = keys[f]
                if i + 1 < len(frames) and self.shot_index(frames[i + 1]) != self.shot_index(f):
                    interp = "CONSTANT"
                want[f] = interp
                setattr(owner, path, v)
                owner.keyframe_insert(path, frame=f)
                n += 1
            full = owner.path_from_id(path)
            for fc in fcurves_of(owner.id_data):
                if fc.data_path == full:
                    for kp in fc.keyframe_points:
                        kp.interpolation = want.get(int(round(kp.co.x)), "BEZIER")
        return n


def fcurves_of(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    try:
        from bpy_extras.anim_utils import action_get_channelbag_for_slot
        cb = action_get_channelbag_for_slot(ad.action, ad.action_slot)
        return list(cb.fcurves) if cb else []
    except ImportError:
        return list(ad.action.fcurves)

"""Character asset package: Bit and the kid.

Faces work like Ninjago's printed faces: a 2D face is mapped onto the 3D head, in four layers
(base, eyes, brows, mouth). Each layer picks one drawn cell from its atlas, and eyes and brows can
also slide (glances, brow raises). Shots ask for named expressions; blinks and lip sync are derived
from the expression timeline, so a character's face behaves the same in every shot.

Bodies are rigged with armatures; arms (and the kid's legs) are 2-bone IK chains reaching for
named hand targets.
"""
import json, math, os, random
import bpy, bmesh
from mathutils import Vector, Euler
import lib
from lib import M, PAL, R, col, mk, empty, NB

FACES_DIR = os.path.join(lib.ROOT, "assets", "faces")
FACES = json.load(open(os.path.join(FACES_DIR, "faces.json")))
GRID = 4
LAYERS = ("base", "eyes", "brows", "mouth")


# ---------------------------------------------------------------- face projection + shader
def face_uv(me, size, cx=0.0, cz=0.0, front_bias=0.15):
    """Planar UV from the front (looking down +Y) plus a 'front' mask so the face prints only once."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    uv = bm.loops.layers.uv.new("FaceUV")
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv].uv = ((co.x - cx) / size + 0.5, (co.z - cz) / size + 0.5)
    front = [min(1.0, max(0.0, (-v.normal.y - front_bias) * 4)) for v in bm.verts]
    bm.to_mesh(me)
    bm.free()
    a = me.attributes.new("front", "FLOAT", "POINT")
    a.data.foreach_set("value", front)


def face_material(name, base_hex, char):
    """Toon body colour with the four face layers composited on top, unshaded like print."""
    m, b = lib._mat(name)
    rgb = b.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = col(base_hex)
    color = lib.toon_core(b, rgb.outputs[0])
    uvn = b.new("ShaderNodeUVMap", uv_map="FaceUV")
    sep = b.new("ShaderNodeSeparateXYZ")
    b.L.new(uvn.outputs["UV"], sep.inputs[0])
    frontn = b.new("ShaderNodeAttribute", attribute_name="front")
    ctl = {"rgb": rgb.outputs[0]}
    for layer in LAYERS:
        idx, du, dv = b.value(0), b.value(0), b.value(0)
        u = b.math("SUBTRACT", sep.outputs[0], du)
        v = b.math("SUBTRACT", sep.outputs[1], dv)
        ccol = b.math("FLOORED_MODULO", idx, GRID)
        crow = b.math("FLOOR", b.math("DIVIDE", idx, GRID))
        U = b.math("DIVIDE", b.math("ADD", u, ccol), GRID)
        V = b.math("DIVIDE", b.math("ADD", v, b.math("SUBTRACT", GRID - 1, crow)), GRID)
        cxyz = b.new("ShaderNodeCombineXYZ")
        b.L.new(U, cxyz.inputs[0]); b.L.new(V, cxyz.inputs[1])
        tex = b.new("ShaderNodeTexImage", extension="CLIP", interpolation="Linear")
        tex.image = bpy.data.images.load(os.path.join(FACES_DIR, f"{char}_{layer}.png"), check_existing=True)
        b.L.new(cxyz.outputs[0], tex.inputs["Vector"])
        inside = b.math("MULTIPLY",
                        b.math("MULTIPLY", b.math("GREATER_THAN", u, 0.0), b.math("LESS_THAN", u, 1.0)),
                        b.math("MULTIPLY", b.math("GREATER_THAN", v, 0.0), b.math("LESS_THAN", v, 1.0)))
        a = b.math("MULTIPLY", b.math("MULTIPLY", inside, frontn.outputs["Fac"]), tex.outputs["Alpha"])
        color = b.vmath("ADD", color, b.vmath("SCALE", b.vmath("SUBTRACT", tex.outputs["Color"], color), scale=a))
        ctl[layer], ctl[layer + "_du"], ctl[layer + "_dv"] = idx, du, dv
    lib.emit_out(b, color)
    return m, ctl


# ---------------------------------------------------------------- expression library
# mouth families: [rest, closed while talking, small, medium, large]
BIT_MOUTHS = {
    "happy": ["smile", "pressed", "open_s", "open_m", "open_l"],
    "excited": ["open_m", "pressed", "open_s", "open_m", "open_l"],
    "panic": ["o_s", "o_s", "o_s", "o_l", "o_l"],
    "wail": ["wail", "o_s", "o_l", "wail", "wail"],
    "thinking": ["wavy", "pressed", "open_s", "open_m", "open_m"],
    "smug": ["grin", "grin", "grin_open", "grin_open", "grin_open"],
    "frozen": ["flat"] * 5,
    "worried": ["frown", "pressed", "open_s", "o_s", "o_l"],
}
BIT_EXPR = {
    "happy": dict(eyes="happy", brows="none", mouth="happy"),
    "excited": dict(eyes="excited", brows="soft", mouth="excited"),
    "panic": dict(eyes="panic", brows="raised", mouth="panic", props=("sweat",)),
    "wail": dict(eyes="squeeze", brows="worried", mouth="wail", props=("sweat",)),
    "thinking": dict(eyes="look_up", brows="one_up", mouth="thinking", props=("bubbles",)),
    "smug": dict(eyes="wink", brows="skeptic", mouth="smug", props=("sparkle",)),
    "frozen": dict(eyes="frozen", brows="none", mouth="frozen"),
    "wonder": dict(eyes="wonder", brows="soft", mouth="happy"),
    "worried": dict(eyes="happy", brows="worried", mouth="worried"),
    "sleepy": dict(eyes="half", brows="none", mouth="happy"),
}
KID_MOUTHS = {
    "happy": ["smile", "pressed", "open_s", "open_m", "open_l"],
    "ask": ["o", "pressed", "open_s", "o", "open_l"],
    "shout": ["shout", "pressed", "open_m", "open_l", "shout"],
}
KID_EXPR = {
    "neutral": dict(eyes="normal", brows="neutral", mouth="happy"),
    "curious": dict(eyes="normal", brows="curious", mouth="ask"),
    "shout": dict(eyes="squint", brows="angry", mouth="shout"),
    "happy": dict(eyes="happy", brows="neutral", mouth="happy"),
    "surprised": dict(eyes="wide", brows="neutral", mouth="ask"),
    "worried": dict(eyes="wide", brows="worried", mouth="ask"),
}
BLINKABLE = {"happy", "look_up", "wonder", "half", "normal", "wide"}


class Character:
    """Shared face/IK behaviour. Subclasses build geometry and fill self.face, self.hand, HANDS."""
    EXPR, MOUTHS, CHAR = {}, {}, ""
    HANDS = {}

    def __init__(self, A):
        self.A = A
        self.changes = [(0, self.default_expr)]
        self.talks, self.looks = [], []
        self.props = {}
        self.cells = FACES[self.CHAR]["layers"]

    # --- placement and posing
    def place(self, f, loc, rz=0.0):
        self.A.key(self.root, "location", f, Vector(loc))
        self.A.key(self.root, "rotation_euler", f, Euler((0, 0, R(rz))))

    def hands(self, f, left=None, right=None, interp="BEZIER"):
        for side, name, sx in (("L", left, -1), ("R", right, 1)):
            if name is None:
                continue
            x, y, z = self.HANDS[name]
            self.A.key(self.hand[side], "location", f, Vector((x * sx, y, z)), interp)

    def expr(self, f, name):
        self.changes.append((int(f), name))

    def look(self, f, dx=0.0, dy=0.0, brow=0.0, interp="BEZIER"):
        """Slide the printed eyes (and brows) in face-UV units: ~0.03 is a glance."""
        self.A.key(self.face["eyes_du"], "default_value", f, -dx, interp)
        self.A.key(self.face["eyes_dv"], "default_value", f, -dy, interp)
        self.A.key(self.face["brows_du"], "default_value", f, -dx, interp)
        self.A.key(self.face["brows_dv"], "default_value", f, -(dy + brow), interp)

    def talk(self, line):
        self.talks.append(line)

    # --- resolve the expression timeline into face keys
    def finalize(self, total, visible, blinks=True):
        """visible(f) -> bool. Writes eyes/brows/mouth cell keys, auto blinks, lip sync and props."""
        rnd = random.Random(hash(self.CHAR) & 0xFFFF)
        ch = sorted(self.changes, key=lambda c: c[0])
        expr_at = [None] * total
        j = 0
        for f in range(total):
            while j + 1 < len(ch) and ch[j + 1][0] <= f:
                j += 1
            expr_at[f] = ch[j][1]
        E = lambda f: self.EXPR[expr_at[f]]
        eyes = [E(f)["eyes"] for f in range(total)]
        brows = [E(f)["brows"] for f in range(total)]
        fam = lambda f: self.MOUTHS[E(f)["mouth"]]
        mouth = [fam(f)[0] for f in range(total)]
        # blinks: every 2-4 s while the eyes are open and the expression holds
        f = rnd.randint(20, 60) if blinks else total
        while f < total - 4:
            if all(eyes[f + d] in BLINKABLE and expr_at[f + d] == expr_at[f] for d in range(4)):
                for d in range(3):
                    eyes[f + d] = "blink"
                f += rnd.randint(55, 95)
            else:
                f += 6
        # lip sync from the voice envelope, through the active expression's mouth family
        for line in self.talks:
            for i, v in enumerate(line["env"]):
                g = line["start"] + i
                if g >= total:
                    break
                k = 1 if v == 0 else 2 if v < 0.4 else 3 if v < 0.72 else 4
                mouth[g] = fam(g)[k]
        for layer, seq in (("eyes", eyes), ("brows", brows), ("mouth", mouth)):
            last = None
            for g, name in enumerate(seq):
                idx = self.cells[layer][name]
                if idx != last or g in self.A.cuts:
                    self.A.key(self.face[layer], "default_value", g, float(idx), "CONSTANT")
                    last = idx
        # expression props (sweat drop, sparkle, thought bubbles)
        frames = sorted({0, *self.A.cuts, *[c[0] for c in ch if c[0] < total]})
        for g in frames:
            want = set(E(g).get("props", ())) if visible(g) else set()
            for name, obj in self.props.items():
                self.A.show(obj, g, name in want)


# ---------------------------------------------------------------- Bit
S_BIT = 0.00625                     # metres per sheet unit (sheet body 160 wide -> 1.0 m)


def sheet_bit(x, y):
    return ((x - 100) * S_BIT, 0.06 + (210 - y) * S_BIT)


def cubic(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n):
        t = i / (n - 1)
        out.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
                         for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


class Bit(Character):
    CHAR, EXPR, MOUTHS = "bit", BIT_EXPR, BIT_MOUTHS
    default_expr = "happy"
    HANDS = {
        "rest": (0.57, 0.0, 0.24), "up": (0.78, -0.05, 1.02), "wave_a": (0.66, -0.15, 0.98),
        "wave_b": (0.86, -0.05, 0.82), "chin": (0.2, -0.46, 0.36), "hip": (0.47, 0.12, 0.3),
        "present": (0.8, -0.3, 0.6), "point": (1.0, -0.25, 0.62), "shrug": (0.76, -0.12, 0.62),
        "flail_a": (0.85, -0.05, 1.0), "flail_b": (0.7, -0.2, 0.84), "cheer": (0.62, -0.12, 1.08),
        "wag": (0.55, -0.28, 0.98),
    }

    def __init__(self, A):
        super().__init__(A)
        self.root = empty("Bit")
        r = self.rig = empty("Bit_rig", parent=self.root)
        # body: revolved from the character sheet's outline
        prof = cubic((100, 44), (152, 44), (178, 88), (180, 134)) + cubic((180, 134), (182, 184), (146, 210), (100, 210))[1:]
        prof = [sheet_bit(x, y) for x, y in prof]
        body_me = lib.m_lathe("bit_body", prof, seg=64, depth_scale=0.88)
        face_uv(body_me, 140 * S_BIT, 0.0, sheet_bit(100, 130)[1])
        self.mat, self.face = face_material("bit_face", PAL["bit"], "bit")
        self.body = mk("Bit_body", body_me, self.mat, parent=r, outline=0.022)
        glow, self.glow_k = lib.glow_mat("bit_glow", PAL["bit"])
        halo = mk("Bit_halo", lib.m_sphere("bit_halo", (0.75, 0.66, 0.78), 40), glow, loc=(0, 0, 0.6), parent=r, shadow=False)
        bm = bmesh.new(); bm.from_mesh(halo.data); bmesh.ops.reverse_faces(bm, faces=bm.faces); bm.to_mesh(halo.data); bm.free()
        foot_m, _ = lib.toon("bit_feet", PAL["bit"])
        for sx in (-1, 1):
            mk(f"Bit_foot{sx}", lib.m_sphere("bit_foot", (0.105, 0.12, 0.056)), foot_m, loc=(0.15 * sx, -0.04, 0.05), parent=r, outline=0.014)
        mk("Bit_antenna", lib.m_cone("bit_ant", 0.016, 0.016, 0.16), M["ink_f"], loc=(0, 0, 1.15), parent=r)
        self.cursor_m, self.cursor_rgb = lib.toon("bit_cursor", PAL["cursor"])
        mk("Bit_cursor", lib.m_box("bit_cursor", (0.085, 0.06, 0.135)), self.cursor_m, loc=(0, 0, 1.29), parent=r, outline=0.012, bevel=0.018)
        # rig: noodle arms as 2-bone IK chains with a little rubber-hose stretch
        shoulder, ctrl, hand = (0.43, 0.0, 0.49), (0.66, 0.0, 0.45), (0.57, 0.0, 0.24)
        bones, self.hand = [], {}
        for side, sx in (("L", -1), ("R", 1)):
            S, C, H = [(x * sx, y, z) for x, y, z in (shoulder, ctrl, hand)]
            mid = lib.qbez(S, C, H, 3)[1]
            bones += [(f"arm{side}_up", S, tuple(mid), None), (f"arm{side}_lo", tuple(mid), H, f"arm{side}_up")]
        self.arm = lib.armature("Bit_armature", r, bones)
        arm_m, self.arm_rgb = lib.toon("bit_arms", PAL["bit"])
        for side, sx in (("L", -1), ("R", 1)):
            S, C, H = [(x * sx, y, z) for x, y, z in (shoulder, ctrl, hand)]
            me, ts = lib.m_tube(f"bit_arm{side}", lib.qbez(S, C, H, 18), 0.032)
            o = mk(f"Bit_arm{side}", me, arm_m, parent=self.arm, arm=self.arm, outline=0.016)
            lib.weight_tube(o, ts, f"arm{side}_up", f"arm{side}_lo")
            mk(f"Bit_hand{side}", lib.m_sphere("bit_hand", (0.05, 0.05, 0.05), 20, H), arm_m, parent=self.arm,
               arm=self.arm, group=f"arm{side}_lo", outline=0.016)
            t = empty(f"Bit_handIK{side}", loc=H, parent=r)
            lib.ik(self.arm, f"arm{side}_lo", t, stretch=0.4)
            self.hand[side] = t
        # expression props
        drop = mk("Bit_sweat", lib.m_sphere("sweat", (0.045, 0.02, 0.06), 20), M["drop"], loc=(0.36, -0.36, 0.98), parent=r, outline=0.01, shadow=False)
        mk("Bit_sweat_tip", lib.m_cone("sweat_tip", 0.043, 0.0, 0.06, 20, (0, 0, 0.04)), M["drop"], parent=drop, outline=0.01, shadow=False)
        star = bpy.data.meshes.new("sparkle")
        pts = []
        for i in range(8):
            a = math.pi / 2 * i / 2
            rr = 0.09 if i % 2 == 0 else 0.03
            pts.append((rr * math.cos(a), 0, rr * math.sin(a)))
        star.from_pydata([(0, 0, 0)] + pts, [], [(0, i + 1, (i + 1) % 8 + 1) for i in range(8)])
        spark = mk("Bit_sparkle", star, M["sunny_f"], loc=(0.56, -0.25, 1.05), parent=r, shadow=False)
        bub = empty("Bit_bubbles", parent=r)
        for i, (x, z, rr) in enumerate(((0.42, 1.02, 0.03), (0.52, 1.13, 0.045), (0.64, 1.28, 0.065))):
            mk(f"Bit_bubble{i}", lib.m_sphere("bubble", (rr, rr, rr), 20), M["white"], loc=(x, -0.2, z), parent=bub, outline=0.01, shadow=False)
        self.props = {"sweat": drop, "sparkle": spark, "bubbles": bub}

    # --- body controls
    def squash(self, f, s, z=0.0, interp="BEZIER"):
        self.A.key(self.rig, "scale", f, Vector((1 / math.sqrt(s), 1 / math.sqrt(s), s)), interp)
        self.A.key(self.rig, "location", f, Vector((0, 0, z)), interp)

    def glow(self, f, k, interp="BEZIER"):
        self.A.key(self.glow_k, "default_value", f, k, interp)

    def tint(self, f, hexc, interp="CONSTANT"):
        for s in (self.face["rgb"], self.arm_rgb):
            self.A.key(s, "default_value", f, col(hexc), interp)

    def idle(self, f0, f1, amp=0.025, period=24):
        f = f0
        while f < f1:
            self.squash(f, 1.0)
            if f + period // 2 < f1:
                self.squash(f + period // 2, 1.0 - amp)
            f += period

    def hop(self, f, height=0.28):
        for d, s, z in ((-4, 1.0, 0), (0, 0.8, 0), (5, 1.15, height), (11, 0.85, 0), (15, 1.05, 0), (19, 1.0, 0)):
            self.squash(f + d, s, z)

    def reset(self, f):
        """Neutral state at a shot start."""
        self.squash(f, 1.0)
        self.glow(f, 0.35)
        self.tint(f, PAL["bit"])
        self.hands(f, "rest", "rest")
        self.look(f, 0, 0)


# ---------------------------------------------------------------- the kid
S_KID = 0.24 / 42


class Kid(Character):
    CHAR, EXPR, MOUTHS = "kid", KID_EXPR, KID_MOUTHS
    default_expr = "neutral"
    HANDS = {
        "rest": (0.27, 0.0, 0.4), "raise": (0.32, -0.08, 1.15), "point": (0.7, -0.35, 0.72),
        "point_cam": (0.25, -0.7, 0.78), "hip": (0.32, 0.06, 0.52), "wave": (0.4, -0.1, 1.0),
        "chin": (0.08, -0.3, 0.86), "think": (0.12, -0.28, 0.6),
    }

    def __init__(self, A):
        super().__init__(A)
        self.root = empty("Kid")
        r = self.rig = empty("Kid_rig", parent=self.root)
        r.scale = (1.12, 1.12, 1.12)
        hip_l, knee_l, ankle_l = (0.085, 0.0, 0.33), (0.085, -0.035, 0.18), (0.085, 0.0, 0.05)
        sh_l, el_l, hd_l = (0.2, 0.0, 0.68), (0.27, 0.0, 0.54), (0.27, 0.0, 0.4)
        bones = [("hips", (0, 0, 0.33), (0, 0, 0.62), None)]
        for side, sx in (("L", -1), ("R", 1)):
            m = lambda p: (p[0] * sx, p[1], p[2])
            bones += [(f"thigh{side}", m(hip_l), m(knee_l), "hips"), (f"shin{side}", m(knee_l), m(ankle_l), f"thigh{side}"),
                      (f"arm{side}_up", m(sh_l), m(el_l), "hips"), (f"arm{side}_lo", m(el_l), m(hd_l), f"arm{side}_up")]
        self.arm = a = lib.armature("Kid_armature", r, bones)
        self.hips = a.pose.bones["hips"]
        mk("Kid_torso", lib.m_box("kid_torso", (0.4, 0.28, 0.42)), M["sunny"], loc=(0, 0, 0.52), parent=a, arm=a, group="hips", outline=0.015, bevel=0.11)
        for z in (0.46, 0.58):
            mk(f"Kid_stripe{z}", lib.m_box("kid_stripe", (0.405, 0.285, 0.035)), M["orange"], loc=(0, 0, z), parent=a, arm=a, group="hips", bevel=0.012)
        head_me = lib.m_sphere("kid_head", (0.24, 0.23, 0.24), 48)
        face_uv(head_me, 84 * S_KID, 0.0, 0.0)
        self.mat, self.face = face_material("kid_face", PAL["skin"], "kid")
        mk("Kid_head", head_me, self.mat, loc=(0, 0, 0.98), parent=a, arm=a, group="hips", outline=0.015)
        mk("Kid_hair", self._hair(), M["hair"], loc=(0, 0, 0.98), parent=a, arm=a, group="hips", outline=0.012)
        skin_m, _ = lib.toon("kid_skin", PAL["skin"])
        self.hand, self.foot = {}, {}
        for side, sx in (("L", -1), ("R", 1)):
            m = lambda p: (p[0] * sx, p[1], p[2])
            me, ts = lib.m_tube(f"kid_leg{side}", lib.qbez(m(hip_l), m(knee_l), m(ankle_l), 14), 0.045, seg=12)
            o = mk(f"Kid_leg{side}", me, M["ink_f"], parent=a, arm=a)
            lib.weight_tube(o, ts, f"thigh{side}", f"shin{side}")
            mk(f"Kid_shoe{side}", lib.m_sphere("kid_shoe", (0.07, 0.1, 0.045), 20, (0.085 * sx, -0.03, 0.035)), M["white"],
               parent=a, arm=a, group=f"shin{side}", outline=0.01)
            ft = empty(f"Kid_footIK{side}", loc=m(ankle_l), parent=r)
            lib.ik(a, f"shin{side}", ft)
            me, ts = lib.m_tube(f"kid_arm{side}", lib.qbez(m(sh_l), m(el_l), m(hd_l), 14), 0.042, seg=12)
            o = mk(f"Kid_arm{side}", me, skin_m, parent=a, arm=a, outline=0.012)
            lib.weight_tube(o, ts, f"arm{side}_up", f"arm{side}_lo")
            mk(f"Kid_hand{side}", lib.m_sphere("kid_hand", (0.05, 0.05, 0.05), 16, m(hd_l)), skin_m, parent=a, arm=a,
               group=f"arm{side}_lo", outline=0.012)
            ht = empty(f"Kid_handIK{side}", loc=m(hd_l), parent=r)
            lib.ik(a, f"arm{side}_lo", ht)
            self.hand[side], self.foot[side] = ht, ft

    def _hair(self):
        """A cap of hair with the sheet's M-shaped hairline cut out of the front."""
        me = lib.m_sphere("kid_hair", (0.255, 0.245, 0.25), 64, (0, 0.012, 0.012))
        bm = bmesh.new(); bm.from_mesh(me)
        kill = []
        for v in bm.verts:
            xs = 80 + v.co.x / S_KID
            hair_y = 46 + 18 * min(1.0, ((xs - 80) / 42) ** 2)
            z_line = (68 - hair_y) * S_KID
            if (v.co.y < -0.02 and v.co.z < z_line) or v.co.z < -0.075:
                kill.append(v)
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        # snap the jagged cut edge onto the smooth hairline curve
        for v in bm.verts:
            if not v.is_boundary:
                continue
            xs = 80 + v.co.x / S_KID
            target = (68 - (46 + 18 * min(1.0, ((xs - 80) / 42) ** 2))) * S_KID if v.co.y < -0.02 else -0.075
            if abs(v.co.z - target) < 0.03:
                v.co.z = target
        bm.to_mesh(me); bm.free()
        return me

    def bob(self, f0, f1, amp=0.012, period=26):
        f = f0
        while f < f1:
            self.A.key(self.hips, "location", f, Vector((0, 0, 0)))
            self.A.key(self.hips, "location", f + period // 2, Vector((0, -amp, 0)))
            f += period

    def reset(self, f):
        self.hands(f, "rest", "rest")
        self.A.key(self.hips, "location", f, Vector((0, 0, 0)))
        self.A.key(self.hips, "rotation_quaternion", f, (1, 0, 0, 0))
        self.look(f, 0, 0)

    def lean(self, f, deg_fwd=0.0, deg_side=0.0):
        q = Euler((R(deg_fwd), 0, R(deg_side))).to_quaternion()
        self.A.key(self.hips, "rotation_quaternion", f, q)

"""Build, animate and render the 9:16 short from build/timing.json. Everything is framed for vertical.

  Blender -b -P blender/build_episode.py -- --stills         # key moments to build/stills
  Blender -b -P blender/build_episode.py -- --frames 120,300
  Blender -b -P blender/build_episode.py -- --render         # full frame sequence
"""
import json, math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Euler
import lib, cast
from lib import PAL, M, R, col, mk, empty

BUILD = os.path.join(lib.ROOT, "build")
T = json.load(open(os.path.join(BUILD, "timing.json")))
FPS, SHOTS = T["fps"], T["shots"]
TOTAL = T["total_frames"]
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PCT = 50 if "--stills" in ARGS or "--frames" in ARGS else 100
random.seed(7)

scn = lib.init(FPS, tuple(T["resolution"]))
scn.render.resolution_percentage = PCT
A = lib.Anim(cuts=[s["start"] for s in SHOTS])
BG = lib.world(PAL["cream"])
S = {s["id"]: s for s in SHOTS}


def ev(shot, tag):
    return next(e for e in shot["events"] if e.get("tag") == tag)


def lines(shot, who=None):
    return [e for e in shot["events"] if e["kind"] == "line" and (who is None or e["who"] == who)]


# ---------------------------------------------------------------- sets
room = empty("SET_room")
mk("Floor", lib.m_box("floor", (60, 60, 0.02), (0, 20, -0.01)), M["floor"], parent=room)
space = empty("SET_space")
mk("Stars", lib.m_stars("stars"), M["star"], parent=space, shadow=False)
earth = mk("Earth", lib.m_sphere("earth", (3.2, 3.2, 3.2), seg=64), M["earth"], outline=0.05)
ground = empty("SET_ground")
HILL_R, HILL_C = 40.0, Vector((0, 0, -39.7))
mk("Hill", lib.m_sphere("hill", (HILL_R,) * 3, seg=96), M["hill"], loc=HILL_C, parent=ground)


def ground_z(x, y):
    return math.sqrt(max(0.0, HILL_R ** 2 - x * x - y * y)) + HILL_C.z


# ---------------------------------------------------------------- cast
bit, kid = cast.Bit(A), cast.Kid(A)


def word_block(word, key, width):
    root = empty(f"Block_{word}")
    mk(f"Block_{word}_body", lib.m_box(f"blk_{word}", (width, 0.36, 0.52), (0, 0, 0.26)), M[key], parent=root, outline=0.02, bevel=0.07)
    mk(f"Block_{word}_nub", lib.m_box(f"nub_{word}", (0.2, 0.16, 0.1), (0, 0, 0.55)), M[key], parent=root, outline=0.012, bevel=0.03)
    lib.text(f"Block_{word}_label", word, 0.2, M["ink_f"], parent=root, loc=(0, -0.185, 0.17), extrude=0.004)
    for sx in (-1, 1):
        mk(f"Block_{word}_eye{sx}", lib.m_sphere("blk_eye", (0.022, 0.012, 0.022), 12), M["ink_f"], loc=(0.06 * sx, -0.183, 0.4), parent=root, shadow=False)
    lib.curve_poly(f"Block_{word}_smile", [(0.04 * t, -0.185, 0.34 + 0.012 * t * t) for t in (-1, -0.5, 0, 0.5, 1)], 0.008, M["ink_f"], parent=root)
    return root


blocks = [word_block("METEOR", "sunny", 1.05), word_block("CRASH", "pink", 0.95), word_block("EARTH", "leaf", 0.95)]


class Meteor:
    def __init__(self):
        self.root = empty("Meteor")
        self.body = empty("Meteor_body", parent=self.root)
        p = mk("Potato", lib.m_sphere("potato", (1.2, 0.85, 0.9), 56), M["potato"], parent=self.body)
        tex = bpy.data.textures.new("potato_lumps", "CLOUDS"); tex.noise_scale = 0.75
        d = p.modifiers.new("Lumps", "DISPLACE"); d.texture, d.strength, d.mid_level = tex, 0.16, 0.5
        p.data.materials.append(M["outline"])
        s = p.modifiers.new("Outline", "SOLIDIFY")
        s.thickness, s.offset, s.use_flip_normals, s.use_rim, s.material_offset = 0.035, 1.0, True, False, 1
        for (x, z, r) in ((-0.75, 0.35, 0.09), (0.7, -0.3, 0.08), (-0.45, -0.45, 0.06), (0.85, 0.35, 0.05)):
            mk("Potato_spot", lib.m_sphere("spot", (r, 0.02, r * 0.7), 16), M["spot"],
               loc=(x, -0.84 * math.sqrt(max(0.05, 1 - (x / 1.2) ** 2 - (z / 0.9) ** 2)) - 0.04, z), parent=self.body, shadow=False)
        for sx in (-1, 1):
            mk(f"Potato_eye{sx}", lib.m_sphere("pot_eye", (0.09, 0.06, 0.09), 16), M["ink_f"], loc=(0.3 * sx, -0.86, 0.1), parent=self.body, shadow=False)
            mk(f"Potato_brow{sx}", lib.m_sphere("pot_brow", (0.17, 0.035, 0.035), 16), M["ink_f"], loc=(0.3 * sx, -0.84, 0.3), rot=(0, R(-24 * sx), 0), parent=self.body, shadow=False)
        lib.curve_poly("Potato_frown", [(0.16 * t, -0.83, -0.22 - 0.05 * t * t) for t in (-1, -0.5, 0, 0.5, 1)], 0.022, M["ink_f"], parent=self.body)
        self.tongue = mk("Potato_tongue", lib.m_sphere("pot_tongue", (0.17, 0.3, 0.09), 20, (0, -0.28, 0)), M["pink"], loc=(0, -0.72, -0.26), parent=self.body, outline=0.012)
        self.tail = empty("Meteor_tail", parent=self.root)
        # comet tail, not a party hat: short, fat, two-tone; inner layer nudged toward camera (local +X ~ world -Y)
        mk("Flame_outer", lib.m_cone("flame_o", 1.08, 0.0, 3.0, offset=(0, 0, 1.6)), M["orange_f"], parent=self.tail, outline=0.03, shadow=False)
        mk("Flame_inner", lib.m_cone("flame_i", 0.78, 0.0, 2.2, offset=(0, 0, 1.3)), M["sunny_f"], loc=(0.32, 0, 0.2), parent=self.tail, shadow=False)
        mk("Flame_core", lib.m_cone("flame_c", 0.45, 0.0, 1.2, offset=(0, 0, 0.9)), M["white_f"], loc=(0.55, 0, 0.3), parent=self.tail, shadow=False)

    def trail(self, f, direction):
        A.key(self.tail, "rotation_euler", f, Vector(direction).normalized().to_track_quat("Z", "Y").to_euler())

    def flicker(self, f0, f1):
        for f in range(f0, f1, 2):
            s = 1.0 + (0.08 if (f // 2) % 2 else -0.06)
            A.key(self.tail, "scale", f, Vector((s, s, s * 1.05)), "CONSTANT")

    def wobble(self, f0, f1, deg=7, period=14):
        for i, f in enumerate(range(f0, f1, period // 2)):
            A.key(self.body, "rotation_euler", f, Euler((0, R(deg if i % 2 else -deg), 0)))


def dino(name, key):
    root = empty(name)
    r = empty(f"{name}_rig", parent=root)
    mk(f"{name}_body", lib.m_sphere(f"{name}_b", (0.55, 0.3, 0.32)), M[key], loc=(0, 0, 0.58), parent=r, outline=0.02)
    mk(f"{name}_neck", lib.m_sphere(f"{name}_n", (0.11, 0.11, 0.34)), M[key], loc=(0.42, 0, 0.92), rot=(0, R(28), 0), parent=r, outline=0.015)
    head = empty(f"{name}_headpiv", loc=(0.55, 0, 1.2), parent=r)
    mk(f"{name}_head", lib.m_sphere(f"{name}_h", (0.22, 0.15, 0.14)), M[key], loc=(0.08, 0, 0.02), parent=head, outline=0.015)
    mk(f"{name}_eye", lib.m_sphere(f"{name}_e", (0.03, 0.02, 0.04), 12), M["ink_f"], loc=(0.14, -0.145, 0.06), parent=head, shadow=False)
    mk(f"{name}_tail", lib.m_cone(f"{name}_t", 0.22, 0.02, 0.8, offset=(0, 0, 0.4)), M[key], loc=(-0.45, 0, 0.55), rot=(0, R(-100), 0), parent=r, outline=0.015)
    for x in (-0.25, 0.25):
        for y in (-0.13, 0.13):
            mk(f"{name}_leg", lib.m_cone(f"{name}_l", 0.075, 0.075, 0.34, offset=(0, 0, 0.17)), M[key], loc=(x, y, 0), parent=r, outline=0.012)
    return root, r, head


met = Meteor()
bubble = empty("ThoughtBubble")
mk("Bubble_cloud", lib.m_sphere("bub_cloud", (0.42, 0.012, 0.36), 48), M["white_f"], parent=bubble, outline=0.02, shadow=False)
mk("Bubble_sky", lib.m_sphere("bub_sky", (0.37, 0.01, 0.31), 48), lib.flat("flat_bubble_sky", PAL["space"]), loc=(0, -0.018, 0), parent=bubble, shadow=False)
for i, (x, z) in enumerate(((-0.22, 0.16), (0.2, 0.2), (0.27, -0.12), (-0.05, -0.22), (0.05, 0.24), (-0.28, -0.05))):
    mk(f"Bubble_star{i}", lib.m_sphere("bub_star", (0.012, 0.005, 0.012), 8), M["white_f"], loc=(x, -0.03, z), parent=bubble, shadow=False)
for i, (x, z, r) in enumerate(((-0.42, -0.36, 0.035), (-0.33, -0.27, 0.055))):
    mk(f"Bubble_dot{i}", lib.m_sphere("bub_dot", (r, 0.01, r), 20), M["white_f"], loc=(x, 0, z), parent=bubble, outline=0.012, shadow=False)
dinoA, dinoB = dino("DinoA", "grape"), dino("DinoB", "orange")
streak = empty("ShootingStar")
mk("Streak_tail", lib.m_sphere("streak", (1.1, 0.035, 0.035), 16, (1.0, 0, 0)), M["star"], parent=streak, shadow=False)
mk("Streak_head", lib.m_sphere("streak_h", (0.1, 0.1, 0.1), 16), M["star"], parent=streak, shadow=False)
rock = empty("FactRock")
grey, _ = lib.toon("toon_rock", "#8A8FA3")
mk("Rock_body", lib.m_sphere("rock", (0.16, 0.14, 0.13), 20), grey, parent=rock, outline=0.012)
mk("Rock_flame", lib.m_cone("rock_flame", 0.13, 0.0, 0.9, offset=(0, 0, 0.5)), M["sunny_f"], parent=rock, shadow=False)
flash = mk("ImpactFlash", lib.m_sphere("flash", (1, 1, 1), 32), M["sunny_f"], shadow=False, outline=0.04)

# ---------------------------------------------------------------- cameras and captions
cams = {}


def camera(sid, lens):
    cd = bpy.data.cameras.new(f"Cam_{sid}")
    cd.lens, cd.clip_start, cd.clip_end = lens, 0.05, 500
    c = mk(f"Cam_{sid}", cd)
    cams[sid] = c
    return c


def aim(cam, f, loc, target, roll=0.0, interp="BEZIER"):
    loc, target = Vector(loc), Vector(target)
    q = (target - loc).to_track_quat("-Z", "Y")
    if roll:
        q = q @ Euler((0, 0, R(roll))).to_quaternion()
    A.key(cam, "location", f, loc, interp)
    A.key(cam, "rotation_euler", f, q.to_euler(), interp)


def frame(cam, f, subj, frac, half_w, dx=0.0, dz=0.0, interp="BEZIER"):
    """Level 9:16 camera: frame width 2*half_w at the subject plane, world point subj sits at `frac` of height (top=0)."""
    x, y, z = subj
    d = 2 * half_w / 0.5625 * cam.data.lens / 36
    zc = z - (0.5 - frac) * d * 36 / cam.data.lens
    aim(cam, f, (x + dx, y - d, zc + dz), (x, y, zc), interp=interp)


def wrap(t, width=20):
    out, cur = [], ""
    for w in t.split():
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    if len(out) == 2:  # balance two rows: "a rock as big / as a city..." not "a rock as big as a / city..."
        ws = t.split()
        out = min(([" ".join(ws[:i]), " ".join(ws[i:])] for i in range(1, len(ws))),
                  key=lambda r: (max(len(x) for x in r) > width, max(len(x) for x in r)))
    return out


def phrases(text):
    out, cur = [], []
    for w in text.split():
        cur.append(w)
        if w.endswith((",", ".", "!", "?", ";", ":")) and not w.startswith("..."):
            out.append(" ".join(cur)); cur = []
    return out + ([" ".join(cur)] if cur else [])


def caption_segments(line):
    """Caption cards of at most 2 rows; cards break at phrase boundaries, only splitting a phrase that can't fit one card."""
    segs, cur = [], ""
    for ph in phrases(line["text"]):
        cand = (cur + " " + ph).strip()
        if len(wrap(cand)) <= 2:
            cur = cand
            continue
        if cur:
            segs.append(wrap(cur))
        rows = wrap(ph)
        segs += [rows[i:i + 2] for i in range(0, len(rows) - 2, 2)] if len(rows) > 2 else []
        cur = " ".join(rows[(len(rows) - 1) // 2 * 2:]) if len(rows) > 2 else ph
    if cur:
        segs.append(wrap(cur))
    total = sum(len(" ".join(s)) for s in segs)
    f, out = line["start"], []
    for s in segs:
        dur = (line["end"] - line["start"]) * len(" ".join(s)) / total
        out.append(("\n".join(s), int(f), int(f + dur)))
        f += dur
    return out


CAP_AT = {}


def caption(cam, body, f0, f1, idx, at=0.74):
    """Big two-line caption centred at `at` of frame height (top=0), clear of the Shorts/Reels/TikTok bottom UI."""
    vis_h = 36 / cam.data.lens
    grp = empty(f"Caption_{idx}", parent=cam, loc=(0, -(at - 0.5) * vis_h, -1.0))
    t = lib.text(f"Caption_{idx}_text", body, vis_h * 0.036, M["white_f"], parent=grp, rot=(0, 0, 0), loc=(0, 0, 0.002))
    bpy.context.view_layer.update()
    w, h = t.dimensions.x, t.dimensions.y
    mk(f"Caption_{idx}_plate", lib.m_box(f"cap_plate_{idx}", (w + vis_h * 0.05, h + vis_h * 0.035, 0.001)), M["ink_f"], parent=grp, shadow=False, bevel=vis_h * 0.012)
    A.show(grp, 0, False); A.show(grp, f0, True); A.show(grp, f1, False)


# ---------------------------------------------------------------- shot-level setup
SETS = {"room": room, "space": space, "ground": ground}
SKY = {"room": PAL["cream"], "space": PAL["space"], "ground": "#2A2F6B"}
CAST = {
    "S01": {kid.root, bubble, met.root}, "S02": {bit.root}, "S03": {bit.root, *blocks}, "S04": {met.root, earth},
    "S05": {bit.root, met.root, dinoA[0], dinoB[0]}, "S06": {bit.root}, "S07": {kid.root},
    "S08": {bit.root}, "S09": {bit.root, earth, streak}, "S10": {earth, rock},
    "S11": {rock, flash, dinoA[0], dinoB[0]}, "S12": {bit.root},
}
ALL = set().union(*CAST.values())
for s in SHOTS:
    f0 = s["start"]
    for name, grp in SETS.items():
        A.show(grp, f0, name == s["set"] or (name == "space" and s["set"] == "ground"))
    for o in ALL:
        A.show(o, f0, o in CAST[s["id"]])
    A.key(BG, "default_value", f0, col(SKY[s["set"]]))
    bit.reset(f0); kid.reset(f0)
    scn.timeline_markers.new(s["id"], frame=f0)
for f in range(0, TOTAL, 12):
    A.key(bit.cursor_rgb, "default_value", f, col(PAL["cursor"] if (f // 12) % 2 == 0 else "#8A3A10"), "CONSTANT")

# --- S01 hook: the kid asks, and the rude potato is already on screen in a thought bubble (visual promise on frame 0)
s = S["S01"]; f0, f1 = s["start"], s["end"]; q = ev(s, "ask")
kid.place(f0, (0, 0, 0), 14); kid.bob(f0, f1)
kid.expr(f0, "curious"); kid.talk(q)
kid.hands(f0, "rest", "rest"); kid.hands(q["start"] + 3, "raise", "rest"); kid.hands(f1 - 1, "raise", "rest")
kid.lean(f0, 0); kid.lean(q["start"] + 8, 6)
kid.look(f0, 0.035, 0.03)
BC = Vector((0.45, 0.3, 1.72))
A.key(bubble, "location", f0, BC)
for f, sc in ((f0, 0.9), (f0 + 3, 1.06), (f0 + 6, 1.0)):
    A.key(bubble, "scale", f, Vector((sc, sc, sc)))
m0, m1 = BC + Vector((-0.04, -0.14, 0.03)), BC + Vector((0.1, -0.14, -0.07))
A.key(met.root, "location", f0, m0); A.key(met.root, "scale", f0, Vector((0.14, 0.14, 0.14)))
A.key(met.root, "location", f1 - 1, m1, "LINEAR")
met.trail(f0, (m0 - m1).normalized() + Vector((0, 0.3, 0)))
met.flicker(f0, f1); met.wobble(f0, f1, 9, 10)
A.key(met.tongue, "scale", f0, Vector((1.1, 1.0, 1.0)))
for i, f in enumerate(range(f0 + 2, f1, 4)):
    A.key(met.tongue, "scale", f, Vector((1.1 if i % 2 else 0.95, 0.85 if i % 2 else 1.05, 1)))
cam = camera("S01", 52)
frame(cam, f0, (0.2, 0, 1.1), 0.5, 0.75, 0, 0.1); frame(cam, f1 - 1, (0.2, 0, 1.1), 0.5, 0.68, 0, 0.1)

# --- S02 Bit lights up and hops
s = S["S02"]; f0, f1 = s["start"], s["end"]; d, ooh = ev(s, "ding"), ev(s, "ooh")
bit.place(f0, (0, 0, 0), -8)
bit.expr(f0, "happy"); bit.expr(d["start"] + 2, "excited")
bit.hop(d["start"] + 3)
bit.hands(d["start"] + 3, "rest", "rest"); bit.hands(d["start"] + 8, "cheer", "cheer")
bit.hands(f1 - 1, "cheer", "cheer")
bit.glow(d["start"] + 2, 0.35); bit.glow(d["start"] + 6, 1.1); bit.glow(f1 - 1, 0.8)
bit.talk(ooh)
cam = camera("S02", 42)
frame(cam, f0, (0, 0, 0.62), 0.42, 0.98, 0, 0.15); frame(cam, f1 - 1, (0, 0, 0.62), 0.42, 0.9, 0, 0.15)

# --- S03 the word blocks stack into a tower while Bit thinks
s = S["S03"]; f0, f1 = s["start"], s["end"]
bit.place(f0, (0.55, -0.1, 0), -24); bit.idle(f0, f1)
bit.expr(f0, "thinking"); bit.hands(f0, "hip", "chin")
for l in lines(s, "bit"):
    bit.talk(l)
for i, (blk, tag) in enumerate(zip(blocks, ("block1", "block2", "block3"))):
    land = ev(s, tag)["start"]
    x, z, rz = -0.55 + (0.04, -0.05, 0.03)[i], 0.52 * i, (4, -5, 3)[i]
    A.key(blk, "location", f0, Vector((x, 0.35, 4.5)))
    A.key(blk, "rotation_euler", f0, Euler((0, 0, R(rz))))
    A.key(blk, "scale", f0, Vector((1, 1, 1)))
    A.key(blk, "location", land - 8, Vector((x, 0.35, z + 3.0)))
    A.key(blk, "location", land, Vector((x, 0.35, z)), "LINEAR")
    for dd, sc in ((-1, (0.92, 1, 1.12)), (1, (1.15, 1, 0.8)), (4, (0.95, 1, 1.07)), (7, (1, 1, 1))):
        A.key(blk, "scale", land + dd, Vector(sc))
    A.key(bit.face["eyes_dv"], "default_value", land - 6, -0.0)
fl = ev(s, "flash")
bit.expr(fl["start"], "excited"); bit.hands(fl["start"], "hip", "chin"); bit.hands(fl["start"] + 5, "cheer", "cheer")
bit.hop(fl["start"] + 1, 0.18)
bit.glow(fl["start"], 0.4); bit.glow(fl["start"] + 5, 1.4)
for i, blk in enumerate(blocks):
    A.key(blk, "scale", fl["start"] + 2 * i, Vector((1, 1, 1)))
    A.key(blk, "scale", fl["start"] + 2 * i + 4, Vector((1.1, 1.1, 1.1)))
    A.key(blk, "scale", fl["start"] + 2 * i + 9, Vector((1, 1, 1)))
cam = camera("S03", 30)
frame(cam, f0, (0, 0.2, 0), 0.68, 1.3, 0.1, 0.2); frame(cam, fl["start"], (0, 0.2, 0), 0.68, 1.22, 0.08, 0.2)
frame(cam, fl["start"] + 4, (0, 0.2, 0), 0.65, 1.1, 0.06, 0.2); frame(cam, f1 - 1, (0, 0.2, 0), 0.65, 1.07, 0.06, 0.2)

# --- S04 the rude potato drops in from the top of frame (Bit is voice-over)
s = S["S04"]; f0, f1 = s["start"], s["end"]; rb = ev(s, "raspberry")
A.key(earth, "location", f0, Vector((0.3, 5, -6.4))); A.key(earth, "scale", f0, Vector((1.3, 1.3, 1.3)))
A.key(earth, "rotation_euler", f0, Euler((R(15), 0, 0))); A.key(earth, "rotation_euler", f1 - 1, Euler((R(15), 0, R(14))))
start, mid = Vector((-6.0, 3.0, 8.0)), Vector((0.1, 0.4, 1.6))
A.key(met.root, "location", f0, start); A.key(met.root, "scale", f0, Vector((1, 1, 1)))
A.key(met.root, "location", f0 + 22, mid)
A.key(met.root, "location", f1 - 1, mid + Vector((0, -0.25, -0.1)))
met.trail(f0, (start - mid).normalized() + Vector((0, 0.2, 0)))
met.flicker(f0, f1); met.wobble(f0, f1)
A.key(met.tongue, "scale", f0, Vector((1, 0.02, 1)))
A.key(met.tongue, "scale", rb["start"] - 2, Vector((1, 0.02, 1)))
A.key(met.tongue, "scale", rb["start"] + 3, Vector((1.1, 1.0, 1.0)))
for i, f in enumerate(range(rb["start"] + 4, rb["end"], 3)):
    A.key(met.tongue, "scale", f, Vector((1.1 if i % 2 else 0.95, 0.9 if i % 2 else 1.05, 1)))
A.key(met.tongue, "scale", rb["end"] + 2, Vector((1, 0.02, 1)))
cam = camera("S04", 35)
aim(cam, f0, (0, -9.5, 0.6), (0, 0, 0.6))
aim(cam, rb["start"] - 4, (0.05, -8.2, 1.0), (0.1, 0, 1.0))
aim(cam, rb["start"] + 3, (0.1, -5.4, 1.4), (0.1, 0.4, 1.4))
aim(cam, f1 - 1, (0.1, -5.2, 1.4), (0.1, 0.4, 1.4))

# --- S05 total chaos: potato fills the sky, dinosaurs faint, Bit wails in the foreground
s = S["S05"]; f0, f1 = s["start"], s["end"]; pan, faint = ev(s, "panic"), ev(s, "faint")
bx, by = 0.0, -1.4
bit.place(f0, (bx, by, ground_z(bx, by)), 8)
bit.expr(f0, "panic"); bit.expr(pan["start"] + 4, "wail")
bit.talk(pan); bit.glow(f0, 0.9)
for i, f in enumerate(range(f0, f1, 3)):
    bit.hands(f, "flail_a" if i % 2 else "flail_b", "flail_b" if i % 2 else "flail_a")
    A.key(bit.rig, "location", f, Vector((0.02 * (1 if i % 2 else -1), 0, 0.03 if i % 4 == 0 else 0)))
A.key(met.root, "location", f0, Vector((0.6, 16, 12.5))); A.key(met.root, "scale", f0, Vector((2.6, 2.6, 2.6)))
A.key(met.root, "location", f1 - 1, Vector((0.3, 14, 10.5)))
met.trail(f0, (0.3, 1, 0.6)); met.flicker(f0, f1); met.wobble(f0, f1, 10, 8)
A.key(met.tongue, "scale", f0, Vector((1.1, 1, 1)))
for (root, rig, head), (x, y, rz) in ((dinoA, (-1.2, 0.4, 0)), (dinoB, (1.25, 1.2, 180))):
    A.key(root, "location", f0, Vector((x, y, ground_z(x, y) - 0.02)))
    A.key(root, "scale", f0, Vector((1.5, 1.5, 1.5)))
    A.key(root, "rotation_euler", f0, Euler((0, 0, R(rz))))
    A.key(rig, "rotation_euler", f0, Euler((0, 0, 0)))
    A.key(rig, "location", f0, Vector((0, 0, 0)))
    A.key(head, "rotation_euler", f0, Euler((0, R(-10), 0)))
    A.key(head, "rotation_euler", f0 + 8, Euler((0, R(-45), 0)))
    for i, f in enumerate(range(f0 + 8, faint["start"] - 8, 2)):
        A.key(rig, "location", f, Vector((0.02 if i % 2 else -0.02, 0, 0)), "CONSTANT")
    A.key(rig, "location", faint["start"] - 8, Vector((0, 0, 0)))
    A.key(rig, "rotation_euler", faint["start"] - 8, Euler((0, 0, 0)))
    A.key(rig, "rotation_euler", faint["start"] - 4, Euler((R(8), 0, 0)))
    A.key(rig, "rotation_euler", faint["start"], Euler((R(-92), 0, 0)), "LINEAR")
    A.key(rig, "rotation_euler", faint["start"] + 3, Euler((R(-84), 0, 0)))
    A.key(rig, "rotation_euler", faint["start"] + 6, Euler((R(-90), 0, 0)))
cam = camera("S05", 28)
for i, f in enumerate(range(f0, f1, 2)):
    amt = 0.6 if f < faint["start"] else 1.6
    aim(cam, f, (0.0, -5.6 + 0.008 * (f - f0), 0.9), Vector((0.0, 0, 1.75)) + Vector((random.uniform(-1, 1) * 0.03 * amt, 0, random.uniform(-1, 1) * 0.03 * amt)),
        roll=random.uniform(-1, 1) * amt)

# --- S06 confidently wrong: smug wink, finger wag
s = S["S06"]; f0, f1 = s["start"], s["end"]; sm = ev(s, "smug")
bit.place(f0, (0, 0, 0), -18); bit.idle(f0, f1)
bit.expr(f0, "smug"); bit.talk(sm)
for i, f in enumerate(range(f0, f1, 7)):
    bit.hands(f, "hip", "wag" if i % 2 else "wave_b")
bit.look(f0, 0.0, 0.0, brow=0.0); bit.look(sm["start"] + 6, 0.0, 0.0, brow=0.02)
cam = camera("S06", 46)
frame(cam, f0, (0, 0, 0.62), 0.42, 0.95, -0.35, 0.15); frame(cam, f1 - 1, (0, 0, 0.62), 0.42, 0.86, -0.3, 0.15)

# --- S07 the kid calls it out, pointing at camera
s = S["S07"]; f0, f1 = s["start"], s["end"]; ck = ev(s, "check")
kid.place(f0, (0, 0, 0), -8); kid.bob(f0, f1, 0.01, 16)
kid.expr(f0, "shout"); kid.talk(ck)
kid.hands(f0, "hip", "rest"); kid.hands(ck["start"] + 2, "hip", "point_cam"); kid.hands(f1 - 1, "hip", "point_cam")
kid.lean(f0, 0); kid.lean(ck["start"] + 4, 9)
cam = camera("S07", 50)
frame(cam, f0, (0, 0, 1.1), 0.36, 0.62, 0, 0.05); frame(cam, ck["start"] + 4, (0, 0, 1.1), 0.37, 0.5, 0, 0.05); frame(cam, f1 - 1, (0, 0, 1.1), 0.37, 0.49, 0, 0.05)

# --- S08 Bit freezes and glitches
s = S["S08"]; f0, f1 = s["start"], s["end"]
bit.place(f0, (0, 0, 0), 0)
bit.expr(f0, "frozen"); bit.glow(f0, 0.0)
bit.hands(f0, "rest", "rest")
for i, f in enumerate(range(f0, f1, 2)):
    bit.tint(f, PAL["grape"] if i % 2 else "#2FA4C8")
    A.key(bit.rig, "location", f, Vector(((0.02 if i % 2 else -0.02), 0, 0)), "CONSTANT")
cam = camera("S08", 58)
frame(cam, f0, (0, 0, 0.62), 0.42, 0.95); frame(cam, f1 - 1, (0, 0, 0.62), 0.43, 0.72)

# --- S09 reveal (1.5 s): Bit lights up in space, shooting star, quick push-in
s = S["S09"]; f0, f1 = s["start"], s["end"]; star, f1l = ev(s, "star"), ev(s, "fact1")
EC, ER = Vector((0.2, 5, -6.9)), 3.2 * 1.4
A.key(earth, "location", f0, EC); A.key(earth, "scale", f0, Vector((1.4, 1.4, 1.4)))
A.key(earth, "rotation_euler", f0, Euler((R(15), 0, R(40)))); A.key(earth, "rotation_euler", f1 - 1, Euler((R(15), 0, R(44))))
bit.place(f0, (0, -4.4, 0.4), 0); bit.place(f1 - 1, (0, -4.4, 0.46), 0)
bit.expr(f0, "wonder"); bit.talk(f1l); bit.glow(f0, 0.5); bit.glow(f0 + 6, 1.2)
bit.hands(f0, "rest", "rest"); bit.hands(f0 + 6, "rest", "present"); bit.hands(f1 - 1, "rest", "present")
p0, p1 = Vector((3, 6, 5.0)), Vector((-4, 6, 3.4))
A.key(streak, "location", f0, p0)
A.key(streak, "rotation_euler", f0, Euler((0, -math.atan2(p1.z - p0.z, p1.x - p0.x) + math.pi, 0)))
A.key(streak, "location", f0 + 2, p0); A.key(streak, "location", f0 + 20, p1, "LINEAR")
A.show(streak, f0 + 21, False)
cam = camera("S09", 34)
frame(cam, f0, (0, -4.4, 0.95), 0.38, 1.0, 0, 0.05); frame(cam, f1 - 1, (0, -4.4, 0.95), 0.38, 0.8, 0, 0.05)
# strong beat: a "REAL FACT!" stamp slams down on the word "fact", with a thud and a jolt
st = ev(s, "stamp")["start"]
vis_h = 36 / cam.data.lens
stamp = empty("Stamp_fact", parent=cam, loc=(0, -(0.60 - 0.5) * vis_h, -1.0), rot=(0, 0, R(-6)))
stt = lib.text("Stamp_fact_text", "REAL FACT!", vis_h * 0.078, M["white_f"], parent=stamp, rot=(0, 0, 0), loc=(0, 0, 0.003))
bpy.context.view_layer.update()
sw, sh_ = stt.dimensions.x + vis_h * 0.07, stt.dimensions.y + vis_h * 0.05
mk("Stamp_fact_plate", lib.m_box("stamp_plate", (sw, sh_, 0.001)), M["pink_f"], parent=stamp, loc=(0, 0, 0.0015), shadow=False, bevel=vis_h * 0.012)
mk("Stamp_fact_rim", lib.m_box("stamp_rim", (sw + vis_h * 0.016, sh_ + vis_h * 0.016, 0.001)), M["ink_f"], parent=stamp, shadow=False, bevel=vis_h * 0.014)
A.show(stamp, 0, False); A.show(stamp, st, True); A.show(stamp, f1, False)
for df, sc in ((0, 2.3), (3, 0.9), (5, 1.05), (7, 1.0)):
    A.key(stamp, "scale", st + df, Vector((sc, sc, sc)))
for i, df in enumerate(range(3, 9, 1)):
    A.key(bit.rig, "location", st + df, Vector(((0.03 if i % 2 else -0.03) * (1 - i / 6), 0, 0)), "CONSTANT")
A.key(bit.rig, "location", st + 9, Vector((0, 0, 0)), "CONSTANT")

# --- S10 the rock (2.9 s): a city-sized rock streaks down at Earth, "66 MILLION YEARS AGO" title
s = S["S10"]; f0, f1 = s["start"], s["end"]
A.key(earth, "location", f0, EC); A.key(earth, "scale", f0, Vector((1.4, 1.4, 1.4)))
A.key(earth, "rotation_euler", f0, Euler((R(15), 0, R(44)))); A.key(earth, "rotation_euler", f1 - 1, Euler((R(15), 0, R(52))))
impact = EC + Vector((-0.7, -1.2, 2.6)).normalized() * ER
r0 = impact + Vector((3.6, -1.2, 5.4))
r1 = impact + (r0 - impact) * 0.15
A.key(rock, "scale", f0, Vector((4.5, 4.5, 4.5)))
A.key(rock, "location", f0, r0); A.key(rock, "location", f1 - 1, r1, "LINEAR")
A.key(rock, "rotation_euler", f0, (r0 - impact).normalized().to_track_quat("Z", "Y").to_euler())
for i, f in enumerate(range(f0, f1, 2)):
    k = 1.0 + (0.1 if i % 2 else -0.08)
    A.key(rock, "scale", f, Vector((4.5, 4.5, 4.5 * k)), "CONSTANT")
cam = camera("S10", 30)
aim(cam, f0, (0.4, -9.5, 0.9), r0.lerp(EC, 0.5))
aim(cam, f1 - 1, (0.1, -7.6, 0.0), r1.lerp(EC, 0.3))
vis_h = 36 / cam.data.lens
title = empty("Title_66", parent=cam, loc=(0, 0.33 * vis_h, -1.0))
tt = lib.text("Title_66_text", "66 MILLION\nYEARS AGO", vis_h * 0.06, M["sunny_f"], parent=title, rot=(0, 0, 0), loc=(0, 0, 0.002))
bpy.context.view_layer.update()
mk("Title_66_plate", lib.m_box("title_plate", (tt.dimensions.x + vis_h * 0.07, tt.dimensions.y + vis_h * 0.05, 0.001)), M["ink_f"], parent=title, shadow=False, bevel=vis_h * 0.015)
A.show(title, 0, False); A.show(title, f0 + 2, True); A.show(title, f1, False)
A.key(title, "scale", f0 + 2, Vector((0.6, 0.6, 0.6))); A.key(title, "scale", f0 + 6, Vector((1.08, 1.08, 1.08))); A.key(title, "scale", f0 + 9, Vector((1, 1, 1)))

# --- S11 impact (2.9 s): BOOM on the horizon, the sky turns orange, the dinosaurs look up and keel over
s = S["S11"]; f0, f1 = s["start"], s["end"]; boom, f3 = ev(s, "boom"), ev(s, "fact3")
bye = f3["start"] + int(0.42 * (f3["end"] - f3["start"]))
hz = Vector((1.6, 32, -9.0))
a0 = hz + Vector((-16, 0, 34))
A.key(rock, "scale", f0, Vector((11, 11, 11)))
A.key(rock, "location", f0, a0); A.key(rock, "location", f0 + 7, hz, "LINEAR")
A.key(rock, "rotation_euler", f0, (a0 - hz).normalized().to_track_quat("Z", "Y").to_euler())
A.show(rock, f0 + 8, False)
A.key(flash, "location", f0, hz); A.show(flash, f0, False); A.show(flash, f0 + 7, True)
A.key(flash, "scale", f0 + 7, Vector((0.5,) * 3)); A.key(flash, "scale", f0 + 14, Vector((19,) * 3)); A.key(flash, "scale", f1 - 1, Vector((24,) * 3), "LINEAR")
A.key(BG, "default_value", f1 - 1, col("#F7A04B"), "LINEAR")
A.key(BG, "default_value", f0 + 7, col(SKY["ground"])); A.key(BG, "default_value", f0 + 14, col("#E8743B"))
for (root, rig, head), (x, y, rz), lag in ((dinoA, (-0.95, 0.5, 0), 0), (dinoB, (1.0, 1.3, 180), 7)):
    bye_d = bye + lag
    A.key(root, "location", f0, Vector((x, y, ground_z(x, y) - 0.02)))
    A.key(root, "scale", f0, Vector((1.5, 1.5, 1.5)))
    A.key(root, "rotation_euler", f0, Euler((0, 0, R(rz))))
    A.key(rig, "location", f0, Vector((0, 0, 0)))
    A.key(rig, "rotation_euler", f0, Euler((0, 0, 0)))
    A.key(head, "rotation_euler", f0, Euler((0, R(-5), 0)))
    A.key(head, "rotation_euler", f0 + 10, Euler((0, R(-50), 0)))
    A.key(rig, "rotation_euler", bye_d - 6, Euler((0, 0, 0)))
    A.key(rig, "rotation_euler", bye_d - 2, Euler((R(8), 0, 0)))
    A.key(rig, "rotation_euler", bye_d + 2, Euler((R(-92), 0, 0)), "LINEAR")
    A.key(rig, "rotation_euler", bye_d + 5, Euler((R(-84), 0, 0)))
    A.key(rig, "rotation_euler", bye_d + 8, Euler((R(-90), 0, 0)))
    A.key(head, "rotation_euler", bye_d + 8, Euler((0, R(-50), 0)))
    for i, f in enumerate(range(bye_d + 12, f1, 6)):
        A.key(head, "rotation_euler", f, Euler((0, R(-50 + (12 if i % 2 else 0)), 0)))
cam = camera("S11", 28)
for i, f in enumerate(range(f0, f1, 2)):
    amt = 0.0 if f < f0 + 7 else (2.2 if f < f0 + 20 else 0.7)
    back = max(0.0, (f - bye) / max(1, f1 - bye))
    aim(cam, f, (0.0, -5.4 + 0.006 * (f - f0) - 1.3 * back, 0.8 + 0.5 * back), Vector((0.1, 0, 2.0 + 0.6 * back)) + Vector((random.uniform(-1, 1) * 0.04 * amt, 0, random.uniform(-1, 1) * 0.04 * amt)),
        roll=random.uniform(-1, 1) * amt)

# --- S12 loop: "Ask me another!" (cuts straight back to the kid's question)
s = S["S12"]; f0, f1 = s["start"], s["end"]; an = ev(s, "another")
bit.place(f0, (0, 0, 0), -6); bit.idle(f0, f1)
bit.expr(f0, "excited"); bit.talk(an); bit.glow(f0, 0.9)
for i, f in enumerate(range(f0, f1, 6)):
    bit.hands(f, "rest", "wave_a" if i % 2 else "wave_b")
cam = camera("S12", 42)
frame(cam, f0, (0, 0, 0.62), 0.42, 1.0, 0, 0.15); frame(cam, f1 - 1, (0, 0, 0.62), 0.42, 0.92, 0, 0.15)

# ---------------------------------------------------------------- captions, faces, cameras
n = 0
for s in SHOTS:
    for l in lines(s):
        for body, a, b in caption_segments(l):
            caption(cams[s["id"]], body, a, b, n, CAP_AT.get(s["id"], 0.74)); n += 1
for s in SHOTS:
    scn.timeline_markers[s["id"]].camera = cams[s["id"]]
scn.camera = cams["S01"]
in_shot = lambda obj: (lambda g: obj in CAST[SHOTS[A.shot_index(g)]["id"]])
bit.finalize(TOTAL, in_shot(bit.root))
kid.finalize(TOTAL, in_shot(kid.root))
nkeys = A.write()

scn.frame_start, scn.frame_end = 0, TOTAL - 1
scn.render.use_sequencer = False
try:
    se = scn.sequence_editor_create()
    (se.strips if hasattr(se, "strips") else se.sequences).new_sound("mix", os.path.join(BUILD, "mix.wav"), 1, 0)
except Exception as exc:
    print("sound strip skipped:", exc)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BUILD, "episode01.blend"))
print(f"built: {TOTAL} frames, {len(SHOTS)} shots, {nkeys} keys, {scn.render.resolution_x}x{scn.render.resolution_y} @ {PCT}%")


def render_frames(frames, folder):
    os.makedirs(folder, exist_ok=True)
    for f in frames:
        scn.frame_set(f)
        scn.render.filepath = os.path.join(folder, f"f{f:04d}.png")
        bpy.ops.render.render(write_still=True)


if "--stills" in ARGS:
    picks = [0, ev(S["S01"], "ask")["start"] + 20, S["S01"]["end"] - 2, ev(S["S02"], "ooh")["start"] + 4, ev(S["S03"], "block3")["start"] + 8,
             ev(S["S04"], "behold")["start"] + 6, ev(S["S04"], "raspberry")["start"] + 8, ev(S["S05"], "panic")["start"] + 12,
             ev(S["S05"], "faint")["start"] + 8, ev(S["S06"], "smug")["start"] + 14, ev(S["S07"], "check")["start"] + 10,
             S["S08"]["start"] + 9, ev(S["S09"], "stamp")["start"] + 1, ev(S["S09"], "stamp")["start"] + 10, S["S10"]["start"] + 12, S["S10"]["end"] - 3,
             S["S11"]["start"] + 5, S["S11"]["start"] + 18, S["S11"]["end"] - 4, S["S12"]["start"] + 14]
    render_frames(picks, os.path.join(BUILD, "stills"))
elif "--frames" in ARGS:
    render_frames([int(x) for x in ARGS[ARGS.index("--frames") + 1].split(",")], os.path.join(BUILD, "stills"))
elif "--render" in ARGS:
    scn.render.filepath = os.path.join(BUILD, "frames", "f")
    bpy.ops.render.render(animation=True)

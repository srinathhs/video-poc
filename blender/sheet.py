"""Expression sheet for review: every named expression, front and 3/4, for Bit and the kid.

  Blender -b -P blender/sheet.py      -> build/sheet/*.png and build/expression_sheet.png
"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
import lib, cast
from lib import PAL, R

OUT = os.path.join(lib.ROOT, "build", "sheet")
scn = lib.init(res=(600, 760))
lib.world(PAL["cream"])
lib.mk("Floor", lib.m_box("floor", (40, 40, 0.02), (0, 10, -0.01)), lib.M["floor"])

BIT_POSES = {
    "happy": ("rest", "rest"), "excited": ("cheer", "cheer"), "panic": ("flail_a", "flail_b"),
    "wail": ("up", "up"), "thinking": ("hip", "chin"), "smug": ("hip", "wag"), "frozen": ("rest", "rest"),
    "wonder": ("present", "present"), "worried": ("chin", "rest"), "sleepy": ("rest", "rest"),
}
KID_POSES = {
    "neutral": ("rest", "rest"), "curious": ("raise", "rest"), "shout": ("hip", "point_cam"),
    "happy": ("wave", "rest"), "surprised": ("rest", "rest"), "worried": ("chin", "rest"),
}
jobs = [("bit", e, v) for e in BIT_POSES for v in ("front", "3/4")] + [("kid", e, v) for e in KID_POSES for v in ("front", "3/4")]
A = lib.Anim(cuts=range(len(jobs)))
bit, kid = cast.Bit(A), cast.Kid(A)

cams = {}
for who, loc, tgt, lens in (("bit", (0, -3.3, 0.85), (0, 0, 0.66), 55), ("kid", (0, -3.1, 0.95), (0, 0, 0.8), 55)):
    cd = bpy.data.cameras.new(f"cam_{who}"); cd.lens = lens
    c = lib.mk(f"cam_{who}", cd, loc=loc)
    c.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cams[who] = c

for f, (who, e, view) in enumerate(jobs):
    ch, other = (bit, kid) if who == "bit" else (kid, bit)
    ch.place(f, (0, 0, 0), 0 if view == "front" else -35)
    other.place(f, (50, 0, 0))
    ch.expr(f, e)
    ch.reset(f); other.reset(f)
    l, r = (BIT_POSES if who == "bit" else KID_POSES)[e]
    ch.hands(f, l, r)
    if who == "bit" and e == "frozen":
        bit.tint(f, PAL["grape"])
    if who == "bit" and e in ("excited", "wonder"):
        bit.glow(f, 0.9)
    cam = cams[who]
    vis_h = 36 / cam.data.lens
    lab = lib.text(f"label_{f}", f"{e} - {view}", vis_h * 0.045, lib.M["ink_f"], parent=cam, rot=(0, 0, 0),
                   loc=(0, -vis_h * 0.43, -1.0))
    A.show(lab, 0, False); A.show(lab, f, True); A.show(lab, f + 1, False)
    m = scn.timeline_markers.new(f"j{f}", frame=f); m.camera = cam

total = len(jobs)
bit.finalize(total, lambda g: jobs[g][0] == "bit", blinks=False)
kid.finalize(total, lambda g: jobs[g][0] == "kid", blinks=False)
A.write()
scn.frame_start, scn.frame_end = 0, total - 1
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(lib.ROOT, "build", "characters.blend"))

os.makedirs(OUT, exist_ok=True)
for f in range(total):
    scn.frame_set(f)
    scn.render.filepath = os.path.join(OUT, f"s{f:02d}.png")
    bpy.ops.render.render(write_still=True)

nb = len(BIT_POSES) * 2
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "1", "-i", os.path.join(OUT, "s%02d.png"),
                "-vf", "scale=300:380,tile=8x4:padding=4:color=white", "-frames:v", "1",
                os.path.join(lib.ROOT, "build", "expression_sheet.png")], check=True)
print("sheet done", total)

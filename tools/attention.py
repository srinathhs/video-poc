"""Attention map, layer 1 of the design doc: measured signals + LLM rubric -> per-half-second attention score and flags.

Directional only. This is not a trained engagement predictor (layer 2) and not calibrated on real retention data.

  <blender python with numpy> tools/attention.py      -> build/attention.json, build/attention_thumbs/*.jpg
"""
import json, os, subprocess, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO = os.path.join(ROOT, "out", "ask_bit_ep01_short.mp4")
T = json.load(open(os.path.join(ROOT, "build", "timing.json")))
RUBRIC = json.load(open(os.path.join(ROOT, "script", "attention_rubric.json")))
FPS, N = T["fps"], T["total_frames"]
W, H = 54, 96
BIN = 12  # frames per bin (0.5 s)

# ---------------------------------------------------------------- measured signals
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", VIDEO, "-vf", f"scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                     capture_output=True, check=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)[:N]
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", VIDEO, "-ac", "1", "-ar", "48000", "-f", "s16le", "-"],
                     capture_output=True, check=True).stdout
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768

cuts = [s["start"] for s in T["shots"]]
shot_of = np.zeros(N, int)
for i, s in enumerate(T["shots"]):
    shot_of[s["start"]:s["end"]] = i

motion = np.zeros(N)
for f in range(1, len(frames)):
    if f in cuts:  # a cut is counted separately, not as motion
        motion[f] = motion[f - 1]
        continue
    motion[f] = np.abs(frames[f] - frames[f - 1]).mean()
spf = 48000 // FPS
loud = np.array([np.sqrt(np.mean(audio[f * spf:(f + 1) * spf] ** 2) + 1e-12) for f in range(N)])
speech = np.zeros(N, bool); sfx = np.zeros(N, bool)
for s in T["shots"]:
    for e in s["events"]:
        (speech if e["kind"] == "line" else sfx)[e["start"]:e["end"]] = True
since_cut = np.array([(f - max(c for c in cuts if c <= f)) / FPS for f in range(N)])


def norm(x, lo_pct=5, hi_pct=95):
    lo, hi = np.percentile(x, lo_pct), np.percentile(x, hi_pct)
    return np.clip((x - lo) / (hi - lo + 1e-9), 0, 1)


# per-shot rubric strength, with beats (devices that land at a moment) as short bumps
rub = {r["id"]: r for r in RUBRIC["shots"]}
device = np.zeros(N)
strong = []  # seconds at which a strong beat (peak >= 0.8) lands
for i, s in enumerate(T["shots"]):
    device[s["start"]:s["end"]] = rub[s["id"]]["strength"]
    for b in rub[s["id"]].get("beats", []):
        ev = next(e for e in s["events"] if e.get("tag") == b["tag"])
        f0 = ev["start"] + int(b.get("at", 0) * (ev["end"] - ev["start"]))
        if b["peak"] >= 0.8:
            strong.append(f0 / FPS)
        for f in range(max(0, f0 - 4), min(N, f0 + 18)):
            device[f] = max(device[f], min(1.0, b["peak"] * (1 - max(0, f - f0) / 18)))

m_n, a_n = norm(motion), norm(loud)
cut_fresh = np.exp(-since_cut / 1.6)
stim = 0.25 * m_n + 0.15 * a_n + 0.10 * speech + 0.15 * cut_fresh + 0.35 * device
# staleness: attention decays when a shot holds past ~3 s without a new beat
stale = np.clip((since_cut - 3.0) / 3.0, 0, 1) * (device < 0.7)
score = np.clip(stim - 0.15 * stale, 0, 1)

# ---------------------------------------------------------------- bins and flags
nb = int(np.ceil(N / BIN))
def binned(x, fn=np.mean):
    return [round(float(fn(x[i * BIN:(i + 1) * BIN])), 3) for i in range(nb)]

bins = {"t": [round(i * BIN / FPS, 2) for i in range(nb)], "motion": binned(m_n), "audio": binned(a_n),
        "speech": binned(speech.astype(float)), "sfx": binned(sfx.astype(float)), "device": binned(device),
        "cut": [int(any(i * BIN <= c < (i + 1) * BIN for c in cuts)) for i in range(nb)], "score": binned(score)}

flags = []
def flag(kind, sev, t0, t1, msg):
    flags.append({"kind": kind, "severity": sev, "t0": round(t0, 2), "t1": round(t1, 2), "msg": msg})

first_line = min(e["start"] for s in T["shots"] for e in s["events"] if e["kind"] == "line") / FPS
if first_line > 1.0:
    flag("hook", "high", 0, first_line, f"First spoken word only at {first_line:.1f} s")
hook = float(score[:int(2 * FPS)].mean())
if hook < float(np.median(score)):
    flag("hook", "medium", 0, 2.0, f"Opening 2 s score {hook:.2f} is below the video's median {float(np.median(score)):.2f}: "
         "the hook is verbal only and the first frame holds no visual promise")
for i, s in enumerate(T["shots"]):
    d = (s["end"] - s["start"]) / FPS
    if d > 4.0:
        flag("cadence", "medium", s["start"] / FPS, s["end"] / FPS, f"{s['id']} holds {d:.1f} s (rule: cut every 2-4 s)")
run = 0
for f in range(N + 1):
    quiet = f < N and score[f] < 0.32 and not speech[f]
    if quiet:
        run += 1
    elif run:
        if run >= FPS * 0.75:
            flag("dead_zone", "high" if run >= FPS * 1.5 else "medium", (f - run) / FPS, f / FPS,
                 f"{run / FPS:.1f} s with no speech and low motion")
        run = 0
beats = sorted(strong)
for a, b in zip([0.0] + beats, beats + [N / FPS]):
    if b - a > 6.0:
        flag("device_density", "medium", a, b, f"{b - a:.1f} s between strong beats (rule: one every ~5 s)")

# ---------------------------------------------------------------- thumbnails
tdir = os.path.join(ROOT, "build", "attention_thumbs")
os.makedirs(tdir, exist_ok=True)
for i, s in enumerate(T["shots"]):
    mid = (s["start"] + s["end"]) // 2
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{mid / FPS:.3f}", "-i", VIDEO, "-frames:v", "1",
                    "-vf", "scale=144:256", "-q:v", "4", os.path.join(tdir, f"{s['id']}.jpg")], check=True)

shots = [{"id": s["id"], "title": s["title"], "t0": s["start"] / FPS, "t1": s["end"] / FPS,
          "score": round(float(score[s["start"]:s["end"]].mean()), 3), **{k: v for k, v in rub[s["id"]].items() if k != "id"}}
         for s in T["shots"]]
out = {"video": "ask_bit_ep01_short.mp4", "duration": N / FPS, "median": round(float(np.median(score)), 3), "fps": FPS, "bin_s": BIN / FPS, "bins": bins,
       "shots": shots, "flags": flags, "overall": {"mean": round(float(score.mean()), 3), "hook_2s": round(hook, 3),
       "min_bin": min(bins["score"]), "loop": RUBRIC.get("loop", "")}, "personas": RUBRIC.get("personas", [])}
json.dump(out, open(os.path.join(ROOT, "build", "attention.json"), "w"), indent=1)
print(f"attention: mean {out['overall']['mean']:.2f}, hook {hook:.2f}, {len(flags)} flags")
for s in shots:
    print(f"  {s['id']} {s['t0']:5.1f}-{s['t1']:5.1f}s  {s['score']:.2f}  {s['device']}")
for fl in flags:
    print("  FLAG", fl)

# ---------------------------------------------------------------- review page (published with video.mp4 and thumbs/ beside it)
page = open(os.path.join(ROOT, "tools", "attention_map.html")).read()
page = page.replace("__DATA__", json.dumps(out).replace("</", "<\\/"))
pdir = os.path.join(ROOT, "build", "attention_map")
os.makedirs(pdir, exist_ok=True)
open(os.path.join(pdir, "index.html"), "w").write(page)
print("page:", os.path.join(pdir, "index.html"))

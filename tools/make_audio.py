#!/usr/bin/env python3
"""Stage 1 of the POC: audio is the timing master.

Reads script/episode01.json, makes scratch dialogue with macOS `say` and
sound effects with ffmpeg, lays every event on the timeline, and writes:
  build/timing.json  - shot/event frame ranges + per-frame mouth envelopes
  build/mix.wav      - the full scratch mix
  build/captions.srt - captions for the dialogue
"""
import array, hashlib, json, math, os, subprocess, sys, wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "script", "episode01.json")
BUILD = os.path.join(ROOT, "build")
AUD = os.path.join(BUILD, "audio")
SR = 48000

SFX = {
    "clunk": "aevalsrc='0.9*sin(2*PI*(150-80*t)*t)*exp(-13*t)+0.35*(random(0)*2-1)*exp(-45*t)':d=0.4:s=48000",
    "ding": "aevalsrc='0.35*sin(2*PI*1320*t)*exp(-4*t)+0.2*sin(2*PI*1980*t)*exp(-5*t)':d=0.9:s=48000",
    "whoosh": "anoisesrc=d=1.1:c=pink:a=0.5:r=48000,bandpass=f=900:w=700,afade=t=in:d=0.5,afade=t=out:st=0.55:d=0.55",
    "raspberry": "aevalsrc='0.45*sgn(sin(2*PI*72*t))*(0.6+0.4*sin(2*PI*29*t))*(1-exp(-30*t))':d=1.0:s=48000,lowpass=f=1400,afade=t=out:st=0.75:d=0.25",
    "thud": "aevalsrc='0.9*sin(2*PI*(70-25*t)*t)*exp(-7*t)+0.25*(random(0)*2-1)*exp(-30*t)':d=0.7:s=48000,lowpass=f=600",
    "glitch": "aevalsrc='0.22*sgn(sin(2*PI*if(lt(mod(t\\,0.16)\\,0.08)\\,660\\,440)*t))':d=0.9:s=48000",
    "boom": "aevalsrc='0.9*sin(2*PI*(58-22*t)*t)*exp(-3.2*t)+0.55*(random(0)*2-1)*exp(-6*t)':d=1.4:s=48000,lowpass=f=420",
    "sparkle": "aevalsrc='0.22*sin(2*PI*(1700+900*t)*t)*exp(-2.2*t)*(0.6+0.4*sin(2*PI*14*t))':d=1.3:s=48000",
}


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def read_wav(path):
    with wave.open(path, "rb") as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1
        n = w.getnframes()
        data = array.array("h", w.readframes(n))
    return data


def make_line(text, voice, out):
    if os.path.exists(out):
        return
    aiff = out[:-4] + ".aiff"
    run(["say", "-v", voice["say_voice"], "-r", str(voice["rate"]), "-o", aiff, text])
    p = voice.get("pitch", 1.0)
    af = f"aresample={SR},asetrate={int(SR*p)},aresample={SR},atempo={1/p:.4f}," if p != 1.0 else f"aresample={SR},"
    af += "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,loudnorm=I=-18:TP=-2"
    run(["ffmpeg", "-y", "-i", aiff, "-af", af, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", out])
    os.remove(aiff)


def make_sfx(name, out):
    if os.path.exists(out):
        return
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", SFX[name], "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", out])


def envelope(samples, fps):
    """Per-frame mouth-open value 0..1 from RMS, on 2s for a cartoon feel."""
    hop = SR // fps
    rms = []
    for i in range(0, len(samples), hop):
        chunk = samples[i:i + hop]
        if not chunk:
            break
        rms.append(math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 32768)
    peak = max(rms) if rms else 1
    env = [min(1.0, (r / peak) ** 0.7) if peak > 0 else 0 for r in rms]
    env = [round(env[i - i % 2], 3) for i in range(len(env))]  # hold every other frame
    env = [0 if v < 0.12 else v for v in env]
    return env


def srt_time(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def main():
    spec = json.load(open(SCRIPT))
    fps = spec["fps"]
    os.makedirs(AUD, exist_ok=True)
    t = 0.0
    shots_out, clips, captions = [], [], []
    for shot in spec["shots"]:
        start = t
        cur = t + shot.get("lead", 0.3)
        events = []
        for ev in shot["events"]:
            cur += ev.get("gap", 0.0)
            if ev["kind"] == "line":
                voice = dict(spec["voices"][ev["who"]], **{k: ev[k] for k in ("rate", "pitch") if k in ev})
                key = hashlib.sha1((ev["who"] + ev["text"] + json.dumps(voice)).encode()).hexdigest()[:10]
                path = os.path.join(AUD, f"line_{ev['who']}_{key}.wav")
                make_line(ev["text"], voice, path)
            else:
                path = os.path.join(AUD, f"sfx_{ev['name']}.wav")
                make_sfx(ev["name"], path)
            samples = read_wav(path)
            dur = len(samples) / SR
            e = {"kind": ev["kind"], "tag": ev.get("tag"), "start_s": round(cur, 3), "dur_s": round(dur, 3),
                 "start": round(cur * fps), "end": round((cur + dur) * fps), "file": os.path.relpath(path, ROOT)}
            if ev["kind"] == "line":
                e.update(who=ev["who"], text=ev["text"], env=envelope(samples, fps))
                captions.append((cur, cur + dur, ev["text"]))
            else:
                e["name"] = ev["name"]
            events.append(e)
            clips.append((path, cur))
            if ev.get("advance", True):
                cur += dur
        end = cur + shot.get("tail", 0.5)
        shots_out.append({"id": shot["id"], "title": shot["title"], "set": shot["set"],
                          "start": round(start * fps), "end": round(end * fps), "events": events})
        t = end
    # make shot boundaries contiguous in frames
    for a, b in zip(shots_out, shots_out[1:]):
        a["end"] = b["start"]
    total = shots_out[-1]["end"]
    timing = {"fps": fps, "resolution": spec["resolution"], "total_frames": total, "shots": shots_out}
    json.dump(timing, open(os.path.join(BUILD, "timing.json"), "w"), indent=1)

    # mix
    cmd = ["ffmpeg", "-y"]
    for p, _ in clips:
        cmd += ["-i", p]
    parts = [f"[{i}]adelay={int(st*1000)}:all=1[a{i}]" for i, (_, st) in enumerate(clips)]
    mix = "".join(f"[a{i}]" for i in range(len(clips)))
    fc = ";".join(parts) + f";{mix}amix=inputs={len(clips)}:normalize=0,apad,atrim=0:{total/fps:.3f},alimiter=limit=0.9[out]"
    cmd += ["-filter_complex", fc, "-map", "[out]", "-ar", str(SR), "-ac", "2", os.path.join(BUILD, "mix.wav")]
    run(cmd)

    with open(os.path.join(BUILD, "captions.srt"), "w") as f:
        for i, (a, b, text) in enumerate(captions, 1):
            f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n")

    print(f"{len(shots_out)} shots, {total} frames ({total/fps:.1f}s)")
    for s in shots_out:
        print(f"  {s['id']} {s['title']:<22} frames {s['start']:>4}-{s['end']:<4} ({(s['end']-s['start'])/fps:.1f}s)")


if __name__ == "__main__":
    main()

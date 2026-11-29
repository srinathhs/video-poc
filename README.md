# Ask Bit: video pipeline POC

A first end-to-end slice of the technical design: a script becomes a rendered, voiced, captioned **vertical short
(9:16, 1080×1920, ~30 s)** of "What if a meteor hit Earth?". Blender renders 9:16 natively: every shot is staged
and framed for vertical, nothing is cropped afterwards. Everything runs on the Mac. No API keys are needed.

```bash
./run.sh            # about 4 min on an M4 Pro, writes out/ask_bit_ep01_short.mp4
```

| Stage | File | What it does |
|---|---|---|
| Script | `script/episode01.json` | 10 short-form shots (hook in the first 2 s, a cut every 2–4 s, loop ending), dialogue, SFX cues and tags |
| Audio first | `tools/make_audio.py` | Scratch voices (macOS `say`), procedural SFX (ffmpeg), mix, captions, and `build/timing.json` with frame ranges and per-frame mouth envelopes |
| Face sprites | `tools/draw_faces.py` | Ninjago-style printed faces: eyes, brows and mouth atlases for Bit and the kid, drawn from the character sheet's vector shapes |
| Shared kit | `blender/lib.py` | Toon materials with inverted-hull outlines, mesh builders, armatures and IK helpers, cut-aware keyframing |
| Characters | `blender/cast.py` | Rigged Bit and kid (IK arms, IK legs on the kid), named hand targets, an expression library (`expr("smug")`), auto blinks and lip sync from the audio envelope |
| Expression sheet | `blender/sheet.py` | Every expression, front and 3/4, to `build/expression_sheet.png` for review |
| Build | `blender/build_episode.py` | Sets, props and the 10 shots; a `frame()` helper places subjects at fixed heights in the 9:16 frame; captions sit at 74% height, clear of the platform UI |
| Render and mux | `run.sh` | EEVEE frames, then ffmpeg to MP4 |
| Attention map | `tools/attention.py` | Measured signals (motion, sound, speech, cuts) plus a Claude rubric, scored every half second, with rule flags and a review page |

Useful while iterating:

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/sheet.py                           # expression sheet
/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_episode.py -- --stills       # key moments to build/stills
/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_episode.py -- --frames 120,300
```

`build/episode01.blend` is saved on every run. Open it to scrub the timeline, with scratch audio in the sequencer.

Not in this slice yet: final voices (OpenRouter TTS), image-generated storyboard frames, Rhubarb visemes,
text-to-motion and image-to-3D (fal.ai), and attention layers 2, 4 and 5 (a trained engagement predictor, a channel
model on real retention data, and a human panel).

## Example outputs

`examples/` holds the outputs of one full run, so you can see the results without running Blender:

| File | What it is |
|---|---|
| `ask_bit_ep01_short.mp4`, `.srt` | The 27.7 s vertical short (1080×1920) and its captions |
| `contact_sheet.png` | One frame per second of the short |
| `expression_sheet.png` | Every expression for Bit and the kid, front and 3/4 |
| `attention.json` | Per-half-second attention scores, flags and shot notes |
| `attention_map/index.html` | The attention map page: video beside the heat timeline (open it locally) |
| `blend/episode01.blend` | The full Blender scene for the short: 12 shot cameras, rigs, keyframes, with face textures and the audio mix packed in |
| `blend/characters.blend` | Bit and the kid with their rigs and expression poses, from the expression sheet |

The `.blend` files link the title font (Arial Rounded, an Apple system font) instead of packing it; without it, captions use Blender's built-in font.

The attention map is directional: measured signals plus a Claude rubric (`script/attention_rubric.json`), rebuilt with
`/Applications/Blender.app/Contents/Resources/5.3/python/bin/python3.13 tools/attention.py`.

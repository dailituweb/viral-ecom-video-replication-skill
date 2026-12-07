---
name: viral-ecom-video-replication
description: >-
  Use this skill when the user asks to 1:1 replicate, swap characters or scenes,
  fix shot continuity, upgrade beat-sync BGM, or re-edit vertical (9:16) viral
  TikTok/Reels e-commerce UGC videos using image-generator, Google Flow
  (Omni 1.2 Flash), Colab ComfyUI (MiniMax-H3 Turbo), and ffmpeg.
---

# Viral E-Commerce Video 1:1 Replication & Beat-Sync SOP

Production-tested workflow for taking a single proven vertical (`9:16`) TikTok/Reels e-commerce winning ad and generating unlimited, copyright-clean, subtitle-free, frame-accurate character/scene variants (e.g., mom + sleeping daughter, night-shift nurse, bearded dad + toddler, or even a Golden Retriever driving) with millisecond-synced viral beat-drop BGM while keeping the exact winning product demo and conversion pacing untouched.

## Included Helper Scripts

- [analyze_beats.py](./scripts/analyze_beats.py) — Extracts audio, prints `50ms` RMS energy envelopes, locates beat-stops and drop peaks, and computes exact bar period (`autocorrelation`) + `atempo` for millisecond beat alignment.
- [comfyui_batch_submit.py](./scripts/comfyui_batch_submit.py) — Resolves live ComfyUI tunnel URLs (EasyColab or direct), uploads keyframes, queues `MiniMax-H3 Turbo` 8-step video/BGM batches (with optional `--front` priority insertion that preserves existing queue items), downloads outputs, and builds timestamped contact sheets.
- [splice_and_mix.py](./scripts/splice_and_mix.py) — Performs exact `30fps` frame-count shot replacement (`trim=start_frame:end_frame`), applies the **Reverse-Generation Trick** (`reverse`), mixes beat-synced BGM (`-14 LUFS`, seamless bar loop, clean outro fade), and renders a 6-frame QA strip.

---

## Phase 1: Deconstruct the Winning Source Video

1. **Extract Exact Cut Boundaries (`30fps`)**:
   - Run scene-cut detection (`ffmpeg -i source.mp4 -vf "select=gt(scene,0.25),showinfo" -f null -`) to map every shot's exact frame range (`start_frame..end_frame`).
   - Separate **replaceable hook/hero character shots** (typically `0.00–4.80s` pain-point interior cuts + `12.87–14.70s` closing hero shot) from **reusable product-proof shots** (`4.80–12.87s` unboxing, film-peel, installation, daytime/nighttime glare proofs).
2. **Wardrobe & Hand-Continuity Planning**:
   - Inspect close-up hands/sleeves in the reusable product-demo segment (e.g., denim sleeve + white smartwatch). Match the new persona's outer layer and wrist accessory so transitions into product close-ups stay 100% seamless without regenerating product demos.

---

## Phase 2: Visual Continuity & Character Realism Rules

1. **Master Framing Anchor**:
   - Generate and visually approve **one** master `9:16` opening keyframe first (raw candid smartphone dashcam/UGC look, bare-faced natural texture, zero AI gloss, zero watermarks/subtitles).
   - Anchor EVERY subsequent interior keyframe edit directly to this master keyframe so camera angle, mirror, seats, dashboard, and character identity stay locked pixel-for-pixel.

2. **Same-Scene Secondary Character Persistence**:
   - Any secondary character established in an interior scene (e.g., a sleeping toddler hugging a teddy bear in a rear child car seat) **MUST remain visible in every subsequent interior cut of that same event**. Never let background passengers vanish between cuts.

3. **Natural Independent Reactions (Zero Staged Mirroring)**:
   - Secondary characters react independently to physical reality rather than copying the driver's gesture:
     - *Brief glare cut*: Driver winces and shields eyes; sleeping child in the backseat **remains peacefully asleep with arms resting down** (never mirror the eye-shield gesture).
     - *Impact / off-road bushes cut*: Sudden physical jolt wakes the child up startled, bouncing dynamically against the 5-point harness straps clutching their plush toy/straps.

4. **High-Energy Physical Dynamics for Danger/Impact Shots**:
   - Explicitly prompt and verify **strong multi-bounce vertical + lateral body pitching**, flying hair/ears/lanyards, hands wrestling the steering wheel, headlight-lit exterior foliage motion blur against the side window, red brake-light glow in the rear glass, and authentic handheld cabin shake. Reject stiff takes.

5. **Exact Split-Second Pose Matching — The Reverse-Generation Trick**:
   - When a fast `0.5–1.0s` cut must land 1:1 on an exact target pose (head-turn direction, diagonal forearm angle, back-of-hand/ring orientation, crisp shadow cutoff) and the I2V model only conditions on `first_frame`:
     1. Use `image-generator` with both the master anchor and the exact pose reference to create the **1:1 target end-frame** (keeping any sleeping background passenger motionless).
     2. Prompt I2V starting **from that target end-frame** to reverse the motion cleanly back into the opening squinting expression (e.g., swiftly dropping the hand/paw from the eyes toward the steering wheel while background characters stay still).
     3. Apply ffmpeg `reverse` to the clean motion slice (`splice_and_mix.py --reverse`) so forward playback sweeps naturally and lands **100% pixel-exact** on the required target pose.

---

## Phase 3: Fast Multi-Take I2V Rendering (Colab ComfyUI / Google Flow)

- Always generate **2–3 takes per critical shot** (`608×1056`, 8-step `MiniMax-H3 Turbo` on A100-40GB takes ~20–25s/clip), then scale/crop cleanly to `720×1280` (`scale=720:1280:force_original_aspect_ratio=increase:flags=lanczos,crop=720:1280,setsar=1`).
- Always resolve the live ComfyUI tunnel `public_url` dynamically from EasyColab (`GET /minimax_api/comfyui/status`) rather than hardcoding expired tunnel URLs.
- To prioritize a short batch without wiping an existing queue, submit via `POST /prompt` with `"front": true` (see `comfyui_batch_submit.py --front`).
- Inspect timestamped contact sheets (`4–6 fps` grids) for every candidate before selecting the cleanest motion window.
- Never use shell `sleep` loops for async renders; use scheduled wakeup timers.

---

## Phase 4: Viral Beat-Sync BGM (`强卡点配乐`)

1. **Zero Slow Intros, Pure Instrumental Hook**:
   - Never use slow piano intros or unintended vocals/lyrics unless explicitly requested.
   - Generate 3 distinct `120–128 BPM` pure-instrumental styles in parallel (e.g., **Stomp-Clap → Electro Drop**, **Hard Trap-Pop**, **Future-Bounce / Slap-House**; on `MiniMax-H3 Turbo`, dummy `256×256` with `length=362` produces `15.1s` `32 kHz` stereo audio in ~25s/track).
   - Required structure: immediate punchy downbeat at `0.00s`, rhythmic hits through pain-point cuts, rising snare/sweep through unboxing (`4.80–8.40s`), crisp `0.20s` near-silent beat-stop pause, and an explosive full-spectrum beat drop right at the solution reveal (`8.60s`).

2. **Mandatory Auditory QA + Millisecond Alignment**:
   - Extract MP3s and **actually listen to every candidate** (never pick by waveform alone; reject unintended singing or weak grooves).
   - Run `python3 scripts/analyze_beats.py <track.mp4> --drop-target 8.60` to measure `50ms` RMS peaks, locate exact intro attack & drop timestamps, compute exact `atempo`, and find the exact 1-bar autocorrelation loop period if seamless extension is needed.
   - Normalize to `-14 LUFS` (`loudnorm=I=-14:TP=-1.0:LRA=11`) with a smooth `0.55s` end fade-out (`48 kHz` stereo `192k` AAC, `-movflags +faststart`).

---

## Phase 5: Frame-Accurate Splicing, Verification & Cleanup

1. **Zero-Drift Assembly**:
   - When swapping individual shots inside an already beat-synced video, match **exact frame counts (`30fps`)** via `trim=start_frame:end_frame` and `-c:a copy` so total duration (`e.g. 441 frames = 14.700s`) and audio sync never drift by even a single frame.
2. **Sight + Sound Final QA**:
   - Inspect the final assembled `.mp4` (both sight and sound) PLUS a 6-frame progression strip of any `0.5–1.0s` action cut before delivery.
3. **Strict Cleanup Policy**:
   - **Always delete** temporary scratch clips, contact sheets, extracted WAV/MP3 fragments, and intermediate files once verified.
   - **NEVER delete** complete assembled `.mp4` deliverables or archived reference keyframe folders (`flow_keyframes_*/`).

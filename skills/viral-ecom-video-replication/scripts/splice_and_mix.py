#!/usr/bin/env python3
"""
Frame-exact 30fps vertical (720x1280) video segment splicer & -14 LUFS
beat-sync BGM mixer, with native support for the Reverse-Generation Trick.

Usage:
    python3 splice_and_mix.py --plan plan.json --output final.mp4

Example plan.json:
{
  "base_video": "/path/to/template_441f.mp4",
  "width": 720,
  "height": 1280,
  "fps": 30,
  "segments": [
    {"src": "/path/to/s1_open.mp4", "start": 0.00, "end": 1.45, "target_frames": 40},
    {"base_frames": [40, 74]},
    {"src": "/path/to/s3_rev.mp4", "start": 0.00, "end": 0.85, "reverse": true, "target_frames": 17},
    {"base_frames": [91, 116]},
    {"src": "/path/to/s5_bushes.mp4", "start": 0.45, "end": 1.65, "target_frames": 28},
    {"base_frames": [144, 386]},
    {"src": "/path/to/s11_day.mp4", "start": 0.40, "end": 2.70, "target_frames": 55}
  ],
  "audio": {
    "mode": "copy_base"
  }
}
"""

import argparse
import json
import subprocess


def main():
    parser = argparse.ArgumentParser(description="Frame-exact shot splicer & beat-sync BGM mixer")
    parser.add_argument("--plan", required=True, help="JSON edit plan")
    parser.add_argument("--output", required=True, help="Final output MP4 path")
    parser.add_argument("--qa-strip", default=None, help="Optional output JPG for 6-frame QA strip of a fast cut")
    parser.add_argument("--qa-start", type=float, default=2.467, help="QA strip start timestamp (s)")
    parser.add_argument("--qa-dur", type=float, default=0.567, help="QA strip duration (s)")
    args = parser.parse_args()

    plan = json.load(open(args.plan))
    w = plan.get("width", 720)
    h = plan.get("height", 1280)
    fps = plan.get("fps", 30)

    inputs = ["-i", plan["base_video"]]
    src_map = {}
    for seg in plan["segments"]:
        if "src" in seg and seg["src"] not in src_map:
            src_map[seg["src"]] = len(inputs) // 2
            inputs += ["-i", seg["src"]]

    audio_cfg = plan.get("audio", {"mode": "copy_base"})
    bgm_idx = None
    if audio_cfg.get("mode") == "bgm":
        bgm_idx = len(inputs) // 2
        inputs += ["-i", audio_cfg["src"]]

    filters = []
    v_labels = []
    total_frames = 0
    for idx, seg in enumerate(plan["segments"]):
        lbl = f"v{idx}"
        v_labels.append(f"[{lbl}]")
        if "base_frames" in seg:
            sf, ef = seg["base_frames"]
            filters.append(f"[0:v]trim=start_frame={sf}:end_frame={ef},setpts=PTS-STARTPTS[{lbl}]")
            total_frames += ef - sf
        else:
            in_i = src_map[seg["src"]]
            st, en = seg["start"], seg["end"]
            tf = seg["target_frames"]
            total_frames += tf
            target_dur = tf / float(fps)
            speed_factor = target_dur / max(1e-6, (en - st))
            rev_clause = ",reverse" if seg.get("reverse") else ""
            filters.append(
                f"[{in_i}:v]trim=start={st:.4f}:end={en:.4f},setpts=PTS-STARTPTS{rev_clause},"
                f"setpts=(PTS-STARTPTS)*{speed_factor:.6f},"
                f"fps={fps},trim=start_frame=0:end_frame={tf},setpts=PTS-STARTPTS,"
                f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={w}:{h},setsar=1[{lbl}]"
            )

    filters.append(f"{''.join(v_labels)}concat=n={len(v_labels)}:v=1:a=0,format=yuv420p[vout]")

    total_dur = total_frames / float(fps)
    cmd = ["ffmpeg", "-y", "-loglevel", "warning", *inputs]

    if audio_cfg.get("mode") == "bgm":
        trim_st = audio_cfg.get("trim_start", 0.0)
        atempo = audio_cfg.get("atempo", 1.0)
        fade_d = audio_cfg.get("fade_out", 0.55)
        fade_st = max(0.0, total_dur - fade_d)
        if "loop_split" in audio_cfg and "loop_from" in audio_cfg:
            ts, tf_l = audio_cfg["loop_split"], audio_cfg["loop_from"]
            end_s = audio_cfg.get("source_end", 15.05)
            filters.append(
                f"[{bgm_idx}:a]asplit=2[a1][a2];"
                f"[a1]atrim=start={trim_st:.4f}:end={ts:.4f},asetpts=PTS-STARTPTS[ap1];"
                f"[a2]atrim=start={tf_l:.4f}:end={end_s:.4f},asetpts=PTS-STARTPTS[ap2];"
                f"[ap1][ap2]acrossfade=d=0.03:c1=tri:c2=tri,"
                f"atempo={atempo:.6f},atrim=start=0:end={total_dur:.4f},asetpts=PTS-STARTPTS,"
                f"loudnorm=I=-14:TP=-1.0:LRA=11,afade=t=out:st={fade_st:.3f}:d={fade_d:.3f}[aout]"
            )
        else:
            filters.append(
                f"[{bgm_idx}:a]atrim=start={trim_st:.4f},asetpts=PTS-STARTPTS,"
                f"atempo={atempo:.6f},atrim=start=0:end={total_dur:.4f},asetpts=PTS-STARTPTS,"
                f"loudnorm=I=-14:TP=-1.0:LRA=11,afade=t=out:st={fade_st:.3f}:d={fade_d:.3f}[aout]"
            )
        cmd += [
            "-filter_complex", ";".join(filters),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest", args.output,
        ]
    else:
        cmd += [
            "-filter_complex", ";".join(filters),
            "-map", "[vout]", "-map", "0:a:0",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "copy", "-movflags", "+faststart", args.output,
        ]

    subprocess.run(cmd, check=True)
    print(f"Assembled {args.output} ({total_frames} frames @ {fps}fps = {total_dur:.3f}s)")

    if args.qa_strip:
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", f"{args.qa_start:.3f}", "-t", f"{args.qa_dur:.3f}",
                "-i", args.output, "-vf", "fps=10,scale=270:-1,tile=6x1", "-frames:v", "1", args.qa_strip,
            ],
            check=True,
        )
        print(f"Saved QA progression strip -> {args.qa_strip}")


if __name__ == "__main__":
    main()

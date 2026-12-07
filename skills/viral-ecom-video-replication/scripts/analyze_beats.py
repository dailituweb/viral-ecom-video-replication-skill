#!/usr/bin/env python3
"""
Analyze 50ms RMS energy envelopes, detect beat-stops / main drop peaks,
and compute exact atempo & autocorrelation bar-loop boundaries for
millisecond-accurate TikTok/Reels beat-sync BGM alignment.

Usage:
    python3 analyze_beats.py track.mp4 --drop-target 8.60 --intro-attack 0.04
"""

import argparse
import math
import os
import struct
import subprocess
import tempfile
import wave


def extract_mono_wav(src_path: str, wav_path: str, sr: int = 16000) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", src_path, "-vn", "-ac", "1", "-ar", str(sr), wav_path,
        ],
        check=True,
    )


def compute_rms_envelope(samples, sr: int, win_sec: float):
    win = int(sr * win_sec)
    out = []
    for i in range(0, len(samples) - win, win):
        seg = samples[i : i + win]
        rms = math.sqrt(sum(x * x for x in seg) / len(seg)) / 32768.0
        out.append((i / sr, rms))
    return out


def detect_bar_period(samples, sr: int, start_sec: float, min_bar=1.60, max_bar=2.30):
    win = int(sr * 0.01)  # 10ms resolution
    start_idx = int(sr * start_sec)
    env = []
    for i in range(start_idx, len(samples) - win, win):
        seg = samples[i : i + win]
        env.append(math.sqrt(sum(x * x for x in seg) / len(seg)))
    best_lag, best_corr = 0, -1.0
    for lag in range(int(min_bar * 100), min(int(max_bar * 100), len(env) // 2)):
        m = len(env) - lag
        if m <= 10:
            break
        num = sum(env[i] * env[i + lag] for i in range(m))
        den = math.sqrt(
            sum(env[i] ** 2 for i in range(m))
            * sum(env[i + lag] ** 2 for i in range(m))
            + 1e-9
        )
        corr = num / den
        if corr > best_corr:
            best_corr, best_lag = corr, lag
    bar_sec = best_lag * 0.01
    bpm = 240.0 / bar_sec if bar_sec > 0 else 0.0
    return bar_sec, bpm, best_corr


def main():
    parser = argparse.ArgumentParser(description="50ms RMS beat-drop & bar-loop analyzer")
    parser.add_argument("input", help="Path to source audio or video file (.mp4/.mp3/.wav)")
    parser.add_argument("--drop-target", type=float, default=8.60, help="Target video timestamp (s) for main beat drop")
    parser.add_argument("--drop-time", type=float, default=None, help="Manual drop timestamp (s) in source track")
    parser.add_argument("--intro-attack", type=float, default=0.04, help="Leading silence to trim (s)")
    parser.add_argument("--video-dur", type=float, default=14.70, help="Total target video duration (s)")
    parser.add_argument("--window", type=float, default=0.05, help="RMS window in seconds (default 0.05)")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as td:
        wav_path = os.path.join(td, "mono.wav")
        extract_mono_wav(args.input, wav_path)
        with wave.open(wav_path, "rb") as w:
            sr, n = w.getframerate(), w.getnframes()
            samples = struct.unpack(f"<{n}h", w.readframes(n))

    dur = n / sr
    env = compute_rms_envelope(samples, sr, args.window)
    print(f"=== {os.path.basename(args.input)} | duration={dur:.2f}s | window={args.window*1000:.0f}ms ===")

    # Print full 50ms profile for drop inspection
    best_jump = (0.0, 0.0)
    for idx, (t, r) in enumerate(env):
        bar = "#" * int(r * 45)
        marker = ""
        if idx >= 2 and 6.0 <= t <= 12.5:
            prev_min = min(env[idx - 1][1], env[idx - 2][1])
            jump = r - prev_min
            if jump > best_jump[1]:
                best_jump = (t, jump)
            if jump > 0.18:
                marker = " <-- SHARP DROP CANDIDATE"
        print(f"  {t:5.2f}s | {r:.3f} | {bar}{marker}")

    drop_t = args.drop_time if args.drop_time is not None else best_jump[0]
    atempo = (drop_t - args.intro_attack) / args.drop_target if args.drop_target > 0 else 1.0
    print("\n--- Alignment Recommendation ---")
    print(f"Detected/Selected drop timestamp : {drop_t:.2f}s")
    print(f"Trim start (intro attack)        : {args.intro_attack:.2f}s")
    print(f"Target drop in video             : {args.drop_target:.2f}s")
    print(f"Exact atempo multiplier          : {atempo:.6f}")

    avail_after = (dur - drop_t) / atempo
    needed_after = args.video_dur - args.drop_target
    print(f"Audio remaining after drop       : {avail_after:.2f}s (needed: {needed_after:.2f}s)")

    if drop_t + 3.0 < dur:
        bar_sec, bpm, corr = detect_bar_period(samples, sr, drop_t)
        print(f"Drop 1-bar period (autocorr)     : {bar_sec:.2f}s (~{bpm:.1f} BPM, corr={corr:.3f})")
        if avail_after < needed_after and bar_sec > 0:
            t_split = min(dur - 0.15, drop_t + 2 * bar_sec)
            t_loop = t_split - bar_sec
            print(
                f"Suggested seamless loop filter   : "
                f"A=[{args.intro_attack:.2f}..{t_split:.2f}s] acrossfade(0.03s) -> B=[{t_loop:.2f}..{dur-0.05:.2f}s]"
            )


if __name__ == "__main__":
    main()

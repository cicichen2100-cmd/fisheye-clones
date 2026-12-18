#!/usr/bin/env python3
"""将整片或按顺序排列的三段视频合成一条 12 秒竖片。"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


MUSIC = Path(__file__).resolve().parents[1] / "assets" / "motion.mp4"
CHECKS = (15, 83, 94, 110, 116, 141, 186, 216, 225, 243, 270, 300, 309, 324, 357)
SOUND = "aresample=48000,atrim=end_sample=576000,asetpts=N/SR/TB"


def encoder():
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            raise ValueError("请提供 FFmpeg 或设置 FFMPEG 环境变量。") from None
    return exe


def run(exe, *args):
    job = subprocess.run([exe, "-hide_banner", "-nostdin", "-nostats", "-n",
                          "-xerror", *args], capture_output=True, timeout=300)
    log = job.stderr.decode("utf-8", "replace")
    if job.returncode:
        raise ValueError(log.strip()[-850:] or "FFmpeg 处理失败。")
    return log, job.stdout


def footage(exe, path):
    # Use displayed dimensions after autorotation. Keep real timestamps for VFR.
    log, _ = run(exe, "-i", path, "-map", "0:v:0", "-vf", "settb=AVTB,showinfo",
                 "-vsync", "passthrough", "-f", "null", "-")
    rows = re.findall(r"\[Parsed_showinfo_.*?\] +n: *\d+ +pts: *(-?\d+) .*?"
                      r" sar:(\d+)/(\d+) s:(\d+)x(\d+)", log)
    if len(rows) < 2 or len({r[1:] for r in rows}) != 1:
        raise ValueError(f"{path.name} 需要至少两帧且画幅恒定。")
    pts = [int(row[0]) for row in rows]
    if any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError(f"{path.name} 时间戳异常。")
    x, y, width, height = map(int, rows[0][1:])
    ratio = width / height * (x / y if x and y else 1)
    if abs(ratio * 16 / 9 - 1) > 0.015:
        raise ValueError(f"{path.name} 与 9:16 相差超过 1.5%，请先调整构图。")
    return pts, ratio


def retime(index, count, pts, ratio):
    # Map first and last frames exactly. One extra frame flushes fps before trim.
    span = pts[-1] - pts[0]
    stretch = f"(PTS-STARTPTS)*{count-1}*1000000/(30*{span})"
    clock = (f"if(eq(N,{len(pts)}),{count+1}/30/TB,"
             f"if(eq(N,0),0,max(33333,round({stretch}))))")
    w = 2 * math.ceil(max(360, 640 * ratio) - 1e-8)
    h = 2 * math.ceil(max(640, 360 / ratio) - 1e-8)
    return (f"[{index}:v:0]tpad=stop=1:stop_mode=clone,settb=AVTB,setpts='{clock}',"
            f"fps=30,trim=end_frame={count},scale={w}:{h}:flags=lanczos,"
            f"setsar=1,crop=720:1280,format=yuv420p,showinfo@seg{index}[s{index}]")


def check_audio(exe, path):
    try:
        _, pcm = run(exe, "-i", path, "-map", "0:a:0", "-af", SOUND,
                     "-ac", "1", "-f", "s16le", "pipe:1")
    except ValueError as exc:
        if "matches no streams" in str(exc):
            raise ValueError(f"{path.name} 中没有音轨。") from None
        raise
    if len(pcm) != 576000 * 2:
        raise ValueError(f"{path.name} 的第一条音轨不足 12 秒。")


def finish(args):
    if len(args.clips) not in (1, 3):
        raise ValueError("请传入一条整片或按顺序排列的三段视频。")
    for path, suffixes in [(args.out, (".mp4",)), (args.review, (".jpg", ".jpeg"))]:
        if path and (path.suffix.lower() not in suffixes or path.exists() or path.is_symlink()):
            raise ValueError(f"需要未占用的 {suffixes[0]} 输出路径，收到 {path}。")
    exe = encoder()
    music = None if args.mute else args.audio or MUSIC
    for path in args.clips + ([music] if music else []):
        if not path.is_file():
            raise ValueError(f"找不到本地文件 {path}。")
    sizes = [360] if len(args.clips) == 1 else [116, 109, 135]
    inputs, filters, speeds = [], [], []
    for i, (path, count) in enumerate(zip(args.clips, sizes)):
        pts, ratio = footage(exe, path.resolve())
        speeds.append(round((pts[-1] - pts[0]) * 30 / (1e6 * (count - 1)), 3))
        inputs.extend(["-threads", "2", "-i", path.resolve()])
        filters.append(retime(i, count, pts, ratio))
    n = len(sizes)
    filters.append("".join(f"[s{i}]" for i in range(n)) +
                   f"concat=n={n}:v=1:a=0,settb=1/30,setpts=N[v]")
    audio = ["-an"]
    if music:
        check_audio(exe, music.resolve())
        inputs.extend(["-i", music.resolve()])
        audio = ["-map", f"{n}:a:0", "-af", SOUND, "-c:a", "aac", "-b:a", "192k"]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        movie = Path(temp).resolve() / "movie.mp4"
        log, _ = run(exe, *inputs, "-filter_complex_threads", "2", "-filter_complex",
                     ";".join(filters), "-map", "[v]", *audio, "-map_metadata", "-1",
                     "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-r", "30",
                     "-pix_fmt", "yuv420p", "-movflags", "+faststart", movie)
        for i, count in enumerate(sizes):
            times = re.findall(rf"\[showinfo@seg{i} .*?\] +n: *\d+ +pts: *(\d+)", log)
            if list(map(int, times)) != list(range(count)):
                raise ValueError(f"第 {i+1} 段帧数或时间轴错误。")
        ticks, _ = footage(exe, movie)
        if len(ticks) != 360 or any(abs(t - i * 1e6 / 30) > 2 for i, t in enumerate(ticks)):
            raise ValueError("成片时间轴错误，应为 30 fps、360 帧。")
        if music:
            check_audio(exe, movie)
        files = [(movie, args.out)]
        if args.review:
            sheet = movie.with_suffix(".jpg")
            select = "+".join(f"eq(n,{t})" for t in CHECKS)
            run(exe, "-i", movie, "-vf",
                f"select='{select}',scale=216:384,tile=5x3:padding=3:margin=3",
                "-frames:v", "1", "-q:v", "2", "-update", "1", sheet)
            files.append((sheet, args.review))
        for src, dst in files:
            dst.parent.mkdir(parents=True, exist_ok=True)
            with src.open("rb") as reader, dst.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
    return dict(status="success", output=str(args.out), frames=360, fps=30, seconds=12,
                audio=str(music) if music else None, speed=speeds,
                review=str(args.review) if args.review else None,
                review_frames=CHECKS if args.review else [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--review", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--audio", type=Path, help="使用该文件第一条音轨的前 12 秒。")
    group.add_argument("--mute", action="store_true", help="输出静音视频。")
    try:
        print(json.dumps(finish(parser.parse_args()), ensure_ascii=False))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(json.dumps(dict(status="failed", error=str(error)), ensure_ascii=False))
        raise SystemExit(1)

"""赛事演示录制器：屏幕采集 → ffmpeg → MP4（流式，内存安全）。

抓屏实际速度可能低于目标 fps（高分辨率 CPU 吃紧）。若直接按目标 fps 编码，
视频会被加速、页面计时器快进。本实现：
  1) 边抓边写临时视频（按目标 fps）；
  2) 记录真实抓屏耗时，抓完用 setpts 把时长校正回真实时间。

依赖：mss + imageio-ffmpeg（自带 ffmpeg 二进制）。

用法：python scripts/recorder.py --out demo/demo.mp4 --duration 108 --fps 15 --scale 0.5
"""
from __future__ import annotations

import argparse
import os
import subprocess
import time

import mss
import numpy as np
import imageio_ffmpeg


def _grab_size(monitor_idx: int, scale: float):
    with mss.mss() as sct:
        mon = sct.monitors[monitor_idx]
        w, h = mon["width"], mon["height"]
    w, h = int(w * scale), int(h * scale)
    return w - w % 2, h - h % 2


def record(out: str, duration: float, fps: int, monitor_idx: int = 1, scale: float = 1.0):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    w, h = _grab_size(monitor_idx, scale)
    tmp = os.path.splitext(out)[0] + ".raw.mp4"

    # 阶段1：流式抓屏写入临时视频
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-", "-an", "-c:v", "libx264",
        "-preset", "ultrafast", "-crf", "26",
        "-pix_fmt", "yuv420p", tmp,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    n_frames = int(duration * fps)
    interval = 1.0 / fps
    start = time.time()
    written = 0
    with mss.mss() as sct:
        mon = sct.monitors[monitor_idx]
        for i in range(n_frames):
            t0 = time.time()
            raw = sct.grab(mon)
            frame = np.frombuffer(raw.bgra, dtype=np.uint8).reshape(raw.height, raw.width, 4)
            frame = frame[:, :, [2, 1, 0]]  # BGRA -> RGB
            if scale != 1.0:
                step = max(1, int(round(1 / scale)))
                frame = frame[::step, ::step]
            frame = frame[:h, :w]
            try:
                proc.stdin.write(frame.tobytes())
                written += 1
            except BrokenPipeError:
                break
            dt = time.time() - t0
            if dt < interval:
                time.sleep(interval - dt)
            if (i + 1) % 300 == 0:
                print(f"  抓帧 {i+1}/{n_frames} ({time.time()-start:.0f}s)", flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace")
    if proc.wait() != 0:
        raise RuntimeError(f"临时编码失败: {err[-400:]}")
    real_elapsed = time.time() - start
    print(f"  实际 {written} 帧 / {real_elapsed:.1f}s", flush=True)

    # 阶段2：按真实耗时校正播放速度（setpts），避免计时器快进
    raw_dur = written / fps
    ratio = real_elapsed / raw_dur if raw_dur > 0 else 1.0
    cmd2 = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", tmp, "-vf", f"setpts={ratio:.6f}*PTS",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out,
    ]
    proc2 = subprocess.run(cmd2, capture_output=True, text=True)
    if proc2.returncode != 0:
        raise RuntimeError(f"校正编码失败: {proc2.stderr[-400:]}")
    if os.path.exists(tmp):
        os.remove(tmp)
    size = os.path.getsize(out) / 1024 / 1024
    print(f"完成: {out} — 视频时长≈{real_elapsed:.0f}s / {size:.2f} MB", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="demo/demo.mp4")
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--duration", type=float, default=108)
    ap.add_argument("--monitor", type=int, default=1)
    ap.add_argument("--scale", type=float, default=0.5)
    args = ap.parse_args()
    record(args.out, args.duration, args.fps, args.monitor, args.scale)


if __name__ == "__main__":
    main()

"""一键录制赛事演示：启动全新 kiosk 驾驶舱（计时从0开始）→ 录制 → 收尾。

全程单进程驱动，录制期间不与其它窗口交互，避免焦点切换污染画面。

用法：python scripts/record_demo.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time

import imageio_ffmpeg

from recorder import record

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file:///E:/workbuddy/2026-12-08-19-17-51/lceda-nilm-agent/demo/cockpit.html"
OUT = os.path.join(HERE, "..", "demo", "demo.mp4")
PROFILE = os.path.join(os.environ.get("TEMP", "."), "edge-record-fresh")


def main():
    # 1) 清理旧 profile，确保全新会话（计时器从 00:00 开始）
    if os.path.isdir(PROFILE):
        shutil.rmtree(PROFILE, ignore_errors=True)
    time.sleep(1)

    # 2) 启动全新 kiosk 全屏窗口
    args = [
        EDGE, "--kiosk", "--new-window",
        f"--user-data-dir={PROFILE}",
        "--no-first-run", "--no-default-browser-check", "--disable-sync",
        "--disable-features=Translate,msEdgeSplitScreen",
        "--disable-extensions", "--start-maximized", URL,
    ]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"kiosk 已启动 pid={proc.pid}，等待页面加载与计时归零...", flush=True)
    time.sleep(7)

    # 3) 录制（驾驶舱总时长约 107s，录 108s 覆盖全部场景）
    #    scale=0.5 → 1280x720，抓屏更快、体积更小，且时长校正避免快进
    record(OUT, duration=108, fps=15, scale=0.5)

    # 4) 收尾：关闭 kiosk
    proc.terminate()
    print("录制完成，kiosk 已关闭。", flush=True)


if __name__ == "__main__":
    main()

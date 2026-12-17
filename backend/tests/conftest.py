"""Pytest configuration and shared synthetic media helpers for TRACER Pipeline A tests."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Callable, Tuple

import cv2
import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("YOLO_CONFIG_DIR", str(BACKEND_DIR / ".ultralytics"))


def create_synthetic_mp4(
    out_path: Path,
    *,
    width: int = 640,
    height: int = 360,
    fps: float = 10.0,
    frame_count: int = 30,
    draw_frame_fn: Callable[[np.ndarray, int], None] | None = None,
) -> Path:
    """Create a valid MP4 file using OpenCV VideoWriter for testing."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
    assert writer.isOpened(), f"Failed to open VideoWriter for {out_path}"
    try:
        for idx in range(frame_count):
            frame = np.full((height, width, 3), 210, dtype=np.uint8)
            if draw_frame_fn is not None:
                draw_frame_fn(frame, idx)
            writer.write(frame)
    finally:
        writer.release()
    assert out_path.exists() and out_path.stat().st_size > 0
    return out_path


def create_real_subject_mp4(
    out_path: Path,
    *,
    width: int = 1280,
    height: int = 720,
    fps: float = 10.0,
    total_frames: int = 70,
) -> Path:
    """
    Create an MP4 where a real photo patch from ultralytics assets (person)
    slides vertically across y=150..550 so YOLO11n detects a real person
    moving across zone boundaries while background remains static.
    """
    import ultralytics

    asset_img_path = Path(ultralytics.__file__).resolve().parent / "assets" / "zidane.jpg"
    src = cv2.imread(str(asset_img_path))
    assert src is not None, f"Missing ultralytics sample image: {asset_img_path}"

    # Crop a clear standing person region and scale to realistic CCTV size
    patch = cv2.resize(src[:, 100:560], (160, 240), interpolation=cv2.INTER_AREA)
    ph, pw = patch.shape[:2]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
    assert writer.isOpened()
    try:
        background = np.full((height, width, 3), 205, dtype=np.uint8)
        # Add subtle static floor texture so it resembles a real background
        cv2.rectangle(background, (80, 120), (width - 80, height - 40), (190, 190, 195), 2)
        for idx in range(total_frames):
            frame = background.copy()
            # Keep subject moving from y_top=60 down to y_top=360 (footpoint crosses y=400!)
            progress = idx / max(1, total_frames - 1)
            x_left = 420
            y_top = int(60 + progress * 300)
            y_bot = min(height, y_top + ph)
            x_right = min(width, x_left + pw)
            frame[y_top:y_bot, x_left:x_right] = patch[: y_bot - y_top, : x_right - x_left]
            writer.write(frame)
    finally:
        writer.release()
    return out_path

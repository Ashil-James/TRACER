from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2

logger = logging.getLogger(__name__)


class InvalidVideoError(Exception):
    """Raised when OpenCV cannot open or decode a video file."""


@dataclass(frozen=True)
class VideoMetadata:
    fps: float
    duration_sec: float
    width: int
    height: int
    frame_count: int
    thumbnail_path: Optional[Path] = None


def extract_video_metadata(
    video_path: Path,
    thumbnail_path: Optional[Path] = None,
    jpeg_quality: int = 90,
) -> VideoMetadata:
    """
    Open the MP4 with OpenCV, verify at least one readable frame, extract FPS,
    resolution, frame count, and duration, and optionally write a preview thumbnail.
    """
    if not video_path.exists() or not video_path.is_file():
        raise InvalidVideoError(f"Video file not found: {video_path}")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        cap.release()
        raise InvalidVideoError(f"OpenCV could not open video container: {video_path.name}")

    try:
        ret, first_frame = cap.read()
        if not ret or first_frame is None or first_frame.size == 0:
            raise InvalidVideoError(
                f"Video '{video_path.name}' contains no readable frames."
            )

        height, width = int(first_frame.shape[0]), int(first_frame.shape[1])
        prop_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        prop_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        if prop_w > 0 and prop_h > 0:
            width, height = prop_w, prop_h

        raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        raw_count = int(round(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))

        frame_count = raw_count
        if frame_count <= 0:
            # Fallback: scan frames if container header lacks frame count
            counted = 1
            while True:
                ok, _ = cap.read()
                if not ok:
                    break
                counted += 1
            frame_count = counted

        if math.isnan(raw_fps) or math.isinf(raw_fps) or raw_fps <= 0.0 or raw_fps > 240.0:
            logger.warning(
                "Invalid FPS %.3f reported for %s; falling back to 30.0 FPS.",
                raw_fps,
                video_path.name,
            )
            fps = 30.0
        else:
            fps = round(raw_fps, 4)

        duration_sec = round(frame_count / fps, 3)

        saved_thumb: Optional[Path] = None
        if thumbnail_path is not None:
            thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
            ok = cv2.imwrite(
                str(thumbnail_path),
                first_frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)],
            )
            if ok and thumbnail_path.exists() and thumbnail_path.stat().st_size > 0:
                saved_thumb = thumbnail_path
            else:
                logger.warning("Failed to write preview thumbnail to %s", thumbnail_path)

        return VideoMetadata(
            fps=fps,
            duration_sec=duration_sec,
            width=width,
            height=height,
            frame_count=frame_count,
            thumbnail_path=saved_thumb,
        )
    finally:
        cap.release()

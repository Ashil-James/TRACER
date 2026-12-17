from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class MotionResult:
    has_motion: bool
    motion_ratio: float
    foreground_pixels: int
    total_pixels: int
    is_warmup: bool


class MotionFilter:
    """OpenCV MOG2 background subtraction filter with noise removal and warmup handling."""

    def __init__(
        self,
        *,
        history: int = 500,
        var_threshold: float = 25.0,
        detect_shadows: bool = True,
        motion_threshold: float = 0.004,
        warmup_frames: int = 5,
        downscale_width: int = 640,
        morph_kernel_size: int = 3,
    ) -> None:
        self.motion_threshold = float(motion_threshold)
        self.warmup_frames = max(0, int(warmup_frames))
        self.downscale_width = max(64, int(downscale_width))
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=int(history),
            varThreshold=float(var_threshold),
            detectShadows=bool(detect_shadows),
        )
        k = max(1, int(morph_kernel_size))
        if k % 2 == 0:
            k += 1
        self._kernel: Optional[np.ndarray] = (
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)) if k > 1 else None
        )
        self._frames_seen = 0

    def apply(self, frame_bgr: np.ndarray) -> MotionResult:
        """
        Update MOG2 model with the next frame and compute cleaned foreground motion ratio.
        """
        h, w = frame_bgr.shape[:2]
        if w > self.downscale_width:
            scale = self.downscale_width / float(w)
            resized = cv2.resize(
                frame_bgr,
                (self.downscale_width, max(1, int(round(h * scale)))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            resized = frame_bgr

        raw_mask = self._subtractor.apply(resized)
        # Exclude shadow pixels (MOG2 encodes shadows as 127, moving foreground as 255)
        _, binary_mask = cv2.threshold(raw_mask, 200, 255, cv2.THRESH_BINARY)

        if self._kernel is not None:
            binary_mask = cv2.morphologyEx(binary_mask, cv2.MORPH_OPEN, self._kernel)
            binary_mask = cv2.dilate(binary_mask, self._kernel, iterations=1)

        fg_pixels = int(cv2.countNonZero(binary_mask))
        total_pixels = int(binary_mask.shape[0] * binary_mask.shape[1])
        ratio = (fg_pixels / total_pixels) if total_pixels > 0 else 0.0

        is_warmup = self._frames_seen < self.warmup_frames
        self._frames_seen += 1

        has_motion = is_warmup or (ratio >= self.motion_threshold)
        return MotionResult(
            has_motion=has_motion,
            motion_ratio=ratio,
            foreground_pixels=fg_pixels,
            total_pixels=total_pixels,
            is_warmup=is_warmup,
        )

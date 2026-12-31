from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import logging
import math
from pathlib import Path
import shutil
import subprocess
from typing import Deque, Iterable, List, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def sanitize_fps(fps: float, fallback: float = 15.0) -> float:
    if fps is None or math.isnan(fps) or math.isinf(fps) or fps <= 0.0 or fps > 240.0:
        return fallback
    return float(fps)


def compute_even_dimensions(
    width: int,
    height: int,
    max_width: int = 960,
    max_height: int = 540,
) -> Tuple[int, int]:
    """Scale dimensions proportionally inside max bounds and round to even integers for H.264."""
    if width <= 0 or height <= 0:
        return 640, 360
    scale = min(1.0, max_width / float(width), max_height / float(height))
    target_w = max(2, int(round(width * scale)))
    target_h = max(2, int(round(height * scale)))
    target_w -= target_w % 2
    target_h -= target_h % 2
    return max(2, target_w), max(2, target_h)


def resize_for_clip(
    frame_bgr: np.ndarray,
    max_width: int = 960,
    max_height: int = 540,
) -> np.ndarray:
    h, w = frame_bgr.shape[:2]
    target_w, target_h = compute_even_dimensions(w, h, max_width=max_width, max_height=max_height)
    if target_w == w and target_h == h:
        return frame_bgr
    return cv2.resize(frame_bgr, (target_w, target_h), interpolation=cv2.INTER_AREA)


@dataclass(frozen=True)
class BufferedFrame:
    frame_idx: int
    timestamp_sec: float
    jpeg_bytes: bytes


class RollingFrameBuffer:
    """
    Memory-bounded rolling pre-event frame buffer backed by collections.deque.
    Stores resized JPEG-encoded frames so 5 seconds at 30fps remains lightweight in RAM.
    """

    def __init__(
        self,
        *,
        fps: float,
        pre_event_seconds: float = 5.0,
        max_width: int = 960,
        max_height: int = 540,
        jpeg_quality: int = 85,
    ) -> None:
        self.fps = sanitize_fps(fps)
        self.pre_event_seconds = max(0.5, float(pre_event_seconds))
        self.buffer_size = max(1, int(round(self.fps * self.pre_event_seconds)))
        self.max_width = max(64, int(max_width))
        self.max_height = max(64, int(max_height))
        self.jpeg_quality = int(jpeg_quality)
        self._buffer: Deque[BufferedFrame] = deque(maxlen=self.buffer_size)

    def encode_frame(self, frame_bgr: np.ndarray, frame_idx: int, timestamp_sec: float) -> BufferedFrame:
        resized = resize_for_clip(frame_bgr, max_width=self.max_width, max_height=self.max_height)
        ok, encoded = cv2.imencode(
            ".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality]
        )
        if not ok:
            raise RuntimeError(f"Failed to JPEG-encode frame {frame_idx} for rolling buffer.")
        return BufferedFrame(
            frame_idx=frame_idx,
            timestamp_sec=timestamp_sec,
            jpeg_bytes=encoded.tobytes(),
        )

    def append(self, frame_bgr: np.ndarray, frame_idx: int, timestamp_sec: float) -> BufferedFrame:
        item = self.encode_frame(frame_bgr, frame_idx=frame_idx, timestamp_sec=timestamp_sec)
        self._buffer.append(item)
        return item

    def snapshot(self) -> List[BufferedFrame]:
        """Return a shallow copy of current pre-event buffered frames in chronological order."""
        return list(self._buffer)

    def __len__(self) -> int:
        return len(self._buffer)


@dataclass(frozen=True)
class ClipWriteResult:
    path: Path
    frame_count: int
    duration_sec: float
    codec: str


def _resolve_ffmpeg_executable() -> Optional[str]:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return None


def verify_readable_image(image_path: Path) -> bool:
    if not image_path.exists() or image_path.stat().st_size == 0:
        return False
    img = cv2.imread(str(image_path))
    return img is not None and img.size > 0


def verify_playable_clip(clip_path: Path) -> int:
    """Count actually decodable frames rather than trusting the container header."""
    if not clip_path.exists() or clip_path.stat().st_size == 0:
        raise RuntimeError(f"Generated clip missing or empty: {clip_path}")

    cap = cv2.VideoCapture(str(clip_path))
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f"OpenCV cannot open generated clip: {clip_path}")
    try:
        ok, frame = cap.read()
        if not ok or frame is None or frame.size == 0:
            raise RuntimeError(f"Generated clip has no decodable frames: {clip_path}")
        count = 1
        while cap.grab():
            count += 1
        return count
    finally:
        cap.release()


def write_snapshot_jpeg(
    frame_bgr: np.ndarray,
    out_path: Path,
    jpeg_quality: int = 90,
) -> Path:
    """Write a snapshot JPG to disk and verify it succeeded."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(
        str(out_path),
        frame_bgr,
        [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)],
    )
    if not ok or not verify_readable_image(out_path):
        raise RuntimeError(f"Failed to write or verify snapshot image: {out_path}")
    return out_path


def _verify_count(path, expected):
    if verify_playable_clip(path) != expected:
        raise RuntimeError("Encoded clip frame count does not match its source")


def _decode_buffered_frames(frames: Iterable[BufferedFrame]) -> List[np.ndarray]:
    decoded: List[np.ndarray] = []
    for item in frames:
        arr = np.frombuffer(item.jpeg_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None or not img.size:
            raise RuntimeError(f"Corrupt buffered frame {item.frame_idx}")
        decoded.append(img)
    return decoded


def _write_with_ffmpeg(
    frames_bgr: List[np.ndarray],
    fps: float,
    out_path: Path,
    ffmpeg_exe: str,
) -> ClipWriteResult:
    h, w = frames_bgr[0].shape[:2]
    target_w = max(2, w - (w % 2))
    target_h = max(2, h - (h % 2))

    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{target_w}x{target_h}",
        "-r",
        f"{fps:.4f}",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None
    try:
        for frame in frames_bgr:
            if frame.shape[1] != target_w or frame.shape[0] != target_h:
                frame = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
            proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    _, stderr = proc.communicate(timeout=60)
    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FFmpeg clip encoding failed (exit {proc.returncode}): {err_msg[-500:]}")

    _verify_count(out_path, len(frames_bgr))
    actual_duration = round(len(frames_bgr) / fps, 3)
    return ClipWriteResult(
        path=out_path,
        frame_count=len(frames_bgr),
        duration_sec=actual_duration,
        codec="h264_ffmpeg",
    )


def _write_with_opencv(
    frames_bgr: List[np.ndarray],
    fps: float,
    out_path: Path,
) -> ClipWriteResult:
    h, w = frames_bgr[0].shape[:2]
    target_w = max(2, w - (w % 2))
    target_h = max(2, h - (h % 2))

    last_err: Optional[Exception] = None
    for fourcc_name in ("avc1", "mp4v"):
        fourcc = cv2.VideoWriter_fourcc(*fourcc_name)
        writer = cv2.VideoWriter(str(out_path), fourcc, fps, (target_w, target_h))
        if not writer.isOpened():
            writer.release()
            continue
        try:
            for frame in frames_bgr:
                if frame.shape[1] != target_w or frame.shape[0] != target_h:
                    frame = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
                writer.write(frame)
        finally:
            writer.release()

        try:
            _verify_count(out_path, len(frames_bgr))
            actual_duration = round(len(frames_bgr) / fps, 3)
            return ClipWriteResult(
                path=out_path,
                frame_count=len(frames_bgr),
                duration_sec=actual_duration,
                codec=f"opencv_{fourcc_name}",
            )
        except Exception as exc:
            last_err = exc
            continue

    raise RuntimeError(f"OpenCV VideoWriter failed to produce playable clip {out_path}: {last_err}")


def write_event_clip(
    buffered_frames: Iterable[BufferedFrame],
    fps: float,
    out_path: Path,
    codec_preference: str = "ffmpeg_h264",
) -> ClipWriteResult:
    """
    Encode buffered JPEG frames into a verifiable MP4 clip at out_path.
    Prefers H.264 via FFmpeg (browser-playable) and falls back to OpenCV VideoWriter.
    """
    frames_bgr = _decode_buffered_frames(buffered_frames)
    if not frames_bgr:
        raise RuntimeError(f"No valid frames available to write clip: {out_path}")

    safe_fps = sanitize_fps(fps)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg_exe = _resolve_ffmpeg_executable() if codec_preference.startswith("ffmpeg") else None
    if ffmpeg_exe:
        try:
            return _write_with_ffmpeg(frames_bgr, safe_fps, out_path, ffmpeg_exe)
        except Exception as exc:
            logger.warning("FFmpeg encoding failed, falling back to OpenCV VideoWriter: %s", exc)

    return _write_with_opencv(frames_bgr, safe_fps, out_path)

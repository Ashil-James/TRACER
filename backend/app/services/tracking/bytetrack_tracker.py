from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

import numpy as np
import supervision as sv

from app.services.detection.yolo_detector import DetectionItem, FrameDetections

_BACKEND_DIR = Path(__file__).resolve().parents[3]
os.environ.setdefault("YOLO_CONFIG_DIR", str(_BACKEND_DIR / ".ultralytics"))

from ultralytics.trackers.byte_tracker import BYTETracker  # noqa: E402


class _TrackerBoxes:
    """Minimal Boxes-compatible adapter for Ultralytics BYTETracker."""

    def __init__(self, xyxy: np.ndarray, conf: np.ndarray, cls: np.ndarray) -> None:
        self.xyxy = np.asarray(xyxy, dtype=np.float32).reshape(-1, 4) if len(xyxy) else np.empty((0, 4), dtype=np.float32)
        if len(self.xyxy):
            cx = (self.xyxy[:, 0] + self.xyxy[:, 2]) * 0.5
            cy = (self.xyxy[:, 1] + self.xyxy[:, 3]) * 0.5
            w = self.xyxy[:, 2] - self.xyxy[:, 0]
            h = self.xyxy[:, 3] - self.xyxy[:, 1]
            self.xywh = np.stack([cx, cy, w, h], axis=1).astype(np.float32)
        else:
            self.xywh = np.empty((0, 4), dtype=np.float32)
        self.conf = np.asarray(conf, dtype=np.float32).reshape(-1)
        self.cls = np.asarray(cls, dtype=np.float32).reshape(-1)

    def __len__(self) -> int:
        return int(self.conf.shape[0])

    def __getitem__(self, idx) -> "_TrackerBoxes":
        return _TrackerBoxes(self.xyxy[idx], self.conf[idx], self.cls[idx])


def _bbox_iou(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = max(0.0, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(0.0, (bx2 - bx1) * (by2 - by1))
    denom = area_a + area_b - inter
    return (inter / denom) if denom > 0.0 else 0.0


def _is_near_or_inside(
    person_box: Tuple[float, float, float, float],
    obj_box: Tuple[float, float, float, float],
    iou_threshold: float = 0.05,
) -> bool:
    """Associate carried items/vehicles overlapping or centered inside an expanded person box."""
    if _bbox_iou(person_box, obj_box) >= iou_threshold:
        return True
    px1, py1, px2, py2 = person_box
    pw = px2 - px1
    ph = py2 - py1
    pad_x = pw * 0.15
    pad_y = ph * 0.10
    ox = (obj_box[0] + obj_box[2]) * 0.5
    oy = (obj_box[1] + obj_box[3]) * 0.5
    return (px1 - pad_x) <= ox <= (px2 + pad_x) and (py1 - pad_y) <= oy <= (py2 + pad_y)


@dataclass(frozen=True)
class TrackedObject:
    track_id: int
    class_id: int
    class_name: str
    confidence: float
    bbox_xyxy: Tuple[float, float, float, float]
    footpoint: Tuple[float, float]
    associated_classes: List[str] = field(default_factory=list)


@dataclass
class TrackedFrameResult:
    tracks: List[TrackedObject]
    sv_detections: sv.Detections


class ByteTrackSessionTracker:
    """
    Single-session ByteTrack wrapper preserving local track IDs across a video.
    """

    def __init__(
        self,
        *,
        track_activation_threshold: float = 0.35,
        track_low_threshold: float = 0.1,
        track_buffer_steps: int = 15,
        match_threshold: float = 0.8,
        object_association_iou: float = 0.05,
    ) -> None:
        self.track_activation_threshold = float(track_activation_threshold)
        self.track_low_threshold = float(track_low_threshold)
        self.track_buffer_steps = max(3, int(track_buffer_steps))
        self.match_threshold = float(match_threshold)
        self.object_association_iou = float(object_association_iou)
        self._tracker = self._create_tracker()

    def _create_tracker(self) -> BYTETracker:
        args = SimpleNamespace(
            track_high_thresh=self.track_activation_threshold,
            track_low_thresh=self.track_low_threshold,
            new_track_thresh=self.track_activation_threshold,
            track_buffer=self.track_buffer_steps,
            match_thresh=self.match_threshold,
            fuse_score=False,
        )
        return BYTETracker(args)

    def reset(self) -> None:
        """Reset tracker state cleanly between sessions."""
        self._tracker = self._create_tracker()

    def update(
        self,
        detections: FrameDetections,
        frame_bgr: Optional[np.ndarray] = None,
    ) -> TrackedFrameResult:
        """
        Update ByteTrack with the current frame's detections and return tracked objects
        plus a supervision.Detections object carrying tracker_id values.
        """
        boxes = _TrackerBoxes(detections.xyxy, detections.confidence, detections.class_id)
        tracked_rows = self._tracker.update(boxes, img=frame_bgr)

        if tracked_rows is None or len(tracked_rows) == 0:
            return TrackedFrameResult(tracks=[], sv_detections=sv.Detections.empty())

        # Build lookup from detection index to class name
        det_items: List[DetectionItem] = detections.items
        cls_id_to_name: Dict[int, str] = {item.class_id: item.class_name for item in det_items}

        xyxy_list: List[List[float]] = []
        conf_list: List[float] = []
        cls_list: List[int] = []
        tid_list: List[int] = []
        tracks: List[TrackedObject] = []

        for row in tracked_rows:
            x1, y1, x2, y2 = float(row[0]), float(row[1]), float(row[2]), float(row[3])
            if x2 <= x1 or y2 <= y1:
                continue
            track_id = int(row[4])
            score = float(row[5]) if len(row) > 5 else 0.5
            cls_id = int(row[6]) if len(row) > 6 else 0
            det_idx = int(row[7]) if len(row) > 7 else -1

            if 0 <= det_idx < len(det_items):
                cls_name = det_items[det_idx].class_name
            else:
                cls_name = cls_id_to_name.get(cls_id, f"class_{cls_id}")

            bbox = (x1, y1, x2, y2)
            footpoint = ((x1 + x2) * 0.5, y2)

            associated = [cls_name]
            if cls_name == "person":
                for other in det_items:
                    if other.class_name != "person" and _is_near_or_inside(
                        bbox, other.bbox_xyxy, iou_threshold=self.object_association_iou
                    ):
                        if other.class_name not in associated:
                            associated.append(other.class_name)

            tracks.append(
                TrackedObject(
                    track_id=track_id,
                    class_id=cls_id,
                    class_name=cls_name,
                    confidence=max(0.0, min(1.0, score)),
                    bbox_xyxy=bbox,
                    footpoint=footpoint,
                    associated_classes=associated,
                )
            )
            xyxy_list.append([x1, y1, x2, y2])
            conf_list.append(max(0.0, min(1.0, score)))
            cls_list.append(cls_id)
            tid_list.append(track_id)

        if not tracks:
            return TrackedFrameResult(tracks=[], sv_detections=sv.Detections.empty())

        sv_dets = sv.Detections(
            xyxy=np.asarray(xyxy_list, dtype=np.float32),
            confidence=np.asarray(conf_list, dtype=np.float32),
            class_id=np.asarray(cls_list, dtype=np.int32),
            tracker_id=np.asarray(tid_list, dtype=np.int32),
        )
        return TrackedFrameResult(tracks=tracks, sv_detections=sv_dets)

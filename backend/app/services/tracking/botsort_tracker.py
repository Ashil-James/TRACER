from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import supervision as sv

from app.services.tracking.relationships import Relationships
from app.services.tracking.edge_returns import EdgeReturns
from app.services.tracking.recovery import IdentityRecovery
from app.services.detection.yolo_detector import DetectionItem, FrameDetections, tracking_group

_BACKEND_DIR = Path(__file__).resolve().parents[3]
os.environ.setdefault("YOLO_CONFIG_DIR", str(_BACKEND_DIR / ".ultralytics"))

from ultralytics.trackers.bot_sort import BOTSORT  # noqa: E402


class _TrackerBoxes:
    """Minimal Boxes-compatible adapter for Ultralytics BOTSORT."""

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
    """Check carried items overlapping or centered inside an expanded person box."""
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
    is_strong: bool = True
    resume: Optional[dict] = None
    template_score: Optional[float] = None


@dataclass
class TrackedFrameResult:
    tracks: List[TrackedObject]
    sv_detections: sv.Detections


@dataclass
class _Identity:
    track_id: int
    class_id: int
    class_name: str
    last_seen: float
    box: Tuple[float, float, float, float]
    color: Optional[np.ndarray] = None
    strong_hits: int = 0
    last_step: int = 0
    class_scores: Counter = field(default_factory=Counter)
    nearby_person: Optional[int] = None
    nearby_hits: int = 0

    def observe_label(self, item: DetectionItem) -> None:
        # Let repeated strong evidence correct the first label within a family
        # (e.g. truck vs car). A single conflicting frame cannot switch it.
        self.class_scores[(item.class_id, item.class_name)] += item.confidence
        self.strong_hits += 1
        if self.strong_hits >= 3:
            (self.class_id, self.class_name), _ = self.class_scores.most_common(1)[0]


def _center_color(frame: Optional[np.ndarray], box: tuple) -> Optional[np.ndarray]:
    """Coarse, transient color check to reject dissimilar track fragments."""
    if frame is None:
        return None
    x1, y1, x2, y2 = box
    dx, dy = (x2 - x1) * 0.25, (y2 - y1) * 0.2
    crop = frame[max(0, int(y1 + dy)):int(y1 + 2.5 * dy), max(0, int(x1 + dx)):int(x2 - dx)]
    if not crop.size:
        return None
    return np.array(cv2.mean(crop)[:3])


class BoTSORTSessionTracker:
    """
    Single-session BoT-SORT wrapper preserving local track IDs across a video.
    """

    def __init__(
        self,
        *,
        track_activation_threshold: float = 0.35,
        track_low_threshold: float = 0.1,
        track_buffer_steps: int = 15,
        match_threshold: float = 0.8,
        track_recovery_sec: float = 20.0,
        track_lost_buffer_sec: float = 3.0,
        object_association_iou: float = 0.05,
    ) -> None:
        self.track_activation_threshold = float(track_activation_threshold)
        self.track_low_threshold = float(track_low_threshold)
        self.track_buffer_steps = max(3, int(track_buffer_steps))
        self.match_threshold = float(match_threshold)
        self.object_association_iou = float(object_association_iou)
        self.track_lost_buffer_sec = float(track_lost_buffer_sec)
        self.track_recovery_sec = track_recovery_sec
        self.reset()

    def _create_tracker(self) -> BOTSORT:
        args = SimpleNamespace(
            track_high_thresh=self.track_activation_threshold,
            track_low_thresh=self.track_low_threshold,
            new_track_thresh=self.track_activation_threshold,
            track_buffer=self.track_buffer_steps,
            match_thresh=self.match_threshold,
            fuse_score=False,
            gmc_method="sparseOptFlow",
            proximity_thresh=0.5,
            appearance_thresh=0.8,
            with_reid=True,
            model="auto",
        )
        return BOTSORT(args)

    def reset(self) -> None:
        """Reset tracker state cleanly between sessions."""
        self._trackers: Dict[str, BOTSORT] = {}
        self._identities: Dict[Tuple[str, int], _Identity] = {}
        self.relationships = Relationships()
        self.edge_returns = EdgeReturns(self.track_recovery_sec)
        self.recovery = IdentityRecovery(self.track_recovery_sec)
        self._next_id = 1
        self._step = 0

    @property
    def has_live_identities(self) -> bool:
        return bool(self._identities)

    def _recover(
        self, item: DetectionItem, color: Optional[np.ndarray], visible: set[Tuple[str, int]]
    ) -> Optional[_Identity]:
        """Reconnect a new raw ID only to an unambiguous, currently absent track."""
        candidates = []
        for key, previous in self._identities.items():
            if key in visible or previous.class_id != item.class_id or previous.strong_hits < 2:
                continue
            has_color = color is not None and previous.color is not None
            if _bbox_iou(previous.box, item.bbox_xyxy) < (0.30 if has_color else 0.50):
                continue
            if has_color:
                if np.mean(np.abs(color - previous.color)) > 50:
                    continue
            candidates.append(key)
        if len(candidates) != 1:
            return None
        return self._identities.pop(candidates[0])

    def update(
        self,
        detections: FrameDetections,
        frame_bgr: Optional[np.ndarray] = None,
        *,
        timestamp_sec: Optional[float] = None,
    ) -> TrackedFrameResult:
        # Keep appearance and geometry matching within each group so a
        # bicycle, bag or vehicle cannot take over the track of a person.
        self._step += 1
        now = self._step if timestamp_sec is None else timestamp_sec
        lifetime = self.track_buffer_steps if timestamp_sec is None else self.track_lost_buffer_sec
        self._identities = {
            key: state for key, state in self._identities.items() if now - state.last_seen <= lifetime
        }
        recover = timestamp_sec is not None and self.track_recovery_sec > lifetime
        if recover:
            self.recovery.expire({s.track_id for s in self._identities.values()}, now)
        # Never carry stale Kalman velocities across idle gaps. Preserve the
        # session ID counter so new arrivals cannot reuse earlier public IDs.
        if not self._identities:
            self._trackers.clear()
        grouped: Dict[str, List[DetectionItem]] = defaultdict(list)
        for item in detections.items:
            group = tracking_group(item.class_name)
            grouped[group].append(item)
            if group not in self._trackers and item.confidence >= self.track_activation_threshold:
                self._trackers[group] = self._create_tracker()

        # Advance even the groups with no matches. Raw IDs are private to each tracker.
        observations: Dict[Tuple[str, int], DetectionItem] = {}
        for group, tracker in self._trackers.items():
            current = FrameDetections.from_items(grouped[group])
            boxes = _TrackerBoxes(current.xyxy, current.confidence, current.class_id)
            # Preserve detection order within each class group. Synthetic or
            # externally supplied boxes may have no detector features.
            features = [item.feature for item in current.items]
            feats = np.stack(features) if features and all(f is not None for f in features) else None
            for row in tracker.update(boxes, img=frame_bgr, feats=feats):
                observations[(group, int(row[4]))] = current.items[int(row[7])]

        appearances = []
        visible = set(observations)
        tracks: List[TrackedObject] = []
        for key, item in observations.items():
            state = self._identities.get(key)
            strong = item.template_score is None and item.confidence >= self.track_activation_threshold
            color = _center_color(frame_bgr, item.bbox_xyxy) if strong else None
            # BoT-SORT can also reuse its own lost ID when a different subject
            # occupies the same spot. Only veto it across an actual gap.
            if (
                state is not None and self._step > state.last_step + 1
                and color is not None and state.color is not None
                and np.mean(np.abs(color - state.color)) > 75
            ):
                del self._identities[key]
                state = None
            reassigned = state is None
            if state is None:
                # A raw ID can survive many seconds of idle sampling. Never let a
                # weak observation restart an expired identity.
                if not strong:
                    continue
                state = self._recover(item, color, visible)
                if state is None:
                    state = _Identity(self._next_id, item.class_id, item.class_name, now, item.bbox_xyxy)
                    self._next_id += 1
                self._identities[key] = state
            resume = None
            if state.last_step and (reassigned or self._step > state.last_step + 1):
                resume = dict(method="geometry" if reassigned else "botsort",
                              gap_sec=now-state.last_seen, iou=float(_bbox_iou(state.box, item.bbox_xyxy)))
            state.last_seen = now
            state.last_step = self._step
            state.box = item.bbox_xyxy
            if strong:
                state.observe_label(item)
                if recover:
                    appearances.append((state.track_id, item, color, state.strong_hits))
                if color is not None:
                    state.color = color if state.color is None else 0.75 * state.color + 0.25 * color

            x1, y1, x2, y2 = item.bbox_xyxy
            tracks.append(TrackedObject(
                track_id=state.track_id,
                class_id=state.class_id,
                class_name=state.class_name,
                confidence=item.confidence,
                bbox_xyxy=item.bbox_xyxy,
                footpoint=((x1 + x2) * 0.5, y2),
                associated_classes=[state.class_name],
                is_strong=strong, resume=resume, template_score=item.template_score,
            ))

        if recover:
            self.edge_returns.observe(now, frame_bgr, appearances)
        if appearances:
            self.recovery.observe(appearances, now)
        self.relationships.observe(now, self._associate_items(tracks))
        if not tracks:
            return TrackedFrameResult(tracks=[], sv_detections=sv.Detections.empty())

        sv_dets = sv.Detections(
            xyxy=np.asarray([t.bbox_xyxy for t in tracks], dtype=np.float32),
            confidence=np.asarray([t.confidence for t in tracks], dtype=np.float32),
            class_id=np.asarray([t.class_id for t in tracks], dtype=np.int32),
            tracker_id=np.asarray([t.track_id for t in tracks], dtype=np.int32),
        )
        return TrackedFrameResult(tracks=tracks, sv_detections=sv_dets)

    def _associate_items(self, tracks: List[TrackedObject]):
        """Add contextual tags only after repeated agreement with one nearby person."""
        pairs = []
        people = [t for t in tracks if t.class_name == "person" and t.is_strong]
        by_id = {state.track_id: state for state in self._identities.values()}
        for item in tracks:
            if item.class_name not in {"backpack", "handbag", "suitcase", "bottle", "laptop", "cell phone"}:
                continue
            if item.confidence < self.track_activation_threshold:
                continue
            state = by_id[item.track_id]
            nearby = [
                p for p in people
                if _is_near_or_inside(p.bbox_xyxy, item.bbox_xyxy, self.object_association_iou)
            ]
            if len(nearby) == 1:
                pairs.append((nearby[0], item))
            # Legacy contextual tags are not ownership evidence.
            person = max(nearby, key=lambda p: _bbox_iou(p.bbox_xyxy, item.bbox_xyxy), default=None)
            if person is None or person.track_id != state.nearby_person:
                state.nearby_person = person.track_id if person else None
                state.nearby_hits = 0
            if person is not None:
                state.nearby_hits += 1
                if state.nearby_hits >= 2 and item.class_name not in person.associated_classes:
                    person.associated_classes.append(item.class_name)
        return pairs

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import math
from pathlib import Path
import threading
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DetectionItem:
    class_id: int
    class_name: str
    confidence: float
    bbox_xyxy: Tuple[float, float, float, float]
    feature: Optional[np.ndarray] = field(default=None, compare=False, repr=False)
    template_score: Optional[float] = None


@dataclass(frozen=True)
class FrameDetections:
    xyxy: np.ndarray        # shape (N, 4), float32
    confidence: np.ndarray  # shape (N,), float32
    class_id: np.ndarray    # shape (N,), int32
    class_names: List[str]
    items: List[DetectionItem]

    @classmethod
    def from_items(cls, items: List[DetectionItem]) -> FrameDetections:
        return cls(
            xyxy=np.asarray([d.bbox_xyxy for d in items], dtype=np.float32).reshape(-1, 4),
            confidence=np.asarray([d.confidence for d in items], dtype=np.float32),
            class_id=np.asarray([d.class_id for d in items], dtype=np.int32),
            class_names=[d.class_name for d in items],
            items=items,
        )


def tracking_group(label: str) -> str:
    """Allow common label fluctuations within a track, never across unrelated classes."""
    if label in {"car", "truck", "bus"}:
        return "road_vehicle"
    if label in {"handbag", "backpack", "suitcase"}:
        return "luggage"
    return label


def _duplicate(a: DetectionItem, b: DetectionItem) -> bool:
    """Catch conflicting labels and partial boxes left behind by class-wise YOLO NMS."""
    if tracking_group(a.class_name) != tracking_group(b.class_name):
        return False
    x1, y1, x2, y2 = a.bbox_xyxy
    u1, v1, u2, v2 = b.bbox_xyxy
    w, h = x2 - x1, y2 - y1
    dw, dh = u2 - u1, v2 - v1
    inter = max(0, min(x2, u2) - max(x1, u1)) * max(0, min(y2, v2) - max(y1, v1))
    if inter >= 0.85 * (w * h + dw * dh - inter):
        return True
    if inter < 0.90 * min(w * h, dw * dh):
        return False
    # A head/torso box and a full body share a top edge and both sides.
    # Containment alone would also suppress a smaller person in a crowd.
    if a.class_name == "person":
        return (
            abs(y1 - v1) <= 0.08 * min(h, dh)
            and max(abs(x1 - u1), abs(x2 - u2)) <= 0.15 * max(w, dw)
        )
    if tracking_group(a.class_name) == "road_vehicle":
        return (
            min(abs(x1 - u1), abs(x2 - u2)) <= 0.08 * min(w, dw)
            and max(abs(y1 - v1), abs(y2 - v2)) <= 0.15 * max(h, dh)
        )
    return False


class YoloDetector:
    """Thread-safe lazy wrapper around Ultralytics YOLO inference."""

    def __init__(
        self,
        *,
        model_path: str | Path = "yolo11s.pt",
        device: str = "auto",
        confidence_threshold: float = 0.35,
        iou_threshold: float = 0.60,
        image_size: int = 960,
        allowed_classes: Optional[Set[str]] = None,
    ) -> None:
        self.model_path = str(model_path)
        self.device = device
        self.confidence_threshold = float(confidence_threshold)
        self.iou_threshold = float(iou_threshold)
        self.image_size = int(image_size)
        self.allowed_classes: Set[str] = (
            {c.strip().lower() for c in allowed_classes if c.strip()}
            if allowed_classes
            else set()
        )
        self._model = None
        self._resolved_device: Optional[str] = None
        self._lock = threading.Lock()

    def _select_device(self) -> str:
        if self.device and self.device.lower() != "auto":
            return self.device
        try:
            import torch

            if torch.cuda.is_available():
                return "0"
        except Exception:
            pass
        return "cpu"

    def load(self) -> None:
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            from ultralytics import YOLO

            model_target = Path(self.model_path)
            if model_target.parent and str(model_target.parent) != ".":
                model_target.parent.mkdir(parents=True, exist_ok=True)
            self._resolved_device = self._select_device()
            logger.info(
                "Loading YOLO model '%s' on device '%s'...",
                self.model_path,
                self._resolved_device,
            )
            self._model = YOLO(self.model_path)

    def parse_ultralytics_result(self, result) -> FrameDetections:
        """
        Convert a single Ultralytics Results object into filtered FrameDetections.
        Separated as a pure parser method for deterministic unit testing.
        """
        names_map: Dict[int, str] = getattr(result, "names", {}) or {}
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            return FrameDetections.from_items([])

        raw_xyxy = _to_numpy(boxes.xyxy)
        if len(raw_xyxy) == 0:
            return FrameDetections.from_items([])
        features = getattr(result, "feats", None)
        if features is not None:
            features = _to_numpy(features)
        raw_conf = _to_numpy(boxes.conf)
        raw_cls = _to_numpy(boxes.cls)
        shape = getattr(result, "orig_shape", None)

        items: List[DetectionItem] = []

        for idx in np.argsort(-raw_conf, kind="stable"):
            conf = float(raw_conf[idx])
            if not self.confidence_threshold <= conf <= 1.0 or not math.isfinite(raw_cls[idx]):
                continue
            cls_id = int(raw_cls[idx])
            cls_name = str(names_map.get(cls_id, f"class_{cls_id}")).strip().lower()
            if self.allowed_classes and cls_name not in self.allowed_classes:
                continue

            x1, y1, x2, y2 = [float(v) for v in raw_xyxy[idx][:4]]
            if not all(map(math.isfinite, (x1, y1, x2, y2))):
                continue
            if shape is not None:
                h, w = shape[:2]
                x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1:
                continue

            item = DetectionItem(
                cls_id, cls_name, conf, (x1, y1, x2, y2),
                feature=features[idx] if features is not None else None,
            )
            if not any(_duplicate(item, other) for other in items):
                items.append(item)

        return FrameDetections.from_items(items)

    def detect(self, frame_bgr: np.ndarray, *, image_size: int | None = None) -> FrameDetections:
        return self.detect_batch([frame_bgr], image_size=image_size)[0]

    def detect_batch(self, frames: list[np.ndarray], *, image_size: int | None = None) -> list[FrameDetections]:
        """Keep detection features and coordinates local to each input image."""
        if not frames:
            return []
        from app.services.detection.reid_predictor import ReIDPredictor

        self.load()
        assert self._model is not None
        with self._lock:
            results = self._model.predict(
                source=frames if len(frames) > 1 else frames[0],
                predictor=ReIDPredictor,
                conf=self.confidence_threshold,
                iou=self.iou_threshold,
                imgsz=image_size or self.image_size,
                device=self._resolved_device,
                verbose=False,
            )
        if not results:
            return [FrameDetections.from_items([]) for _ in frames]
        if len(results) != len(frames):
            raise RuntimeError("Detector returned an unexpected batch length")
        return [self.parse_ultralytics_result(result) for result in results]


def _to_numpy(tensor_or_array) -> np.ndarray:
    if hasattr(tensor_or_array, "cpu"):
        return tensor_or_array.cpu().numpy()
    return np.asarray(tensor_or_array)

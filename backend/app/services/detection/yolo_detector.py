from __future__ import annotations

from dataclasses import dataclass
import logging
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


@dataclass(frozen=True)
class FrameDetections:
    xyxy: np.ndarray        # shape (N, 4), float32
    confidence: np.ndarray  # shape (N,), float32
    class_id: np.ndarray    # shape (N,), int32
    class_names: List[str]
    items: List[DetectionItem]


class YoloDetector:
    """Thread-safe lazy wrapper around Ultralytics YOLO inference."""

    def __init__(
        self,
        *,
        model_path: str | Path = "yolo11n.pt",
        device: str = "auto",
        confidence_threshold: float = 0.35,
        iou_threshold: float = 0.45,
        image_size: int = 640,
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
            return FrameDetections(
                xyxy=np.empty((0, 4), dtype=np.float32),
                confidence=np.empty((0,), dtype=np.float32),
                class_id=np.empty((0,), dtype=np.int32),
                class_names=[],
                items=[],
            )

        raw_xyxy = _to_numpy(boxes.xyxy)
        if len(raw_xyxy) == 0:
            return FrameDetections(
                xyxy=np.empty((0, 4), dtype=np.float32),
                confidence=np.empty((0,), dtype=np.float32),
                class_id=np.empty((0,), dtype=np.int32),
                class_names=[],
                items=[],
            )
        raw_conf = _to_numpy(boxes.conf)
        raw_cls = _to_numpy(boxes.cls)

        kept_xyxy: List[List[float]] = []
        kept_conf: List[float] = []
        kept_cls: List[int] = []
        kept_names: List[str] = []
        items: List[DetectionItem] = []

        for idx in range(len(raw_xyxy)):
            conf = float(raw_conf[idx])
            if conf < self.confidence_threshold:
                continue
            cls_id = int(raw_cls[idx])
            cls_name = str(names_map.get(cls_id, f"class_{cls_id}")).strip().lower()
            if self.allowed_classes and cls_name not in self.allowed_classes:
                continue

            x1, y1, x2, y2 = [float(v) for v in raw_xyxy[idx][:4]]
            if x2 <= x1 or y2 <= y1:
                continue

            kept_xyxy.append([x1, y1, x2, y2])
            kept_conf.append(conf)
            kept_cls.append(cls_id)
            kept_names.append(cls_name)
            items.append(
                DetectionItem(
                    class_id=cls_id,
                    class_name=cls_name,
                    confidence=conf,
                    bbox_xyxy=(x1, y1, x2, y2),
                )
            )

        if not items:
            return FrameDetections(
                xyxy=np.empty((0, 4), dtype=np.float32),
                confidence=np.empty((0,), dtype=np.float32),
                class_id=np.empty((0,), dtype=np.int32),
                class_names=[],
                items=[],
            )

        return FrameDetections(
            xyxy=np.asarray(kept_xyxy, dtype=np.float32),
            confidence=np.asarray(kept_conf, dtype=np.float32),
            class_id=np.asarray(kept_cls, dtype=np.int32),
            class_names=kept_names,
            items=items,
        )

    def detect(self, frame_bgr: np.ndarray) -> FrameDetections:
        """Run YOLO inference on a single BGR frame and return filtered detections."""
        self.load()
        assert self._model is not None
        results = self._model.predict(
            source=frame_bgr,
            conf=self.confidence_threshold,
            iou=self.iou_threshold,
            imgsz=self.image_size,
            device=self._resolved_device,
            verbose=False,
        )
        if not results:
            return FrameDetections(
                xyxy=np.empty((0, 4), dtype=np.float32),
                confidence=np.empty((0,), dtype=np.float32),
                class_id=np.empty((0,), dtype=np.int32),
                class_names=[],
                items=[],
            )
        return self.parse_ultralytics_result(results[0])


def _to_numpy(tensor_or_array) -> np.ndarray:
    if hasattr(tensor_or_array, "cpu"):
        return tensor_or_array.cpu().numpy()
    return np.asarray(tensor_or_array)

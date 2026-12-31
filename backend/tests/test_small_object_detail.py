import numpy as np
import pytest

from app.core.config import Settings

from app.services.detection.detail import SmallObjectDetail
from app.services.detection.yolo_detector import DetectionItem, FrameDetections
from app.services.tracking.botsort_tracker import BoTSORTSessionTracker


class Detector:
    def __init__(self):
        self.label = "motorcycle"
        self.calls = 0
        self.score = .65

    def detect_batch(self, frames, *, image_size):
        assert len(frames) <= 6
        return [self.detect(frame, image_size=image_size) for frame in frames]

    def detect(self, frame, *, image_size):
        assert image_size == 320
        self.calls += 1
        if frame[0, 0, 0] != 255 or not self.score:
            return FrameDetections.from_items([])
        return FrameDetections.from_items([
            DetectionItem(3, self.label, self.score, (15, 17, 42, 55)),
        ])


def sample():
    frame = np.random.default_rng(8).integers(0, 254, (720, 1280, 3), dtype=np.uint8)
    x, y, _ = list(SmallObjectDetail.tiles(1280, 720))[2]
    frame[y, x] = 255
    detector = Detector()
    return detector, SmallObjectDetail(detector, .35, .1, 6), frame, (x+15, y+17, x+42, y+55)


def test_crop_mapping_duplicate_suppression_and_cadence():
    detector, detail, frame, box = sample()
    full = FrameDetections.from_items([DetectionItem(3, "motorcycle", .15, box)])
    result = detail.refine(frame, full, 0)
    assert result.class_names == ["motorcycle"]
    assert result.items[0].bbox_xyxy == box and result.items[0].confidence == .65
    calls = detector.calls
    detail.refine(frame, full, .125)
    assert detector.calls == calls + 1
    detector, detail, frame, box = sample()
    detector.score = .2
    empty = FrameDetections.from_items([])
    assert detail.refine(frame, empty, 0).items == []
    calls = detector.calls
    assert detail.refine(frame, empty, .5) is empty and calls == detector.calls


def test_template_requires_confirmation_and_stays_weak():
    detector, detail, frame, box = sample()
    empty = FrameDetections.from_items([])
    tracker = BoTSORTSessionTracker()
    for i in range(3):
        detections = detail.refine(frame, empty, i/8)
        track, = tracker.update(detections, frame, timestamp_sec=i/8).tracks
        assert track.is_strong
    detector.score = 0
    calls = detector.calls
    bridge = detail.refine(frame, empty, .375)
    assert detector.calls == calls
    weak, = tracker.update(bridge, frame, timestamp_sec=.375).tracks
    assert weak.track_id == track.track_id and not weak.is_strong
    assert weak.template_score > .95
    assert detail.refine(np.zeros_like(frame), empty, .5).items == []
    assert detail.refine(frame, empty, 3).items == []


def test_no_template_after_only_one_hit():
    detector, detail, frame, box = sample()
    empty = FrameDetections.from_items([])
    detail.refine(frame, empty, 0)
    detector.score = 0
    assert not detail.refine(frame, empty, .125).items


@pytest.mark.parametrize("label", sorted(Settings(_env_file=None).allowed_classes_set))
def test_detail_supported_classes(label):
    detector, detail, frame, box = sample()
    detector.label = label
    full = FrameDetections.from_items([])
    first = detail.refine(frame, full, 0)
    item, = first.items
    assert item.class_name == label and item.bbox_xyxy == box
    calls = detector.calls
    # No follow-up cost for an object now recognized by the full-frame detector.
    assert detail.refine(frame, first, .125) is first
    assert detector.calls == calls


def test_overlap_between_classes_and_budget_in_busy_scene():
    detector, detail, frame, box = sample()
    for x, y, _ in list(detail.tiles(1280, 720))[:6]:
        frame[y, x] = 255
    person = DetectionItem(0, "person", .92, box)
    full = FrameDetections.from_items([person])
    first = detail.refine(frame, full, 0)
    assert first.class_names.count("motorcycle") == 6
    assert first.class_names.count("person") == 1
    for now in [.125, .25, .375]:
        calls = detector.calls
        detail.refine(frame, full, now)
        assert detector.calls - calls <= 1


def test_weak_hint_outside_sweep_and_rotating_rows():
    detector, detail, frame, _ = sample()
    empty = FrameDetections.from_items([])
    frame[:] = 0
    detail.refine(frame, empty, 0)
    frame[0,0] = 255
    weak = FrameDetections.from_items([DetectionItem(3, "motorcycle", .18, (15,17,42,55))])
    calls = detector.calls
    item, = detail.refine(frame, weak, .125).items
    assert detector.calls == calls + 1 and item.confidence == .65
    covered = np.zeros((720,1280), dtype=bool)
    for index in range(8):
        for x,y,side in detail.tiles(1280,720,index):
            covered[y:y+side, x:x+side] = True
    assert covered.all()


def test_no_cross_class_template_reassignment():
    detector, detail, frame, _ = sample()
    empty = FrameDetections.from_items([])
    for n in range(3):
        detail.refine(frame, empty, n/8)
    detector.label = "person"
    result = detail.refine(frame, empty, .5)
    assert set(result.class_names) == {"person", "motorcycle"}
    assert next(i for i in result.items if i.class_name == "person").template_score is None
    assert next(i for i in result.items if i.class_name == "motorcycle").template_score is not None


def test_batch_preserves_features_and_allow_list():
    from types import SimpleNamespace
    from app.services.detection.yolo_detector import YoloDetector

    def predict(source, **kwargs):
        assert kwargs["imgsz"] == 320 and len(source) == 2
        boxes = SimpleNamespace(xyxy=np.array([[1,2,10,12],[2,2,12,13]]),
                                cls=np.array([0,1]), conf=np.array([.8,.9]))
        return [SimpleNamespace(names={0:"person", 1:"bicycle"}, boxes=boxes,
                                feats=np.array([[n,0],[n,1]])) for n in range(2)]

    model = YoloDetector(allowed_classes={"bicycle"})
    model._model = SimpleNamespace(predict=predict)
    results = model.detect_batch([np.zeros((32,32,3), dtype=np.uint8)]*2, image_size=320)
    assert [r.class_names for r in results] == [["bicycle"], ["bicycle"]]
    assert [r.items[0].feature.tolist() for r in results] == [[0,1],[1,1]]

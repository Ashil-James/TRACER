"""Count overlapping subjects without multiplying detector calls by class count."""
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.config import Settings
from app.services.detection.detail import SmallObjectDetail
from app.services.detection.yolo_detector import DetectionItem, FrameDetections


FRAME = np.zeros((320, 400, 3), dtype=np.uint8)
LABELS = sorted(Settings(_env_file=None).allowed_classes_set)


def subject(label, x, confidence=.85, top=130, bottom=190):
    return DetectionItem(LABELS.index(label), label, confidence, (x, top, x+80, bottom))


def scene(*labels):
    detector = Mock(image_size=960)
    full = FrameDetections.from_items([
        subject(label, x, confidence)
        for label in labels for x, confidence in [(70,.85), (100,.26)]
    ])
    detector.detect.return_value = FrameDetections.from_items([
        subject(label, 320-x, .75, 70, 130) for label in labels for x in [70,100]
    ])
    return detector, SmallObjectDetail(detector, .35, .1, 6), full


@pytest.mark.parametrize("label", LABELS)
def test_close_pair_requires_two_distinct_proposals(label):
    detector, detail, full = scene(label)
    result = detail._resolve_crowds(FRAME, full, 0)
    assert result.items == [subject(label, 70, .75), subject(label, 100, .75)]
    assert detector.detect.call_count == 1


def test_all_classes_share_one_pass_and_do_not_suppress_each_other():
    detector, detail, full = scene(*LABELS)
    result = detail._resolve_crowds(FRAME, full, 0)
    assert detector.detect.call_count == 1
    for label in LABELS:
        assert sum(i.class_name == label and i.confidence >= .35 for i in result.items) == 2


def test_unsupported_item_cannot_borrow_person_or_other_luggage_evidence():
    detector, detail, full = scene("person", "backpack")
    detector.detect.return_value = FrameDetections.from_items([
        subject("handbag", 250, .8, 70, 130), subject("person", 250, .8, 70, 130),
        subject("person", 30, .8, 70, 130)
    ])
    assert detail._resolve_crowds(FRAME, full, 0) is full


def test_unrelated_subject_outside_crop_survives():
    _, detail, full = scene("person")
    outside = subject("person", 130, .9, 0, 40)
    # Far enough away to be outside the mirrored view.
    revised = detail._supported_split(full.items + [outside],
                                     [subject("person", 70), subject("person", 100)])
    assert outside in revised and len(revised) == 3


def test_skip_clear_scenes_and_limit_unsuccessful_retries():
    detector, detail, full = scene("person")
    clear = FrameDetections.from_items([subject("person", 70), subject("person", 100)])
    assert detail._resolve_crowds(FRAME, clear, 0) is clear
    detector.detect.assert_not_called()
    detector.detect.return_value = FrameDetections.from_items([])
    for now in [0, .125, .25, .375]:
        assert detail._resolve_crowds(FRAME, full, now) is full
    assert detector.detect.call_count == 1
    detail._resolve_crowds(FRAME, full, .51)
    assert detector.detect.call_count == 2


def test_cutoff_crop_is_rejected():
    detector, detail, full = scene("truck")
    detector.detect.return_value = FrameDetections.from_items([
        subject("truck", 250, .8, 70, 130), subject("truck", 220, .8, 0, 130)
    ])
    assert detail._resolve_crowds(FRAME, full, 0) is full


def test_extra_detections_cannot_collapse_another_pair():
    _, detail, _ = scene("person")
    original = [subject("person", 20), subject("person", 70),
                subject("person", 200,.28), subject("person", 230,.27)]
    alternate = [subject("person", 45), subject("person", 200), subject("person", 230)]
    assert detail._supported_split(original, alternate) is None


@pytest.mark.parametrize("label", LABELS)
def test_adjacent_subjects_keep_two_confirmed_ids(label):
    from app.services.events.rule_engine import EventRuleEngine
    from app.services.events.zones import parse_camera_zones
    from app.services.tracking.botsort_tracker import BoTSORTSessionTracker
    from app.services.video.clip_buffer import RollingFrameBuffer

    _, detail, full = scene(label)
    tracker = BoTSORTSessionTracker()
    buffer = RollingFrameBuffer(fps=8)
    published = []
    engine = EventRuleEngine(
        session_id="test", zones=parse_camera_zones({}, video_width=400, video_height=320),
        rolling_buffer=buffer, on_track_finalized=published.append,
    )
    for index in range(5):
        now = index / 8
        detections = detail._resolve_crowds(FRAME, full, now)
        tracked = tracker.update(detections, FRAME, timestamp_sec=now)
        engine.process_step(frame_bgr=FRAME, buffered_frame=buffer.append(
            FRAME, frame_idx=index, timestamp_sec=now), timestamp_sec=now,
            tracks=tracked.tracks, line_crossings={}, polygon_members={})
    engine.finalize_all(.5)
    assert len(published) == 2
    assert len({t.track_id for t in published}) == 2
    assert all(t.primary_class == label and t.detection_count == 5 for t in published)


def test_failed_dense_rechecks_back_off_until_more_subjects_appear():
    detector, detail, pair = scene("person")
    detector.detect.return_value = FrameDetections.from_items([])
    group = FrameDetections.from_items(pair.items + [subject("person", 155)])
    for now in [0, .125, .25, .375, .5]:
        detail._resolve_crowds(FRAME, group, now)
    assert detector.detect.call_count == 2
    larger = FrameDetections.from_items(group.items + [subject("person", 210), subject("person", 250)])
    detail._resolve_crowds(FRAME, larger, .625)
    assert detector.detect.call_count == 3


def test_tall_subjects_use_smaller_inference_size_and_map_back_to_source():
    detector, detail, _ = scene("person")
    full = FrameDetections.from_items([subject("person", 70, .8, 60, 260),
                                      subject("person", 100, .26, 60, 260)])
    detector.detect.return_value = FrameDetections.from_items([
        subject("person", 250, .75, 50, 250), subject("person", 220, .75, 50, 250)
    ])
    revised = detail._resolve_crowds(FRAME, full, 0)
    assert detector.detect.call_args.kwargs["image_size"] == 512
    assert revised.items == [subject("person", x, .75, 60, 260) for x in [70, 100]]

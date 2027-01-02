"""Regression cases for overlapping motorcycles during a camera pan."""
from unittest.mock import Mock

import numpy as np

from app.services.detection.detail import SmallObjectDetail
from app.services.detection.yolo_detector import DetectionItem, FrameDetections


def bike(left, score=.8):
    return DetectionItem(3, "motorcycle", score, (left, 130, left+80, 190))


def check_view(original, mirrored):
    detector = Mock(image_size=960)
    detector.detect.return_value = FrameDetections.from_items([
        # A 400 pixel wide image, 200 high band centered at y=160.
        DetectionItem(3, "motorcycle", .75, (320-left, 70, 400-left, 130))
        for left in mirrored
    ])
    frame = np.zeros((320, 400, 3), dtype=np.uint8)
    detail = SmallObjectDetail(detector, .35, .1, 6)
    full = FrameDetections.from_items(original)
    return detector, full, detail._resolve_crowds(frame, full, 0.)


def test_row_recovers_occluded_bike_without_counting_both_views():
    person = DetectionItem(0, "person", .99, (80, 35, 140, 195))
    detector, _, result = check_view([person, bike(70), bike(100,.25), bike(180)], [70,100,180])
    assert detector.detect.call_count == 1
    assert result.items == [person, bike(70,.75), bike(100,.75), bike(180,.75)]


def test_one_original_proposal_cannot_support_two_motorcycles():
    _, original, result = check_view([bike(70), bike(100,.25), bike(180)], [70,170,190])
    assert result is original


def test_clear_motorcycles_avoid_second_pass():
    detector, original, result = check_view([bike(5), bike(130), bike(260)], [])
    assert result is original
    detector.detect.assert_not_called()


def test_less_informative_crop_keeps_original_detections():
    _, original, result = check_view([bike(70), bike(100,.25), bike(180)], [70,180])
    assert result is original

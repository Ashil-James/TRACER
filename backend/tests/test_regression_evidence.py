from types import SimpleNamespace

import numpy as np
import pytest

from app.benchmark import evaluate
from app.services.events.photo import Photo, retain_view
from app.services.tracking.relationships import Relationships
from app.services.video.coverage import coverage_report, clip_coverage
from app.services.video.clip_buffer import BufferedFrame, _decode_buffered_frames


def test_benchmark_counts_switches_merges_and_crossings():
    truth = dict(frames=[0,1,2], boxes=[[f,"person",1,0,0,20,20] for f in range(3)],
                 crossings=[[1,"gate","entry","person"]])
    good = evaluate(truth, truth)
    assert good["hota"] == good["idf1"] == good["crossing_f1"] == 1
    generated = dict(boxes=[truth["boxes"][0], [1,"person",2,0,0,20,20]],
                     crossings=[[1,"gate","exit","person"]])
    result = evaluate(truth, generated)
    assert result["id_switches"] == 1 and result["idf1"] == .4
    assert result["recall"] == 2/3 and result["crossing_f1"] == 0
    assert result["relative_count_error"] == 1
    assert evaluate(truth | generated, truth)["possible_merges"] == 1
    assert evaluate(truth, dict(boxes=[], crossings=[]))["recall"] == 0
    with pytest.raises(ValueError):
        evaluate(truth, dict(boxes=truth["boxes"]*2, crossings=[]))


def test_empty_labeled_frames_count_false_positives():
    data = evaluate(dict(frames=[5], boxes=[]), dict(boxes=[[5,"car",3,0,0,4,4]]))
    assert data["precision"] == 0 and data["recall"] is None
    assert data["classes"]["car"]["unique_count_error"] == 1


def test_motion_relationships_close_on_ambiguity_and_reassignment():
    def subject(key, x):
        return SimpleNamespace(track_id=key, bbox_xyxy=(x, 10, x+30, 110))
    history = Relationships()
    for j in range(8):
        history.observe(j/8, [(subject(1, j*4), subject(2, 12))])
    assert [r["relation"] for r in history.intervals] == ["near"]
    history.observe(1, [])
    for j in range(8):
        history.observe(1.125+j/8, [(subject(3, j*4), subject(2, j*4))])
    row = history.intervals[-1]
    assert row["relation"] == "moving_together" and row["person_segment"] == 3
    assert row["start_sec"] >= 1.625 and row["end_sec"] == 2
    history.observe(4, [(subject(3, 40), subject(2, 40))])
    assert row["end_sec"] == 2


def test_views_preserve_endpoints_limit_memory_and_copy_pixels():
    frame = np.zeros((40,40,3), dtype=np.uint8)
    views = []
    for i in range(30):
        frame[:] = i
        retain_view(views, Photo(.8, (2,2,32,32), i), i, frame)
    assert len(views) == 5 and views[0][2].mean() == 0 and views[-1][2].mean() == 29


def test_coverage_checks_frame_count_duration_and_clip_tail():
    assert coverage_report(100, 10, 100, 9.9, 10)["status"] == "complete"
    assert coverage_report(100, 10, 99, 9.8, 10)["status"] == "warning"
    assert coverage_report(100, 10, 50, 9.9, 10)["status"] == "incomplete"
    assert coverage_report(100, 10, 100, 5, 10)["status"] == "incomplete"
    assert coverage_report(0, 0, 40, 3.9, 10)["status"] == "unverified"
    frames = [BufferedFrame(i, i/10, b"corrupt") for i in range(300)]
    event = SimpleNamespace(clip_frames=frames, start_timestamp_sec=5, end_timestamp_sec=90)
    assert clip_coverage(event) == (0, 29.9, True)
    with pytest.raises(RuntimeError):
        _decode_buffered_frames(frames)


def test_raw_detector_reads_only_labeled_frames(tmp_path):
    from tests.conftest import create_synthetic_mp4
    from app.benchmark import evaluate_detector
    video = create_synthetic_mp4(tmp_path/"sample.mp4", frame_count=5)
    detection = SimpleNamespace(confidence=1, class_name="person", bbox_xyxy=(0,0,20,20))
    detector = SimpleNamespace(detect=lambda image: SimpleNamespace(items=[detection]))
    labels = dict(frames=[0,4], boxes=[[0,"person",1,0,0,20,20]])
    result = evaluate_detector(labels, video, detector)
    assert result["precision"] == .5 and result["recall"] == 1 and "idf1" not in result
    with pytest.raises(ValueError, match="ended"):
        evaluate_detector(dict(frames=[6], boxes=[]), video, detector)

from datetime import datetime, timezone

import cv2
import numpy as np
import pytest

from app.core.config import Settings
from app.database.repositories import events_repo
from app.services.events.photo import assess
from app.services.events.pipeline import VideoProcessingPipeline
from app.services.events.rule_engine import EventRuleEngine
from app.services.events.zones import parse_camera_zones
from app.services.tracking.botsort_tracker import TrackedObject
from app.services.video.clip_buffer import RollingFrameBuffer


def subject(box=(80, 40, 200, 220), score=.7, key=1):
    return TrackedObject(key, 0, "person", score, box, (140, 220), ["person"])


def test_photo_quality_prefers_visible_subject():
    frame = np.random.default_rng(42).integers(0, 255, (260, 340, 3), dtype=np.uint8)
    good = assess(frame, subject(), [], 0)
    assert good.score > assess(frame, subject((0, 40, 120, 220), .99), [], 0).score
    assert good.score > assess(frame, subject((100, 100, 115, 125), .99), [], 0).score
    assert good.score > assess(frame, subject(score=.99), [subject(key=2)], 0).score
    assert assess(frame, subject((0, 0, 80, 80)), [], 0).box[:2] == (0, 0)


@pytest.mark.parametrize("crossing", [True, False])
def test_sharp_crop_and_context_share_one_frame(tmp_path, monkeypatch, crossing):
    frame = np.random.default_rng(5).integers(0, 255, (260, 340, 3), dtype=np.uint8)
    blurred = cv2.GaussianBlur(frame, (31, 31), 8)
    buf = RollingFrameBuffer(fps=10, pre_event_seconds=1)
    engine = EventRuleEngine(session_id="test", rolling_buffer=buf,
                             zones=parse_camera_zones({}, video_width=340, video_height=260))
    for i, img in enumerate([blurred, frame, blurred]):
        bf = buf.append(img, frame_idx=i, timestamp_sec=i/10)
        engine.process_step(frame_bgr=img, buffered_frame=bf, timestamp_sec=i/10,
                            tracks=[subject(score=.7 if i==1 else .99)], polygon_members={},
                            line_crossings={1: [("door", "entry")]} if crossing and i==0 else {})
    evt, = engine.finalize_all(.3)
    assert evt.start_timestamp_sec == 0 and evt.photo.seconds == .1
    assert np.array_equal(evt.best_frame_bgr, frame)
    evt.clip_frames.clear()
    settings = Settings(_env_file=None, cloudinary_enabled=False, snapshots_dir=str(tmp_path))
    monkeypatch.setattr(events_repo, "insert_event", lambda **row: row)
    row = VideoProcessingPipeline(settings=settings)._persist_event(
        evt=evt, camera_id="test", session_id="test", base_timestamp=datetime.now(timezone.utc), fps=10)
    assert row["photo_offset_sec"] == .1
    assert cv2.imread(row["snapshot_path"]).shape == frame.shape
    assert cv2.imread(row["crop_path"]).shape == (208, 140, 3)

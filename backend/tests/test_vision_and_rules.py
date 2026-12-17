from __future__ import annotations

from types import SimpleNamespace
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.services.detection.yolo_detector import DetectionItem, FrameDetections, YoloDetector
from app.services.events.rule_engine import EventRuleEngine
from app.services.events.zones import ZoneConfigError, parse_camera_zones
from app.services.tracking.bytetrack_tracker import ByteTrackSessionTracker
from app.services.video.clip_buffer import (
    RollingFrameBuffer,
    verify_playable_clip,
    verify_readable_image,
    write_event_clip,
    write_snapshot_jpeg,
)
from app.services.video.metadata import InvalidVideoError, extract_video_metadata
from app.services.video.motion import MotionFilter
from tests.conftest import create_synthetic_mp4


def test_metadata_extraction_and_invalid_video(tmp_path: Path) -> None:
    def draw(frame: np.ndarray, idx: int) -> None:
        cv2.rectangle(frame, (20 + idx * 4, 40), (80 + idx * 4, 140), (40, 40, 200), -1)

    mp4_path = create_synthetic_mp4(
        tmp_path / "sample.mp4", width=640, height=360, fps=12.0, frame_count=24, draw_frame_fn=draw
    )
    thumb_path = tmp_path / "thumb.jpg"
    meta = extract_video_metadata(mp4_path, thumbnail_path=thumb_path)

    assert meta.width == 640
    assert meta.height == 360
    assert meta.fps == pytest.approx(12.0, rel=0.05)
    assert meta.frame_count == 24
    assert meta.duration_sec == pytest.approx(2.0, rel=0.1)
    assert meta.thumbnail_path == thumb_path
    assert verify_readable_image(thumb_path)

    bad_file = tmp_path / "corrupt.mp4"
    bad_file.write_bytes(b"not a real video file at all")
    with pytest.raises(InvalidVideoError):
        extract_video_metadata(bad_file)


def test_mog2_motion_mask_generation() -> None:
    mf = MotionFilter(
        history=50,
        var_threshold=20.0,
        detect_shadows=True,
        motion_threshold=0.003,
        warmup_frames=2,
        downscale_width=320,
        morph_kernel_size=3,
    )
    bg = np.full((360, 640, 3), 180, dtype=np.uint8)

    # Warmup frames report motion
    res0 = mf.apply(bg)
    res1 = mf.apply(bg)
    assert res0.has_motion is True
    assert res1.has_motion is True

    # Static frames report no motion after warmup
    for _ in range(10):
        static_res = mf.apply(bg)
    assert static_res.has_motion is False
    assert static_res.motion_ratio < 0.001

    # Moving foreground block triggers motion mask
    moving = bg.copy()
    cv2.rectangle(moving, (120, 80), (260, 300), (20, 20, 20), -1)
    motion_res = mf.apply(moving)
    assert motion_res.has_motion is True
    assert motion_res.foreground_pixels > 100
    assert motion_res.motion_ratio >= 0.003


def test_yolo_detection_output_parsing() -> None:
    detector = YoloDetector(
        confidence_threshold=0.40,
        allowed_classes={"person", "backpack", "car"},
    )
    fake_boxes = SimpleNamespace(
        xyxy=np.array(
            [
                [10.0, 20.0, 100.0, 200.0],  # valid person
                [15.0, 25.0, 90.0, 180.0],   # low confidence -> filtered
                [200.0, 50.0, 300.0, 150.0], # disallowed class 'chair' -> filtered
                [300.0, 50.0, 420.0, 190.0], # valid backpack
            ],
            dtype=np.float32,
        ),
        conf=np.array([0.88, 0.25, 0.91, 0.67], dtype=np.float32),
        cls=np.array([0, 0, 56, 24], dtype=np.float32),
    )
    fake_result = SimpleNamespace(
        names={0: "person", 24: "backpack", 56: "chair"},
        boxes=fake_boxes,
    )

    parsed = detector.parse_ultralytics_result(fake_result)
    assert len(parsed.items) == 2
    assert parsed.class_names == ["person", "backpack"]
    assert parsed.confidence[0] == pytest.approx(0.88)
    assert parsed.confidence[1] == pytest.approx(0.67)


def test_bytetrack_id_persistence_and_session_reset() -> None:
    tracker = ByteTrackSessionTracker(
        track_activation_threshold=0.35,
        track_buffer_steps=10,
        match_threshold=0.8,
    )

    def make_det(x1: float, y1: float, x2: float, y2: float) -> FrameDetections:
        return FrameDetections(
            xyxy=np.array([[x1, y1, x2, y2]], dtype=np.float32),
            confidence=np.array([0.9], dtype=np.float32),
            class_id=np.array([0], dtype=np.int32),
            class_names=["person"],
            items=[DetectionItem(0, "person", 0.9, (x1, y1, x2, y2))],
        )

    empty = FrameDetections(
        xyxy=np.empty((0, 4), dtype=np.float32),
        confidence=np.empty((0,), dtype=np.float32),
        class_id=np.empty((0,), dtype=np.int32),
        class_names=[],
        items=[],
    )

    t0 = tracker.update(make_det(100, 100, 160, 260))
    t1 = tracker.update(make_det(106, 100, 166, 260))
    assert len(t0.tracks) == 1 and len(t1.tracks) == 1
    first_id = t0.tracks[0].track_id
    assert t1.tracks[0].track_id == first_id

    # Short missed detections
    assert tracker.update(empty).tracks == []
    assert tracker.update(empty).tracks == []

    t4 = tracker.update(make_det(118, 100, 178, 260))
    assert len(t4.tracks) == 1
    assert t4.tracks[0].track_id == first_id

    # Reset tracker starts fresh IDs for next session
    tracker.reset()
    t_next = tracker.update(make_det(100, 100, 160, 260))
    assert len(t_next.tracks) == 1
    assert t_next.tracks[0].track_id == 1


def test_zone_config_parsing_scaling_and_validation() -> None:
    cfg = {
        "zones": [
            {"name": "entry_line", "type": "line", "points": [[120, 400], [880, 400]]},
            {
                "name": "reception_wait",
                "type": "polygon",
                "points": [[100, 200], [600, 200], [600, 550], [100, 550]],
            },
            {
                "name": "restricted_door",
                "type": "polygon",
                "points": [[300, 150], [720, 150], [720, 600], [300, 600]],
            },
        ]
    }
    # Video at half of 1280x720 -> coordinates scale 0.5x
    runtime = parse_camera_zones(cfg, video_width=640, video_height=360)
    assert len(runtime.lines) == 1
    assert runtime.lines[0].points == ((60, 200), (440, 200))
    assert len(runtime.polygons) == 2
    assert runtime.polygons[0].is_restricted is False
    assert runtime.polygons[1].is_restricted is True

    # Invalid coordinates / zone types raise ZoneConfigError when strict=True
    with pytest.raises(ZoneConfigError):
        parse_camera_zones(
            {"zones": [{"name": "bad", "type": "circle", "points": [[10, 10]]}]},
            video_width=640,
            video_height=360,
            strict=True,
        )
    with pytest.raises(ZoneConfigError):
        parse_camera_zones(
            {"zones": [{"name": "bad_line", "type": "line", "points": [[10, 10]]}]},
            video_width=640,
            video_height=360,
            strict=True,
        )


def test_entry_exit_direction_logic() -> None:
    import supervision as sv

    cfg = {
        "reference_resolution": [1000, 1000],
        "zones": [
            {
                "name": "gate_line",
                "type": "line",
                "points": [[100, 500], [900, 500]],
                "direction": "top_to_bottom",
            }
        ],
    }
    zones = parse_camera_zones(cfg, video_width=1000, video_height=1000)

    def make_sv(tid: int, bottom_y: float) -> tuple[sv.Detections, dict[int, tuple[float, float]]]:
        xyxy = np.array([[450.0, bottom_y - 120.0, 510.0, bottom_y]], dtype=np.float32)
        det = sv.Detections(
            xyxy=xyxy,
            confidence=np.array([0.9], dtype=np.float32),
            class_id=np.array([0], dtype=np.int32),
            tracker_id=np.array([tid], dtype=np.int32),
        )
        return det, {tid: (480.0, bottom_y)}

    # Cross top -> bottom => entry
    det1, pts1 = make_sv(1, 450.0)
    c1, _ = zones.evaluate(det1, pts1, 0.0)
    assert c1 == {}

    det2, pts2 = make_sv(1, 550.0)
    c2, _ = zones.evaluate(det2, pts2, 0.5)
    assert c2 == {1: [("gate_line", "entry")]}

    # Cross bottom -> top => exit
    det3, pts3 = make_sv(1, 450.0)
    c3, _ = zones.evaluate(det3, pts3, 1.0)
    assert c3 == {1: [("gate_line", "exit")]}


def test_rule_engine_loitering_grace_restricted_dedup_and_general() -> None:
    import supervision as sv
    from app.services.tracking.bytetrack_tracker import TrackedObject

    cfg = {
        "reference_resolution": [1000, 1000],
        "zones": [
            {
                "name": "wait_area",
                "type": "polygon",
                "points": [[100, 100], [400, 100], [400, 400], [100, 400]],
                "restricted": False,
                "loitering_threshold_sec": 4.0,
            },
            {
                "name": "vault_door",
                "type": "polygon",
                "points": [[600, 100], [900, 100], [900, 400], [600, 400]],
                "restricted": True,
            },
        ],
    }
    zones = parse_camera_zones(cfg, video_width=1000, video_height=1000)
    rb = RollingFrameBuffer(fps=10.0, pre_event_seconds=2.0, max_width=320, max_height=240)
    engine = EventRuleEngine(
        session_id="sess-test",
        zones=zones,
        rolling_buffer=rb,
        loitering_duration_sec=4.0,
        missed_detection_grace_sec=2.0,
        event_cooldown_sec=3.0,
        general_activity_min_detections=2,
        general_activity_min_duration_sec=1.0,
        clip_post_event_sec=1.0,
        clip_max_duration_sec=15.0,
        fps=10.0,
    )

    dummy_frame = np.full((240, 320, 3), 128, dtype=np.uint8)

    def step(t_sec: float, tracks_spec: list[tuple[int, float, float, str]]) -> None:
        bf = rb.append(dummy_frame, frame_idx=int(round(t_sec * 10)), timestamp_sec=t_sec)
        engine.append_frame_to_buffers(bf)
        if tracks_spec:
            xyxy = np.array(
                [[x - 20, y - 100, x + 20, y] for _, x, y, _ in tracks_spec],
                dtype=np.float32,
            )
            sv_det = sv.Detections(
                xyxy=xyxy,
                confidence=np.array([0.9] * len(tracks_spec), dtype=np.float32),
                class_id=np.array([0] * len(tracks_spec), dtype=np.int32),
                tracker_id=np.array([tid for tid, _, _, _ in tracks_spec], dtype=np.int32),
            )
            t_objs = [
                TrackedObject(
                    track_id=tid,
                    class_id=0,
                    class_name=cls_name,
                    confidence=0.9,
                    bbox_xyxy=(x - 20, y - 100, x + 20, y),
                    footpoint=(x, y),
                    associated_classes=[cls_name],
                )
                for tid, x, y, cls_name in tracks_spec
            ]
        else:
            sv_det = sv.Detections.empty()
            t_objs = []

        pts = {t.track_id: t.footpoint for t in t_objs}
        lc, pm = zones.evaluate(sv_det, pts, t_sec)
        engine.process_step(
            frame_bgr=dummy_frame,
            buffered_frame=bf,
            timestamp_sec=t_sec,
            tracks=t_objs,
            line_crossings=lc,
            polygon_members=pm,
        )

    # Track 1 enters wait_area at t=0, has a 1s missed detection at t=2 (inside 2s grace),
    # stays until t=5 -> triggers ONE loitering event (not multiple per frame!)
    # Track 2 enters vault_door at t=1 -> triggers ONE restricted_access event.
    # Track 3 walks outside zones from t=1..3 -> triggers ONE general_activity event.
    step(0.0, [(1, 250, 250, "person")])
    step(1.0, [(1, 250, 250, "person"), (2, 750, 250, "person"), (3, 500, 800, "person")])
    step(2.0, [(2, 755, 255, "person"), (3, 510, 800, "person")])  # track 1 missed for 1s!
    step(3.0, [(1, 250, 250, "person"), (2, 755, 255, "person"), (3, 520, 800, "person")])
    step(4.5, [(1, 250, 250, "person")])  # loitering crosses 4.0s threshold!
    step(5.5, [(1, 250, 250, "person")])  # still loitering -> same event, no duplicate!

    finalized = engine.pop_ready_events(5.5) + engine.finalize_all(6.0)
    by_type = {}
    for e in finalized:
        by_type.setdefault(e.event_type, []).append(e)

    assert len(by_type.get("loitering", [])) == 1
    assert by_type["loitering"][0].zone_name == "wait_area"
    assert by_type["loitering"][0].local_track_id == 1

    assert len(by_type.get("restricted_access", [])) == 1
    assert by_type["restricted_access"][0].zone_name == "vault_door"
    assert by_type["restricted_access"][0].local_track_id == 2

    assert len(by_type.get("general_activity", [])) == 1
    assert by_type["general_activity"][0].local_track_id == 3
    assert by_type["general_activity"][0].zone_name == "general"


def test_rolling_buffer_snapshot_and_clip_creation(tmp_path: Path) -> None:
    # 5-second buffer at 10 FPS -> capacity 50 frames
    rb = RollingFrameBuffer(fps=10.0, pre_event_seconds=5.0, max_width=320, max_height=240)
    assert rb.buffer_size == 50

    # Short video: only 15 frames (1.5s) added -> clip reports actual 1.5s, NOT 5s!
    for i in range(15):
        img = np.full((240, 320, 3), 100, dtype=np.uint8)
        cv2.putText(img, f"F{i}", (40, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        rb.append(img, frame_idx=i, timestamp_sec=i / 10.0)

    assert len(rb) == 15
    snap_path = write_snapshot_jpeg(np.full((240, 320, 3), 120, dtype=np.uint8), tmp_path / "snap.jpg")
    assert verify_readable_image(snap_path)

    clip_res = write_event_clip(rb.snapshot(), fps=10.0, out_path=tmp_path / "clip.mp4")
    assert clip_res.frame_count == 15
    assert clip_res.duration_sec == pytest.approx(1.5, rel=0.05)
    assert verify_playable_clip(clip_res.path) >= 1

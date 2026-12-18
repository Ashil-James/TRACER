from types import SimpleNamespace

import numpy as np

from app.core.config import Settings
from app.services.detection.yolo_detector import DetectionItem, FrameDetections, YoloDetector
from app.services.events.pipeline import VideoProcessingPipeline
from app.services.events.rule_engine import EventRuleEngine
from app.services.events.zones import parse_camera_zones
from app.services.tracking.bytetrack_tracker import ByteTrackSessionTracker, TrackedObject
from app.services.video.clip_buffer import RollingFrameBuffer


def detections(*items):
    return FrameDetections.from_items(list(items))


def person(x=10, confidence=0.9):
    return DetectionItem(0, "person", confidence, (x, 10, x + 40, 110))


def test_partial_boxes_and_disagreeing_labels_do_not_hide_distinct_neighbors():
    result = SimpleNamespace(
        orig_shape=(120, 180),
        names={0: "person", 2: "car", 7: "truck", 24: "backpack"},
        boxes=SimpleNamespace(
            xyxy=np.array([
                [-2, 10, 45, 110], [1, 10, 44, 62], [24, 12, 68, 112],
                [8, 25, 30, 60], [80, 25, 171, 100], [80, 25, 172, 101],
                [135, 25, 171, 98], [np.nan, 10, 130, 150], [200, 0, 221, 40],
            ]),
            cls=np.array([0, 0, 0, 24, 2, 7, 2, 0, 0]),
            conf=np.array([.95, .51, .89, .71, .90, .53, .49, .8, .85]),
        ),
    )
    parsed = YoloDetector().parse_ultralytics_result(result)
    assert sorted(parsed.class_names) == ["backpack", "car", "person", "person"]
    assert parsed.xyxy[0, 0] == 0
    assert parsed.xyxy.shape == (4, 4)


def test_weak_matches_extend_a_track_but_cannot_start_or_revive_it():
    pipeline = VideoProcessingPipeline(settings=Settings(_env_file=None, cloudinary_enabled=False))
    assert pipeline.detector.confidence_threshold == 0.10
    tracker = ByteTrackSessionTracker(track_lost_buffer_sec=2)
    weak = detections(person(confidence=.21))
    assert not tracker.update(weak, timestamp_sec=0).tracks
    first = tracker.update(detections(person()), timestamp_sec=.1).tracks[0]
    continued = tracker.update(weak, timestamp_sec=.25).tracks[0]
    assert first.track_id == continued.track_id and not continued.is_strong
    # Wall time, not number of samples, expires a stale ID.
    assert not tracker.update(weak, timestamp_sec=4).tracks
    later = tracker.update(detections(person()), timestamp_sec=4.2).tracks[0]
    assert later.track_id != first.track_id


def test_recover_fragment_only_when_unambiguous_and_appearance_agrees():
    # Force ByteTrack to lose its internal ID before the session's time limit.
    def run(color, second_person=False):
        tracker = ByteTrackSessionTracker(track_buffer_steps=3)
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        initial = detections(person(), person(34)) if second_person else detections(person())
        for i in range(2):
            tracker.update(initial, frame, timestamp_sec=i / 10)
        for i in range(2, 9):
            tracker.update(detections(), frame, timestamp_sec=i / 10)
        for i in range(9, 11):
            result = tracker.update(detections(person(22)), frame + color, timestamp_sec=i / 10)
        return result.tracks[0].track_id

    assert run(0) == 1
    assert run(220) != 1
    assert run(0, second_person=True) == 3


def test_bag_is_one_track_and_only_tags_one_person_after_repeated_matches():
    tracker = ByteTrackSessionTracker()
    bag = DetectionItem(24, "backpack", .92, (37, 37, 55, 67))
    car = DetectionItem(2, "car", .91, (10, 10, 50, 110))
    current = detections(person(), person(33), bag, car)
    first = tracker.update(current)
    assert all(t.associated_classes == [t.class_name] for t in first.tracks)
    result = tracker.update(current)
    assert len(set(result.sv_detections.tracker_id)) == 4
    assert [t.track_id for t in result.tracks] == list(result.sv_detections.tracker_id)
    people = [t for t in result.tracks if t.class_name == "person"]
    assert sum("backpack" in t.associated_classes for t in people) == 1
    assert all("car" not in t.associated_classes for t in people)
    assert sum(t.class_name == "backpack" for t in result.tracks) == 1


def test_reused_raw_id_after_occlusion_does_not_merge_different_appearances():
    tracker = ByteTrackSessionTracker()
    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    for i in range(2):
        before = tracker.update(detections(person()), frame, timestamp_sec=i / 10)
    tracker.update(detections(), frame, timestamp_sec=.5)
    after = tracker.update(detections(person()), frame + 230, timestamp_sec=1)
    assert before.tracks[0].track_id != after.tracks[0].track_id


def test_vehicle_label_corrects_without_counting_a_second_vehicle():
    tracker = ByteTrackSessionTracker()
    box = (10, 20, 90, 65)
    car = DetectionItem(2, "car", .85, box)
    truck = DetectionItem(7, "truck", .6, box)
    tracks = [tracker.update(detections(item)).tracks[0] for item in (truck, car, car, truck)]
    assert len({t.track_id for t in tracks}) == 1
    assert tracks[-1].class_name == "car"
    assert tracks[-1].associated_classes == ["car"]


def test_one_person_can_trigger_multiple_events_but_only_one_track_is_indexed():
    zones = parse_camera_zones({"zones": [
        {"name": "restricted", "type": "polygon", "points": [[0, 0], [1, 0], [1, 1], [0, 1]]},
        {"name": "lobby", "type": "polygon", "points": [[0, 0], [1, 0], [1, 1], [0, 1]]},
    ]}, video_width=120, video_height=120)
    buffer = RollingFrameBuffer(fps=10, pre_event_seconds=1)
    stored = []
    engine = EventRuleEngine(
        session_id="test", zones=zones, rolling_buffer=buffer, on_track_finalized=stored.append,
        clip_post_event_sec=0, loitering_duration_sec=1, missed_detection_grace_sec=2,
    )
    frame = np.zeros((120, 120, 3), dtype=np.uint8)

    def step(t, tracks, crossings=None):
        bf = buffer.append(frame, frame_idx=round(t * 10), timestamp_sec=t)
        engine.append_frame_to_buffers(bf)
        engine.process_step(
            frame_bgr=frame, buffered_frame=bf, timestamp_sec=t, tracks=tracks,
            line_crossings=crossings or {}, polygon_members={"restricted": {1, 2}, "lobby": {3, 4}},
        )
        return engine.pop_ready_events(t)

    def obj(tid, name="person", strong=True):
        return TrackedObject(tid, 0, name, .9 if strong else .2, (10, 5, 50, 95), (30, 95), [name], strong)

    # A single false positive in a restricted zone, a stationary bag, and a
    # person who disappears before the loitering threshold.
    bag = obj(3, "backpack")
    assert not step(0, [obj(1), obj(2), bag, obj(4)])
    events = step(.2, [obj(1), obj(2, strong=False), bag, obj(4)], {1: [("gate", "entry")]})
    events += step(.4, [obj(1), bag, obj(4)], {1: [("gate", "exit")]})
    events += step(1.5, [obj(1), bag])
    events += engine.finalize_all(1.5)
    assert sorted(e.event_type for e in events if e.local_track_id == 1) == ["entry", "exit", "restricted_access"]
    assert not any(e.local_track_id == 2 or e.event_type == "loitering" for e in events)
    assert [(s.track_id, s.primary_class) for s in stored] == [(1, "person"), (3, "backpack"), (4, "person")]
    assert len(stored[0].samples) == 4

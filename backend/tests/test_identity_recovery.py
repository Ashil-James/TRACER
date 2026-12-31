import numpy as np
import pytest

from app.services.detection.yolo_detector import DetectionItem, FrameDetections
from app.services.tracking.botsort_tracker import BoTSORTSessionTracker


def person(x=10, feature=(1, 0), confidence=.92):
    return DetectionItem(0, "person", confidence, (x, 10, x+40, 110),
                         None if feature is None else np.array(feature, dtype=np.float32))


def step(tracker, time, *items, color=60):
    frame = np.full((120, 400, 3), color, dtype=np.uint8)
    return tracker.update(FrameDetections.from_items(list(items)), frame, timestamp_sec=time).tracks


def history(*people, horizon=20):
    tracker = BoTSORTSessionTracker(track_recovery_sec=horizon)
    for t in (0, .125, .25):
        step(tracker, t, *people)
    step(tracker, 3.5)
    assert not tracker.has_live_identities
    return tracker


def test_identity_returns_with_new_motion_segment_and_expires():
    tracker = history(person())
    first = step(tracker, 10, person(85))[0]
    assert first.track_id != 1
    assert tracker.recovery.identity(first.track_id) != 1
    second = step(tracker, 10.125, person(88))[0]
    assert second.track_id == first.track_id
    assert tracker.recovery.identity(second.track_id) == 1
    step(tracker, 10.25, person(89))
    step(tracker, 32)
    assert not tracker.recovery.lost
    assert tracker.recovery.identity(second.track_id) == 1
    for t in (33, 33.125):
        later = step(tracker, t, person(89))[0]
    assert tracker.recovery.identity(later.track_id) != 1
    tracker.reset()
    assert not tracker.recovery.links and not tracker.recovery.live


@pytest.mark.parametrize("old,new,color,horizon", [
    ([person()], [person(feature=(0, 1))], 60, 20),
    ([person()], [person(feature=None)], 60, 20),
    ([person()], [person(confidence=.4)], 60, 20),
    ([person()], [person()], 225, 20),
    ([person()], [person(330)], 60, 20),
    ([person()], [person()], 60, 0),
    ([person(), person(100)], [person(55)], 60, 20),
    ([person()], [person(), person(100)], 60, 20),
    ([person()], [person(), person(100, confidence=.45)], 60, 20),
    ([person(), person(100, (.91, .415))], [person(55)], 60, 20),
])
def test_uncertain_returns_are_never_merged(old, new, color, horizon):
    tracker = history(*old, horizon=horizon)
    for t in (9, 9.125, 9.25):
        tracks = step(tracker, t, *new, color=color)
    assert len(tracks) == len(new)
    assert not tracker.recovery.links


def test_multiple_distinct_people_recover_independently():
    people = [person(), person(130, (0, 1))]
    tracker = history(*people)
    for t in (12, 12.125):
        tracks = step(tracker, t, *reversed(people))
    assert [tracker.recovery.identity(t.track_id) for t in tracks] == [2, 1]


def test_confirmed_ids_compact_recoveries_and_keep_overlaps_separate():
    from app.database.repositories.tracks_repo import confirmed_ids
    rows = [dict(local_track_id=k, class_name=label, first_seen_sec=start, last_seen_sec=end)
            for k, label, start, end in [(2, "car", 0, 20), (4, "person", 1, 3),
                                         (8, "person", 2, 4), (9, "person", 6, 8),
                                         (12, "person", 10, 12)]]
    assert confirmed_ids(rows, {8: 4, 9: 4, 12: 9}) == {4: 1, 8: 2, 9: 1, 12: 1, 2: 3}


def test_edge_return_requires_multiple_views_and_no_competitor():
    from app.services.tracking.edge_returns import EdgeReturns
    frame = np.full((120, 160, 3), 100, dtype=np.uint8)
    edge = EdgeReturns(20)
    for key, start in [(1, 0), (2, 6)]:
        for i in range(3):
            edge.observe(start+i/8, frame, [(key, person(0), None, i+1)])
            if i < 2:
                assert not edge.links(int)
    assert edge.links(int) == {2: 1}
    edge.proposals[2].add(3)
    assert not edge.links(int)

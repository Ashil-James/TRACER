from types import SimpleNamespace

import cv2
import numpy as np

from app.services.events.photo import Photo
from app.services.tracking.evidence import TrackEvidence


def test_best_track_crop_and_items_survive_both_merge_paths(tmp_path):
    evidence = TrackEvidence(tmp_path, 90)

    def add(key, score, time, item):
        track = SimpleNamespace(primary_class="person", detected_objects={"person", item},
            photo=Photo(score, (5, 5, 25, 45), time),
            best_frame_bgr=np.full((50, 50, 3), int(score*100), dtype=np.uint8))
        evidence.record(key, track)

    add(4, .6, 2, "backpack")
    add(4, .7, 7, "bottle")
    add(8, .9, 12, "backpack")
    add(8, .5, 14, "laptop")
    row, = evidence.final_rows({4: 1, 8: 1})
    evidence.cleanup(True)
    assert row[0] == 1 and row[2:] == (12, ["backpack", "bottle", "laptop"])
    assert len(list(tmp_path.glob("track_*.jpg"))) == 1
    image = cv2.imread(row[1])
    assert image.shape == (40, 20, 3) and image.mean() == 90
    evidence.cleanup(False)
    assert not list(tmp_path.iterdir())

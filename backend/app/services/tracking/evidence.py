"""Keep source views for each segment and a best crop for each published identity."""
from collections import defaultdict
from pathlib import Path
from uuid import uuid4

from app.services.storage.media_storage import remove_file_quietly, to_db_relative_path
from app.services.video.clip_buffer import write_snapshot_jpeg


class TrackEvidence:
    def __init__(self, directory: Path, quality: int):
        self.directory = directory
        self.quality = quality
        self.items = defaultdict(set)
        self.photos = {}
        self.keep = set()
        self.views = {}
        self.paths = set()
        self.intervals = []
        self.decisions = {}

    def record(self, key, track, *, temporal=False):
        for photo, frame, crop, _ in getattr(track, "views", []):
            path = self.directory / f"view_{uuid4().hex}.jpg"
            self.paths.add(path)
            write_snapshot_jpeg(crop, path, jpeg_quality=self.quality)
            self.views.setdefault(key, []).append(dict(frame=frame, seconds=photo.seconds,
                score=photo.score, box=photo.box, crop_path=to_db_relative_path(path)))
        if track.primary_class == "person" and not temporal:
            self.items[key].update(track.detected_objects - {"person"})
        photo = track.photo
        if not photo or (key in self.photos and self.photos[key][0] >= photo.score):
            return
        path = self.directory / f"track_{uuid4().hex}.jpg"
        try:
            write_snapshot_jpeg(photo.crop(track.best_frame_bgr), path, jpeg_quality=self.quality)
        except Exception:
            remove_file_quietly(path)
            raise
        if key in self.photos:
            remove_file_quietly(self.photos[key][2])
        self.photos[key] = (photo.score, round(photo.seconds, 3), path)

    def final_rows(self, mapping):
        groups = defaultdict(list)
        for key, dest in mapping.items():
            groups[dest].append(key)
        rows = []
        for dest, keys in groups.items():
            items = sorted(set().union(*(self.items.get(k, set()) for k in keys)))
            best = max((self.photos[k] for k in keys if k in self.photos),
                       key=lambda p: p[0], default=None)
            if best:
                self.keep.add(best[2])
            rows.append((dest, to_db_relative_path(best[2]) if best else None,
                         best[1] if best else None, items))
        return rows

    def cleanup(self, committed):
        if not committed:
            for path in self.paths:
                remove_file_quietly(path)
        for _, _, path in self.photos.values():
            if not committed or path not in self.keep:
                remove_file_quietly(path)

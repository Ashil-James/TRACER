"""Score the subject at source resolution, independently of event confidence."""
from dataclasses import dataclass
from math import sqrt

import cv2
import numpy as np


@dataclass(frozen=True)
class Photo:
    score: float
    box: tuple[int, int, int, int]
    seconds: float

    def crop(self, frame):
        x, y, r, b = self.box
        return frame[y:b, x:r]


def assess(frame, subject, tracks, seconds):
    height, width = frame.shape[:2]
    x, y, r, b = map(round, subject.bbox_xyxy)
    x, y, r, b = max(0, x), max(0, y), min(width, r), min(height, b)
    w, h = r-x, b-y
    if min(w, h) < 2:
        return None
    # Exclude the outline so a sharp background edge cannot dominate focus.
    inner = frame[y+h//10:b-h//10, x+w//10:r-w//10]
    gray = cv2.cvtColor(inner, cv2.COLOR_BGR2GRAY)
    if max(gray.shape) > 320:
        scale = 320 / max(gray.shape)
        gray = cv2.resize(gray, (max(1, round(gray.shape[1]*scale)),
                                 max(1, round(gray.shape[0]*scale))), interpolation=cv2.INTER_AREA)
    variance = cv2.Laplacian(gray, cv2.CV_32F).var()
    focus = variance / (variance + 100.)
    size = min(1., sqrt(w*h) / 160)
    clipped = sum((x <= 1, y <= 1, r >= width-1, b >= height-1))
    overlap = 0.
    for other in tracks:
        if other.track_id == subject.track_id:
            continue
        l, t, right, bottom = other.bbox_xyxy
        area = max(0, min(r, right)-max(x, l)) * max(0, min(b, bottom)-max(y, t))
        overlap = max(overlap, area / (w*h))
    # Box overlap is a visibility heuristic, not a segmentation mask.
    score = (.35*focus + .35*size + .30*subject.confidence
             - .45*overlap - .18*clipped - (0 if subject.is_strong else 2))
    dx, dy = max(2, round(w*.08)), max(2, round(h*.08))
    return Photo(float(score), (max(0,x-dx), max(0,y-dy), min(width,r+dx), min(height,b+dy)), seconds)


def retain_view(views, photo, frame_idx, frame):
    """Bound active-track memory and prefer sharp, distinct, time-separated views."""
    crop = photo.crop(frame)
    if max(crop.shape[:2]) > 640:
        scale = 640 / max(crop.shape[:2])
        crop = cv2.resize(crop, (max(1, round(crop.shape[1]*scale)),
                                 max(1, round(crop.shape[0]*scale))), interpolation=cv2.INTER_AREA)
    signature = cv2.resize(crop, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32)
    if len(views) >= 2 and photo.seconds - views[-1][0].seconds < .5:
        if photo.score <= views[-1][0].score:
            return
        views.pop()
    views.append((photo, frame_idx, crop.copy(), signature))
    if len(views) > 5:
        def utility(j):
            current, _, _, appearance = views[j]
            neighbors = (views[j-1], views[j+1])
            gap = min(abs(current.seconds-v[0].seconds) for v in neighbors)
            change = min(np.mean(np.abs(appearance-v[3])) for v in neighbors)
            return gap * (1 + max(0, current.score) + change/64)
        views.pop(min(range(1, len(views)-1), key=utility))

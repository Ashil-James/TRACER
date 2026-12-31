"""Compare multiple views of people who leave and return at a frame boundary."""
from collections import defaultdict, deque

import cv2
import numpy as np


def clothing(frame, box):
    x, y, r, b = map(int, box)
    w, h = r - x, b - y
    if w < 24 or h < 64:
        return None
    crop = frame[y+h//5:y+3*h//5, x+w//4:r-w//4]
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
    hist = cv2.calcHist([lab], [0, 1, 2], None, [8, 16, 16],
                        [0, 256, 96, 160, 96, 160]).ravel()
    if hist.sum() < crop.shape[0] * crop.shape[1] * .3:
        return None
    return np.sqrt(hist / hist.sum())


def matches(previous, current):
    # Require independent support from multiple views, including views where
    # both the detector embedding and clothing distribution agree.
    a, b = previous[-1][1], current[0][1]
    h = max(a[3]-a[1], b[3]-b[1])
    if min(a[3]-a[1], b[3]-b[1]) < .55*h or abs(a[3]-b[3]) > .35*h:
        return False
    appearance = np.stack([v[2] for v in current]) @ np.stack([v[2] for v in previous]).T
    colors = np.stack([v[3] for v in current]) @ np.stack([v[3] for v in previous]).T
    joint = (appearance >= .68) & (colors >= .75)
    if joint.any(1).sum() >= 3 and joint.any(0).sum() >= 3:
        return True
    # A narrow sliver at the image edge can change scale abruptly. Only
    # consider a brief gap at the same location with both cues repeated.
    return (current[0][0] - previous[-1][0] <= 5
            and abs(a[3]-b[3]) <= .2*h and max(a[2]-a[0], b[2]-b[0]) <= .35*h
            and (appearance.max(1) >= .8).sum() >= 2
            and colors.max() >= .75 and (colors.max(1) >= .65).sum() >= 2
            and (colors.max(0) >= .65).sum() >= 2)


class EdgeReturns:
    def __init__(self, horizon):
        self.horizon = horizon
        self.views = defaultdict(lambda: deque(maxlen=32))
        self.starts = {}
        self.proposals = defaultdict(set)

    def observe(self, now, frame, observations):
        if not self.horizon or frame is None:
            return
        for key in list(self.views):
            if now - self.views[key][-1][0] > self.horizon:
                del self.views[key], self.starts[key]
        for segment, item, _, hits in observations:
            if item.class_name != "person" or item.feature is None or item.confidence < .55:
                continue
            hist = clothing(frame, item.bbox_xyxy)
            vec = np.asarray(item.feature, dtype=np.float32)
            norm = np.linalg.norm(vec)
            if hist is None or not np.isfinite(norm) or norm < 1e-8:
                continue
            x, _, r, _ = item.bbox_xyxy
            edge = -1 if x <= 2 else 1 if r >= frame.shape[1]-2 else 0
            if segment not in self.views:
                self.starts[segment] = (now, edge if hits <= 2 else 0)
            self.views[segment].append((now, item.bbox_xyxy, vec/norm, hist, edge))
        for segment, _, _, _ in observations:
            if segment not in self.views:
                continue
            start, edge = self.starts[segment]
            current = self.views[segment]
            if not edge or len(current) < 3 or now-start > 4:
                continue
            for key, previous in self.views.items():
                gap = start - previous[-1][0]
                if (len(previous) >= 3 and 0 < gap <= self.horizon and previous[-1][4] == edge
                        and key not in self.proposals[segment] and matches(previous, current)):
                    self.proposals[segment].add(key)

    def links(self, identity):
        # Suppress competing assignments in either direction.
        pairs = {(identity(new), identity(old)) for new, candidates in self.proposals.items()
                 for old in candidates if identity(new) != identity(old)}
        from collections import Counter
        incoming = Counter(new for new, old in pairs)
        outgoing = Counter(old for new, old in pairs)
        return {new: old for new, old in pairs if incoming[new] == outgoing[old] == 1}

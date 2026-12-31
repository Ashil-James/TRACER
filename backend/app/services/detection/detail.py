"""Shared detail scans and short-lived appearance support for distant objects."""
from dataclasses import dataclass, replace

import cv2
import numpy as np

from app.services.detection.yolo_detector import DetectionItem, FrameDetections, tracking_group


def overlaps(a, b):
    x, y, r, s = a
    l, t, u, v = b
    area = max(0, min(r,u)-max(x,l)) * max(0, min(s,v)-max(y,t))
    return area > .5 * min((r-x)*(s-y), (u-l)*(v-t))


def same_object(a, b):
    return (tracking_group(a.class_name) == tracking_group(b.class_name)
            and overlaps(a.bbox_xyxy, b.bbox_xyxy))


@dataclass
class Candidate:
    tile: tuple
    item: DetectionItem
    seen: float
    hits: int = 0
    patch: np.ndarray | None = None
    anchor: tuple = ()
    last_check: float = -1.


class SmallObjectDetail:
    def __init__(self, detector, high, low, interval, *, budget=1):
        self.detector = detector
        self.high, self.low = high, low
        self.interval = interval
        self.budget = budget
        self.cursor = 0
        self.next_scan = 0.
        self.next_hint = 0.
        self.scan_index = 0
        self.candidates = []

    @staticmethod
    def side(width, height):
        return min(320, 16 * round(min(width, height) / 80))

    @classmethod
    def tiles(cls, width, height, scan_index=0):
        # Start near the horizon, then sweep other rows within the same scan budget.
        side = cls.side(width, height)
        if side < 64:
            return
        stride = round(.8 * side)
        first = round(height * .375)
        rows = list(range(first, height-side+1, stride))
        rows += [height-side, *range(first-stride, 0, -stride), 0]
        rows = list(dict.fromkeys(rows))
        # Keep the horizon on every pass and rotate the remaining rows.
        other = rows[1:]
        offset = scan_index % len(other)
        columns = (width-side+stride-1)//stride
        for y in (first, other[offset]):
            for col in range(min(11, columns)+1):
                x = round(col*(width-side)/11) if columns > 11 else min(col*stride, width-side)
                yield x, y, side

    def _hint(self, frame, full, strong):
        """Recheck one uncertain small box anywhere in the frame, including outside scan rows."""
        height, width = frame.shape[:2]
        side = self.side(width, height)
        if side < 64:
            return None
        for item in sorted(full.items, key=lambda i: -i.confidence):
            if item.confidence >= self.high:
                continue
            l, t, r, b = item.bbox_xyxy
            if max(r-l, b-t) > side*.65 or any(same_object(i, item) for i in strong):
                continue
            x = min(width-side, max(0, round((l+r-side)/2)))
            y = min(height-side, max(0, round((t+b-side)/2)))
            return x, y, side

    def _detect(self, frame, tiles):
        # A fixed batch bound keeps feature-map memory independent of scene density.
        for start in range(0, len(tiles), 6):
            batch = tiles[start:start+6]
            crops = [frame[y:y+side, x:x+side] for x,y,side in batch]
            results = self.detector.detect_batch(crops, image_size=320)
            for (x, y, side), result in zip(batch, results, strict=True):
                for item in result.items:
                    l, t, r, b = item.bbox_xyxy
                    if min(l, t, side-r, side-b) < 1 or min(r-l, b-t) < 6:
                        continue
                    yield replace(item, bbox_xyxy=(l+x, t+y, r+x, b+y)), (x,y,side)

    def _bridge(self, frame, candidate, now):
        # An appearance match is only a low-stage BoT-SORT association.
        if (candidate.hits < 3 or now-candidate.seen > 2.5 or candidate.patch is None
                or self.high-self.low < .01):
            return None
        patch = candidate.patch
        h, w = patch.shape[:2]
        l, t, r, b = candidate.anchor
        x, y = max(0, l-w), max(0, t-h)
        region = frame[y:b+h, x:r+w]
        scores = cv2.matchTemplate(region, patch, cv2.TM_CCOEFF_NORMED)
        _, score, _, (dx, dy) = cv2.minMaxLoc(scores)
        box = (x+dx, y+dy, x+dx+w, y+dy+h)
        if score < .76 or not overlaps(box, candidate.item.bbox_xyxy):
            return None
        return replace(candidate.item, bbox_xyxy=box, confidence=(self.low+self.high)/2,
                       template_score=score)

    def refine(self, frame, full, now):
        # Reuse full-frame hits instead of paying to rediscover the same subject.
        strong = [i for i in full.items if i.confidence >= self.high]
        active = [c for c in self.candidates if now-c.seen <= 2.5
                  and not any(same_object(i, c.item) for i in strong)]
        # For a stable, confirmed subject check appearance between YOLO refreshes.
        # Skipped checks never extend the lifetime of the last actual detection.
        pending = []
        for c in active:
            if now - c.last_check < .2 and c.hits >= 3:
                match = self._bridge(frame, c, now)
                if match is not None and match.template_score >= .88:
                    continue
            pending.append(c.tile)
        follow = list(dict.fromkeys(pending))
        if len(follow) > self.budget:
            offset = self.cursor % len(follow)
            follow = (follow[offset:] + follow[:offset])[:self.budget]
            self.cursor += self.budget
        if now >= self.next_scan:
            self.next_scan = now + self.interval
            follow.extend(self.tiles(frame.shape[1], frame.shape[0], self.scan_index))
            self.scan_index += 1
        elif len(follow) < self.budget and now >= self.next_hint:
            hint = self._hint(frame, full, strong)
            if hint and not any(overlaps(c.item.bbox_xyxy, (hint[0], hint[1],
                               hint[0]+hint[2], hint[1]+hint[2])) for c in active):
                follow.append(hint)
                self.next_hint = now + .75
        tiles = list(dict.fromkeys(follow))
        if not tiles and not active:
            self.candidates = []
            return full

        found = sorted(self._detect(frame, tiles), key=lambda pair: -pair[0].confidence)
        output = list(full.items)
        retained = []

        def add(item):
            for i, prev in enumerate(output):
                if same_object(prev, item):
                    if (item.template_score is None and prev.confidence < self.high
                            and item.confidence > prev.confidence):
                        output[i] = item
                        return True
                    return False
            output.append(item)
            return True

        for candidate in active:
            if candidate.tile in tiles:
                candidate.last_check = now
            item = next((item for item, tile in found if tile == candidate.tile
                         and same_object(item, candidate.item)), None)
            if item is None:
                item = self._bridge(frame, candidate, now)
                if item is None:
                    if now-candidate.seen < .5:
                        retained.append(candidate)
                    continue
            add(item)
            candidate.item = item
            if item.template_score is None:
                self._update(candidate, frame, now)
            retained.append(candidate)
        for item, tile in found:
            if item.confidence < self.high:
                break
            if any(same_object(c.item, item) for c in retained) or not add(item):
                continue
            candidate = Candidate(tile, item, now)
            self._update(candidate, frame, now)
            retained.append(candidate)
        self.candidates = retained[:max(4, self.budget*2)]
        return FrameDetections.from_items(output)

    def _update(self, candidate, frame, now):
        candidate.seen = candidate.last_check = now
        if candidate.item.confidence >= self.high:
            candidate.hits += 1
        l, t, r, b = map(round, candidate.item.bbox_xyxy)
        patch = frame[t:b, l:r]
        if cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).std() >= 8:
            candidate.patch = patch.copy()
            candidate.anchor = (l,t,r,b)

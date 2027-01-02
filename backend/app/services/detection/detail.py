"""Shared detail scans and short-lived appearance support for distant objects."""
from collections import defaultdict
from dataclasses import dataclass, replace

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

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
        self.failed_checks = {}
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

    def _resolve_crowds(self, frame, full, now):
        """Share one mirrored view across ambiguous classes at the same image height."""
        by_label = defaultdict(list)
        for item in full.items:
            by_label[item.class_name].append(item)

        targets = {}
        for label, items in by_label.items():
            if len(items) < 2:
                continue
            plausible = [i for i in items if i.confidence >= max(.2, self.low)]
            # Retry quickly when a pan reveals more subjects. Repeated unsuccessful
            # checks of a similarly sized group back off to one per second.
            deadline, previous = self.failed_checks.get(label, (0, 0))
            if now < deadline and len(plausible) < previous + 2:
                continue
            strong = [i for i in plausible if i.confidence >= self.high]
            # Without a weak proposal, a one-to-one recheck cannot increase the count.
            if not strong or len(strong) == len(items):
                continue
            if any(overlaps(a.bbox_xyxy, b.bbox_xyxy)
                   for a in strong for b in plausible if a is not b):
                targets[label] = plausible
        if not targets:
            return full

        height, width = frame.shape[:2]
        # Prioritize the densest group. Include enough vertical context for tall subjects.
        primary = max(targets, key=lambda label: len(targets[label]))
        boxes = [item.bbox_xyxy for item in targets[primary]]
        # Reuse a small set of tensor shapes as boxes grow during a pan.
        required = 1.25 * max(b-t for _,t,_,b in boxes)
        band = min(height, next((h for h in (width//2, 3*width//4, width)
                                 if h >= required), height))
        center = np.median([(t+b)/2 for _,t,_,b in boxes])
        top = min(height-band, max(0, int(center)-band//2))
        crop = cv2.flip(frame[top:top+band], 1)
        # Keep the pixel budget near 640 x 320 even for taller crops.
        size = 640 if band <= width//2 else 512
        result = self.detector.detect(crop, image_size=min(size, self.detector.image_size))
        alternate = defaultdict(list)
        for item in result.items:
            if item.class_name not in targets:
                continue
            l, t, r, b = item.bbox_xyxy
            if (top and t < 1) or (top+band < height and b > band-1):
                continue
            alternate[item.class_name].append(
                replace(item, bbox_xyxy=(width-r, top+t, width-l, top+b)))

        replacements = {}
        for label, proposals in targets.items():
            candidates = alternate[label]
            revised = self._supported_split(by_label[label], candidates)
            if revised is not None:
                replacements[label] = revised
                self.failed_checks.pop(label, None)
            elif label == primary:
                deadline, _ = self.failed_checks.get(label, (0, 0))
                delay = .125 if len(proposals) >= 3 else .5
                if label in self.failed_checks and now <= deadline + 1:
                    delay = 1.
                self.failed_checks[label] = (now + delay, len(proposals))
        if not replacements:
            return full
        kept = [item for item in full.items if item.class_name not in replacements]
        for revised in replacements.values():
            kept.extend(revised)
        return FrameDetections.from_items(kept)

    def _supported_split(self, original, alternate):
        """Require a distinct source proposal for each strong box in the second view."""
        confirmed = [i for i in alternate if i.confidence >= self.high]
        if not confirmed or len(confirmed) > len(original):
            return None
        support = np.array([[overlaps(i.bbox_xyxy, j.bbox_xyxy) for j in original]
                            for i in confirmed], dtype=bool)
        covered = support.any(axis=0)
        strong = covered & np.array([item.confidence >= self.high for item in original])
        if not 0 < strong.sum() < len(confirmed):
            return None
        # Prefer matches to existing strong detections. A split elsewhere must
        # never hide two previously distinct subjects behind a single box.
        cost = np.where(support, ~strong, len(confirmed) + 1)
        rows, cols = linear_sum_assignment(cost)
        if not support[rows, cols].all() or strong[cols].sum() != strong.sum():
            return None
        # Preserve subjects outside the crop. Do not feed two weak matches for one track.
        kept = [item for item, hit in zip(original, covered) if not hit]
        return kept + [item for item in alternate if item.confidence >= self.high
                       or not any(overlaps(item.bbox_xyxy, i.bbox_xyxy) for i in kept)]

    def refine(self, frame, full, now):
        full = self._resolve_crowds(frame, full, now)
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

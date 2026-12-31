"""Time-local proximity and co-motion evidence. Never infer ownership."""
from collections import deque
from math import dist


def center(obj):
    x, y, r, b = obj.bbox_xyxy
    return ((x+r)/2, (y+b)/2)


class Relationships:
    def __init__(self):
        self.windows = {}
        self.active = {}
        self.intervals = []

    def observe(self, now, pairs):
        seen = set()
        for person, item in pairs:
            key = (person.track_id, item.track_id)
            seen.add(key)
            window = self.windows.setdefault(key, deque())
            if window and now - window[-1][0] > .75:
                window.clear()
                self.active.pop(key, None)
            while window and now - window[0][0] > 1.5:
                window.popleft()
            p, i = center(person), center(item)
            window.append((now, p, i))
            if len(window) < 2:
                continue
            start, p0, i0 = window[0]
            height = max(1, person.bbox_xyxy[3] - person.bbox_xyxy[1])
            delta = dist((p[0]-p0[0], p[1]-p0[1]), (i[0]-i0[0], i[1]-i0[1]))
            relative = [(a[0]-b[0], a[1]-b[1]) for _, a, b in window]
            stable = all(dist(offset, relative[0]) <= .15*height for offset in relative)
            moving = (stable and len(window) >= 4 and now-start >= .5
                      and min(dist(p,p0), dist(i,i0)) >= .12*height
                      and delta <= .08*height)
            relation = "moving_together" if moving else "near"
            row = self.active.get(key)
            if row and row["relation"] == relation:
                row["end_sec"] = now
                row["observations"] += 1
            else:
                row = dict(person_segment=key[0], item_segment=key[1], relation=relation,
                           start_sec=now if row else start, end_sec=now,
                           observations=1 if row else len(window))
                self.active[key] = row
                self.intervals.append(row)
        for key in self.windows.keys() - seen:
            del self.windows[key]
            self.active.pop(key, None)

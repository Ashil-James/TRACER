"""Short-lived appearance memory. Never reuse a movement segment across a long gap."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np


@dataclass
class Profile:
    label: str
    seen: float
    box: tuple
    vector: np.ndarray
    color: np.ndarray
    hits: int = 1
    candidate: int | None = None


def compatible(old: Profile, new: Profile, *, min_similarity: float = 0.93) -> bool:
    if old.label != new.label or old.vector.shape != new.vector.shape:
        return False
    x, y, r, b = old.box
    u, v, s, t = new.box
    # Constrain travel and scale in subject-relative units for a fixed camera.
    height = max(b - y, t - v)
    if min(b - y, t - v) < 0.6 * height:
        return False
    if np.hypot((x + r - u - s) / 2, b - t) > 2.5 * height:
        return False
    return (np.mean(np.abs(old.color - new.color)) <= 30
            and float(old.vector @ new.vector) >= min_similarity)


class IdentityRecovery:
    def __init__(self, horizon: float):
        self.horizon = horizon
        self.live: dict[int, Profile] = {}
        self.lost: dict[int, Profile] = {}
        self.decisions = {}
        self.last_segments = {}
        self.links: dict[int, int] = {}

    def identity(self, segment: int) -> int:
        return self.links.get(segment, segment)

    def expire(self, active: set[int], now: float) -> None:
        for segment in self.live.keys() - active:
            profile = self.live.pop(segment)
            if profile.hits >= 3:
                self.lost[self.identity(segment)] = profile
                self.last_segments[self.identity(segment)] = segment
        # Only the lightweight ID links survive beyond the recovery horizon.
        self.lost = {k: p for k, p in self.lost.items() if now - p.seen <= self.horizon}

    def observe(self, observations, now: float) -> None:
        fresh = {}
        for segment, item, color, hits in observations:
            if item.feature is None or color is None:
                if segment in self.live:
                    self.live[segment].candidate = None
                continue
            vec = np.asarray(item.feature, dtype=np.float32).reshape(-1)
            norm = np.linalg.norm(vec)
            if not np.isfinite(norm) or norm < 1e-8:
                self.live.pop(segment, None)
                continue
            fresh[segment] = (Profile(item.class_name, now, item.bbox_xyxy, vec / norm, color), hits, item.confidence)

        # Both directions must be unique. A second plausible match vetoes
        # recovery even if one similarity score is slightly better.
        options = {}
        if self.lost and any(h <= 2 for _, h, _ in fresh.values()):
            for segment, (sample, _, _) in fresh.items():
                # Near misses may block an assignment but cannot win one.
                options[segment] = [
                    k for k, old in self.lost.items()
                    if compatible(old, sample, min_similarity=0.88)
                ]
        votes = Counter(k for keys in options.values() for k in keys)
        for segment, (sample, hits, confidence) in fresh.items():
            if confidence < 0.55:
                if segment in self.live:
                    self.live[segment].candidate = None
                continue
            old = self.live.get(segment)
            keys = options.get(segment, [])
            match = keys[0] if len(keys) == 1 and votes[keys[0]] == 1 else None
            if match is not None and not compatible(self.lost[match], sample):
                match = None
            if hits == 1:
                sample.candidate = match
            if old is not None and old.label == sample.label and old.vector.shape == sample.vector.shape:
                if (hits == 2 and match is not None and old.candidate == match
                        and now - old.seen <= 1.0 and compatible(old, sample)):
                    self.links[segment] = match
                    prior = self.lost.pop(match)
                    self.decisions[segment] = dict(method="appearance", target=self.last_segments.get(match, match),
                        gap_sec=old.seen-prior.seen, similarity=float(prior.vector @ sample.vector))
                if float(old.vector @ sample.vector) >= 0.80:
                    avg = 0.8 * old.vector + 0.2 * sample.vector
                    sample.vector = avg / np.linalg.norm(avg)
                    sample.color = 0.8 * old.color + 0.2 * sample.color
                    sample.hits = old.hits + 1
            self.live[segment] = sample

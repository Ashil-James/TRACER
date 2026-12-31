"""Schedule detector updates in video time, independent of processing speed."""

from math import isfinite


class VideoClock:
    def __init__(self, fps: float):
        self.step = 1.0 / fps
        self.time = None
        self.origin = None

    def advance(self, position_ms: float) -> float:
        fallback = 0.0 if self.time is None else self.time + self.step
        if isfinite(position_ms) and position_ms >= 0:
            pts = position_ms / 1000.0
            if self.origin is None:
                self.origin = pts - fallback
            relative = pts - self.origin
            if self.time is None or relative > self.time + 1e-8:
                fallback = relative
        self.time = fallback
        return fallback


class InferenceSchedule:
    def __init__(self, source_fps: float, target_fps: float, idle_sec: float):
        self.period = 1.0 / min(source_fps, max(0.5, target_fps))
        self.idle = idle_sec
        self.waiting = False
        self.last = None
        self.deadline = 0.0
        self.pending = False

    def due(self, now: float, *, motion: bool, active: bool) -> bool:
        # Remember even a single motion pulse between scheduled observations.
        self.pending |= motion
        if self.last is not None:
            if now + 1e-8 < self.deadline:
                return False
            if not (active or self.pending):
                self.waiting = True
                if self.idle <= 0 or now - self.last + 1e-8 < self.idle:
                    return False

        # Advance the ideal deadline, avoiding cumulative frame rounding.
        # Re-anchor after idle or dropped frames instead of catch-up bursts.
        if self.last is None or self.waiting or now - self.deadline >= self.period - 1e-8:
            self.deadline = now
        self.waiting = False
        self.deadline += self.period
        self.pending = False
        self.last = now
        return True

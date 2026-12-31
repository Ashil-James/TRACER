from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from app.services.events.photo import Photo, assess, retain_view
from app.services.events.zones import CameraZonesRuntime, PolygonZoneRuntime
from app.services.tracking.botsort_tracker import TrackedObject
from app.services.video.clip_buffer import BufferedFrame, RollingFrameBuffer


@dataclass
class ActiveEvent:
    event_key: str
    local_track_id: int
    primary_class: str
    event_type: str
    zone_name: str
    start_timestamp_sec: float
    end_timestamp_sec: float
    best_frame_bgr: np.ndarray
    best_confidence: float
    photo: Optional[Photo] = None
    confidences: List[float] = field(default_factory=list)
    detected_objects: Set[str] = field(default_factory=set)
    clip_frames: List[BufferedFrame] = field(default_factory=list)
    post_roll_until_sec: Optional[float] = None
    max_clip_frames: int = 900

    def add_observation(
        self,
        *,
        timestamp_sec: float,
        frame_bgr: np.ndarray,
        confidence: float,
        objects: List[str],
        photo: Optional[Photo],
    ) -> None:
        self.end_timestamp_sec = max(self.end_timestamp_sec, timestamp_sec)
        self.confidences.append(float(confidence))
        self.detected_objects.update(objects)
        if photo and (not self.photo or photo.score > self.photo.score):
            self.photo = photo
            self.best_confidence = float(confidence)
            self.best_frame_bgr = frame_bgr.copy()

    def append_clip_frame(self, buffered_frame: BufferedFrame) -> None:
        if len(self.clip_frames) < self.max_clip_frames:
            self.clip_frames.append(buffered_frame)

    @property
    def summary_confidence(self) -> float:
        if not self.confidences:
            return max(0.0, min(1.0, self.best_confidence))
        avg = sum(self.confidences) / len(self.confidences)
        return round(max(0.0, min(1.0, avg)), 4)

    @property
    def sorted_objects(self) -> List[str]:
        return [self.primary_class, *sorted(self.detected_objects - {self.primary_class})]


@dataclass
class ZoneOccupancyState:
    zone_name: str
    is_restricted: bool
    is_active: bool = False
    entered_at_sec: float = 0.0
    last_inside_sec: float = 0.0
    missed_since_sec: Optional[float] = None
    active_event_key: Optional[str] = None
    entry_pre_frames: List[BufferedFrame] = field(default_factory=list)
    dwell_frames: List[BufferedFrame] = field(default_factory=list)
    best_frame_bgr: Optional[np.ndarray] = None
    best_confidence: float = 0.0
    photo: Optional[Photo] = None
    confidences: List[float] = field(default_factory=list)
    detected_objects: Set[str] = field(default_factory=set)


@dataclass
class TrackRuntimeState:
    track_id: int
    primary_class: str
    first_seen_sec: float
    last_seen_sec: float
    detection_count: int
    best_frame_bgr: np.ndarray
    best_confidence: float
    photo: Optional[Photo] = None
    confidences: List[float] = field(default_factory=list)
    detected_objects: Set[str] = field(default_factory=set)
    zone_hits: Dict[str, int] = field(default_factory=dict)
    has_specific_event: bool = False
    cooldowns: Dict[Tuple[str, str], float] = field(default_factory=dict)
    zone_occupancy: Dict[str, ZoneOccupancyState] = field(default_factory=dict)
    candidate_frames: List[BufferedFrame] = field(default_factory=list)
    observations: list = field(default_factory=list)
    views: list = field(default_factory=list)
    samples: list[tuple[float, int, int, int, int]] = field(default_factory=list)

    @property
    def primary_zone_name(self) -> str:
        if not self.zone_hits:
            return "general"
        return max(self.zone_hits.items(), key=lambda kv: kv[1])[0]


class EventRuleEngine:
    """
    Stateful Pipeline A rule engine for entry, exit, loitering, restricted_access,
    and general_activity with cooldown deduplication and missed-detection grace.
    """

    def __init__(
        self,
        *,
        session_id: str,
        zones: CameraZonesRuntime,
        rolling_buffer: RollingFrameBuffer,
        loitering_duration_sec: float = 8.0,
        missed_detection_grace_sec: float = 2.5,
        event_cooldown_sec: float = 5.0,
        general_activity_min_detections: int = 3,
        general_activity_min_duration_sec: float = 1.0,
        clip_post_event_sec: float = 2.5,
        clip_max_duration_sec: float = 30.0,
        fps: float = 30.0,
        track_expire_sec: float = 3.5,
        on_track_finalized: Optional[Callable[[TrackRuntimeState], None]] = None,
    ) -> None:
        self.session_id = session_id
        self.zones = zones
        self.rolling_buffer = rolling_buffer
        self.loitering_duration_sec = float(loitering_duration_sec)
        self.missed_detection_grace_sec = float(missed_detection_grace_sec)
        self.event_cooldown_sec = float(event_cooldown_sec)
        self.general_activity_min_detections = max(1, int(general_activity_min_detections))
        self.general_activity_min_duration_sec = float(general_activity_min_duration_sec)
        self.clip_post_event_sec = max(0.0, float(clip_post_event_sec))
        self.track_expire_sec = max(self.missed_detection_grace_sec, float(track_expire_sec))
        self.on_track_finalized = on_track_finalized

        safe_fps = rolling_buffer.fps
        self.max_clip_frames = max(10, int(round(safe_fps * max(1.0, float(clip_max_duration_sec)))))

        self._tracks: Dict[int, TrackRuntimeState] = {}
        self._active_events: Dict[str, ActiveEvent] = {}
        self._event_seq = 0
        self._poly_by_name: Dict[str, PolygonZoneRuntime] = {p.name: p for p in zones.polygons}

    def has_active_tracks_or_events(self) -> bool:
        return bool(self._tracks or self._active_events)

    def _next_event_key(self, track_id: int, event_type: str, zone_name: str) -> str:
        self._event_seq += 1
        return f"{self.session_id}:{track_id}:{event_type}:{zone_name}:{self._event_seq}"

    def _in_cooldown(self, track: TrackRuntimeState, event_type: str, zone_name: str, now_sec: float) -> bool:
        last_sec = track.cooldowns.get((event_type, zone_name))
        if last_sec is None:
            return False
        return (now_sec - last_sec) < self.event_cooldown_sec

    def append_frame_to_buffers(self, buffered_frame: BufferedFrame) -> None:
        """Append each raw frame to active events, pending loitering zones, and general candidates."""
        for evt in self._active_events.values():
            evt.append_clip_frame(buffered_frame)

        for track in self._tracks.values():
            if not track.has_specific_event and len(track.candidate_frames) < self.max_clip_frames:
                track.candidate_frames.append(buffered_frame)
            for occ in track.zone_occupancy.values():
                if occ.is_active and occ.active_event_key is None:
                    if len(occ.dwell_frames) < self.max_clip_frames:
                        occ.dwell_frames.append(buffered_frame)

    def process_step(
        self,
        *,
        frame_bgr: np.ndarray,
        buffered_frame: BufferedFrame,
        timestamp_sec: float,
        tracks: List[TrackedObject],
        line_crossings: Dict[int, List[Tuple[str, str]]],
        polygon_members: Dict[str, Set[int]],
    ) -> None:
        """Advance event state machines for all current and recently active tracks."""
        seen_ids: Set[int] = set()

        for obj in tracks:
            if obj.track_id in seen_ids:
                continue
            seen_ids.add(obj.track_id)
            photo = assess(frame_bgr, obj, tracks, timestamp_sec)
            # Line crossings can use a clearer view just after the crossing.
            for evt in self._active_events.values():
                if (evt.local_track_id == obj.track_id and evt.event_type in ("entry", "exit")
                        and timestamp_sec <= evt.start_timestamp_sec + min(.5, self.clip_post_event_sec)
                        and photo and (not evt.photo or photo.score > evt.photo.score)):
                    evt.best_frame_bgr = frame_bgr.copy()
                    evt.best_confidence = obj.confidence
                    evt.photo = photo
            state = self._tracks.get(obj.track_id)
            if state is None:
                pre_frames = self.rolling_buffer.snapshot()
                if not pre_frames or pre_frames[-1].frame_idx != buffered_frame.frame_idx:
                    pre_frames.append(buffered_frame)
                state = TrackRuntimeState(
                    track_id=obj.track_id,
                    primary_class=obj.class_name,
                    first_seen_sec=timestamp_sec,
                    last_seen_sec=timestamp_sec,
                    detection_count=int(obj.is_strong),
                    best_frame_bgr=frame_bgr.copy(),
                    best_confidence=obj.confidence,
                    photo=photo,
                    confidences=[obj.confidence],
                    detected_objects=set(obj.associated_classes),
                    candidate_frames=pre_frames[-self.max_clip_frames :],
                )
                self._tracks[obj.track_id] = state
            else:
                state.last_seen_sec = timestamp_sec
                state.detection_count += int(obj.is_strong)
                if obj.template_score is None:
                    state.confidences.append(obj.confidence)
                if state.primary_class == "person":
                    state.detected_objects.update(obj.associated_classes)
                elif not state.has_specific_event:
                    # Keep exactly one subject label, fixed once evidence is emitted.
                    state.primary_class = obj.class_name
                    state.detected_objects = {obj.class_name}
                if photo and (not state.photo or photo.score > state.photo.score):
                    state.photo = photo
                    state.best_confidence = obj.confidence
                    state.best_frame_bgr = frame_bgr.copy()

            if self.on_track_finalized is not None:
                left, top, right, bottom = map(round, obj.bbox_xyxy)
                state.samples.append((round(timestamp_sec, 3), left, top, right, bottom))
                observation = (buffered_frame.frame_idx, float(obj.confidence), bool(obj.is_strong), obj.resume)
                if obj.template_score is not None:
                    observation = (buffered_frame.frame_idx, None, False, obj.resume,
                                   {"template_score": obj.template_score})
                state.observations.append(observation)
                if photo and obj.is_strong:
                    retain_view(state.views, photo, buffered_frame.frame_idx, frame_bgr)

            # Only strong observations confirm a subject. Keep weaker matches for
            # continuity, but do not create a new line event from an uncertain box.
            # 1. Line crossing rules -> entry / exit
            for zone_name, event_type in line_crossings.get(obj.track_id, ()):
                if not obj.is_strong or self._in_cooldown(state, event_type, zone_name, timestamp_sec):
                    continue
                self._start_line_event(
                    state=state,
                    event_type=event_type,
                    zone_name=zone_name,
                    frame_bgr=frame_bgr,
                    buffered_frame=buffered_frame,
                    timestamp_sec=timestamp_sec,
                    confidence=obj.confidence,
                    photo=photo,
                    objects=obj.associated_classes if state.primary_class == "person" else [state.primary_class],
                )

            # 2. Polygon rules -> restricted_access / loitering
            for poly in self.zones.polygons:
                is_inside = obj.track_id in polygon_members.get(poly.name, set())
                if is_inside:
                    state.zone_hits[poly.name] = state.zone_hits.get(poly.name, 0) + 1
                if state.primary_class != "person":
                    continue
                self._update_polygon_state(
                    state=state,
                    poly=poly,
                    is_inside=is_inside,
                    associated_objects=obj.associated_classes,
                    confidence=obj.confidence,
                    photo=photo,
                    frame_bgr=frame_bgr,
                    buffered_frame=buffered_frame,
                    timestamp_sec=timestamp_sec,
                )

        # 3. Handle missed detections on active tracks (preserve loitering/restricted timers during grace)
        expired_ids: List[int] = []
        for tid, state in self._tracks.items():
            if tid in seen_ids:
                continue

            for poly in self.zones.polygons:
                occ = state.zone_occupancy.get(poly.name)
                if occ and occ.is_active:
                    self._update_polygon_state(
                        state=state,
                        poly=poly,
                        is_inside=False,
                        associated_objects=[],
                        confidence=0.0,
                        frame_bgr=None,
                        buffered_frame=buffered_frame,
                        timestamp_sec=timestamp_sec,
                    )

            if (timestamp_sec - state.last_seen_sec) > self.track_expire_sec:
                expired_ids.append(tid)

        for tid in expired_ids:
            state = self._tracks.pop(tid)
            self._retire_track(state, now_sec=timestamp_sec)

    def _start_line_event(
        self,
        *,
        state: TrackRuntimeState,
        event_type: str,
        zone_name: str,
        frame_bgr: np.ndarray,
        buffered_frame: BufferedFrame,
        timestamp_sec: float,
        confidence: float,
        objects: List[str],
        photo: Optional[Photo],
    ) -> None:
        key = self._next_event_key(state.track_id, event_type, zone_name)
        pre_frames = self.rolling_buffer.snapshot()
        if not pre_frames or pre_frames[-1].frame_idx != buffered_frame.frame_idx:
            pre_frames.append(buffered_frame)

        evt = ActiveEvent(
            event_key=key,
            local_track_id=state.track_id,
            primary_class=state.primary_class,
            event_type=event_type,
            zone_name=zone_name,
            start_timestamp_sec=timestamp_sec,
            end_timestamp_sec=timestamp_sec,
            best_frame_bgr=frame_bgr.copy(),
            best_confidence=confidence,
            photo=photo,
            confidences=[confidence],
            detected_objects=set(objects),
            clip_frames=pre_frames[-self.max_clip_frames :],
            post_roll_until_sec=timestamp_sec + self.clip_post_event_sec,
            max_clip_frames=self.max_clip_frames,
        )
        self._active_events[key] = evt
        state.has_specific_event = True
        state.candidate_frames.clear()
        state.cooldowns[(event_type, zone_name)] = timestamp_sec

    def _update_polygon_state(
        self,
        *,
        state: TrackRuntimeState,
        poly: PolygonZoneRuntime,
        is_inside: bool,
        associated_objects: List[str],
        confidence: float,
        frame_bgr: Optional[np.ndarray],
        buffered_frame: BufferedFrame,
        timestamp_sec: float,
        photo: Optional[Photo] = None,
    ) -> None:
        occ = state.zone_occupancy.get(poly.name)
        if occ is None:
            if not is_inside:
                return
            occ = ZoneOccupancyState(zone_name=poly.name, is_restricted=poly.is_restricted)
            state.zone_occupancy[poly.name] = occ

        if is_inside:
            assert frame_bgr is not None
            if not occ.is_active:
                pre_frames = self.rolling_buffer.snapshot()
                if not pre_frames or pre_frames[-1].frame_idx != buffered_frame.frame_idx:
                    pre_frames.append(buffered_frame)
                occ.is_active = True
                occ.entered_at_sec = timestamp_sec
                occ.last_inside_sec = timestamp_sec
                occ.missed_since_sec = None
                occ.entry_pre_frames = pre_frames[-self.max_clip_frames :]
                occ.dwell_frames = []
                occ.best_frame_bgr = frame_bgr.copy()
                occ.best_confidence = confidence
                occ.photo = photo
                occ.confidences = [confidence]
                occ.detected_objects = set(associated_objects)

                if poly.is_restricted:
                    if not self._in_cooldown(state, "restricted_access", poly.name, timestamp_sec):
                        key = self._next_event_key(state.track_id, "restricted_access", poly.name)
                        evt = ActiveEvent(
                            event_key=key,
                            local_track_id=state.track_id,
                            primary_class=state.primary_class,
                            event_type="restricted_access",
                            zone_name=poly.name,
                            start_timestamp_sec=timestamp_sec,
                            end_timestamp_sec=timestamp_sec,
                            best_frame_bgr=frame_bgr.copy(),
                            best_confidence=confidence,
                            photo=photo,
                            confidences=[confidence],
                            detected_objects=set(associated_objects),
                            clip_frames=list(occ.entry_pre_frames),
                            post_roll_until_sec=None,
                            max_clip_frames=self.max_clip_frames,
                        )
                        self._active_events[key] = evt
                        occ.active_event_key = key
                        state.has_specific_event = True
                        state.candidate_frames.clear()
                        state.cooldowns[("restricted_access", poly.name)] = timestamp_sec
            else:
                occ.last_inside_sec = timestamp_sec
                occ.missed_since_sec = None
                occ.confidences.append(confidence)
                occ.detected_objects.update(associated_objects)
                if not occ.active_event_key and photo and (not occ.photo or photo.score > occ.photo.score):
                    occ.photo = photo
                    occ.best_confidence = confidence
                    occ.best_frame_bgr = frame_bgr.copy()

                if occ.active_event_key and occ.active_event_key in self._active_events:
                    self._active_events[occ.active_event_key].add_observation(
                        timestamp_sec=timestamp_sec,
                        frame_bgr=frame_bgr,
                        confidence=confidence,
                        objects=associated_objects,
                        photo=photo,
                    )
                elif not poly.is_restricted:
                    threshold = (
                        poly.loitering_threshold_sec
                        if poly.loitering_threshold_sec is not None
                        else self.loitering_duration_sec
                    )
                    dwell_sec = timestamp_sec - occ.entered_at_sec
                    if dwell_sec >= threshold and not self._in_cooldown(
                        state, "loitering", poly.name, occ.entered_at_sec
                    ):
                        key = self._next_event_key(state.track_id, "loitering", poly.name)
                        combined_frames = (occ.entry_pre_frames + occ.dwell_frames)[-self.max_clip_frames :]
                        best_img = occ.best_frame_bgr if occ.best_frame_bgr is not None else frame_bgr.copy()
                        evt = ActiveEvent(
                            event_key=key,
                            local_track_id=state.track_id,
                            primary_class=state.primary_class,
                            event_type="loitering",
                            zone_name=poly.name,
                            start_timestamp_sec=occ.entered_at_sec,
                            end_timestamp_sec=timestamp_sec,
                            best_frame_bgr=best_img,
                            best_confidence=occ.best_confidence,
                            photo=occ.photo,
                            confidences=list(occ.confidences),
                            detected_objects=set(occ.detected_objects),
                            clip_frames=combined_frames,
                            post_roll_until_sec=None,
                            max_clip_frames=self.max_clip_frames,
                        )
                        self._active_events[key] = evt
                        occ.active_event_key = key
                        occ.dwell_frames.clear()
                        state.has_specific_event = True
                        state.candidate_frames.clear()
                        state.cooldowns[("loitering", poly.name)] = timestamp_sec
        else:
            if not occ.is_active:
                return
            if occ.missed_since_sec is None:
                occ.missed_since_sec = timestamp_sec

            absent_sec = timestamp_sec - occ.missed_since_sec
            # Misses preserve the timer, but only an actual observation can
            # establish that the subject stayed past the loitering threshold.
            if absent_sec <= self.missed_detection_grace_sec:
                return

            # Grace period exceeded -> close zone occupancy and transition open event to post-roll
            self._close_zone_occupancy(state, occ, now_sec=timestamp_sec)

    def _close_zone_occupancy(
        self, state: TrackRuntimeState, occ: ZoneOccupancyState, *, now_sec: float
    ) -> None:
        occ.is_active = False
        occ.missed_since_sec = None
        occ.entry_pre_frames.clear()
        occ.dwell_frames.clear()
        if occ.active_event_key and occ.active_event_key in self._active_events:
            evt = self._active_events[occ.active_event_key]
            evt.end_timestamp_sec = max(evt.start_timestamp_sec, occ.last_inside_sec)
            evt.post_roll_until_sec = now_sec + self.clip_post_event_sec
            state.cooldowns[(evt.event_type, evt.zone_name)] = now_sec
        occ.active_event_key = None

    def _retire_track(self, state: TrackRuntimeState, *, now_sec: float) -> None:
        # A first-frame BoT-SORT ID can be a one-frame false positive, even in a
        # restricted zone. Discard provisional events on expiry and at EOF.
        if state.detection_count < 2:
            for key, evt in list(self._active_events.items()):
                if evt.local_track_id == state.track_id:
                    del self._active_events[key]
            return

        for occ in state.zone_occupancy.values():
            if occ.is_active:
                self._close_zone_occupancy(state, occ, now_sec=now_sec)

        duration = state.last_seen_sec - state.first_seen_sec
        if (
            not state.has_specific_event
            and state.detection_count < self.general_activity_min_detections
            and duration < self.general_activity_min_duration_sec
        ):
            return
        if self.on_track_finalized is not None:
            self.on_track_finalized(state)
        if state.has_specific_event:
            return

        zone_name = state.primary_zone_name or "general"
        key = self._next_event_key(state.track_id, "general_activity", zone_name)
        evt = ActiveEvent(
            event_key=key,
            local_track_id=state.track_id,
            primary_class=state.primary_class,
            event_type="general_activity",
            zone_name=zone_name,
            start_timestamp_sec=state.first_seen_sec,
            end_timestamp_sec=state.last_seen_sec,
            best_frame_bgr=state.best_frame_bgr.copy(),
            best_confidence=state.best_confidence,
            photo=state.photo,
            confidences=list(state.confidences),
            detected_objects=set(state.detected_objects),
            clip_frames=list(state.candidate_frames)[-self.max_clip_frames :],
            post_roll_until_sec=state.last_seen_sec,
            max_clip_frames=self.max_clip_frames,
        )
        self._active_events[key] = evt
        state.candidate_frames.clear()

    def pop_ready_events(self, current_timestamp_sec: float) -> List[ActiveEvent]:
        """Return completed events whose post-event tail collection window has finished."""
        ready_keys = [
            key
            for key, evt in self._active_events.items()
            if evt.post_roll_until_sec is not None and current_timestamp_sec >= evt.post_roll_until_sec
            and (evt.local_track_id not in self._tracks or self._tracks[evt.local_track_id].detection_count >= 2)
        ]
        return [self._active_events.pop(key) for key in ready_keys]

    def finalize_all(self, end_timestamp_sec: float) -> List[ActiveEvent]:
        """Flush all remaining open events and eligible general_activity tracks at EOF."""
        for state in list(self._tracks.values()):
            self._retire_track(state, now_sec=end_timestamp_sec)
        self._tracks.clear()

        remaining = list(self._active_events.values())
        self._active_events.clear()
        remaining.sort(key=lambda e: (e.start_timestamp_sec, e.local_track_id))
        return remaining

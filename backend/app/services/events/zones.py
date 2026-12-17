from __future__ import annotations

from dataclasses import dataclass
import logging
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import supervision as sv

logger = logging.getLogger(__name__)

VALID_LINE_DIRECTIONS = frozenset(
    {
        "sv_out",
        "out",
        "sv_in",
        "in",
        "top_to_bottom",
        "bottom_to_top",
        "left_to_right",
        "right_to_left",
    }
)


class ZoneConfigError(ValueError):
    """Raised when camera zones_config JSONB contains invalid definitions."""


@dataclass
class LineZoneRuntime:
    name: str
    points: Tuple[Tuple[int, int], Tuple[int, int]]
    direction: str
    sv_zone: sv.LineZone


@dataclass
class PolygonZoneRuntime:
    name: str
    points: np.ndarray
    is_restricted: bool
    loitering_threshold_sec: Optional[float]
    sv_zone: sv.PolygonZone


@dataclass
class CameraZonesRuntime:
    lines: List[LineZoneRuntime]
    polygons: List[PolygonZoneRuntime]
    _prev_footpoints: Dict[int, Tuple[float, float]]

    def evaluate(
        self,
        sv_detections: sv.Detections,
        tracks_by_id: Dict[int, Tuple[float, float]],
        timestamp_sec: float,
    ) -> Tuple[Dict[int, List[Tuple[str, str]]], Dict[str, set[int]]]:
        """
        Evaluate all line and polygon zones for current tracked detections.
        Returns:
          - line_crossings: {track_id: [(zone_name, 'entry' | 'exit'), ...]}
          - polygon_members: {zone_name: set[track_id]}
        """
        line_crossings: Dict[int, List[Tuple[str, str]]] = {}
        polygon_members: Dict[str, set[int]] = {}

        track_ids = (
            [int(t) for t in sv_detections.tracker_id]
            if sv_detections.tracker_id is not None and len(sv_detections) > 0
            else []
        )

        for line in self.lines:
            crossed_in, crossed_out = line.sv_zone.trigger(sv_detections)
            for idx, tid in enumerate(track_ids):
                is_in = bool(crossed_in[idx])
                is_out = bool(crossed_out[idx])
                if not is_in and not is_out:
                    continue
                event_type = _resolve_line_event_type(
                    direction=line.direction,
                    crossed_in=is_in,
                    crossed_out=is_out,
                    prev_pt=self._prev_footpoints.get(tid),
                    curr_pt=tracks_by_id.get(tid),
                )
                line_crossings.setdefault(tid, []).append((line.name, event_type))

        for poly in self.polygons:
            inside_mask = poly.sv_zone.trigger(sv_detections, timestamp=float(timestamp_sec))
            members: set[int] = set()
            for idx, tid in enumerate(track_ids):
                if bool(inside_mask[idx]):
                    members.add(tid)
            polygon_members[poly.name] = members

        # Update previous footpoints for tracked objects seen this step
        for tid, pt in tracks_by_id.items():
            self._prev_footpoints[tid] = pt

        return line_crossings, polygon_members


def _resolve_line_event_type(
    *,
    direction: str,
    crossed_in: bool,
    crossed_out: bool,
    prev_pt: Optional[Tuple[float, float]],
    curr_pt: Optional[Tuple[float, float]],
) -> str:
    d = direction.lower()
    if d in ("sv_in", "in"):
        return "entry" if crossed_in else "exit"
    if d in ("sv_out", "out"):
        return "entry" if crossed_out else "exit"

    if prev_pt is not None and curr_pt is not None:
        dx = curr_pt[0] - prev_pt[0]
        dy = curr_pt[1] - prev_pt[1]
        if d == "top_to_bottom":
            return "entry" if dy >= 0 else "exit"
        if d == "bottom_to_top":
            return "entry" if dy <= 0 else "exit"
        if d == "left_to_right":
            return "entry" if dx >= 0 else "exit"
        if d == "right_to_left":
            return "entry" if dx <= 0 else "exit"

    return "entry" if crossed_out else "exit"


def _validate_points(raw_points: Any, min_points: int, max_points: Optional[int], zone_name: str) -> List[Tuple[float, float]]:
    if not isinstance(raw_points, Sequence) or isinstance(raw_points, (str, bytes)):
        raise ZoneConfigError(f"Zone '{zone_name}' points must be a sequence of [x, y] pairs.")
    if len(raw_points) < min_points or (max_points is not None and len(raw_points) > max_points):
        raise ZoneConfigError(
            f"Zone '{zone_name}' has {len(raw_points)} points; expected between {min_points} and {max_points or 'many'}."
        )
    parsed: List[Tuple[float, float]] = []
    for pt in raw_points:
        if not isinstance(pt, Sequence) or len(pt) != 2:
            raise ZoneConfigError(f"Zone '{zone_name}' contains invalid point: {pt!r}")
        x, y = float(pt[0]), float(pt[1])
        if not (math.isfinite(x) and math.isfinite(y)) or x < 0 or y < 0:
            raise ZoneConfigError(f"Zone '{zone_name}' contains invalid coordinate: {pt!r}")
        parsed.append((x, y))
    return parsed


def _determine_scale_factors(
    points: List[Tuple[float, float]],
    *,
    video_width: int,
    video_height: int,
    zone_dict: Dict[str, Any],
    root_config: Dict[str, Any],
    default_ref_width: int,
    default_ref_height: int,
) -> Tuple[float, float]:
    explicit_norm = zone_dict.get("normalized", root_config.get("normalized"))
    if explicit_norm is True:
        return float(video_width), float(video_height)

    ref_res = zone_dict.get("reference_resolution") or root_config.get("reference_resolution") or root_config.get("resolution")
    if ref_res is not None:
        if not isinstance(ref_res, Sequence) or len(ref_res) != 2:
            raise ZoneConfigError(f"Invalid reference_resolution: {ref_res!r}")
        ref_w, ref_h = float(ref_res[0]), float(ref_res[1])
        if ref_w <= 0 or ref_h <= 0:
            raise ZoneConfigError(f"reference_resolution must be positive: {ref_res!r}")
        return video_width / ref_w, video_height / ref_h

    if explicit_norm is None and points and all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in points):
        return float(video_width), float(video_height)

    max_x = max((x for x, _ in points), default=0.0)
    max_y = max((y for _, y in points), default=0.0)
    ref_w = float(default_ref_width)
    ref_h = float(default_ref_height)
    if max_x > ref_w or max_y > ref_h:
        # If coordinates exceed the default 1280x720 reference, treat native video size or 1920x1080 as reference
        if video_width >= max_x and video_height >= max_y:
            return 1.0, 1.0
        ref_w = max(1920.0, max_x)
        ref_h = max(1080.0, max_y)

    return video_width / ref_w, video_height / ref_h


def _scale_and_clamp(
    points: List[Tuple[float, float]],
    scale_x: float,
    scale_y: float,
    video_width: int,
    video_height: int,
) -> List[Tuple[int, int]]:
    max_x = max(1, video_width - 1)
    max_y = max(1, video_height - 1)
    scaled: List[Tuple[int, int]] = []
    for x, y in points:
        sx = max(0, min(max_x, int(round(x * scale_x))))
        sy = max(0, min(max_y, int(round(y * scale_y))))
        scaled.append((sx, sy))
    return scaled


def parse_camera_zones(
    zones_config: Optional[Dict[str, Any]],
    *,
    video_width: int,
    video_height: int,
    default_ref_width: int = 1280,
    default_ref_height: int = 720,
    max_absent_frames: int = 15,
    strict: bool = True,
) -> CameraZonesRuntime:
    """
    Parse PostgreSQL cameras.zones_config JSONB, validate zone types/coordinates,
    scale coordinates to match the actual video resolution, and construct
    supervision LineZone / PolygonZone objects using BOTTOM_CENTER footpoints.
    """
    if not zones_config:
        return CameraZonesRuntime(lines=[], polygons=[], _prev_footpoints={})

    if not isinstance(zones_config, dict):
        raise ZoneConfigError("zones_config must be a JSON object.")

    raw_zones = zones_config.get("zones")
    if raw_zones is None:
        return CameraZonesRuntime(lines=[], polygons=[], _prev_footpoints={})
    if not isinstance(raw_zones, list):
        raise ZoneConfigError("zones_config.zones must be a list.")

    lines: List[LineZoneRuntime] = []
    polygons: List[PolygonZoneRuntime] = []

    for idx, item in enumerate(raw_zones):
        try:
            if not isinstance(item, dict):
                raise ZoneConfigError(f"Zone at index {idx} must be an object.")
            name = str(item.get("name") or "").strip()
            if not name:
                raise ZoneConfigError(f"Zone at index {idx} is missing a non-empty 'name'.")
            z_type = str(item.get("type") or "").strip().lower()
            if z_type not in ("line", "polygon"):
                raise ZoneConfigError(f"Zone '{name}' has unsupported type '{z_type}'.")

            if z_type == "line":
                raw_pts = _validate_points(item.get("points"), min_points=2, max_points=2, zone_name=name)
                sx, sy = _determine_scale_factors(
                    raw_pts,
                    video_width=video_width,
                    video_height=video_height,
                    zone_dict=item,
                    root_config=zones_config,
                    default_ref_width=default_ref_width,
                    default_ref_height=default_ref_height,
                )
                scaled = _scale_and_clamp(raw_pts, sx, sy, video_width, video_height)
                if scaled[0] == scaled[1]:
                    raise ZoneConfigError(f"Line zone '{name}' endpoints collapsed to the same point.")
                direction = str(item.get("entry_direction") or item.get("direction") or "sv_out").strip().lower()
                if direction not in VALID_LINE_DIRECTIONS:
                    raise ZoneConfigError(
                        f"Line zone '{name}' has invalid direction '{direction}'. Allowed: {sorted(VALID_LINE_DIRECTIONS)}"
                    )
                sv_line = sv.LineZone(
                    start=sv.Point(x=scaled[0][0], y=scaled[0][1]),
                    end=sv.Point(x=scaled[1][0], y=scaled[1][1]),
                    triggering_anchors=[sv.Position.BOTTOM_CENTER],
                    minimum_crossing_threshold=1,
                    max_absent_frames=max_absent_frames,
                )
                lines.append(
                    LineZoneRuntime(
                        name=name,
                        points=(scaled[0], scaled[1]),
                        direction=direction,
                        sv_zone=sv_line,
                    )
                )
            else:
                raw_pts = _validate_points(item.get("points"), min_points=3, max_points=None, zone_name=name)
                sx, sy = _determine_scale_factors(
                    raw_pts,
                    video_width=video_width,
                    video_height=video_height,
                    zone_dict=item,
                    root_config=zones_config,
                    default_ref_width=default_ref_width,
                    default_ref_height=default_ref_height,
                )
                scaled = _scale_and_clamp(raw_pts, sx, sy, video_width, video_height)
                poly_arr = np.asarray(scaled, dtype=np.int64)
                if _polygon_area(poly_arr) <= 0.0:
                    raise ZoneConfigError(f"Polygon zone '{name}' has zero area after scaling.")

                explicit_restricted = item.get("restricted")
                rule_val = str(item.get("rule") or item.get("event_type") or "").strip().lower()
                if explicit_restricted is not None:
                    is_restricted = bool(explicit_restricted)
                elif rule_val:
                    is_restricted = rule_val == "restricted_access"
                else:
                    is_restricted = "restricted" in name.lower()

                loitering_override = item.get("loitering_threshold_sec")
                loitering_sec = float(loitering_override) if loitering_override is not None else None

                sv_poly = sv.PolygonZone(
                    polygon=poly_arr,
                    triggering_anchors=(sv.Position.BOTTOM_CENTER,),
                    require_all_anchors=True,
                )
                polygons.append(
                    PolygonZoneRuntime(
                        name=name,
                        points=poly_arr,
                        is_restricted=is_restricted,
                        loitering_threshold_sec=loitering_sec,
                        sv_zone=sv_poly,
                    )
                )
        except ZoneConfigError as exc:
            if strict:
                raise
            logger.warning("Skipping invalid zone config entry: %s", exc)

    return CameraZonesRuntime(lines=lines, polygons=polygons, _prev_footpoints={})


def _polygon_area(pts: np.ndarray) -> float:
    x = pts[:, 0].astype(np.float64)
    y = pts[:, 1].astype(np.float64)
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))

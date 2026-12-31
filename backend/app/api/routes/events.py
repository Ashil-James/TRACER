from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query, status

from app.core.config import get_settings
from app.database.repositories import events_repo
from app.schemas.event import EventResponse
from app.services.storage.media_storage import build_media_url

router = APIRouter(tags=["Events"])


def _row_to_event_response(row: dict) -> EventResponse:
    settings = get_settings()
    snap_url = row.get("snapshot_cloudinary_url") or build_media_url(
        row.get("snapshot_path"), "snapshots", settings=settings, require_exists=True
    )
    clip_url = row.get("clip_cloudinary_url") or build_media_url(
        row.get("clip_path"), "clips", settings=settings, require_exists=True
    )
    return EventResponse(
        event_id=row["event_id"],
        camera_id=row["camera_id"],
        camera_name=row.get("camera_name"),
        location=row.get("location"),
        session_id=row["session_id"],
        video_id=row.get("video_id"),
        video_filename=row.get("video_filename"),
        video_title=row.get("video_title"),
        duration_sec=row.get("duration_sec"),
        local_track_id=row["local_track_id"],
        global_track_id=row["global_track_id"],
        primary_class=row.get("primary_class"),
        event_type=row["event_type"],
        zone_name=row["zone_name"],
        start_timestamp=row["start_timestamp"],
        end_timestamp=row.get("end_timestamp"),
        timestamp_sec=row.get("timestamp_sec"),
        end_timestamp_sec=row.get("end_timestamp_sec"),
        detected_objects=list(row.get("detected_objects") or []),
        confidence=float(row["confidence"]),
        vlm_caption=row.get("vlm_caption"),
        snapshot_path=row["snapshot_path"],
        segment_id=row.get("segment_id"),
        source_video_url=row.get("source_cloud_url") or build_media_url(
            row.get("source_path"), "uploads", settings=settings, require_exists=True
        ),
        clip_start_sec=row.get("clip_start_sec"),
        clip_end_sec=row.get("clip_end_sec"),
        clip_truncated=row.get("clip_truncated"),
        clip_path=row.get("clip_path"),
        crop_url=build_media_url(
            row.get("crop_path"), "snapshots", settings=settings, require_exists=True
        ),
        photo_offset_sec=row.get("photo_offset_sec"),
        thumbnail_url=snap_url,
        snapshot_url=snap_url,
        clip_url=clip_url,
        snapshot_cloudinary_url=row.get("snapshot_cloudinary_url"),
        snapshot_cloudinary_public_id=row.get("snapshot_cloudinary_public_id"),
        clip_cloudinary_url=row.get("clip_cloudinary_url"),
        clip_cloudinary_public_id=row.get("clip_cloudinary_public_id"),
        cloudinary_folder=row.get("cloudinary_folder"),
    )


def _fetch_events(
    camera_id: Optional[str],
    camera_id_camel: Optional[str],
    event_type: Optional[str],
    event_type_camel: Optional[str],
    video_id: Optional[str],
    video_id_camel: Optional[str],
    session_id: Optional[str],
    limit: int,
    offset: int,
) -> List[EventResponse]:
    eff_camera = camera_id or camera_id_camel
    eff_type = event_type or event_type_camel
    eff_video = video_id or video_id_camel

    if eff_type and eff_type != "all" and eff_type not in events_repo.VALID_EVENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid event_type '{eff_type}'.",
        )

    rows = events_repo.list_events(
        camera_id=eff_camera,
        event_type=eff_type,
        video_id=eff_video,
        session_id=session_id,
        limit=limit,
        offset=offset,
    )
    return [_row_to_event_response(row) for row in rows]


@router.get("/events", response_model=List[EventResponse])
def list_events(
    camera_id: Optional[str] = Query(default=None),
    cameraId: Optional[str] = Query(default=None, include_in_schema=False),
    event_type: Optional[str] = Query(default=None),
    eventType: Optional[str] = Query(default=None, include_in_schema=False),
    video_id: Optional[str] = Query(default=None),
    videoId: Optional[str] = Query(default=None, include_in_schema=False),
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> List[EventResponse]:
    return _fetch_events(
        camera_id,
        cameraId,
        event_type,
        eventType,
        video_id,
        videoId,
        session_id,
        limit,
        offset,
    )


@router.get("/events/{event_id}", response_model=EventResponse)
def get_event(event_id: int) -> EventResponse:
    row = events_repo.get_event_by_id(event_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found.",
        )
    return _row_to_event_response(row)


# Frontend-compatible alias routes (/api/evidence -> same PostgreSQL events data)
@router.get("/evidence", response_model=List[EventResponse], include_in_schema=False)
def list_evidence_alias(
    camera_id: Optional[str] = Query(default=None),
    cameraId: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    eventType: Optional[str] = Query(default=None),
    video_id: Optional[str] = Query(default=None),
    videoId: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> List[EventResponse]:
    return _fetch_events(
        camera_id,
        cameraId,
        event_type,
        eventType,
        video_id,
        videoId,
        session_id,
        limit,
        offset,
    )


@router.get("/evidence/{event_id}", response_model=EventResponse, include_in_schema=False)
def get_evidence_alias(event_id: int) -> EventResponse:
    return get_event(event_id)

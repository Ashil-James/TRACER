from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class EventResponse(BaseModel):
    event_id: int
    camera_id: str
    camera_name: Optional[str] = None
    location: Optional[str] = None
    session_id: str
    video_id: Optional[str] = None
    video_filename: Optional[str] = None
    video_title: Optional[str] = None
    duration_sec: Optional[float] = None
    local_track_id: int
    global_track_id: str
    primary_class: Optional[str] = None
    event_type: str
    zone_name: str
    start_timestamp: datetime
    end_timestamp: Optional[datetime] = None
    timestamp_sec: Optional[float] = None
    end_timestamp_sec: Optional[float] = None
    detected_objects: List[str]
    confidence: float
    vlm_caption: Optional[str] = None
    snapshot_path: str
    segment_id: Optional[int] = None
    source_video_url: Optional[str] = None
    clip_start_sec: Optional[float] = None
    clip_end_sec: Optional[float] = None
    clip_truncated: Optional[bool] = None
    clip_path: Optional[str] = None
    crop_url: Optional[str] = None
    photo_offset_sec: Optional[float] = None
    thumbnail_url: Optional[str] = None
    snapshot_url: Optional[str] = None
    clip_url: Optional[str] = None
    snapshot_cloudinary_url: Optional[str] = None
    snapshot_cloudinary_public_id: Optional[str] = None
    clip_cloudinary_url: Optional[str] = None
    clip_cloudinary_public_id: Optional[str] = None
    cloudinary_folder: Optional[str] = None

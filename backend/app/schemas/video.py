from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class VideoUploadResponse(BaseModel):
    video_id: str
    job_id: str
    camera_id: str
    camera_name: str
    location: str
    title: str
    filename: str
    status: str
    progress: float
    fps: float
    duration_sec: float
    width: int
    height: int
    resolution: str
    frame_count: int
    file_size_bytes: int
    format: str
    recorded_at: Optional[datetime] = None
    uploaded_at: datetime
    thumbnail_url: Optional[str] = None
    video_url: Optional[str] = None
    clip_url: Optional[str] = None
    cloudinary_url: Optional[str] = None
    cloudinary_public_id: Optional[str] = None
    cloudinary_folder: Optional[str] = None


class VideoStatusResponse(BaseModel):
    video_id: str
    job_id: str
    session_id: Optional[str] = None
    status: str
    progress: float
    coverage: Optional[dict] = None
    frames_total: int = 0
    frames_read: int = 0
    frames_selected: int = 0
    frames_skipped: int = 0
    events_detected: int = 0
    track_counts: Optional[dict[str, int]] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class VideoDetailResponse(BaseModel):
    coverage: Optional[dict] = None
    video_id: str
    job_id: Optional[str] = None
    session_id: Optional[str] = None
    camera_id: str
    camera_name: str
    location: str
    title: str
    filename: str
    format: str
    file_size_bytes: int
    fps: float
    duration_sec: float
    width: int
    height: int
    resolution: str
    frame_count: int
    status: str
    progress: float
    frames_read: int = 0
    frames_selected: int = 0
    frames_skipped: int = 0
    events_detected: int = 0
    track_counts: Optional[dict[str, int]] = None
    error_message: Optional[str] = None
    recorded_at: Optional[datetime] = None
    uploaded_at: datetime
    thumbnail_url: Optional[str] = None
    video_url: Optional[str] = None
    clip_url: Optional[str] = None
    cloudinary_url: Optional[str] = None
    cloudinary_public_id: Optional[str] = None
    cloudinary_folder: Optional[str] = None


class ObjectTrackResponse(BaseModel):
    keyframes: list[dict] = Field(default_factory=list)
    relationships: list[dict] = Field(default_factory=list)
    session_id: str
    camera_id: str
    video_id: Optional[str] = None
    best_crop_url: Optional[str] = None
    best_timestamp_sec: Optional[float] = None
    carried_items: list[str] = Field(default_factory=list)
    vlm_caption: Optional[str] = None
    local_track_id: int
    class_name: str
    first_seen_sec: float
    last_seen_sec: float
    samples: list[tuple[float, int, int, int, int]]

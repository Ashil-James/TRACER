from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    database: str = "connected"
    worker_running: bool = False
    timestamp: datetime


class CameraZoneDef(BaseModel):
    name: str
    type: str  # "line" | "polygon"
    points: List[List[float]]
    direction: Optional[str] = None
    entry_direction: Optional[str] = None
    restricted: Optional[bool] = None
    rule: Optional[str] = None
    loitering_threshold_sec: Optional[float] = None
    reference_resolution: Optional[List[int]] = None


class CameraResponse(BaseModel):
    camera_id: str
    name: str
    location: str
    rtsp_url: Optional[str] = None
    zones_config: Optional[Dict[str, Any]] = None
    is_active: bool = True
    created_at: Optional[datetime] = None


class CameraCreateRequest(BaseModel):
    camera_id: str = Field(..., min_length=2, max_length=50, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=100)
    location: str = Field(..., min_length=1, max_length=150)
    rtsp_url: Optional[str] = None
    zones_config: Optional[Dict[str, Any]] = None
    is_active: bool = True

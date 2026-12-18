from __future__ import annotations

import logging
from typing import List
from fastapi import APIRouter, HTTPException, Query, status

from app.core.config import get_settings
from app.database.repositories import cameras_repo
from app.schemas.camera import CameraCreateRequest, CameraResponse
from app.services.storage.cloudinary_storage import get_cloudinary_service, get_video_folder

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cameras", tags=["Cameras"])


@router.get("", response_model=List[CameraResponse])
def list_cameras(active_only: bool = Query(default=False)) -> List[CameraResponse]:
    rows = cameras_repo.list_cameras(active_only=active_only)
    return [CameraResponse(**row) for row in rows]


@router.get("/{camera_id}", response_model=CameraResponse)
def get_camera(camera_id: str) -> CameraResponse:
    row = cameras_repo.get_camera_by_id(camera_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    return CameraResponse(**row)


@router.post("", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(payload: CameraCreateRequest) -> CameraResponse:
    existing = cameras_repo.get_camera_by_id(payload.camera_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Camera '{payload.camera_id}' already exists.",
        )
    row = cameras_repo.create_camera(
        camera_id=payload.camera_id,
        name=payload.name,
        location=payload.location,
        rtsp_url=payload.rtsp_url,
        zones_config=payload.zones_config,
        is_active=payload.is_active,
    )
    settings = get_settings()
    cld = get_cloudinary_service(settings)
    if cld.is_enabled:
        try:
            cld.ensure_folder(get_video_folder(payload.camera_id, settings))
        except Exception as exc:
            logger.warning("Could not pre-create Cloudinary folder for camera %s: %s", payload.camera_id, exc)
    return CameraResponse(**row)

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Optional
import uuid

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status

from app.core.config import get_settings
from app.database.repositories import cameras_repo, jobs_repo, tracks_repo, videos_repo
from app.schemas.video import ObjectTrackResponse, VideoDetailResponse, VideoStatusResponse, VideoUploadResponse
from app.services.storage.cloudinary_storage import (
    CloudinaryStorageError,
    CloudinaryStorageService,
    CloudinaryUploadResult,
)
from app.services.storage.media_storage import (
    PayloadTooLargeError,
    UnsupportedMediaError,
    build_media_url,
    remove_file_quietly,
    resolve_stored_path,
    save_uploaded_video,
    to_db_relative_path,
)
from app.services.video.metadata import InvalidVideoError, extract_video_metadata

router = APIRouter(prefix="/videos", tags=["Videos"])


def _parse_iso_datetime(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid recorded_at ISO timestamp '{raw}'.",
        ) from exc


def _validate_uuid(value: str, field_name: str = "video_id") -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid UUID for {field_name}: '{value}'.",
        ) from exc


def _track_counts(row: dict) -> Optional[dict[str, int]]:
    # A failed/partial job or legacy recording without track data is unknown.
    if row["status"] != "completed":
        return None
    if not row.get("events_detected"):
        return {}
    return row.get("track_counts")


def _row_to_video_detail(row: dict) -> VideoDetailResponse:
    settings = get_settings()
    thumb_url = row.get("thumbnail_cloudinary_url") or build_media_url(
        row.get("thumbnail_path"), "snapshots", settings=settings, require_exists=True
    )
    video_url = row.get("cloudinary_url") or build_media_url(
        row.get("storage_path"), "uploads", settings=settings, require_exists=True
    )
    w = int(row["width"])
    h = int(row["height"])
    return VideoDetailResponse(
        video_id=row["video_id"],
        job_id=row.get("job_id"),
        session_id=row.get("session_id"),
        camera_id=row["camera_id"],
        camera_name=row["camera_name"],
        location=row["location"],
        title=row["title"],
        filename=row["original_filename"],
        format=row["format"],
        file_size_bytes=int(row["file_size_bytes"]),
        fps=float(row["fps"]),
        duration_sec=float(row["duration_sec"]),
        width=w,
        height=h,
        resolution=f"{w}x{h}",
        frame_count=int(row["frame_count"]),
        status=row["status"],
        progress=float(row.get("progress") or 0.0),
        frames_read=int(row.get("frames_read") or 0),
        frames_selected=int(row.get("frames_selected") or 0),
        frames_skipped=int(row.get("frames_skipped") or 0),
        events_detected=int(row.get("events_detected") or 0),
        coverage=row.get("coverage"),
        track_counts=_track_counts(row),
        error_message=row.get("error_message"),
        recorded_at=row.get("recorded_at"),
        uploaded_at=row["uploaded_at"],
        thumbnail_url=thumb_url,
        video_url=video_url,
        clip_url=video_url,
        cloudinary_url=row.get("cloudinary_url"),
        cloudinary_public_id=row.get("cloudinary_public_id"),
        cloudinary_folder=row.get("cloudinary_folder"),
    )


def _cleanup_failed_upload(
    cloudinary_service: CloudinaryStorageService,
    results: tuple[Optional[CloudinaryUploadResult], ...],
    *local_paths: Optional[Path],
) -> None:
    cloudinary_service.cleanup_results(results)
    for local_path in local_paths:
        remove_file_quietly(local_path)


@router.post("/upload", response_model=VideoUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_video(
    request: Request,
    file: UploadFile = File(...),
    camera_id: str = Form(...),
    title: Optional[str] = Form(default=None),
    recorded_at: Optional[str] = Form(default=None),
) -> VideoUploadResponse:
    settings = get_settings()

    camera = cameras_repo.get_camera_by_id(camera_id.strip())
    if not camera:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' does not exist in PostgreSQL.",
        )
    if not camera.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Camera '{camera_id}' is inactive.",
        )

    parsed_recorded_at = _parse_iso_datetime(recorded_at)
    video_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())

    saved_path: Optional[Path] = None
    thumb_path = settings.snapshots_path / f"thumb_{video_id}.jpg"
    try:
        saved_path, stored_filename, size_bytes = await save_uploaded_video(
            file, video_id=video_id, settings=settings
        )
        metadata = extract_video_metadata(
            saved_path,
            thumbnail_path=thumb_path,
            jpeg_quality=settings.jpeg_quality,
        )
    except PayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except (UnsupportedMediaError, InvalidVideoError) as exc:
        remove_file_quietly(saved_path)
        remove_file_quietly(thumb_path)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception:
        remove_file_quietly(saved_path)
        remove_file_quietly(thumb_path)
        raise
    finally:
        await file.close()

    original_filename = file.filename or f"{video_id}.mp4"
    effective_title = (title or "").strip() or Path(original_filename).stem
    file_format = Path(original_filename).suffix.lstrip(".").upper() or "MP4"

    cloudinary_service = request.app.state.cloudinary
    video_cld: Optional[CloudinaryUploadResult] = None
    thumb_cld: Optional[CloudinaryUploadResult] = None

    if cloudinary_service.is_enabled:
        try:
            video_cld = cloudinary_service.upload_video(
                saved_path,
                video_id=video_id,
                camera_id=camera["camera_id"],
                title=effective_title[:200],
            )
            if metadata.thumbnail_path:
                thumb_cld = cloudinary_service.upload_video_thumbnail(
                    metadata.thumbnail_path,
                    video_id=video_id,
                    camera_id=camera["camera_id"],
                )
        except CloudinaryStorageError as exc:
            _cleanup_failed_upload(cloudinary_service, (video_cld, thumb_cld), saved_path, thumb_path)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Cloudinary upload failed: {exc}",
            ) from exc
        except Exception:
            _cleanup_failed_upload(cloudinary_service, (video_cld, thumb_cld), saved_path, thumb_path)
            raise

    try:
        created = videos_repo.create_video_with_job(
            video_id=video_id,
            job_id=job_id,
            camera_id=camera["camera_id"],
            title=effective_title[:200],
            original_filename=original_filename[:255],
            stored_filename=stored_filename,
            storage_path=to_db_relative_path(saved_path),
            mime_type=file.content_type or "video/mp4",
            file_format=file_format,
            file_size_bytes=size_bytes,
            fps=metadata.fps,
            duration_sec=metadata.duration_sec,
            width=metadata.width,
            height=metadata.height,
            frame_count=metadata.frame_count,
            thumbnail_path=(
                to_db_relative_path(metadata.thumbnail_path) if metadata.thumbnail_path else None
            ),
            recorded_at=parsed_recorded_at,
            initial_status="queued",
            cloudinary_url=video_cld.secure_url if video_cld else None,
            cloudinary_public_id=video_cld.public_id if video_cld else None,
            cloudinary_folder=video_cld.asset_folder if video_cld else None,
            thumbnail_cloudinary_url=thumb_cld.secure_url if thumb_cld else None,
            thumbnail_cloudinary_public_id=thumb_cld.public_id if thumb_cld else None,
        )
    except Exception:
        _cleanup_failed_upload(cloudinary_service, (video_cld, thumb_cld), saved_path, thumb_path)
        raise

    worker = getattr(request.app.state, "video_worker", None)
    if worker is not None:
        worker.enqueue(job_id=job_id, video_id=video_id)

    video_row = created["video"]
    job_row = created["job"]
    thumb_url = video_row.get("thumbnail_cloudinary_url") or build_media_url(
        video_row.get("thumbnail_path"), "snapshots", settings=settings, require_exists=True
    )
    video_url = video_row.get("cloudinary_url") or build_media_url(
        video_row.get("storage_path"), "uploads", settings=settings, require_exists=True
    )

    return VideoUploadResponse(
        video_id=video_row["video_id"],
        job_id=job_row["job_id"],
        camera_id=camera["camera_id"],
        camera_name=camera["name"],
        location=camera["location"],
        title=video_row["title"],
        filename=video_row["original_filename"],
        status=job_row["status"],
        progress=float(job_row["progress"]),
        fps=float(video_row["fps"]),
        duration_sec=float(video_row["duration_sec"]),
        width=int(video_row["width"]),
        height=int(video_row["height"]),
        resolution=f"{video_row['width']}x{video_row['height']}",
        frame_count=int(video_row["frame_count"]),
        file_size_bytes=int(video_row["file_size_bytes"]),
        format=video_row["format"],
        recorded_at=video_row.get("recorded_at"),
        uploaded_at=video_row["uploaded_at"],
        thumbnail_url=thumb_url,
        video_url=video_url,
        clip_url=video_url,
        cloudinary_url=video_row.get("cloudinary_url"),
        cloudinary_public_id=video_row.get("cloudinary_public_id"),
        cloudinary_folder=video_row.get("cloudinary_folder"),
    )


@router.get("", response_model=List[VideoDetailResponse])
def list_videos(
    camera_id: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
) -> List[VideoDetailResponse]:
    rows = videos_repo.list_videos(camera_id=camera_id, status=status_filter)
    return [_row_to_video_detail(row) for row in rows]


@router.get("/{video_id}/status", response_model=VideoStatusResponse)
def get_video_status(video_id: str) -> VideoStatusResponse:
    valid_id = _validate_uuid(video_id, "video_id")
    job = jobs_repo.get_latest_job_by_video_id(valid_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video or processing job '{video_id}' not found.",
        )
    return VideoStatusResponse(
        video_id=job["video_id"],
        job_id=job["job_id"],
        session_id=job.get("session_id"),
        status=job["status"],
        progress=float(job["progress"]),
        frames_total=int(job["frames_total"]),
        frames_read=int(job["frames_read"]),
        frames_selected=int(job["frames_selected"]),
        frames_skipped=int(job["frames_skipped"]),
        events_detected=int(job["events_detected"]),
        coverage=job.get("coverage"),
        track_counts=_track_counts(job),
        error_message=job.get("error_message"),
        started_at=job.get("started_at"),
        completed_at=job.get("completed_at"),
        updated_at=job.get("updated_at"),
    )


@router.post("/{video_id}/reprocess", response_model=VideoStatusResponse, status_code=202)
def reprocess_video(video_id: str, request: Request) -> VideoStatusResponse:
    valid_id = _validate_uuid(video_id)
    if not videos_repo.get_video_by_id(valid_id):
        raise HTTPException(status_code=404, detail="Video not found.")
    job = jobs_repo.queue_reprocessing(valid_id)
    if not job:
        raise HTTPException(status_code=409, detail="This recording is already queued or processing.")
    request.app.state.video_worker.enqueue(job_id=job["job_id"], video_id=valid_id)
    return VideoStatusResponse(**job)


@router.get("/{video_id}/tracklets")
def get_tracklets(video_id: str, exclude_link: list[int] = Query(default=[])):
    """Preview identity splits by excluding incoming links to selected segments."""
    job = jobs_repo.get_latest_job_by_video_id(_validate_uuid(video_id))
    if not job:
        raise HTTPException(status_code=404, detail="Video or processing job not found.")
    if job["status"] != "completed" or not job.get("session_id"):
        raise HTTPException(status_code=409, detail="No completed index.")
    rows = tracks_repo.list_segments(job["session_id"])
    if set(exclude_link) - {r["segment_id"] for r in rows}:
        raise HTTPException(status_code=422, detail="Unknown segment.")
    preview = tracks_repo.replay_segments(rows, set(exclude_link))
    for row in rows:
        row["preview_id"] = preview[row["segment_id"]]
        for view in row["keyframes"]:
            view["crop_url"] = build_media_url(view.pop("crop_path"), "snapshots", require_exists=True)
    return {"session_id": job["session_id"], "segments": rows}


@router.get("/{video_id}/tracks", response_model=List[ObjectTrackResponse])
def get_video_tracks(video_id: str) -> list[dict]:
    """Confirmed tracks for the latest job, with time and source-pixel XYXY samples."""
    job = jobs_repo.get_latest_job_by_video_id(_validate_uuid(video_id))
    if not job:
        raise HTTPException(status_code=404, detail="Video or processing job not found.")
    if _track_counts(job) is None or not job.get("session_id"):
        raise HTTPException(status_code=409, detail="This video has no completed track index.")
    tracks = tracks_repo.list_tracks(job["session_id"])
    for track in tracks:
        track["keyframes"] = track.get("keyframes") or []
        track["relationships"] = track.get("relationships") or []
        for view in track["keyframes"]:
            view["crop_url"] = build_media_url(view.pop("crop_path"), "snapshots", require_exists=True)
        track["best_crop_url"] = build_media_url(
            track.pop("best_crop_path", None), "snapshots", require_exists=True
        )
    return tracks


@router.get("/{video_id}", response_model=VideoDetailResponse)
def get_video(video_id: str) -> VideoDetailResponse:
    valid_id = _validate_uuid(video_id, "video_id")
    row = videos_repo.get_video_by_id(valid_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video '{video_id}' not found.",
        )
    return _row_to_video_detail(row)


@router.delete("/{video_id}")
def delete_video(video_id: str, request: Request) -> dict:
    valid_id = _validate_uuid(video_id, "video_id")
    deleted = videos_repo.delete_video_by_id(valid_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video '{video_id}' not found.",
        )

    settings = get_settings()
    cloudinary_service = request.app.state.cloudinary
    video_info = deleted["video"]
    for raw in (video_info.get("storage_path"), video_info.get("thumbnail_path")):
        resolved = resolve_stored_path(raw, settings)
        remove_file_quietly(resolved)

    if cloudinary_service.is_enabled:
        if video_info.get("cloudinary_public_id"):
            cloudinary_service.delete_asset(video_info["cloudinary_public_id"], resource_type="video")
        if video_info.get("thumbnail_cloudinary_public_id"):
            cloudinary_service.delete_asset(
                video_info["thumbnail_cloudinary_public_id"], resource_type="image"
            )

    for media in deleted["event_media"]:
        for raw in (media.get("crop_path"), media.get("snapshot_path"), media.get("clip_path")):
            resolved = resolve_stored_path(raw, settings)
            remove_file_quietly(resolved)
        if cloudinary_service.is_enabled:
            if media.get("snapshot_cloudinary_public_id"):
                cloudinary_service.delete_asset(
                    media["snapshot_cloudinary_public_id"], resource_type="image"
                )
            if media.get("clip_cloudinary_public_id"):
                cloudinary_service.delete_asset(
                    media["clip_cloudinary_public_id"], resource_type="video"
                )

    return {"deleted": True, "video_id": valid_id}

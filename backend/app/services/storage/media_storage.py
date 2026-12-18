from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

from fastapi import UploadFile

from app.core.config import REPO_ROOT, Settings, get_settings

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class StorageError(Exception):
    """Base error for upload/storage operations."""


class UnsupportedMediaError(StorageError):
    """Raised when the uploaded file extension, MIME type, or magic bytes are invalid."""


class PayloadTooLargeError(StorageError):
    """Raised when an upload exceeds configured size limits."""


def ensure_storage_directories(settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    for path in (
        cfg.storage_root_path,
        cfg.uploads_path,
        cfg.snapshots_path,
        cfg.clips_path,
        cfg.models_path,
    ):
        path.mkdir(parents=True, exist_ok=True)


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "video.mp4").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "video.mp4"


def validate_mp4_header(file_path: Path) -> bool:
    """Verify ISO BMFF / MP4 signature ('ftyp' box within the first 64 bytes)."""
    try:
        with file_path.open("rb") as fh:
            header = fh.read(64)
        return len(header) >= 12 and b"ftyp" in header[:64]
    except OSError:
        return False


def to_db_relative_path(file_path: Path) -> str:
    """Store paths relative to the repository root with forward slashes."""
    resolved = file_path.resolve()
    try:
        rel = resolved.relative_to(REPO_ROOT.resolve())
        return rel.as_posix()
    except ValueError:
        return resolved.as_posix()


def resolve_stored_path(raw_path: Optional[str], settings: Settings | None = None) -> Optional[Path]:
    """Safely resolve a stored relative or absolute media path within storage root."""
    if not raw_path:
        return None
    cfg = settings or get_settings()
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = (REPO_ROOT / candidate).resolve()
    else:
        candidate = candidate.resolve()

    storage_root = cfg.storage_root_path.resolve()
    try:
        candidate.relative_to(storage_root)
    except ValueError:
        return None
    return candidate


def build_media_url(
    raw_path: Optional[str],
    category: str,
    settings: Settings | None = None,
    require_exists: bool = True,
) -> Optional[str]:
    """Build a safe API media URL if the file resolves inside storage, or pass through HTTP(S) URLs."""
    if not raw_path:
        return None
    if raw_path.startswith(("http://", "https://")):
        return raw_path
    resolved = resolve_stored_path(raw_path, settings)
    if resolved is None:
        return None
    if require_exists and not resolved.is_file():
        return None
    return f"/api/media/{category}/{resolved.name}"


async def save_uploaded_video(
    upload_file: UploadFile,
    video_id: str,
    settings: Settings | None = None,
) -> tuple[Path, str, int]:
    """
    Validate extension/MIME type, stream upload to storage/uploads/, enforce max size,
    and verify MP4 container header.
    Returns (saved_path, stored_filename, size_bytes).
    """
    cfg = settings or get_settings()
    ensure_storage_directories(cfg)

    original_name = upload_file.filename or "upload.mp4"
    ext = Path(original_name).suffix.lower().lstrip(".")
    if ext not in cfg.allowed_extensions_set:
        allowed = ", ".join(sorted(cfg.allowed_extensions_set))
        raise UnsupportedMediaError(
            f"Unsupported file extension '.{ext or 'none'}'. Allowed: {allowed}."
        )

    content_type = (upload_file.content_type or "").lower()
    allowed_mimes = {"", "video/mp4", "application/mp4", "application/octet-stream"}
    if content_type and content_type not in allowed_mimes:
        raise UnsupportedMediaError(
            f"Unsupported Content-Type '{content_type}'. Expected video/mp4."
        )

    safe_stem = sanitize_filename(Path(original_name).stem)[:80]
    stored_filename = f"{video_id}_{safe_stem}.{ext}"
    destination = (cfg.uploads_path / stored_filename).resolve()

    total_bytes = 0
    chunk_size = 1024 * 1024  # 1 MiB
    max_bytes = cfg.max_upload_size_bytes

    try:
        with destination.open("wb") as out_fp:
            while True:
                chunk = await upload_file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise PayloadTooLargeError(
                        f"Uploaded file exceeds maximum allowed size of {cfg.max_upload_size_mb} MB."
                    )
                out_fp.write(chunk)

        if total_bytes == 0:
            raise UnsupportedMediaError("Uploaded file is empty.")

        if not validate_mp4_header(destination):
            raise UnsupportedMediaError(
                "Invalid MP4 file: missing ISO BMFF 'ftyp' container signature."
            )
    except Exception:
        remove_file_quietly(destination)
        raise

    return destination, stored_filename, total_bytes


def remove_file_quietly(path: Optional[Path | str]) -> None:
    if not path:
        return
    try:
        p = Path(path)
        if p.exists() and p.is_file():
            os.remove(p)
    except OSError:
        pass

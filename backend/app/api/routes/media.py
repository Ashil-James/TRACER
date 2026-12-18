from __future__ import annotations

from pathlib import Path
from typing import Iterator, Tuple

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse

from app.core.config import get_settings
from app.database.repositories import videos_repo

router = APIRouter(prefix="/media", tags=["Media"])

_CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def _parse_range_header(range_header: str, file_size: int) -> Tuple[int, int]:
    if not range_header.startswith("bytes="):
        raise ValueError("Unsupported range unit")
    spec = range_header[len("bytes=") :].split(",")[0].strip()
    if "-" not in spec:
        raise ValueError("Malformed byte range")

    start_str, end_str = spec.split("-", 1)
    if start_str == "":
        suffix_len = int(end_str)
        if suffix_len <= 0:
            raise ValueError("Invalid suffix length")
        start = max(0, file_size - suffix_len)
        end = file_size - 1
    else:
        start = int(start_str)
        end = int(end_str) if end_str else file_size - 1

    if start < 0 or end < start or start >= file_size:
        raise ValueError("Range out of bounds")
    end = min(end, file_size - 1)
    return start, end


def _iter_file_range(file_path: Path, start: int, end: int, chunk_size: int = 256 * 1024) -> Iterator[bytes]:
    remaining = (end - start) + 1
    with file_path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            to_read = min(chunk_size, remaining)
            data = fh.read(to_read)
            if not data:
                break
            remaining -= len(data)
            yield data


@router.get("/{category}/{filename}")
def serve_media(category: str, filename: str, request: Request):
    settings = get_settings()
    dir_map = {
        "uploads": settings.uploads_path,
        "snapshots": settings.snapshots_path,
        "clips": settings.clips_path,
    }
    base_dir = dir_map.get(category)
    if base_dir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown media category '{category}'.",
        )

    if not filename or Path(filename).name != filename or ".." in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid media filename.",
        )

    target = (base_dir / filename).resolve()
    try:
        target.relative_to(base_dir.resolve())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid media path.",
        ) from exc

    if not target.exists() or not target.is_file():
        cld_url = None
        try:
            cld_url = videos_repo.get_cloudinary_url_by_local_filename(category, filename)
        except Exception:
            cld_url = None
        if cld_url:
            return RedirectResponse(url=cld_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Media file '{filename}' not found.",
        )

    media_type = _CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
    file_size = target.stat().st_size
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path=target,
            media_type=media_type,
            headers={"Accept-Ranges": "bytes"},
        )

    try:
        start, end = _parse_range_header(range_header, file_size)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail=str(exc),
            headers={"Content-Range": f"bytes */{file_size}"},
        ) from exc

    content_length = (end - start) + 1
    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
    }
    return StreamingResponse(
        _iter_file_range(target, start, end),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=media_type,
        headers=headers,
    )

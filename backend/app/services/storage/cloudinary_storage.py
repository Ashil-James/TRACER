from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import logging
import mimetypes
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, Iterable, List, Optional
import uuid

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

DEFAULT_EVENT_TYPES: tuple[str, ...] = (
    "entry",
    "exit",
    "loitering",
    "restricted_access",
    "general_activity",
)
DEFAULT_CAMERA_IDS: tuple[str, ...] = (
    "cam_main_gate",
    "cam_lobby_01",
    "cam_server_room",
)

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9_-]+")
_CLOUDINARY_MIN_CHUNK_BYTES = 5 * 1024 * 1024
_CLOUDINARY_API_BASE = "https://api.cloudinary.com/v1_1"


class CloudinaryStorageError(Exception):
    """Raised when a Cloudinary folder, upload, download, or delete operation fails."""


@dataclass(frozen=True)
class CloudinaryUploadResult:
    """Normalized metadata returned after uploading an asset to Cloudinary."""

    public_id: str
    secure_url: str
    url: str
    asset_folder: str
    resource_type: str
    bytes: int
    format: str
    duration: Optional[float] = None


def sanitize_folder_segment(value: Optional[str], fallback: str = "default") -> str:
    """Normalize a dynamic folder/public_id segment for safe Cloudinary paths."""
    cleaned = _SAFE_SEGMENT_RE.sub("_", (value or "").strip()).strip("_-")
    return cleaned or fallback


def get_video_folder(camera_id: Optional[str], settings: Optional[Settings] = None) -> str:
    cfg = settings or get_settings()
    cam = sanitize_folder_segment(camera_id, "general")
    return f"{cfg.cloudinary_videos_folder}/{cam}"


def get_clip_folder(event_type: Optional[str], settings: Optional[Settings] = None) -> str:
    cfg = settings or get_settings()
    evt = sanitize_folder_segment(event_type, "general_activity")
    return f"{cfg.cloudinary_clips_folder}/{evt}"


def get_event_snapshot_folder(event_type: Optional[str], settings: Optional[Settings] = None) -> str:
    cfg = settings or get_settings()
    evt = sanitize_folder_segment(event_type, "general_activity")
    return f"{cfg.cloudinary_snapshots_folder}/events/{evt}"


def get_video_thumbnail_folder(settings: Optional[Settings] = None) -> str:
    cfg = settings or get_settings()
    return f"{cfg.cloudinary_snapshots_folder}/thumbnails"


def sign_cloudinary_params(params: Dict[str, Any], api_secret: str) -> str:
    """Generate a Cloudinary SHA-1 signature for signed upload/destroy calls."""
    items = sorted(
        (key, str(val))
        for key, val in params.items()
        if val is not None and val != ""
    )
    payload = "&".join(f"{key}={val}" for key, val in items) + api_secret
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def build_default_folder_paths(
    camera_ids: Optional[Iterable[str]] = None,
    event_types: Optional[Iterable[str]] = None,
    settings: Optional[Settings] = None,
) -> List[str]:
    """Return the ordered hierarchy of Cloudinary folders and subfolders for TRACER."""
    cfg = settings or get_settings()
    cams = tuple(camera_ids) if camera_ids is not None else DEFAULT_CAMERA_IDS
    evts = tuple(event_types) if event_types is not None else DEFAULT_EVENT_TYPES

    paths: List[str] = [
        cfg.cloudinary_root_folder,
        cfg.cloudinary_videos_folder,
    ]
    for cam_id in cams:
        paths.append(get_video_folder(cam_id, cfg))

    paths.append(cfg.cloudinary_clips_folder)
    for evt_type in evts:
        paths.append(get_clip_folder(evt_type, cfg))

    paths.append(cfg.cloudinary_snapshots_folder)
    paths.append(get_video_thumbnail_folder(cfg))
    paths.append(f"{cfg.cloudinary_snapshots_folder}/events")
    for evt_type in evts:
        paths.append(get_event_snapshot_folder(evt_type, cfg))

    # Deduplicate while preserving hierarchy order
    seen: set[str] = set()
    ordered: List[str] = []
    for path in paths:
        norm = path.strip("/")
        if norm and norm not in seen:
            seen.add(norm)
            ordered.append(norm)
    return ordered


class CloudinaryStorageService:
    """
    Thread-safe Cloudinary client handling folder creation, chunked video uploads,
    image/clip uploads, CDN downloads, and asset deletion.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        *,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._http_client = http_client
        self._owned_client: Optional[httpx.Client] = None
        self._lock = threading.Lock()
        self._ensured_folders: set[str] = set()
        self._folder_mode: Optional[str] = None

    @property
    def is_enabled(self) -> bool:
        return self.settings.is_cloudinary_configured

    def _require_credentials(self) -> tuple[str, str, str]:
        creds = self.settings.resolved_cloudinary_credentials
        if not creds:
            raise CloudinaryStorageError(
                "Cloudinary credentials are not configured. Set CLOUDINARY_URL or "
                "CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET."
            )
        return creds

    @staticmethod
    def _basic_auth_header(api_key: str, api_secret: str) -> str:
        token = base64.b64encode(f"{api_key}:{api_secret}".encode("utf-8")).decode("ascii")
        return f"Basic {token}"

    def _client(self) -> httpx.Client:
        if self._http_client is not None:
            return self._http_client
        with self._lock:
            if self._owned_client is None or self._owned_client.is_closed:
                self._owned_client = httpx.Client(timeout=120.0)
            return self._owned_client

    def close(self) -> None:
        with self._lock:
            if self._owned_client is not None and not self._owned_client.is_closed:
                self._owned_client.close()
                self._owned_client = None

    def get_folder_mode(self) -> str:
        """Detect whether the Cloudinary cloud uses 'dynamic' or 'fixed' folder mode."""
        with self._lock:
            if self._folder_mode is not None:
                return self._folder_mode

        cloud_name, api_key, api_secret = self._require_credentials()
        url = f"{_CLOUDINARY_API_BASE}/{cloud_name}/config"
        headers = {"Authorization": self._basic_auth_header(api_key, api_secret)}
        mode = "dynamic"

        try:
            resp = self._client().get(url, params={"settings": "true"}, headers=headers, timeout=15.0)
            if resp.status_code == 200:
                payload = resp.json()
                detected = (payload.get("settings") or {}).get("folder_mode")
                if detected in ("dynamic", "fixed"):
                    mode = detected
        except Exception as exc:
            logger.debug("Could not query Cloudinary folder_mode, defaulting to dynamic: %s", exc)

        with self._lock:
            self._folder_mode = mode
        return mode

    def ensure_folder(self, folder_path: str) -> str:
        """Ensure a folder (and its parent folders) exists in Cloudinary."""
        normalized = "/".join(seg for seg in folder_path.strip("/").split("/") if seg)
        if not normalized:
            raise CloudinaryStorageError("Cloudinary folder path cannot be empty.")

        with self._lock:
            if normalized in self._ensured_folders:
                return normalized

        cloud_name, api_key, api_secret = self._require_credentials()
        url = f"{_CLOUDINARY_API_BASE}/{cloud_name}/folders/{normalized}"
        headers = {"Authorization": self._basic_auth_header(api_key, api_secret)}

        try:
            resp = self._client().post(url, headers=headers, timeout=30.0)
        except httpx.HTTPError as exc:
            raise CloudinaryStorageError(
                f"Failed to connect to Cloudinary while creating folder '{normalized}': {exc}"
            ) from exc

        if resp.status_code not in (200, 201, 409):
            # Some accounts return 400 with "Folder already exists"
            msg = resp.text
            if "already exists" not in msg.lower():
                raise CloudinaryStorageError(
                    f"Cloudinary create_folder('{normalized}') failed ({resp.status_code}): {msg[:300]}"
                )

        with self._lock:
            parts = normalized.split("/")
            for idx in range(1, len(parts) + 1):
                self._ensured_folders.add("/".join(parts[:idx]))

        return normalized

    def ensure_default_folders(
        self,
        camera_ids: Optional[Iterable[str]] = None,
        event_types: Optional[Iterable[str]] = None,
    ) -> List[str]:
        """Create the complete TRACER folder and subfolder tree inside Cloudinary."""
        paths = build_default_folder_paths(
            camera_ids=camera_ids,
            event_types=event_types,
            settings=self.settings,
        )
        # Create leaf folders first so parent folders are created & cached in fewer requests
        for path in reversed(paths):
            self.ensure_folder(path)
        return paths

    def list_subfolders(self, parent_folder: Optional[str] = None) -> List[Dict[str, Any]]:
        """List root folders or subfolders under parent_folder in Cloudinary."""
        cloud_name, api_key, api_secret = self._require_credentials()
        suffix = f"folders/{parent_folder.strip('/')}" if parent_folder else "folders"
        url = f"{_CLOUDINARY_API_BASE}/{cloud_name}/{suffix}"
        headers = {"Authorization": self._basic_auth_header(api_key, api_secret)}

        try:
            resp = self._client().get(url, headers=headers, timeout=20.0)
        except httpx.HTTPError as exc:
            raise CloudinaryStorageError(f"Failed to list Cloudinary folders: {exc}") from exc

        if resp.status_code != 200:
            raise CloudinaryStorageError(
                f"Cloudinary list folders failed ({resp.status_code}): {resp.text[:300]}"
            )
        return list(resp.json().get("folders") or [])

    def _build_upload_params(
        self,
        *,
        folder: str,
        public_id_name: str,
        display_name: str,
        api_key: str,
        api_secret: str,
        folder_mode: str,
    ) -> Dict[str, str]:
        params: Dict[str, str] = {
            "overwrite": "true",
            "public_id": public_id_name,
            "timestamp": str(int(time.time())),
        }
        if folder_mode == "dynamic":
            params["asset_folder"] = folder
            params["display_name"] = display_name
            params["use_asset_folder_as_public_id_prefix"] = "true"
        else:
            params["folder"] = folder

        params["signature"] = sign_cloudinary_params(params, api_secret)
        params["api_key"] = api_key
        return params

    def upload_file(
        self,
        file_path: Path,
        *,
        folder: str,
        public_id_name: str,
        resource_type: str = "image",
        display_name: Optional[str] = None,
    ) -> CloudinaryUploadResult:
        """
        Upload an image or video file to the target Cloudinary folder.
        Automatically switches to Content-Range chunked upload for large video files.
        """
        if not file_path.exists() or not file_path.is_file():
            raise CloudinaryStorageError(f"Local file does not exist for Cloudinary upload: {file_path}")

        file_size = file_path.stat().st_size
        if file_size <= 0:
            raise CloudinaryStorageError(f"Cannot upload empty file to Cloudinary: {file_path}")

        cloud_name, api_key, api_secret = self._require_credentials()
        normalized_folder = self.ensure_folder(folder)
        folder_mode = self.get_folder_mode()
        safe_public_id = sanitize_folder_segment(Path(public_id_name).stem, "asset")
        effective_display = (display_name or safe_public_id)[:255]

        upload_url = f"{_CLOUDINARY_API_BASE}/{cloud_name}/{resource_type}/upload"
        mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        chunk_size = max(_CLOUDINARY_MIN_CHUNK_BYTES, int(self.settings.cloudinary_chunk_size_bytes))

        try:
            client = self._client()
            if file_size <= chunk_size:
                params = self._build_upload_params(
                    folder=normalized_folder,
                    public_id_name=safe_public_id,
                    display_name=effective_display,
                    api_key=api_key,
                    api_secret=api_secret,
                    folder_mode=folder_mode,
                )
                with file_path.open("rb") as fh:
                    resp = client.post(
                        upload_url,
                        data=params,
                        files={"file": (file_path.name, fh, mime_type)},
                        timeout=300.0,
                    )
                if resp.status_code != 200:
                    raise CloudinaryStorageError(
                        f"Cloudinary upload failed ({resp.status_code}): {resp.text[:400]}"
                    )
                payload = resp.json()
            else:
                unique_upload_id = uuid.uuid4().hex
                payload = {}
                with file_path.open("rb") as fh:
                    offset = 0
                    while offset < file_size:
                        chunk = fh.read(chunk_size)
                        if not chunk:
                            break
                        end = offset + len(chunk) - 1
                        params = self._build_upload_params(
                            folder=normalized_folder,
                            public_id_name=safe_public_id,
                            display_name=effective_display,
                            api_key=api_key,
                            api_secret=api_secret,
                            folder_mode=folder_mode,
                        )
                        headers = {
                            "X-Unique-Upload-Id": unique_upload_id,
                            "Content-Range": f"bytes {offset}-{end}/{file_size}",
                        }
                        resp = client.post(
                            upload_url,
                            data=params,
                            files={"file": (file_path.name, chunk, mime_type)},
                            headers=headers,
                            timeout=300.0,
                        )
                        if resp.status_code != 200:
                            raise CloudinaryStorageError(
                                f"Cloudinary chunked upload failed at offset {offset} ({resp.status_code}): {resp.text[:400]}"
                            )
                        payload = resp.json()
                        offset += len(chunk)
        except httpx.HTTPError as exc:
            raise CloudinaryStorageError(
                f"HTTP error while uploading '{file_path.name}' to Cloudinary: {exc}"
            ) from exc

        secure_url = payload.get("secure_url") or payload.get("url")
        public_id = payload.get("public_id")
        if not secure_url or not public_id:
            raise CloudinaryStorageError(
                f"Cloudinary upload response missing secure_url/public_id for '{file_path.name}'."
            )

        raw_duration = payload.get("duration")
        duration = float(raw_duration) if raw_duration is not None else None
        return CloudinaryUploadResult(
            public_id=public_id,
            secure_url=secure_url,
            url=payload.get("url") or secure_url,
            asset_folder=payload.get("asset_folder") or normalized_folder,
            resource_type=payload.get("resource_type") or resource_type,
            bytes=int(payload.get("bytes") or file_size),
            format=str(payload.get("format") or file_path.suffix.lstrip(".")),
            duration=duration,
        )

    def upload_video(
        self,
        file_path: Path,
        *,
        video_id: str,
        camera_id: str,
        title: Optional[str] = None,
    ) -> CloudinaryUploadResult:
        folder = get_video_folder(camera_id, self.settings)
        return self.upload_file(
            file_path,
            folder=folder,
            public_id_name=file_path.stem or video_id,
            resource_type="video",
            display_name=title or file_path.stem,
        )

    def upload_video_thumbnail(
        self,
        file_path: Path,
        *,
        video_id: str,
        camera_id: str,
    ) -> CloudinaryUploadResult:
        folder = get_video_thumbnail_folder(self.settings)
        return self.upload_file(
            file_path,
            folder=folder,
            public_id_name=f"thumb_{sanitize_folder_segment(camera_id)}_{video_id}",
            resource_type="image",
            display_name=f"thumb_{video_id}",
        )

    def upload_event_clip(
        self,
        file_path: Path,
        *,
        event_type: str,
        camera_id: str,
        session_id: str,
    ) -> CloudinaryUploadResult:
        folder = get_clip_folder(event_type, self.settings)
        cam_seg = sanitize_folder_segment(camera_id, "cam")
        return self.upload_file(
            file_path,
            folder=folder,
            public_id_name=f"{cam_seg}_{file_path.stem}",
            resource_type="video",
            display_name=f"{cam_seg}_{file_path.stem}",
        )

    def upload_event_snapshot(
        self,
        file_path: Path,
        *,
        event_type: str,
        camera_id: str,
        session_id: str,
    ) -> CloudinaryUploadResult:
        folder = get_event_snapshot_folder(event_type, self.settings)
        cam_seg = sanitize_folder_segment(camera_id, "cam")
        return self.upload_file(
            file_path,
            folder=folder,
            public_id_name=f"{cam_seg}_{file_path.stem}",
            resource_type="image",
            display_name=f"{cam_seg}_{file_path.stem}",
        )

    def delete_asset(self, public_id: Optional[str], *, resource_type: str = "image") -> bool:
        """Delete an asset from Cloudinary by public_id. Returns True if deleted or already gone."""
        if not public_id or not self.is_enabled:
            return False

        cloud_name, api_key, api_secret = self._require_credentials()
        destroy_url = f"{_CLOUDINARY_API_BASE}/{cloud_name}/{resource_type}/destroy"
        params: Dict[str, str] = {
            "invalidate": "true",
            "public_id": public_id,
            "timestamp": str(int(time.time())),
        }
        params["signature"] = sign_cloudinary_params(params, api_secret)
        params["api_key"] = api_key

        try:
            resp = self._client().post(destroy_url, data=params, timeout=30.0)
        except httpx.HTTPError as exc:
            logger.warning("Failed to delete Cloudinary %s '%s': %s", resource_type, public_id, exc)
            return False

        if resp.status_code != 200:
            logger.warning(
                "Cloudinary destroy %s '%s' returned %d: %s",
                resource_type,
                public_id,
                resp.status_code,
                resp.text[:300],
            )
            return False

        result = resp.json().get("result")
        return result in ("ok", "not found")

    def cleanup_results(self, results: Iterable[Optional[CloudinaryUploadResult]]) -> None:
        """Best-effort rollback deletion for partial Cloudinary uploads."""
        for item in results:
            if item is not None:
                self.delete_asset(item.public_id, resource_type=item.resource_type)

    def download_file(self, url: str, destination: Path) -> Path:
        """Stream a media asset from Cloudinary URL to a local destination path."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_path = destination.with_name(f".{destination.name}.{uuid.uuid4().hex[:8]}.part")

        try:
            with self._client().stream("GET", url, follow_redirects=True, timeout=300.0) as resp:
                if resp.status_code >= 400:
                    raise CloudinaryStorageError(
                        f"Failed to download Cloudinary media ({resp.status_code}): {url}"
                    )
                with temp_path.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                        fh.write(chunk)
            temp_path.replace(destination)
            return destination
        except Exception:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise


def get_cloudinary_service(settings: Optional[Settings] = None) -> CloudinaryStorageService:
    return CloudinaryStorageService(settings=settings)


def _cli_main() -> None:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="TRACER Cloudinary folder initializer & inspector")
    parser.add_argument("--init-folders", action="store_true", help="Create default TRACER folders/subfolders")
    parser.add_argument("--list", action="store_true", help="List folders under the TRACER root folder")
    args = parser.parse_args()

    service = get_cloudinary_service()
    if not service.is_enabled:
        raise SystemExit("Cloudinary credentials are not configured.")

    if args.init_folders or not args.list:
        created = service.ensure_default_folders()
        print("Ensured folders:")
        for item in created:
            print(f"  - {item}")

    if args.list:
        root = service.settings.cloudinary_root_folder
        tree = {
            root: service.list_subfolders(root),
            f"{root}/videos": service.list_subfolders(f"{root}/videos"),
            f"{root}/clips": service.list_subfolders(f"{root}/clips"),
            f"{root}/snapshots": service.list_subfolders(f"{root}/snapshots"),
            f"{root}/snapshots/events": service.list_subfolders(f"{root}/snapshots/events"),
        }
        print(json.dumps(tree, indent=2))


if __name__ == "__main__":
    _cli_main()

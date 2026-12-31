from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import unquote, urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
_DEFAULT_DATABASE_URL = "postgresql://tracer_admin:tracer_dev_password@127.0.0.1:5432/tracer_db"

# Keep Ultralytics settings/cache inside the workspace so restricted/sandboxed
# environments do not fail trying to access AppData\Roaming\Ultralytics.
_ULTRALYTICS_DIR = BACKEND_DIR / ".ultralytics"
_ULTRALYTICS_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(_ULTRALYTICS_DIR))


def _resolve_dir_path(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute():
        return path
    return (BACKEND_DIR / path).resolve()


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "TRACER Pipeline A API"
    app_env: str = "development"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Database
    database_url: str = Field(default=_DEFAULT_DATABASE_URL)
    db_pool_min_size: int = 2
    db_pool_max_size: int = 10
    run_migrations_on_startup: bool = True

    # CORS
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Storage paths
    storage_dir: str = "../storage"
    uploads_dir: str = "../storage/uploads"
    snapshots_dir: str = "../storage/snapshots"
    clips_dir: str = "../storage/clips"

    # Cloudinary media storage
    cloudinary_url: Optional[str] = None
    cloudinary_cloud_name: Optional[str] = None
    cloudinary_api_key: Optional[str] = None
    cloudinary_api_secret: Optional[str] = None
    cloudinary_enabled: bool = True
    cloudinary_secure: bool = True
    cloudinary_root_folder: str = "tracer"
    cloudinary_chunk_size_bytes: int = 20 * 1024 * 1024
    cloudinary_delete_local_after_upload: bool = False

    # Upload validation
    max_upload_size_mb: int = 500
    allowed_video_extensions: str = "mp4"

    # Motion filtering (MOG2)
    mog2_history: int = 500
    mog2_var_threshold: float = 25.0
    mog2_detect_shadows: bool = True
    motion_threshold: float = 0.004
    motion_warmup_frames: int = 5
    motion_downscale_width: int = 640
    motion_morph_kernel_size: int = 3

    # Inference sampling & stationary track preservation
    inference_sample_fps: float = 8.0
    idle_anchor_check_sec: float = 2.0

    # YOLO Object Detection
    yolo_model_path: str = "yolo11s.pt"
    yolo_device: str = "auto"
    yolo_confidence_threshold: float = Field(default=0.35, gt=0, le=1)
    yolo_iou_threshold: float = 0.60
    yolo_image_size: int = 960
    # The old motorcycle keys remain valid in existing deployments.
    motorcycle_detail_enabled: bool = True
    motorcycle_scan_interval_sec: float = Field(default=6., gt=0)
    small_object_detail_enabled: bool | None = None
    small_object_scan_interval_sec: float | None = Field(default=None, gt=0)
    small_object_tile_budget: int = Field(default=1, ge=1, le=8)
    yolo_allowed_classes: str = (
        "person,bicycle,car,motorcycle,bus,truck,"
        "backpack,handbag,suitcase,bottle,laptop,cell phone"
    )

    # BoT-SORT Tracking
    track_activation_threshold: float = Field(default=0.35, gt=0, le=1)
    track_low_threshold: float = Field(default=0.10, ge=0, lt=1)
    track_recovery_sec: float = Field(default=20.0, ge=0)
    track_lost_buffer_sec: float = Field(default=3.0, gt=0)
    track_min_matching_threshold: float = 0.8

    # Zone scaling fallback
    default_zone_ref_width: int = 1280
    default_zone_ref_height: int = 720

    # Event rules & deduplication
    loitering_duration_sec: float = 8.0
    missed_detection_grace_sec: float = 2.5
    event_cooldown_sec: float = 5.0
    general_activity_min_detections: int = 3
    general_activity_min_duration_sec: float = 1.0
    object_association_iou_threshold: float = 0.05

    # Snapshot & rolling clip settings
    clip_pre_event_sec: float = 5.0
    clip_post_event_sec: float = 2.5
    clip_max_duration_sec: float = 30.0
    clip_max_width: int = 960
    clip_max_height: int = 540
    clip_codec_preference: str = "ffmpeg_h264"
    jpeg_quality: int = 90

    # Worker
    worker_poll_interval_sec: float = 0.5
    progress_update_interval_frames: int = 15

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: Optional[str]) -> str:
        if not value or not str(value).strip():
            return _DEFAULT_DATABASE_URL
        cleaned = str(value).strip().strip('"').strip("'")
        if not cleaned:
            return _DEFAULT_DATABASE_URL
        if cleaned.startswith("postgres://"):
            cleaned = "postgresql://" + cleaned[len("postgres://") :]
        return cleaned

    @field_validator(
        "cloudinary_url",
        "cloudinary_cloud_name",
        "cloudinary_api_key",
        "cloudinary_api_secret",
        mode="before",
    )
    @classmethod
    def _clean_optional_secret(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().strip('"').strip("'")
        return cleaned or None

    @field_validator(
        "cloudinary_root_folder",
        mode="before",
    )
    @classmethod
    def _normalize_cloudinary_folder(cls, value: Optional[str]) -> str:
        cleaned = str(value or "").strip().strip('"').strip("'").strip("/")
        return cleaned or "tracer"

    @property
    def cors_origins(self) -> List[str]:
        return [item.strip() for item in self.allowed_origins.split(",") if item.strip()]

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_video_extensions.split(",")
            if ext.strip()
        }

    @property
    def allowed_classes_set(self) -> set[str]:
        return {
            cls_name.strip().lower()
            for cls_name in self.yolo_allowed_classes.split(",")
            if cls_name.strip()
        }

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def storage_root_path(self) -> Path:
        return _resolve_dir_path(self.storage_dir)

    @property
    def uploads_path(self) -> Path:
        return _resolve_dir_path(self.uploads_dir)

    @property
    def snapshots_path(self) -> Path:
        return _resolve_dir_path(self.snapshots_dir)

    @property
    def clips_path(self) -> Path:
        return _resolve_dir_path(self.clips_dir)

    @property
    def migrations_path(self) -> Path:
        return REPO_ROOT / "db" / "migrations"

    @property
    def models_path(self) -> Path:
        return BACKEND_DIR / "models"

    @property
    def resolved_yolo_model_path(self) -> Path:
        candidate = Path(self.yolo_model_path)
        if candidate.is_absolute():
            return candidate
        if candidate.exists():
            return candidate.resolve()
        return (self.models_path / candidate).resolve()

    @property
    def resolved_cloudinary_credentials(self) -> Optional[Tuple[str, str, str]]:
        """
        Return (cloud_name, api_key, api_secret) when Cloudinary is enabled and configured.
        Supports either CLOUDINARY_URL or CLOUDINARY_CLOUD_NAME / API_KEY / API_SECRET.
        """
        if not self.cloudinary_enabled:
            return None

        url_cloud = url_key = url_secret = None
        if self.cloudinary_url:
            parsed = urlparse(self.cloudinary_url)
            if parsed.scheme.lower() == "cloudinary":
                url_cloud = unquote(parsed.hostname) if parsed.hostname else None
                url_key = unquote(parsed.username) if parsed.username else None
                url_secret = unquote(parsed.password) if parsed.password else None

        cloud_name = self.cloudinary_cloud_name or url_cloud
        api_key = self.cloudinary_api_key or url_key
        api_secret = self.cloudinary_api_secret or url_secret

        if cloud_name and api_key and api_secret:
            return cloud_name, api_key, api_secret
        return None

    @property
    def is_cloudinary_configured(self) -> bool:
        return self.resolved_cloudinary_credentials is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()

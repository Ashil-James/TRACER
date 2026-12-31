from __future__ import annotations

from contextlib import ExitStack, asynccontextmanager
import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import cameras, events, health, media, videos
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.database.connection import close_pool, init_pool
from app.database.migrations import apply_migrations
from app.services.events.pipeline import VideoProcessingPipeline
from app.services.storage.cloudinary_storage import get_cloudinary_service
from app.services.storage.media_storage import ensure_storage_directories
from app.workers.video_worker import VideoWorker

logger = logging.getLogger(__name__)


def _build_api_router() -> APIRouter:
    api_router = APIRouter()
    api_router.include_router(health.router)
    api_router.include_router(cameras.router)
    api_router.include_router(videos.router)
    api_router.include_router(events.router)
    api_router.include_router(media.router)
    return api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings.log_level)
    ensure_storage_directories(settings)
    with ExitStack() as stack:
        init_pool(settings)
        stack.callback(close_pool)

        if settings.run_migrations_on_startup:
            apply_migrations(settings)

        cloudinary_service = get_cloudinary_service(settings)
        stack.callback(cloudinary_service.close)
        app.state.cloudinary = cloudinary_service
        if cloudinary_service.is_enabled:
            try:
                cloudinary_service.ensure_default_folders()
                logger.info("Cloudinary folders initialized (%s).", settings.cloudinary_root_folder)
            except Exception as exc:
                logger.warning("Cloudinary folder initialization failed on startup: %s", exc)

        pipeline = VideoProcessingPipeline(settings=settings, cloudinary_service=cloudinary_service)
        worker = VideoWorker(settings=settings, pipeline=pipeline)
        app.state.video_worker = worker
        # Drain the worker before closing its shared HTTP and database pools.
        stack.callback(worker.stop, timeout_sec=None)
        worker.start()
        logger.info("%s ready.", settings.app_name)
        yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="T.R.A.C.E.R. Pipeline A: Video Ingestion, Motion Filtering, Detection, Tracking, and Rule-Based Events",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    primary_router = _build_api_router()
    app.include_router(primary_router, prefix="/api")
    # Alias /api/v1 for compatibility with earlier frontend defaults
    app.include_router(primary_router, prefix="/api/v1", include_in_schema=False)

    return app


app = create_app()

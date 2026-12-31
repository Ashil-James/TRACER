from __future__ import annotations

import logging
import queue
import threading
from typing import Optional, Tuple

from app.core.config import Settings, get_settings
from app.database.repositories import jobs_repo
from app.services.events.pipeline import VideoProcessingPipeline

logger = logging.getLogger(__name__)


class VideoWorker:
    """
    Simple in-process background worker consuming queued video-processing jobs
    without blocking the FastAPI event loop.
    """

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        pipeline: Optional[VideoProcessingPipeline] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.pipeline = pipeline or VideoProcessingPipeline(settings=self.settings)
        self._queue: queue.Queue[Optional[Tuple[str, str]]] = queue.Queue()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop_event.is_set())

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()

        recovered = jobs_repo.recover_interrupted_jobs()
        for row in recovered:
            self.enqueue(job_id=row["job_id"], video_id=row["video_id"])
            logger.info("Re-queued pending job %s (video=%s)", row["job_id"], row["video_id"])

        self._thread = threading.Thread(
            target=self._run_loop,
            name="tracer-video-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info("Background video worker started.")

    def stop(self, timeout_sec: Optional[float] = 5.0) -> None:
        self._stop_event.set()
        self._queue.put(None)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout_sec)
        logger.info("Background video worker stopped.")

    def enqueue(self, *, job_id: str, video_id: str) -> None:
        self._queue.put((job_id, video_id))

    def _run_loop(self) -> None:
        poll_sec = max(0.1, float(self.settings.worker_poll_interval_sec))
        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=poll_sec)
            except queue.Empty:
                continue

            if item is None:
                self._queue.task_done()
                break

            job_id, video_id = item
            try:
                logger.info("Worker picked up job %s for video %s", job_id, video_id)
                self.pipeline.process_job(
                    job_id=job_id,
                    video_id=video_id,
                    cancel_check=self._stop_event.is_set,
                )
            except Exception:
                # Pipeline already logged and recorded job failure in PostgreSQL
                pass
            finally:
                self._queue.task_done()

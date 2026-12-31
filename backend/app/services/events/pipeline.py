from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
from typing import Callable, Optional
import uuid

import cv2

from app.core.config import Settings, get_settings
from app.database.repositories import (
    cameras_repo,
    events_repo,
    jobs_repo,
    sessions_repo,
    tracks_repo,
    videos_repo,
)
from app.services.detection.yolo_detector import YoloDetector
from app.services.detection.detail import SmallObjectDetail
from app.services.events.rule_engine import ActiveEvent, EventRuleEngine
from app.services.events.zones import parse_camera_zones
from app.services.storage.cloudinary_storage import (
    CloudinaryStorageService,
    CloudinaryUploadResult,
    get_cloudinary_service,
)
from app.services.storage.media_storage import (
    ensure_storage_directories,
    remove_file_quietly,
    resolve_stored_path,
    to_db_relative_path,
)
from app.services.tracking.evidence import TrackEvidence
from app.services.tracking.botsort_tracker import BoTSORTSessionTracker
from app.services.video.clip_buffer import (
    RollingFrameBuffer,
    sanitize_fps,
    write_event_clip,
    write_snapshot_jpeg,
)
from app.services.video.coverage import coverage_report, clip_coverage
from app.services.video.motion import MotionFilter
from app.services.video.sampling import InferenceSchedule, VideoClock

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineRunStats:
    job_id: str
    video_id: str
    session_id: str
    frames_read: int
    frames_selected: int
    frames_skipped: int
    events_detected: int


class VideoProcessingPipeline:
    """
    Executes Pipeline A end-to-end for a queued video:
      tracking_session -> OpenCV frames -> MOG2 -> YOLO -> BoT-SORT -> zones -> rules -> snapshots/clips -> PostgreSQL
    """

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        detector: Optional[YoloDetector] = None,
        cloudinary_service: Optional[CloudinaryStorageService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cloudinary = cloudinary_service or get_cloudinary_service(self.settings)
        self.activation_threshold = max(
            self.settings.yolo_confidence_threshold, self.settings.track_activation_threshold
        )
        self.low_threshold = min(self.settings.track_low_threshold, self.activation_threshold)
        self.detector = detector or YoloDetector(
            model_path=self.settings.resolved_yolo_model_path,
            device=self.settings.yolo_device,
            confidence_threshold=self.low_threshold,
            iou_threshold=self.settings.yolo_iou_threshold,
            image_size=self.settings.yolo_image_size,
            allowed_classes=self.settings.allowed_classes_set,
        )

    def _persist_event(
        self,
        *,
        evt: ActiveEvent,
        camera_id: str,
        session_id: str,
        base_timestamp: datetime,
        fps: float,
    ) -> dict:
        event_uid = uuid.uuid4().hex[:12]
        snap_filename = f"snap_{session_id[:8]}_{evt.event_type}_{event_uid}.jpg"
        clip_filename = f"clip_{session_id[:8]}_{evt.event_type}_{event_uid}.mp4"

        snap_path = self.settings.snapshots_path / snap_filename
        clip_path = self.settings.clips_path / clip_filename

        # 1. Snapshot is NOT NULL in PostgreSQL: must succeed before DB insert
        write_snapshot_jpeg(
            evt.best_frame_bgr,
            snap_path,
            jpeg_quality=self.settings.jpeg_quality,
        )

        # 2. Write and verify event video clip
        clip_rel_path: Optional[str] = None
        clip_out_path: Optional[Path] = None
        if evt.clip_frames:
            clip_res = write_event_clip(
                evt.clip_frames,
                fps=fps,
                out_path=clip_path,
                codec_preference=self.settings.clip_codec_preference,
            )
            clip_out_path = clip_res.path
            clip_rel_path = to_db_relative_path(clip_out_path)
            logger.debug(
                "Saved event clip %s (%d frames, %.2fs, codec=%s)",
                clip_rel_path,
                clip_res.frame_count,
                clip_res.duration_sec,
                clip_res.codec,
            )

        # 3. Upload snapshot & clip to Cloudinary into the snapshots and clips folders
        crop_path = snap_path.with_name("crop_" + snap_filename) if evt.photo else None
        snap_cld: Optional[CloudinaryUploadResult] = None
        clip_cld: Optional[CloudinaryUploadResult] = None
        start_ts = base_timestamp + timedelta(seconds=float(evt.start_timestamp_sec))
        end_ts = base_timestamp + timedelta(seconds=float(max(evt.start_timestamp_sec, evt.end_timestamp_sec)))

        try:
            if self.cloudinary.is_enabled:
                snap_cld = self.cloudinary.upload_event_snapshot(
                    snap_path,
                    event_type=evt.event_type,
                    camera_id=camera_id,
                    session_id=session_id,
                )
                if clip_out_path is not None:
                    clip_cld = self.cloudinary.upload_event_clip(
                        clip_out_path,
                        event_type=evt.event_type,
                        camera_id=camera_id,
                        session_id=session_id,
                    )

            # Close-ups stay on the local media volume.
            if crop_path is not None:
                write_snapshot_jpeg(evt.photo.crop(evt.best_frame_bgr), crop_path,
                                    jpeg_quality=self.settings.jpeg_quality)
            clip_start, clip_end, truncated = clip_coverage(evt)
            inserted = events_repo.insert_event(
                clip_start_sec=clip_start, clip_end_sec=clip_end, clip_truncated=truncated,
                segment_id=evt.local_track_id,
                camera_id=camera_id,
                session_id=session_id,
                local_track_id=evt.local_track_id,
                event_type=evt.event_type,
                zone_name=evt.zone_name,
                start_timestamp=start_ts,
                end_timestamp=end_ts,
                detected_objects=evt.sorted_objects,
                confidence=evt.summary_confidence,
                snapshot_path=to_db_relative_path(snap_path),
                crop_path=to_db_relative_path(crop_path) if crop_path else None,
                photo_offset_sec=round(evt.photo.seconds, 3) if evt.photo else None,
                clip_path=clip_rel_path,
                video_offset_start_sec=round(float(evt.start_timestamp_sec), 3),
                video_offset_end_sec=round(float(max(evt.start_timestamp_sec, evt.end_timestamp_sec)), 3),
                snapshot_cloudinary_url=snap_cld.secure_url if snap_cld else None,
                snapshot_cloudinary_public_id=snap_cld.public_id if snap_cld else None,
                clip_cloudinary_url=clip_cld.secure_url if clip_cld else None,
                clip_cloudinary_public_id=clip_cld.public_id if clip_cld else None,
                cloudinary_folder=(
                    clip_cld.asset_folder
                    if clip_cld
                    else (snap_cld.asset_folder if snap_cld else None)
                ),
            )
        except Exception:
            if crop_path is not None:
                remove_file_quietly(crop_path)
            self.cloudinary.cleanup_results((snap_cld, clip_cld))
            raise

        if self.settings.cloudinary_delete_local_after_upload and snap_cld:
            remove_file_quietly(snap_path)
            if clip_cld and clip_out_path is not None:
                remove_file_quietly(clip_out_path)

        return inserted

    def process_job(
        self,
        job_id: str,
        video_id: str,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> PipelineRunStats:
        ensure_storage_directories(self.settings)

        video_row = videos_repo.get_video_by_id(video_id)
        if not video_row:
            msg = f"Video record '{video_id}' not found."
            jobs_repo.mark_job_failed(job_id, msg)
            raise RuntimeError(msg)

        camera_id = video_row["camera_id"]
        camera_row = cameras_repo.get_camera_by_id(camera_id)
        if not camera_row:
            msg = f"Camera '{camera_id}' not found for video '{video_id}'."
            jobs_repo.mark_job_failed(job_id, msg)
            raise RuntimeError(msg)

        video_path = resolve_stored_path(video_row["storage_path"], self.settings)
        downloaded_from_cloudinary = False
        if not video_path or not video_path.exists():
            cld_video_url = video_row.get("cloudinary_url")
            if cld_video_url and self.cloudinary.is_enabled:
                fallback_name = video_row.get("stored_filename") or f"{video_id}.mp4"
                target_path = (self.settings.uploads_path / fallback_name).resolve()
                logger.info("Local video missing; downloading %s from Cloudinary for processing.", video_id)
                video_path = self.cloudinary.download_file(cld_video_url, target_path)
                downloaded_from_cloudinary = True
            else:
                msg = f"Uploaded video file missing on disk: {video_row['storage_path']}"
                jobs_repo.mark_job_failed(job_id, msg)
                raise RuntimeError(msg)

        session_row = sessions_repo.create_tracking_session(camera_id=camera_id, video_id=video_id)
        session_id = session_row["session_id"]
        total_expected = int(video_row.get("frame_count") or 0)
        jobs_repo.mark_job_processing(job_id=job_id, session_id=session_id, frames_total=total_expected)

        fps = sanitize_fps(float(video_row.get("fps") or 0.0), fallback=30.0)
        width = int(video_row["width"])
        height = int(video_row["height"])
        base_timestamp = video_row.get("recorded_at") or video_row.get("uploaded_at") or datetime.now(timezone.utc)
        if base_timestamp.tzinfo is None:
            base_timestamp = base_timestamp.replace(tzinfo=timezone.utc)

        cap: Optional[cv2.VideoCapture] = None
        tracker: Optional[BoTSORTSessionTracker] = None
        evidence = TrackEvidence(self.settings.snapshots_path, self.settings.jpeg_quality)
        evidence_committed = False

        frames_read = 0
        frames_selected = 0
        frames_skipped = 0
        events_detected = 0

        try:
            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                raise RuntimeError(f"OpenCV failed to open uploaded video '{video_path.name}'.")

            motion_filter = MotionFilter(
                history=self.settings.mog2_history,
                var_threshold=self.settings.mog2_var_threshold,
                detect_shadows=self.settings.mog2_detect_shadows,
                motion_threshold=self.settings.motion_threshold,
                warmup_frames=self.settings.motion_warmup_frames,
                downscale_width=self.settings.motion_downscale_width,
                morph_kernel_size=self.settings.motion_morph_kernel_size,
            )

            clock = VideoClock(fps)
            schedule = InferenceSchedule(
                fps, self.settings.inference_sample_fps, self.settings.idle_anchor_check_sec
            )
            lost_sec = max(self.settings.track_lost_buffer_sec, schedule.period)
            track_buffer_steps = max(5, round(lost_sec / schedule.period))

            tracker = BoTSORTSessionTracker(
                track_activation_threshold=self.activation_threshold,
                track_low_threshold=self.low_threshold,
                track_lost_buffer_sec=lost_sec,
                track_recovery_sec=self.settings.track_recovery_sec,
                track_buffer_steps=track_buffer_steps,
                match_threshold=self.settings.track_min_matching_threshold,
                object_association_iou=self.settings.object_association_iou_threshold,
            )

            zones_runtime = parse_camera_zones(
                camera_row.get("zones_config"),
                video_width=width,
                video_height=height,
                default_ref_width=self.settings.default_zone_ref_width,
                default_ref_height=self.settings.default_zone_ref_height,
                max_absent_frames=track_buffer_steps,
                strict=False,
            )

            rolling_buffer = RollingFrameBuffer(
                fps=fps,
                pre_event_seconds=self.settings.clip_pre_event_sec,
                max_width=self.settings.clip_max_width,
                max_height=self.settings.clip_max_height,
                jpeg_quality=self.settings.jpeg_quality,
            )

            def save_track(track):
                key = track.track_id
                evidence.record(key, track, temporal=True)
                tracks_repo.insert_track(session_id, key, track.primary_class, track.samples,
                                         track.observations, evidence.views.get(key, []))

            rule_engine = EventRuleEngine(
                session_id=session_id,
                on_track_finalized=save_track,
                zones=zones_runtime,
                rolling_buffer=rolling_buffer,
                loitering_duration_sec=self.settings.loitering_duration_sec,
                missed_detection_grace_sec=self.settings.missed_detection_grace_sec,
                event_cooldown_sec=self.settings.event_cooldown_sec,
                general_activity_min_detections=self.settings.general_activity_min_detections,
                general_activity_min_duration_sec=self.settings.general_activity_min_duration_sec,
                clip_post_event_sec=self.settings.clip_post_event_sec,
                clip_max_duration_sec=self.settings.clip_max_duration_sec,
                fps=fps,
                track_expire_sec=max(
                    self.settings.missed_detection_grace_sec + 1.0,
                    lost_sec,
                ),
            )

            detail = None
            enabled = self.settings.small_object_detail_enabled
            if enabled is None:
                enabled = self.settings.motorcycle_detail_enabled
            if enabled and isinstance(self.detector, YoloDetector):
                detail = SmallObjectDetail(
                    self.detector, self.activation_threshold, self.low_threshold,
                    self.settings.small_object_scan_interval_sec or self.settings.motorcycle_scan_interval_sec,
                    budget=self.settings.small_object_tile_budget,
                )
            last_timestamp_sec = 0.0

            while True:
                if cancel_check and cancel_check():
                    raise RuntimeError("Processing cancelled due to worker shutdown.")

                ret, frame_bgr = cap.read()
                if not ret or frame_bgr is None or frame_bgr.size == 0:
                    if frames_read == 0:
                        raise RuntimeError(f"Failed to read initial frame from '{video_path.name}'.")
                    break

                frame_idx = frames_read
                frames_read += 1
                timestamp_sec = clock.advance(cap.get(cv2.CAP_PROP_POS_MSEC))
                last_timestamp_sec = timestamp_sec

                buffered_frame = rolling_buffer.append(frame_bgr, frame_idx=frame_idx, timestamp_sec=timestamp_sec)
                rule_engine.append_frame_to_buffers(buffered_frame)

                motion_res = motion_filter.apply(frame_bgr)
                if schedule.due(
                    timestamp_sec,
                    motion=motion_res.has_motion,
                    active=tracker.has_live_identities or rule_engine.has_active_tracks_or_events(),
                ):
                    frames_selected += 1
                    detections = self.detector.detect(frame_bgr)
                    if detail:
                        detections = detail.refine(frame_bgr, detections, timestamp_sec)
                    tracked = tracker.update(detections, frame_bgr=frame_bgr, timestamp_sec=timestamp_sec)
                    # Keep weak matches in the tracker, but don't consume a line
                    # crossing or start a zone event until the next strong box.
                    reliable = [i for i, t in enumerate(tracked.tracks) if t.is_strong]
                    tracks_by_id = {t.track_id: t.footpoint for t in tracked.tracks if t.is_strong}
                    line_crossings, polygon_members = zones_runtime.evaluate(
                        tracked.sv_detections[reliable] if tracked.tracks else tracked.sv_detections,
                        tracks_by_id=tracks_by_id,
                        timestamp_sec=timestamp_sec,
                    )
                    rule_engine.process_step(
                        frame_bgr=frame_bgr,
                        buffered_frame=buffered_frame,
                        timestamp_sec=timestamp_sec,
                        tracks=tracked.tracks,
                        line_crossings=line_crossings,
                        polygon_members=polygon_members,
                    )
                else:
                    frames_skipped += 1

                for ready_evt in rule_engine.pop_ready_events(timestamp_sec):
                    self._persist_event(
                        evt=ready_evt,
                        camera_id=camera_id,
                        session_id=session_id,
                        base_timestamp=base_timestamp,
                        fps=fps,
                    )
                    events_detected += 1

                if frames_read % max(1, self.settings.progress_update_interval_frames) == 0:
                    denom = max(1, total_expected, frames_read)
                    pct = min(99.0, (frames_read * 100.0) / denom)
                    jobs_repo.update_job_progress(
                        job_id,
                        progress=pct,
                        frames_read=frames_read,
                        frames_selected=frames_selected,
                        frames_skipped=frames_skipped,
                        events_detected=events_detected,
                    )

            report = coverage_report(total_expected, float(video_row.get("duration_sec") or 0),
                                     frames_read, last_timestamp_sec, fps)
            jobs_repo.record_coverage(job_id, report)
            if report["status"] == "incomplete":
                raise RuntimeError(f"Incomplete video: decoded {frames_read}/{total_expected} frames "
                                   f"({report['coverage_percent']}% coverage).")

            # End-of-video flush of all active events & general activity tracks
            for final_evt in rule_engine.finalize_all(last_timestamp_sec):
                self._persist_event(
                    evt=final_evt,
                    camera_id=camera_id,
                    session_id=session_id,
                    base_timestamp=base_timestamp,
                    fps=fps,
                )
                events_detected += 1

            evidence.intervals = tracker.relationships.intervals
            evidence.decisions = tracker.recovery.decisions
            edge_links = tracker.edge_returns.links(tracker.recovery.identity)
            tracks_repo.finalize_ids(session_id, edge_links, evidence)
            evidence_committed = True
            jobs_repo.mark_job_completed(
                job_id,
                frames_read=frames_read,
                frames_selected=frames_selected,
                frames_skipped=frames_skipped,
                events_detected=events_detected,
            )
            if (
                (self.settings.cloudinary_delete_local_after_upload or downloaded_from_cloudinary)
                and video_row.get("cloudinary_url")
            ):
                if cap is not None:
                    cap.release()
                    cap = None
                remove_file_quietly(video_path)
                if self.settings.cloudinary_delete_local_after_upload and video_row.get("thumbnail_cloudinary_url"):
                    remove_file_quietly(resolve_stored_path(video_row.get("thumbnail_path"), self.settings))
            logger.info(
                "Video job %s completed (video=%s, session=%s): read=%d selected=%d skipped=%d events=%d",
                job_id,
                video_id,
                session_id,
                frames_read,
                frames_selected,
                frames_skipped,
                events_detected,
            )
            return PipelineRunStats(
                job_id=job_id,
                video_id=video_id,
                session_id=session_id,
                frames_read=frames_read,
                frames_selected=frames_selected,
                frames_skipped=frames_skipped,
                events_detected=events_detected,
            )

        except Exception as exc:
            logger.exception("Video job %s failed (video=%s, session=%s)", job_id, video_id, session_id)
            jobs_repo.mark_job_failed(
                job_id,
                str(exc),
                frames_read=frames_read,
                frames_selected=frames_selected,
                frames_skipped=frames_skipped,
                events_detected=events_detected,
            )
            raise
        finally:
            evidence.cleanup(evidence_committed)
            if cap is not None:
                cap.release()
            if tracker is not None:
                tracker.reset()
            try:
                sessions_repo.end_tracking_session(session_id)
            except Exception:
                logger.exception("Failed to set ended_at on tracking_session %s", session_id)

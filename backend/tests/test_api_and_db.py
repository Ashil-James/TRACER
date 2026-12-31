from __future__ import annotations

from pathlib import Path
import time
import uuid

import cv2
from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.config import get_settings
from app.database.connection import check_database_health, db_transaction, get_connection
from app.database.repositories import cameras_repo, events_repo, sessions_repo
from app.main import create_app
from app.services.events.pipeline import VideoProcessingPipeline
from app.services.storage.media_storage import resolve_stored_path
from tests.conftest import create_real_subject_mp4, create_synthetic_mp4


@pytest.fixture()
def api_client():
    app = create_app()
    with TestClient(app) as client:
        yield client


def test_postgresql_connection_and_seeded_cameras(api_client: TestClient) -> None:
    assert check_database_health() is True
    resp = api_client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["worker_running"] is True

    cams_resp = api_client.get("/api/cameras")
    assert cams_resp.status_code == 200
    cam_ids = {c["camera_id"] for c in cams_resp.json()}
    assert {"cam_main_gate", "cam_lobby_01", "cam_server_room"}.issubset(cam_ids)


def test_create_camera_without_fake_rtsp_url(api_client: TestClient) -> None:
    test_cam_id = f"cam_test_{uuid.uuid4().hex[:8]}"
    try:
        resp = api_client.post(
            "/api/cameras",
            json={
                "camera_id": test_cam_id,
                "name": "Test Archive Camera",
                "location": "Lab Test Bay",
                "rtsp_url": None,
                "zones_config": {
                    "zones": [
                        {"name": "entry_line", "type": "line", "points": [[100, 350], [900, 350]]}
                    ]
                },
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["camera_id"] == test_cam_id
        assert data["rtsp_url"] is None
    finally:
        with db_transaction() as conn:
            conn.execute("DELETE FROM cameras WHERE camera_id = %s", (test_cam_id,))


def test_upload_validation_rejects_invalid_files_and_unknown_camera(
    api_client: TestClient, tmp_path: Path
) -> None:
    valid_mp4 = create_synthetic_mp4(tmp_path / "valid.mp4", width=320, height=240, fps=10.0, frame_count=12)

    # 1. Unknown camera rejected
    with valid_mp4.open("rb") as fh:
        r_cam = api_client.post(
            "/api/videos/upload",
            data={"camera_id": "cam_does_not_exist"},
            files={"file": ("valid.mp4", fh, "video/mp4")},
        )
    assert r_cam.status_code == 404

    # 2. Disallowed extension rejected
    avi_file = tmp_path / "clip.avi"
    avi_file.write_bytes(b"RIFF0000AVI ")
    with avi_file.open("rb") as fh:
        r_ext = api_client.post(
            "/api/videos/upload",
            data={"camera_id": "cam_main_gate"},
            files={"file": ("clip.avi", fh, "video/x-msvideo")},
        )
    assert r_ext.status_code == 400

    # 3. Fake .mp4 (text file renamed to .mp4) rejected
    fake_mp4 = tmp_path / "fake.mp4"
    fake_mp4.write_text("definitely not an mp4 video", encoding="utf-8")
    with fake_mp4.open("rb") as fh:
        r_fake = api_client.post(
            "/api/videos/upload",
            data={"camera_id": "cam_main_gate"},
            files={"file": ("fake.mp4", fh, "video/mp4")},
        )
    assert r_fake.status_code == 400


def test_database_event_constraints_and_session_lifecycle() -> None:
    from datetime import datetime, timezone

    sess = sessions_repo.create_tracking_session("cam_main_gate")
    sess_id = sess["session_id"]
    assert sess["ended_at"] is None
    try:
        # Invalid event_type rejected
        with pytest.raises(ValueError):
            events_repo.insert_event(
                camera_id="cam_main_gate",
                session_id=sess_id,
                local_track_id=1,
                event_type="invalid_type",
                zone_name="entry_line",
                start_timestamp=datetime.now(timezone.utc),
                end_timestamp=datetime.now(timezone.utc),
                detected_objects=["person"],
                confidence=0.9,
                snapshot_path="storage/snapshots/test.jpg",
            )

        # Valid insert populates generated global_track_id and leaves Phase B/C columns NULL
        row = events_repo.insert_event(
            camera_id="cam_main_gate",
            session_id=sess_id,
            local_track_id=42,
            event_type="general_activity",
            zone_name="general",
            start_timestamp=datetime.now(timezone.utc),
            end_timestamp=datetime.now(timezone.utc),
            detected_objects=["person"],
            confidence=0.87,
            snapshot_path="storage/snapshots/test_placeholder.jpg",
            clip_path=None,
        )
        assert row["global_track_id"] == f"cam_main_gate:{sess_id}:42"
        assert row["vlm_caption"] is None

        with get_connection() as conn:
            raw = conn.execute(
                "SELECT vlm_caption, visual_embedding, caption_embedding FROM events WHERE event_id = %s",
                (row["event_id"],),
            ).fetchone()
            assert raw is not None
            assert raw["vlm_caption"] is None
            assert raw["visual_embedding"] is None
            assert raw["caption_embedding"] is None
    finally:
        ended = sessions_repo.end_tracking_session(sess_id)
        assert ended is not None and ended["ended_at"] is not None
        with db_transaction() as conn:
            conn.execute("DELETE FROM tracking_sessions WHERE session_id = %s::uuid", (sess_id,))


def test_end_to_end_upload_yolo_botsort_zones_media_and_postgres(
    api_client: TestClient, tmp_path: Path
) -> None:
    """
    Upload a real-person MP4 (sliding person patch from ultralytics assets across
    cam_main_gate's entry_line at y=400), process asynchronously through the background
    worker (MOG2 + YOLO11s + BoT-SORT + Supervision LineZone + RollingBuffer + FFmpeg),
    and verify PostgreSQL event rows, snapshots, clips, and HTTP media Range streaming.
    """
    mp4_path = create_real_subject_mp4(
        tmp_path / "gate_walk_test.mp4",
        width=1280,
        height=720,
        fps=10.0,
        total_frames=65,
    )

    video_id: str | None = None
    try:
        with mp4_path.open("rb") as fh:
            up_resp = api_client.post(
                "/api/videos/upload",
                data={
                    "camera_id": "cam_main_gate",
                    "title": "Pipeline A E2E Test",
                },
                files={"file": ("gate_walk_test.mp4", fh, "video/mp4")},
            )
        assert up_resp.status_code == 201, up_resp.text
        uploaded = up_resp.json()
        video_id = uploaded["video_id"]
        assert uploaded["job_id"]
        assert uploaded["status"] in ("uploaded", "queued", "processing", "completed")
        assert uploaded["width"] == 1280
        assert uploaded["height"] == 720
        assert uploaded["fps"] == pytest.approx(10.0, rel=0.05)
        assert uploaded["frame_count"] == 65

        # Poll /api/videos/{video_id}/status until worker finishes
        deadline = time.time() + 120.0
        final_status = None
        while time.time() < deadline:
            st_resp = api_client.get(f"/api/videos/{video_id}/status")
            assert st_resp.status_code == 200
            final_status = st_resp.json()
            if final_status["status"] in ("completed", "failed"):
                break
            time.sleep(0.4)

        assert final_status is not None
        assert final_status["status"] == "completed", f"Job failed: {final_status}"
        assert final_status["progress"] == 100.0
        assert final_status["frames_read"] == 65
        assert final_status["frames_selected"] >= 1
        assert final_status["events_detected"] >= 1
        assert final_status["track_counts"] == {"person": 1}
        assert api_client.get(f"/api/videos/{video_id}").json()["track_counts"] == {"person": 1}
        track_response = api_client.get(f"/api/videos/{video_id}/tracks")
        assert track_response.status_code == 200
        tracks = track_response.json()
        assert len(tracks) == 1 and tracks[0]["class_name"] == "person"
        samples = tracks[0]["samples"]
        assert len(samples) >= 2
        assert samples[0][0] == pytest.approx(tracks[0]["first_seen_sec"])
        assert samples[-1][0] == pytest.approx(tracks[0]["last_seen_sec"])
        assert all(0 <= x1 < x2 <= 1280 and 0 <= y1 < y2 <= 720 for _, x1, y1, x2, y2 in samples)
        session_id = final_status["session_id"]
        assert session_id is not None

        # Verify tracking_session ended_at was populated and is not a seed session
        assert session_id not in {
            "11111111-1111-1111-1111-111111111111",
            "22222222-2222-2222-2222-222222222222",
            "33333333-3333-3333-3333-333333333333",
        }
        sess_row = sessions_repo.get_tracking_session(session_id)
        assert sess_row is not None
        assert sess_row["ended_at"] is not None
        assert sess_row["video_id"] == video_id

        assert api_client.get(f"/api/videos/{video_id}/status").json()["coverage"]["status"] == "complete"
        from app.benchmark import export
        assert export(session_id)["boxes"]
        segments = api_client.get(f"/api/videos/{video_id}/tracklets").json()["segments"]
        assert segments[0]["preview_id"] == tracks[0]["local_track_id"]
        assert len(segments[0]["observations"]) == len(segments[0]["samples"])
        assert 2 <= len(tracks[0]["keyframes"]) <= 5
        for view in tracks[0]["keyframes"]:
            assert api_client.get(view["crop_url"]).status_code == 200
        # Verify events in PostgreSQL & API
        ev_resp = api_client.get("/api/events", params={"video_id": video_id})
        assert ev_resp.status_code == 200
        events = ev_resp.json()
        assert len(events) >= 1

        settings = get_settings()
        for evt in events:
            assert evt["camera_id"] == "cam_main_gate"
            assert evt["session_id"] == session_id
            assert evt["local_track_id"] >= 1
            assert evt["global_track_id"].startswith(f"cam_main_gate:{session_id}:")
            assert evt["event_type"] in {
                "entry",
                "exit",
                "loitering",
                "restricted_access",
                "general_activity",
            }
            assert "person" in evt["detected_objects"]
            assert evt["primary_class"] == "person"
            assert evt["local_track_id"] == tracks[0]["local_track_id"]
            assert 0.0 < evt["confidence"] <= 1.0
            assert evt["vlm_caption"] is None

            # Verify snapshot and clip exist on disk & are readable
            snap_file = resolve_stored_path(evt["snapshot_path"], settings)
            assert snap_file is not None and snap_file.exists()
            assert cv2.imread(str(snap_file)) is not None

            assert evt["clip_start_sec"] <= evt["timestamp_sec"] + .001
            assert evt["clip_end_sec"] >= evt["timestamp_sec"] - .001
            assert evt["clip_truncated"] is False
            assert evt["source_video_url"]
            assert evt["clip_path"] is not None
            clip_file = resolve_stored_path(evt["clip_path"], settings)
            assert clip_file is not None and clip_file.exists()
            cap = cv2.VideoCapture(str(clip_file))
            assert cap.isOpened()
            ok, _ = cap.read()
            cap.release()
            assert ok is True

            # Verify media HTTP routes or Cloudinary CDN URLs & HTTP Range playback
            assert evt["snapshot_url"]
            if evt["snapshot_url"].startswith(("http://", "https://")):
                snap_http = httpx.get(evt["snapshot_url"], timeout=15.0)
            else:
                snap_http = api_client.get(evt["snapshot_url"])
            assert snap_http.status_code == 200
            assert snap_http.headers["content-type"].startswith("image/jpeg")

            assert evt["clip_url"]
            if evt["clip_url"].startswith(("http://", "https://")):
                clip_http = httpx.get(evt["clip_url"], headers={"Range": "bytes=0-1023"}, timeout=15.0)
            else:
                clip_http = api_client.get(evt["clip_url"], headers={"Range": "bytes=0-1023"})
            assert clip_http.status_code == 206
            assert clip_http.headers["content-type"].split(";", 1)[0].strip().lower() == "video/mp4"
            assert clip_http.headers["content-range"].startswith("bytes 0-")

        # Verify entry crossing was detected on cam_main_gate's entry_line
        assert any(e["event_type"] == "entry" and e["zone_name"] == "entry_line" for e in events)

        # Reindexing a stored recording replaces the default query results while
        # keeping the old session available for explicit audit requests.
        retry = api_client.post(f"/api/videos/{video_id}/reprocess")
        assert retry.status_code == 202 and retry.json()["job_id"] != uploaded["job_id"]
        deadline = time.time() + 120
        while time.time() < deadline:
            updated = api_client.get(f"/api/videos/{video_id}/status").json()
            if updated["status"] in ("completed", "failed"):
                break
            time.sleep(.4)
        assert updated["status"] == "completed", updated
        assert updated["session_id"] != session_id
        assert updated["track_counts"] == {"person": 1}
        current = api_client.get("/api/events", params={"video_id": video_id}).json()
        assert {e["session_id"] for e in current} == {updated["session_id"]}
        previous = api_client.get("/api/events", params={"session_id": session_id}).json()
        assert [e["event_id"] for e in previous] == [e["event_id"] for e in events]
    finally:
        if video_id is not None:
            del_resp = api_client.delete(f"/api/videos/{video_id}")
            assert del_resp.status_code == 200


@pytest.mark.parametrize("partial", [False, True])
def test_failed_job_marks_status_failed_and_closes_session(
    api_client: TestClient, tmp_path: Path, partial
) -> None:
    """Verify job failure is recorded and tracking_session.ended_at is still set."""
    from app.database.repositories import jobs_repo, videos_repo
    from app.services.storage.media_storage import remove_file_quietly

    mp4_path = create_synthetic_mp4(tmp_path / "temp_fail.mp4", width=640, height=360, fps=10.0, frame_count=15)
    video_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    missing_path = get_settings().uploads_path / f"{video_id}_deleted_before_run.mp4"

    # Insert a video pointing to a file removed before worker runs -> pipeline fails cleanly
    videos_repo.create_video_with_job(
        video_id=video_id,
        job_id=job_id,
        camera_id="cam_main_gate",
        title="Failure Lifecycle Test",
        original_filename="temp_fail.mp4",
        stored_filename=missing_path.name,
        storage_path=f"storage/uploads/{missing_path.name}",
        mime_type="video/mp4",
        file_format="MP4",
        file_size_bytes=1234,
        fps=10.0,
        duration_sec=1.5,
        width=640,
        height=360,
        frame_count=15,
        thumbnail_path=None,
        recorded_at=None,
        initial_status="queued",
    )
    if partial:
        create_synthetic_mp4(missing_path, frame_count=5)
    remove_file_quietly(mp4_path)

    try:
        pipeline = VideoProcessingPipeline(settings=get_settings())
        with pytest.raises(RuntimeError):
            pipeline.process_job(job_id=job_id, video_id=video_id)

        job = jobs_repo.get_job_by_id(job_id)
        assert job is not None
        assert job["status"] == "failed"
        assert job["error_message"]
        if partial:
            assert job["coverage"]["status"] == "incomplete"
            assert job["coverage"]["decoded_frames"] == 5
            assert sessions_repo.get_tracking_session(job["session_id"])["ended_at"]
    finally:
        api_client.delete(f"/api/videos/{video_id}")


def test_frontend_cors_and_v1_alias_contract(api_client: TestClient) -> None:
    """Verify CORS headers for Vite dev origin and /api/v1 compatibility routes."""
    preflight = api_client.options(
        "/api/videos/upload",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"

    v1_health = api_client.get(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert v1_health.status_code == 200
    assert v1_health.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert v1_health.json()["database"] == "connected"

    v1_cams = api_client.get("/api/v1/cameras")
    assert v1_cams.status_code == 200
    assert len(v1_cams.json()) >= 3




def test_replay_merged_segments_and_item_history(api_client, tmp_path):
    from app.database.repositories import tracks_repo
    from app.services.tracking.evidence import TrackEvidence
    session = sessions_repo.create_tracking_session("cam_main_gate")["session_id"]
    try:
        evidence = TrackEvidence(tmp_path, 90)
        for key, start, label in [(4, 0, "person"), (8, 5, "person"), (9, 10, "person"),
                                  (6, 5, "backpack")]:
            tracks_repo.insert_track(session, key, label,
                [(start,1,1,10,10), (start+1,2,2,11,11)],
                [(start,.85,True,None), (start+1,.9,True,None)], [])
        evidence.decisions[8] = dict(method="appearance", target=4, similarity=.96)
        evidence.intervals.append(dict(person_segment=8, item_segment=6, relation="moving_together",
                                      start_sec=5, end_sec=6, observations=6))
        tracks_repo.finalize_ids(session, {9:4}, evidence)
        rows = tracks_repo.list_segments(session)
        assert len(rows) == 4
        assert tracks_repo.replay_segments(rows, set()) == {4:1,8:1,9:1,6:2}
        assert tracks_repo.replay_segments(rows, {8}) == {4:1,8:2,9:1,6:3}
        person, bag = tracks_repo.list_tracks(session)
        assert len(person["samples"]) == 6 and person["carried_items"] == ["backpack"]
        assert person["relationships"][0]["item_id"] == bag["local_track_id"]
    finally:
        with db_transaction() as conn:
            conn.execute("DELETE FROM tracking_sessions WHERE session_id=%s", (session,))

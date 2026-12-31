from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest

from app.core.config import Settings
from app.services.storage.cloudinary_storage import (
    CloudinaryStorageError,
    CloudinaryStorageService,
    build_default_folder_paths,
    get_clip_folder,
    get_event_snapshot_folder,
    get_video_folder,
    get_video_thumbnail_folder,
    sign_cloudinary_params,
)


def _make_settings(**overrides: Any) -> Settings:
    defaults = {
        "_env_file": None,
        "cloudinary_cloud_name": "demo_cloud",
        "cloudinary_api_key": "123456",
        "cloudinary_api_secret": "shh_secret",
        "cloudinary_enabled": True,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_cloudinary_credential_resolution_variants() -> None:
    # 1. Explicit 3-field credentials
    s1 = _make_settings()
    assert s1.is_cloudinary_configured is True
    assert s1.resolved_cloudinary_credentials == ("demo_cloud", "123456", "shh_secret")

    # 2. CLOUDINARY_URL parsing
    s2 = _make_settings(
        cloudinary_url="cloudinary://key_from_url:sec_from_url@cloud_from_url",
        cloudinary_cloud_name=None,
        cloudinary_api_key=None,
        cloudinary_api_secret=None,
    )
    assert s2.resolved_cloudinary_credentials == ("cloud_from_url", "key_from_url", "sec_from_url")

    # 3. Disabled flag overrides credentials
    s3 = _make_settings(cloudinary_enabled=False)
    assert s3.is_cloudinary_configured is False
    assert s3.resolved_cloudinary_credentials is None


def test_cloudinary_apt_folder_hierarchy() -> None:
    settings = _make_settings()
    assert get_video_folder("cam_main_gate", settings) == "tracer/uploads"
    assert get_clip_folder("restricted_access", settings) == "tracer/clips"
    assert get_event_snapshot_folder("loitering", settings) == "tracer/snapshots"
    assert get_video_thumbnail_folder(settings) == "tracer/snapshots"

    paths = build_default_folder_paths(settings=settings)
    assert paths == ["tracer", "tracer/uploads", "tracer/clips", "tracer/snapshots"]
    custom = _make_settings(cloudinary_root_folder="/custom/")
    assert build_default_folder_paths(["gate"], ["entry"], custom) == [
        "custom", "custom/uploads", "custom/clips", "custom/snapshots"
    ]
    service = CloudinaryStorageService(settings=settings)
    for mode in ("dynamic", "fixed"):
        for folder in paths[1:]:
            params = service._build_upload_params(folder=folder, public_id_name="sample",
                display_name="sample", api_key="test", api_secret="test", folder_mode=mode)
            assert params["asset_folder" if mode == "dynamic" else "folder"] == folder


def test_cloudinary_signature_matches_spec() -> None:
    sig = sign_cloudinary_params(
        {"timestamp": "1700000000", "public_id": "sample", "ignored": ""},
        "my_secret",
    )
    import hashlib

    expected = hashlib.sha1(b"public_id=sample&timestamp=1700000000my_secret").hexdigest()
    assert sig == expected


def test_cloudinary_folder_creation_and_uploads_with_mock_transport(tmp_path: Path) -> None:
    calls: List[Dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"method": request.method, "url": str(request.url), "headers": dict(request.headers)})
        path = request.url.path
        if path.endswith("/config"):
            return httpx.Response(200, json={"settings": {"folder_mode": "dynamic"}})
        if "/folders/" in path and request.method == "POST":
            folder = path.split("/folders/", 1)[1]
            return httpx.Response(200, json={"success": True, "path": folder})
        if path.endswith("/video/upload"):
            body = request.content.decode("latin1", errors="ignore")
            assert "tracer/uploads" in body or "tracer/clips" in body
            if "tracer/clips" in body:
                folder = "tracer/clips"
                pid = f"{folder}/cam_main_gate_clip_01"
            else:
                folder = "tracer/uploads"
                pid = f"{folder}/vid_123"
            return httpx.Response(
                200,
                json={
                    "public_id": pid,
                    "secure_url": f"https://res.cloudinary.com/demo_cloud/video/upload/v1/{pid}.mp4",
                    "url": f"http://res.cloudinary.com/demo_cloud/video/upload/v1/{pid}.mp4",
                    "asset_folder": folder,
                    "resource_type": "video",
                    "bytes": 128,
                    "format": "mp4",
                    "duration": 2.5,
                },
            )
        if path.endswith("/image/upload"):
            return httpx.Response(
                200,
                json={
                    "public_id": "tracer/snapshots/thumb_cam_main_gate_vid_123",
                    "secure_url": "https://res.cloudinary.com/demo_cloud/image/upload/v1/tracer/snapshots/thumb_cam_main_gate_vid_123.jpg",
                    "asset_folder": "tracer/snapshots",
                    "resource_type": "image",
                    "bytes": 64,
                    "format": "jpg",
                },
            )
        if path.endswith("/destroy"):
            return httpx.Response(200, json={"result": "ok"})
        return httpx.Response(404, json={"error": "unexpected"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = CloudinaryStorageService(settings=_make_settings(), http_client=client)

    video_file = tmp_path / "vid_123.mp4"
    video_file.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 100)
    clip_file = tmp_path / "clip_01.mp4"
    clip_file.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 80)
    thumb_file = tmp_path / "thumb.jpg"
    thumb_file.write_bytes(b"\xff\xd8\xff\xd9")

    vid_res = service.upload_video(video_file, video_id="vid_123", camera_id="cam_main_gate", title="Gate Cam")
    assert vid_res.asset_folder == "tracer/uploads"
    assert vid_res.secure_url.startswith("https://res.cloudinary.com/demo_cloud/video/upload/")

    clip_res = service.upload_event_clip(
        clip_file, event_type="entry", camera_id="cam_main_gate", session_id="sess1234"
    )
    assert clip_res.asset_folder == "tracer/clips"
    assert clip_res.public_id == "tracer/clips/cam_main_gate_clip_01"

    thumb_res = service.upload_video_thumbnail(thumb_file, video_id="vid_123", camera_id="cam_main_gate")
    assert thumb_res.asset_folder == "tracer/snapshots"

    # Folder cache prevents duplicate create_folder calls for same folder
    service.ensure_folder("tracer/uploads")
    folder_posts = [c for c in calls if c["method"] == "POST" and "/folders/tracer/uploads" in c["url"]]
    assert len(folder_posts) == 1

    assert service.delete_asset(vid_res.public_id, resource_type="video") is True
    assert service.delete_asset(thumb_res.public_id, resource_type="image") is True


def test_cloudinary_chunked_upload_and_error_handling(tmp_path: Path) -> None:
    chunk_headers: List[Dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/config"):
            return httpx.Response(200, json={"settings": {"folder_mode": "dynamic"}})
        if "/folders/" in request.url.path:
            return httpx.Response(200, json={"success": True})
        if request.url.path.endswith("/video/upload"):
            chunk_headers.append(
                {
                    "content_range": request.headers.get("content-range", ""),
                    "upload_id": request.headers.get("x-unique-upload-id", ""),
                }
            )
            if request.headers.get("content-range", "").startswith("bytes 0-"):
                return httpx.Response(200, json={"done": False})
            return httpx.Response(
                200,
                json={
                    "public_id": "tracer/uploads/big_vid",
                    "secure_url": "https://res.cloudinary.com/demo_cloud/video/upload/v1/tracer/uploads/big_vid.mp4",
                    "asset_folder": "tracer/uploads",
                    "resource_type": "video",
                    "bytes": 6 * 1024 * 1024,
                    "format": "mp4",
                },
            )
        return httpx.Response(500, text="server error")

    # 6 MiB file with 5 MiB min chunk -> 2 chunks!
    big_file = tmp_path / "big_vid.mp4"
    big_file.write_bytes(b"a" * (6 * 1024 * 1024))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = CloudinaryStorageService(
        settings=_make_settings(cloudinary_chunk_size_bytes=5 * 1024 * 1024),
        http_client=client,
    )
    res = service.upload_video(big_file, video_id="big_vid", camera_id="cam_lobby_01")
    assert len(chunk_headers) == 2
    assert chunk_headers[0]["upload_id"] == chunk_headers[1]["upload_id"]
    assert chunk_headers[0]["content_range"] == f"bytes 0-{5 * 1024 * 1024 - 1}/{6 * 1024 * 1024}"
    assert chunk_headers[1]["content_range"] == f"bytes {5 * 1024 * 1024}-{6 * 1024 * 1024 - 1}/{6 * 1024 * 1024}"
    assert res.asset_folder == "tracer/uploads"

    missing = tmp_path / "missing.mp4"
    with pytest.raises(CloudinaryStorageError):
        service.upload_video(missing, video_id="m", camera_id="cam_lobby_01")

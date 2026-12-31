from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from fastapi.testclient import TestClient

from app import main
from app.services.storage import cloudinary_storage
from app.workers.video_worker import VideoWorker


def test_shared_pool_and_shutdown(monkeypatch):
    calls = []
    connections = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            connections.append(self.client_address)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            calls.append(self.path)
            data = b'{"result":"ok"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    settings = main.get_settings().model_copy(update={
        "cloudinary_enabled": True, "cloudinary_cloud_name": "localtest",
        "cloudinary_api_key": "test", "cloudinary_api_secret": "test",
        "run_migrations_on_startup": False,
    })
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "init_pool", lambda cfg: None)
    monkeypatch.setattr(main, "close_pool", lambda: None)
    monkeypatch.setattr(main, "ensure_storage_directories", lambda cfg: None)
    monkeypatch.setattr(VideoWorker, "start", lambda self: None)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(cloudinary_storage, "_CLOUDINARY_API_BASE",
                            f"http://127.0.0.1:{server.server_port}")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            app = main.create_app()
            with TestClient(app):
                service = app.state.cloudinary
                worker_service = app.state.video_worker.pipeline.cloudinary
                assert worker_service is service
                client = service._client()
                assert not client.is_closed
                startup_calls = len(calls)
                service.ensure_default_folders()
                assert len(calls) == startup_calls == 3
                for i in range(5):
                    worker_service.ensure_folder(f"localtest/test{i}")
                assert len(calls) == 8
                assert len(connections) == 1
                print(f"{len(calls)} HTTP requests over {len(connections)} TCP connection")
            assert client.is_closed
        finally:
            server.shutdown()
            thread.join()

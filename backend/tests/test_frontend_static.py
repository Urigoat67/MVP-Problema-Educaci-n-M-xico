from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import health, mount_frontend


def _app(tmp_path) -> FastAPI:
    (tmp_path / "index.html").write_text("<h1>inicio</h1>")
    (tmp_path / "login").mkdir()
    (tmp_path / "login" / "index.html").write_text("<h1>login</h1>")
    (tmp_path / "404.html").write_text("<h1>no existe</h1>")
    application = FastAPI()
    application.get("/health")(health)
    assert mount_frontend(application, str(tmp_path))
    return application


def test_serves_static_front_and_keeps_api(tmp_path):
    client = TestClient(_app(tmp_path))
    assert "inicio" in client.get("/").text
    assert "login" in client.get("/login/").text
    assert client.get("/health").json() == {"status": "ok"}
    missing = client.get("/no-existe/")
    assert missing.status_code == 404 and "no existe" in missing.text


def test_mount_frontend_is_noop_without_build(tmp_path):
    assert mount_frontend(FastAPI(), None) is False
    assert mount_frontend(FastAPI(), str(tmp_path / "missing")) is False

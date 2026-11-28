import io
from pathlib import Path

import pytest
from PIL import Image

import app.routers.reels as reels_mod
from app.config import settings
from app.db import get_db
from app.main import app
from app.models import MediaAsset, Reel
from app.services import storage as storage_mod
from app.services.reels import store_reel_video
from app.services.storage import LocalFileStore, optimize_image
from tests.utils import auth_headers, create_school, login

MP4_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200


@pytest.fixture(autouse=True)
def media_dir(tmp_path, monkeypatch):
    target = tmp_path / "media"
    monkeypatch.setattr(settings, "media_dir", str(target))
    monkeypatch.setattr(settings, "storage_backend", "local")
    return target


@pytest.fixture
def admin(client):
    return auth_headers(login(client, "admin", "admin123"))


@pytest.fixture
def schools(client):
    token = login(client, "admin", "admin123")
    return create_school(client, token, "MEA001"), create_school(client, token, "MEB001")


@pytest.fixture
def db(client):
    gen = app.dependency_overrides[get_db]()
    session = next(gen)
    yield session
    session.close()


def _h(school, role):
    return auth_headers(school[f"{role}_token"])


def _png(size=(2000, 1000)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buf, format="PNG")
    return buf.getvalue()


def _upload(client, headers, content, mime, category="student_note", name="foto.png", **form):
    return client.post(
        "/api/v1/media/upload",
        headers=headers,
        files={"file": (name, content, mime)},
        data={"category": category, **form},
    )


class FakeS3Client:
    class exceptions:  # noqa: N801 - mirrors boto3's client.exceptions
        class ClientError(Exception):
            response: dict = {}

    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentType):  # noqa: N803
        self.objects[Key] = Body

    def upload_file(self, filename, bucket, key, ExtraArgs=None):  # noqa: N803
        self.objects[key] = Path(filename).read_bytes()

    def head_object(self, Bucket, Key):  # noqa: N803
        if Key not in self.objects:
            raise self.exceptions.ClientError()

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.objects.pop(Key, None)

    def generate_presigned_url(self, op, Params, ExpiresIn):  # noqa: N803
        return f"https://s3.test/{Params['Bucket']}/{Params['Key']}?op={op}&exp={ExpiresIn}"


@pytest.fixture
def fake_s3(monkeypatch):
    fake = FakeS3Client()
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "aula-test")
    monkeypatch.setattr(storage_mod, "create_s3_client", lambda *args: fake)
    return fake


# Happy paths ---------------------------------------------------------------
def test_image_upload_is_stored_as_webp_pointer(client, schools, db, media_dir):
    school, _ = schools
    r = _upload(client, _h(school, "alumno"), _png(), "image/png", notes_text="Tema 3")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["mime_type"] == "image/webp"
    assert body["original_filename"] == "foto.webp"
    assert body["plantel_id"] == school["plantel"]["id"]
    assert body["dispatch_url"] == f"/api/v1/media/{body['id']}/file"

    asset = db.get(MediaAsset, body["id"])
    assert asset.storage_provider == "local" and asset.bucket is None
    assert asset.object_key.startswith(f"plantel_{school['plantel']['id']}/student_note/")
    assert asset.object_key.endswith(".webp")
    stored = media_dir / asset.object_key
    assert stored.stat().st_size == asset.size_bytes

    r = client.get(body["dispatch_url"], headers=_h(school, "alumno"))
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, max-age=3600"
    with Image.open(io.BytesIO(r.content)) as img:
        assert img.format == "WEBP" and max(img.size) == 1440


def test_optimize_image_fixes_exif_rotation():
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated 90° (typical phone photo)
    Image.new("RGB", (400, 200)).save(buf, format="JPEG", exif=exif)
    data, mime, ext = optimize_image(buf.getvalue())
    with Image.open(io.BytesIO(data)) as img:
        assert img.size == (200, 400)
    assert (mime, ext) == ("image/webp", "webp")


def test_video_upload_supports_range_requests(client, schools):
    school, _ = schools
    headers = _h(school, "docente")
    r = _upload(client, headers, MP4_BYTES, "video/mp4", "content_photo", "clase.mp4")
    assert r.status_code == 201, r.text
    url = r.json()["dispatch_url"]

    full = client.get(url, headers=headers)
    assert full.status_code == 200 and full.content == MP4_BYTES
    partial = client.get(url, headers={**headers, "Range": "bytes=0-10"})
    assert partial.status_code == 206
    assert partial.content == MP4_BYTES[:11]


def test_signed_url_works_without_bearer(client, schools):
    school, _ = schools
    asset = _upload(client, _h(school, "alumno"), _png((50, 50)), "image/png").json()
    r = client.get(f"/api/v1/media/{asset['id']}/url", headers=_h(school, "alumno"))
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "local" and "signature=" in body["url"]

    assert client.get(body["url"]).status_code == 200
    assert client.get(asset["dispatch_url"]).status_code == 401
    other = _upload(client, _h(school, "alumno2"), _png((50, 50)), "image/png").json()
    signature = body["url"].split("signature=")[1]
    assert client.get(f"{other['dispatch_url']}?signature={signature}").status_code == 401


def test_external_link_uses_no_disk(client, schools, media_dir):
    school, _ = schools
    headers = _h(school, "docente")
    r = client.post(
        "/api/v1/media/external-link",
        headers=headers,
        json={"url": "https://www.youtube.com/watch?v=abc", "category": "content_photo"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["storage_provider"] == "external_url" and body["size_bytes"] == 0
    assert not media_dir.exists() or not any(media_dir.rglob("*.*"))

    r = client.get(body["dispatch_url"], headers=headers, follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "https://www.youtube.com/watch?v=abc"

    r = client.post(
        "/api/v1/media/external-link",
        headers=headers,
        json={"url": "http://inseguro.com/x", "category": "content_photo"},
    )
    assert r.status_code == 422


def test_s3_backend_switch_without_route_changes(client, schools, db, fake_s3):
    school, _ = schools
    headers = _h(school, "docente")
    r = _upload(client, headers, _png((60, 60)), "image/png", "content_photo")
    assert r.status_code == 201, r.text
    asset = db.get(MediaAsset, r.json()["id"])
    assert asset.storage_provider == "s3" and asset.bucket == "aula-test"
    assert asset.object_key in fake_s3.objects

    r = client.get(f"/api/v1/media/{asset.id}/url", headers=headers)
    assert r.status_code == 200
    assert r.json()["url"].startswith("https://s3.test/aula-test/")
    r = client.get(f"/api/v1/media/{asset.id}/file", headers=headers, follow_redirects=False)
    assert r.status_code == 307
    assert "op=get_object" in r.headers["location"]

    assert client.delete(f"/api/v1/media/{asset.id}", headers=headers).status_code == 204
    assert asset.object_key not in fake_s3.objects


def test_presign_upload(client, schools, fake_s3, monkeypatch):
    school, _ = schools
    payload = {
        "filename": "clase.mp4",
        "content_type": "video/mp4",
        "size_bytes": 1000,
        "category": "content_photo",
    }
    r = client.post("/api/v1/media/presign-upload", headers=_h(school, "docente"), json=payload)
    assert r.status_code == 201, r.text
    assert "op=put_object" in r.json()["upload_url"]

    monkeypatch.setattr(settings, "storage_backend", "local")
    r = client.post("/api/v1/media/presign-upload", headers=_h(school, "docente"), json=payload)
    assert r.status_code == 501


# Validation ----------------------------------------------------------------
def test_rejects_disallowed_types(client, schools):
    headers = _h(schools[0], "alumno")
    assert (
        _upload(
            client, headers, b"MZ\x90\x00", "application/x-msdownload", name="a.exe"
        ).status_code
        == 415
    )
    assert _upload(client, headers, b"<script>", "text/html", name="a.html").status_code == 415
    # declared video but the bytes are HTML
    assert _upload(client, headers, b"<html>" * 10, "video/mp4", name="a.mp4").status_code == 415
    assert _upload(client, headers, b"not an image", "image/png").status_code == 400


def test_rejects_files_over_limit(client, schools, monkeypatch):
    monkeypatch.setattr(settings, "media_max_doc_mb", 1)
    big_pdf = b"%PDF-1.7\n" + b"0" * (1024 * 1024 + 1)
    r = _upload(client, _h(schools[0], "alumno"), big_pdf, "application/pdf", name="t.pdf")
    assert r.status_code == 413


def test_local_store_blocks_path_traversal(tmp_path):
    store = LocalFileStore(tmp_path / "media")
    for key in ("../escape.txt", "/etc/passwd", "a/../../x"):
        with pytest.raises(ValueError):
            store.save_bytes(key, b"x", "text/plain")


# RBAC / multi-tenant -------------------------------------------------------
def test_alumno_cannot_upload_teacher_categories(client, schools):
    headers = _h(schools[0], "alumno")
    assert _upload(client, headers, _png((20, 20)), "image/png", "content_photo").status_code == 403
    assert (
        _upload(client, headers, MP4_BYTES, "video/mp4", "reel_video", "r.mp4").status_code == 403
    )
    r = _upload(client, headers, _png((20, 20)), "image/png", visibility="public")
    assert r.status_code == 403


def test_student_notes_are_isolated(client, schools):
    school, _ = schools
    note = _upload(client, _h(school, "alumno"), _png((30, 30)), "image/png", visibility="private")
    note_id = note.json()["id"]

    # classmate: no access, not listed
    assert (
        client.get(f"/api/v1/media/{note_id}/file", headers=_h(school, "alumno2")).status_code
        == 403
    )
    listed = client.get("/api/v1/media", headers=_h(school, "alumno2")).json()
    assert note_id not in {a["id"] for a in listed}
    # alumno's teacher and director: yes; a teacher without that student: no
    assert (
        client.get(f"/api/v1/media/{note_id}/url", headers=_h(school, "docente")).status_code == 200
    )
    assert (
        client.get(f"/api/v1/media/{note_id}/url", headers=_h(school, "director")).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/media/{note_id}/url", headers=_h(school, "docente2")).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/media/{note_id}", headers=_h(school, "docente")).status_code == 403
    )
    assert (
        client.delete(f"/api/v1/media/{note_id}", headers=_h(school, "alumno")).status_code == 204
    )


def test_shared_content_visible_to_plantel_only(client, schools):
    school_a, school_b = schools
    photo = _upload(client, _h(school_a, "docente"), _png((30, 30)), "image/png", "content_photo")
    photo_id = photo.json()["id"]

    listed = client.get("/api/v1/media", headers=_h(school_a, "alumno2")).json()
    assert photo_id in {a["id"] for a in listed}
    r = client.get(f"/api/v1/media/{photo_id}/file", headers=_h(school_b, "docente"))
    assert r.status_code == 403 and r.json()["detail"] == "Fuera de tu plantel."
    assert (
        client.delete(f"/api/v1/media/{photo_id}", headers=_h(school_b, "docente")).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/media/{photo_id}", headers=_h(school_b, "director")).status_code
        == 403
    )
    assert photo_id not in {
        a["id"] for a in client.get("/api/v1/media", headers=_h(school_b, "director")).json()
    }
    assert (
        client.delete(f"/api/v1/media/{photo_id}", headers=_h(school_a, "director")).status_code
        == 204
    )


def test_media_requires_token(client):
    assert client.get("/api/v1/media").status_code == 401
    assert client.get("/api/v1/media/x/file").status_code == 401


def test_admin_list_filters(client, admin, schools):
    school_a, school_b = schools
    _upload(client, _h(school_a, "alumno"), _png((10, 10)), "image/png")
    _upload(client, _h(school_b, "alumno"), _png((10, 10)), "image/png")
    assert len(client.get("/api/v1/media", headers=admin).json()) == 2
    only_b = client.get(
        f"/api/v1/media?plantel_id={school_b['plantel']['id']}", headers=admin
    ).json()
    assert [a["plantel_id"] for a in only_b] == [school_b["plantel"]["id"]]


# System / reels --------------------------------------------------------------
def test_ready_reports_db_and_storage(client, media_dir):
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ready",
        "database": "ok",
        "storage": "ok",
        "storage_provider": "local",
    }
    assert client.get("/health").json() == {"status": "ok"}


def test_reel_video_is_stored_as_media_asset(client, schools, db, tmp_path, monkeypatch):
    monkeypatch.setattr(reels_mod, "generar_reel", lambda reel_id: None)
    school, other = schools
    headers = _h(school, "docente")
    reel_id = client.post("/api/v1/reels", json={"tema": "Fracciones"}, headers=headers).json()[
        "id"
    ]

    mp4 = tmp_path / "render.mp4"
    mp4.write_bytes(MP4_BYTES)
    reel = db.get(Reel, reel_id)
    asset = store_reel_video(db, reel, mp4)
    reel.status = "ready"
    db.commit()

    assert asset.category == "reel_video" and asset.entity_id == str(reel_id)
    assert asset.plantel_id == school["plantel"]["id"]
    assert reel.file_path == asset.object_key

    r = client.get(f"/api/v1/reels/{reel_id}/video", headers=_h(school, "alumno"))
    assert r.status_code == 200 and r.content == MP4_BYTES
    listed = client.get("/api/v1/media?category=reel_video", headers=_h(school, "alumno")).json()
    assert [a["id"] for a in listed] == [asset.id]
    assert (
        client.get(f"/api/v1/media/{asset.id}/file", headers=_h(other, "alumno")).status_code == 403
    )

    Path(settings.media_dir, asset.object_key).unlink()  # ephemeral disk wiped
    assert client.get(f"/api/v1/reels/{reel_id}/video", headers=headers).status_code == 404

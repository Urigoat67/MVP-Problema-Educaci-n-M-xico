import io

import pytest
from PIL import Image

import app.routers.reels as reels_mod
from app.config import settings
from tests.utils import auth_headers, create_school, login

URL = "/api/v1/auth/register-independent"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(reels_mod, "generar_reel", lambda reel_id: None)


def _register(client, email="sofia.mendez@example.com", role="alumno", password="ClaveSegura1"):
    return client.post(URL, json={"email": email, "password": password, "role": role})


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, format="PNG")
    return buf.getvalue()


def _upload(client, headers, category="student_note", visibility="plantel"):
    return client.post(
        "/api/v1/media/upload",
        headers=headers,
        files={"file": ("nota.png", _png(), "image/png")},
        data={"category": category, "visibility": visibility},
    )


def test_register_independent_and_login_by_email(client):
    r = _register(client, email="Sofia.Mendez@Example.com")
    assert r.status_code == 201, r.text
    user = r.json()["user"]
    assert user["plantel_id"] is None
    assert user["rol"] == "alumno"
    assert user["email"] == "sofia.mendez@example.com"
    assert user["username"] == "sofia.mendez"

    token = login(client, "sofia.mendez@example.com", "ClaveSegura1")
    me = client.get("/api/v1/auth/me", headers=auth_headers(token)).json()
    assert me["id"] == user["id"]


def test_register_independent_validation(client):
    assert _register(client).status_code == 201
    r = _register(client, email="SOFIA.MENDEZ@example.com")
    assert r.status_code == 409
    assert r.json()["detail"] == "El correo ya está registrado."
    # same local part, other domain -> unique username suffix
    other = _register(client, email="sofia.mendez@otro.mx").json()["user"]
    assert other["username"] == "sofia.mendez.2"

    for role in ("admin", "director"):
        assert _register(client, email=f"{role}@x.mx", role=role).status_code == 422
    assert _register(client, email="corta@x.mx", password="123").status_code == 422
    assert _register(client, email="no-es-correo").status_code == 422


def test_independent_has_no_school_access(client):
    token = _register(client, role="docente").json()["access_token"]
    headers = auth_headers(token)
    assert client.get("/api/v1/users", headers=headers).status_code == 403
    assert client.get("/api/v1/grupos", headers=headers).status_code == 403
    assert client.get("/api/v1/planteles", headers=headers).status_code == 403
    r = client.post("/api/v1/grupos", json={"nombre": "1A", "plantel_id": 1}, headers=headers)
    assert r.status_code == 403


def test_independent_reels_are_personal(client):
    admin = login(client, "admin", "admin123")
    school = create_school(client, admin, "IND001")
    a = auth_headers(_register(client, email="a@x.mx").json()["access_token"])
    b = auth_headers(_register(client, email="b@x.mx", role="docente").json()["access_token"])

    mine = client.post("/api/v1/reels", json={"tema": "Fracciones"}, headers=a)
    assert mine.status_code == 201
    reel_id = mine.json()["id"]
    school_reel = client.post(
        "/api/v1/reels", json={"tema": "Volcanes"}, headers=auth_headers(school["alumno_token"])
    ).json()["id"]

    assert [r["id"] for r in client.get("/api/v1/reels", headers=a).json()] == [reel_id]
    assert client.get("/api/v1/reels", headers=b).json() == []
    assert client.get(f"/api/v1/reels/{reel_id}", headers=b).status_code == 404
    assert client.get(f"/api/v1/reels/{school_reel}", headers=a).status_code == 404
    school_list = client.get("/api/v1/reels", headers=auth_headers(school["alumno_token"])).json()
    assert reel_id not in {r["id"] for r in school_list}


def test_independent_media_is_private(client):
    admin = login(client, "admin", "admin123")
    school = create_school(client, admin, "IND002")
    alumno = auth_headers(_register(client, email="alu@x.mx").json()["access_token"])
    docente = auth_headers(_register(client, email="doc@x.mx", role="docente").json()["access_token"])

    note = _upload(client, alumno, visibility="plantel")
    assert note.status_code == 201, note.text
    assert note.json()["visibility"] == "private"
    assert note.json()["plantel_id"] is None
    assert _upload(client, alumno, "content_photo").status_code == 403
    photo = _upload(client, docente, "content_photo")
    assert photo.status_code == 201

    note_id, photo_id = note.json()["id"], photo.json()["id"]
    assert [m["id"] for m in client.get("/api/v1/media", headers=alumno).json()] == [note_id]
    assert client.get(f"/api/v1/media/{photo_id}/file", headers=alumno).status_code == 403
    assert client.get(f"/api/v1/media/{note_id}/file", headers=alumno).status_code == 200

    school_photo = _upload(client, auth_headers(school["docente_token"]), "content_photo")
    school_photo_id = school_photo.json()["id"]
    assert client.get(f"/api/v1/media/{school_photo_id}/file", headers=docente).status_code == 403
    director = auth_headers(school["director_token"])
    assert client.get(f"/api/v1/media/{note_id}/url", headers=director).status_code == 403
    assert client.delete(f"/api/v1/media/{note_id}", headers=alumno).status_code == 204

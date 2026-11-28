import pytest

import app.routers.reels as reels_router
import app.services.reels as reel_service
from app.config import settings
from app.db import get_db
from app.main import app
from app.models import Reel
from app.services.reels import store_reel_video
from tests.utils import auth_headers, create_school, login

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(reels_router, "generar_reel", lambda reel_id: None)
    monkeypatch.setattr(reel_service, "generar_reel", lambda reel_id: None)


@pytest.fixture
def schools(client):
    token = login(client, "admin", "admin123")
    return create_school(client, token, "CRA001"), create_school(client, token, "CRB001")


@pytest.fixture
def db(client):
    gen = app.dependency_overrides[get_db]()
    session = next(gen)
    yield session
    session.close()


def _h(school, role):
    return auth_headers(school[f"{role}_token"])


def _finish(db, tmp_path, reel_id: int) -> None:
    mp4 = tmp_path / f"r{reel_id}.mp4"
    mp4.write_bytes(MP4)
    reel = db.get(Reel, reel_id)
    reel.titulo = f"Video {reel_id}"
    store_reel_video(db, reel, mp4)
    reel.status = "ready"
    db.commit()


# Class reels -------------------------------------------------------------------
def test_teacher_sees_generated_reels_of_his_class(client, schools, db, tmp_path):
    school, other = schools
    group_id = school["grupo"]["id"]
    student_reel = client.post("/api/v1/reels", json={"tema": "Volcanes"}, headers=_h(school, "alumno"))
    assert student_reel.status_code == 201
    student_reel_id = student_reel.json()["id"]
    class_video = client.post(f"/api/v1/videos/group/{group_id}", headers=_h(school, "docente"))
    assert class_video.status_code == 200, class_video.text
    class_reel_id = db.query(Reel).filter(Reel.id != student_reel_id).one().id
    # a classmate outside the group creates a reel: must not show up
    client.post("/api/v1/reels", json={"tema": "Ajeno"}, headers=_h(school, "alumno2"))
    _finish(db, tmp_path, student_reel_id)

    r = client.get(f"/api/v1/reels/class/{group_id}", headers=_h(school, "docente"))
    assert r.status_code == 200, r.text
    items = {item["reel_id"]: item for item in r.json()}
    assert set(items) == {student_reel_id, class_reel_id}
    student = items[student_reel_id]
    assert student["source"] == "student" and student["author_name"] == "Cra001 Alumno"
    assert student["status"] == "ready" and "signature=" in student["video_url"]
    assert items[class_reel_id]["source"] == "class" and items[class_reel_id]["video_url"] is None

    played = client.get(student["video_url"])
    assert played.status_code == 200 and played.content == MP4


def test_class_reels_permissions(client, schools):
    school, other = schools
    url = f"/api/v1/reels/class/{school['grupo']['id']}"
    assert client.get(url, headers=_h(school, "director")).status_code == 200
    assert client.get(url, headers=_h(school, "docente2")).status_code == 403
    assert client.get(url, headers=_h(school, "alumno")).status_code == 403
    r = client.get(url, headers=_h(other, "docente"))
    assert r.status_code == 403 and r.json()["detail"] == "Fuera de tu plantel."
    assert client.get(url).status_code == 401
    assert client.get("/api/v1/reels/class/99999", headers=_h(school, "director")).status_code == 404


# School challenge bank -------------------------------------------------------------
NEW = {"title": "Ahorro para el paseo", "subjects": ["Matemáticas"], "prompt": "Calcula cuánto debe ahorrar el grupo por semana."}


def test_teacher_creates_school_challenge(client, schools):
    school, other = schools
    r = client.post("/api/v1/challenges", json=NEW, headers=_h(school, "docente"))
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["plantel_id"] == school["plantel"]["id"]
    assert created["slug"].startswith("ahorro-para-el-paseo-")

    def ids(headers=None):
        return {c["id"] for c in client.get("/api/v1/challenges", headers=headers).json()}

    assert created["id"] in ids(_h(school, "alumno"))
    assert created["id"] not in ids(_h(other, "docente"))
    assert created["id"] not in ids()  # anonymous: shared bank only
    slug_url = f"/api/v1/challenges/{created['slug']}"
    assert client.get(slug_url, headers=_h(other, "docente")).status_code == 404
    assert client.get(slug_url, headers=_h(school, "docente2")).status_code == 200

    proposal = {"challenge_id": created["id"], "proposal": {"idea": "x"}}
    r = client.post("/api/v1/evaluations/prompt", json=proposal, headers=_h(other, "alumno"))
    assert r.status_code == 404
    r = client.post(f"/api/v1/videos/challenge/{created['id']}", headers=_h(other, "docente"))
    assert r.status_code == 404


def test_school_challenge_rules(client, schools):
    school, _ = schools
    assert client.post("/api/v1/challenges", json=NEW, headers=_h(school, "alumno")).status_code == 403
    bad = {**NEW, "subjects": ["Astrología"]}
    assert client.post("/api/v1/challenges", json=bad, headers=_h(school, "docente")).status_code == 422
    assert client.post("/api/v1/challenges", json=NEW).status_code == 401

    created = client.post("/api/v1/challenges", json=NEW, headers=_h(school, "docente")).json()
    url = f"/api/v1/challenges/{created['id']}"
    assert client.delete(url, headers=_h(school, "docente2")).status_code == 403
    assert client.delete(url, headers=_h(school, "director")).status_code == 204
    remaining = {c["id"] for c in client.get("/api/v1/challenges", headers=_h(school, "docente")).json()}
    assert created["id"] not in remaining

    shared = client.get("/api/v1/challenges").json()
    if shared:
        r = client.delete(f"/api/v1/challenges/{shared[0]['id']}", headers=_h(school, "director"))
        assert r.status_code == 403

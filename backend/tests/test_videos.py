"""Illustrative videos of challenges, classes and lessons: generated once, reused by everyone."""

from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.db import get_db
from app.main import app
from app.models import Challenge, ContentVideo, Reel
from app.services import reels as reel_service
from app.services.storage import get_storage_backend
from tests.utils import PASSWORD, auth_headers, create_school, login


@pytest.fixture
def renders(tmp_path, monkeypatch):
    """Replace the reel core with a fast fake that stores a tiny mp4 through the real storage."""
    monkeypatch.setattr(settings, "media_dir", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "storage_backend", "local")
    calls: list[int] = []

    def fake_generate(reel_id: int) -> None:
        calls.append(reel_id)
        db = next(app.dependency_overrides[get_db]())
        reel = db.get(Reel, reel_id)
        mp4 = tmp_path / f"reel-{reel_id}.mp4"
        mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
        reel_service.store_reel_video(db, reel, mp4)
        reel.status, reel.titulo, reel.duracion = "ready", f"Video {reel_id}", 18.0
        db.commit()
        db.close()

    monkeypatch.setattr(reel_service, "generar_reel", fake_generate)
    return calls


@pytest.fixture
def school(client):
    return create_school(client, login(client, "admin", "admin123"), "VID001")


@pytest.fixture
def challenge_id(client):
    db = next(app.dependency_overrides[get_db]())
    challenge = Challenge(slug="agua", title="El reto del agua", subjects=["Matemáticas"], prompt="¿Cuánto se ahorra?")
    db.add(challenge)
    db.commit()
    cid = challenge.id
    db.close()
    return cid


def _db():
    return next(app.dependency_overrides[get_db]())


def _post(client, token, path, **params):
    return client.post(f"/api/v1/videos/{path}", params=params, headers=auth_headers(token))


def test_challenge_video_is_generated_once_and_shared(client, school, challenge_id, renders):
    student, other_student = school["alumno_token"], school["alumno2_token"]
    r = client.get(f"/api/v1/videos/challenge/{challenge_id}", headers=auth_headers(student))
    assert r.status_code == 200 and r.json()["status"] == "none"

    first = _post(client, student, f"challenge/{challenge_id}")
    assert first.status_code == 200, first.text
    assert len(renders) == 1
    # The response is computed before the background task runs; the next read sees it ready.
    ready = client.get(f"/api/v1/videos/challenge/{challenge_id}", headers=auth_headers(other_student)).json()
    assert ready["status"] == "ready" and ready["video_title"] == f"Video {renders[0]}"
    assert ready["can_regenerate"] is False

    again = _post(client, other_student, f"challenge/{challenge_id}").json()
    assert len(renders) == 1  # reused, not generated again
    assert again["status"] == "ready"

    video = client.get(ready["video_url"])  # signed URL: no Authorization header needed
    assert video.status_code == 200 and video.content.startswith(b"\x00\x00\x00\x18ftyp")
    assert _db().query(ContentVideo).count() == 1


def test_students_cannot_force_regeneration_but_teachers_can(client, school, challenge_id, renders):
    _post(client, school["alumno_token"], f"challenge/{challenge_id}")
    assert _post(client, school["alumno_token"], f"challenge/{challenge_id}", regenerate=True).status_code == 403
    r = _post(client, school["docente_token"], f"challenge/{challenge_id}", regenerate=True)
    assert r.status_code == 200 and len(renders) == 2


@pytest.mark.parametrize("breakage", ["expired", "stale", "error"])
def test_broken_video_is_generated_again_on_next_request(client, school, challenge_id, renders, breakage):
    token = school["alumno_token"]
    _post(client, token, f"challenge/{challenge_id}")
    db = _db()
    reel = db.get(Reel, db.query(ContentVideo).one().reel_id)
    if breakage == "expired":  # ephemeral disk lost the file
        get_storage_backend("local").delete(reel.media_asset.object_key)
    elif breakage == "stale":  # process restarted mid-render
        reel.status, reel.updated_at = "processing", datetime.now(timezone.utc) - timedelta(hours=1)
    else:
        reel.status, reel.error = "error", "ffmpeg falló"
    db.commit()
    db.close()

    state = client.get(f"/api/v1/videos/challenge/{challenge_id}", headers=auth_headers(token)).json()
    assert state["status"] == breakage
    assert _post(client, token, f"challenge/{challenge_id}").status_code == 200
    assert len(renders) == 2


def test_lessons_and_their_videos_follow_group_permissions(client, school, renders):
    group_id = school["grupo"]["id"]
    teacher, other_teacher = school["docente_token"], school["docente2_token"]
    lesson = {"group_id": group_id, "title": "Fracciones", "topic": "Qué son las fracciones equivalentes"}
    assert client.post("/api/v1/lessons", json=lesson, headers=auth_headers(other_teacher)).status_code == 403
    assert client.post("/api/v1/lessons", json=lesson, headers=auth_headers(school["alumno_token"])).status_code == 403
    r = client.post("/api/v1/lessons", json=lesson, headers=auth_headers(teacher))
    assert r.status_code == 201, r.text
    lesson_id = r.json()["id"]

    enrolled, outsider = school["alumno_token"], school["alumno2_token"]
    assert [x["id"] for x in client.get("/api/v1/lessons", headers=auth_headers(enrolled)).json()] == [lesson_id]
    assert client.get("/api/v1/lessons", headers=auth_headers(outsider)).json() == []

    assert _post(client, outsider, f"lesson/{lesson_id}").status_code == 403
    assert _post(client, enrolled, f"lesson/{lesson_id}").status_code == 200
    state = client.get(f"/api/v1/videos/lesson/{lesson_id}", headers=auth_headers(teacher)).json()
    assert state["status"] == "ready" and state["can_regenerate"] is True
    assert _post(client, other_teacher, f"lesson/{lesson_id}", regenerate=True).status_code == 403

    assert client.delete(f"/api/v1/lessons/{lesson_id}", headers=auth_headers(teacher)).status_code == 204
    assert client.get(f"/api/v1/videos/lesson/{lesson_id}", headers=auth_headers(enrolled)).status_code == 404


def test_class_video_needs_access_to_the_group(client, school, renders):
    group_id = school["grupo"]["id"]
    assert _post(client, school["alumno2_token"], f"group/{group_id}").status_code == 403
    assert _post(client, school["alumno_token"], f"group/{group_id}").status_code == 200
    other = create_school(client, login(client, "admin", "admin123"), "VID002")
    assert client.get(f"/api/v1/videos/group/{group_id}", headers=auth_headers(other["director_token"])).status_code == 403
    assert len(renders) == 1


def test_unknown_content_and_anonymous_requests(client, school, challenge_id):
    token = school["alumno_token"]
    assert client.get("/api/v1/videos/planet/1", headers=auth_headers(token)).status_code == 404
    assert client.get("/api/v1/videos/challenge/999", headers=auth_headers(token)).status_code == 404
    assert client.post(f"/api/v1/videos/challenge/{challenge_id}").status_code == 401


def test_independent_student_sees_challenge_videos_but_no_lessons(client, challenge_id, renders):
    r = client.post("/api/v1/auth/register-independent",
                    json={"email": "solo@example.com", "password": PASSWORD, "role": "alumno"})
    token = r.json()["access_token"]
    assert client.get("/api/v1/lessons", headers=auth_headers(token)).json() == []
    assert _post(client, token, f"challenge/{challenge_id}").status_code == 200

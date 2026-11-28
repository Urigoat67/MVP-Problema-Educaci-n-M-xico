"""Educational analytics, challenge bank, AI evaluation and results (RBAC + tenant)."""

import json
from datetime import datetime, timezone

import pandas as pd
import pytest

from app.catalog import CRITERIA
from app.db import get_db
from app.main import app
from app.models import Challenge, Usuario
from app.services import analytics, evaluation
from tests.utils import auth_headers, create_school, login


# Service -----------------------------------------------------------------------
def _row(student_id, period, month, subject="Matemáticas", delivered=True, scores=(2, 2, 3, 3)):
    u, d, s, c = scores if delivered else (None,) * 4
    return {
        "student_id": student_id, "group_id": 1, "subject": subject, "period": period,
        "recorded_at": datetime(2026, month, 1, tzinfo=timezone.utc), "delivered": delivered,
        "understanding": u, "data": d, "strategy": s, "conclusion": c,
    }


def _student(id_=1, name="Ana"):
    return Usuario(id=id_, nombre_completo=name, username=f"a{id_}", password_hash="x", rol="alumno")


@pytest.mark.parametrize(
    ("score", "expected"),
    [(None, "Sin datos"), (0, "Bajo"), (44.9, "Bajo"), (45, "Medio-bajo"), (60, "Medio"), (75, "Alto")],
)
def test_levels(score, expected):
    assert analytics.level(score) == expected


def test_prepare_normalizes_scores_and_orders_periods():
    df = analytics.prepare(pd.DataFrame([
        _row(1, "Corte 1", 10, scores=(1, 1, 3, 0)),
        _row(1, "Diagnóstico", 9),
        _row(1, "Corte 1", 10, delivered=False),
    ]))
    assert df.loc[0, "score"] == pytest.approx(50.0)
    assert df.loc[0, "understanding"] == pytest.approx(50.0)
    assert df.loc[0, "conclusion"] == pytest.approx(0.0)
    assert pd.isna(df.loc[2, "score"])
    assert dict(zip(df["period"], df["order"])) == {"Diagnóstico": 1, "Corte 1": 2}


def test_profile_flags_decline_participation_and_focus_area():
    df = analytics.prepare(pd.DataFrame([
        _row(1, "P1", 9, scores=(2, 2, 3, 2)),   # 90
        _row(1, "P2", 10, scores=(2, 1, 2, 1)),  # 60
        _row(1, "P3", 11, scores=(1, 1, 2, 0)),  # 40
        _row(1, "P3", 11, delivered=False),
        _row(1, "P3", 11, delivered=False),
        _row(2, "P3", 11),                       # another student: must not count
    ]))
    profile = analytics.student_profile(df, _student(), "6° A", for_student=False)

    assert profile["score"] == 40.0
    assert profile["level"] == "Bajo"
    assert profile["trend"] == -25.0
    assert profile["participation"] == pytest.approx(33.3)
    assert [p["score"] for p in profile["periods"]] == [90.0, 60.0, 40.0]
    assert {a["type"] for a in profile["alerts"]} == {"low_level", "decline", "participation", "subject"}
    assert profile["risk"] == "high"
    assert profile["focus_area"]["key"] == "conclusion"
    assert profile["focus_subject"] == "Matemáticas"
    assert profile["recommendations"][0] == analytics.TEACHER_STRATEGY["conclusion"]


def test_student_facing_profile_uses_tips_and_goals():
    df = analytics.prepare(pd.DataFrame([
        _row(1, "P1", 9, scores=(1, 1, 1, 1)),
        _row(1, "P2", 10, scores=(2, 2, 2, 1)),
    ]))
    profile = analytics.student_profile(df, _student(), None, for_student=True)
    assert profile["recommendations"][0] == analytics.STUDENT_TIP["conclusion"]
    assert any("Vas mejorando" in r for r in profile["recommendations"])
    assert profile["goals"] and "Conclusión" in profile["goals"][0]
    assert profile["risk"] == "none"


def test_profile_without_results():
    df = analytics.prepare(pd.DataFrame(columns=analytics.COLUMNS))
    profile = analytics.student_profile(df, _student(), None, for_student=True)
    assert profile["level"] == "Sin datos"
    assert profile["risk"] == "no_data"
    assert profile["periods"] == []


# API -----------------------------------------------------------------------------
EXAMPLE = {"understanding": "Qué pide", "data": "Los datos", "strategy": "La cuenta", "conclusion": "Mi respuesta"}
RESULT = {"challenge_title": "El reto del agua", "subject": "Matemáticas",
          "understanding": 2, "data": 1, "strategy": 2, "conclusion": 1}


@pytest.fixture
def school(client):
    return create_school(client, login(client, "admin", "admin123"), "SOL001")


@pytest.fixture
def challenges(client):
    db = next(app.dependency_overrides[get_db]())
    water = Challenge(slug="agua", title="El reto del agua", subjects=["Matemáticas"], prompt="¿Cuánto se ahorra?",
                      examples=[{"proposal": EXAMPLE, "evaluation": {
                          "scores": {"understanding": 2, "data": 2, "strategy": 3, "conclusion": 1},
                          "observations": {k: "ok" for k in EXAMPLE}, "strength": "Bien", "next_step": "Comprueba"}}])
    reading = Challenge(slug="lectura", title="Detectives", subjects=["Lengua"], reading="Había una vez…",
                        prompt="¿Qué pasó?", examples=[])
    db.add_all([water, reading])
    db.commit()
    ids = {"water": water.id, "reading": reading.id}
    db.close()
    return ids


def _record(client, token, school, student_key="alumno", **overrides):
    payload = {**RESULT, "student_id": school[student_key]["id"], "group_id": school["grupo"]["id"], **overrides}
    return client.post("/api/v1/results", json=payload, headers=auth_headers(token))


def test_student_evaluates_and_sees_progress(client, school, challenges):
    token = school["alumno_token"]
    r = client.post("/api/v1/evaluations", headers=auth_headers(token),
                    json={"challenge_id": challenges["water"], "proposal": EXAMPLE})
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "demo" and r.json()["result_id"]

    r = client.get("/api/v1/analytics/students/me", headers=auth_headers(token))
    assert r.status_code == 200, r.text
    profile = r.json()
    assert profile["score"] == 80.0
    assert profile["level"] == "Alto"
    assert profile["group"] == "5° A"
    assert profile["completed_challenges"] == [challenges["water"]]
    assert profile["suggested_challenge"]["id"] == challenges["reading"]
    assert profile["goals"]

    r = client.get("/api/v1/analytics/students/me/ranking", headers=auth_headers(token))
    assert r.json() == [{"position": 1, "name": "Sol001 Alumno", "points": 80.0, "me": True}]


def test_evaluation_without_and_with_llm(client, school, challenges, monkeypatch):
    token = school["alumno_token"]
    new = {"challenge_id": challenges["water"], "proposal": {"understanding": "Otra idea"}}
    monkeypatch.setattr(evaluation.settings, "llm_api_key", None)
    assert client.post("/api/v1/evaluations", json=new, headers=auth_headers(token)).status_code == 503

    answer = {"scores": {"understanding": 1, "data": 0, "strategy": 1, "conclusion": 0},
              "observations": {k: "obs" for k in EXAMPLE}, "strength": "a", "next_step": "b"}

    class FakeResponse:
        status_code = 200

        def __init__(self, content):
            self._content = content

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(self._content)}}]}

    monkeypatch.setattr(evaluation.settings, "llm_api_key", "key")
    monkeypatch.setattr(evaluation.httpx, "post", lambda *a, **k: FakeResponse(answer))
    r = client.post("/api/v1/evaluations", json=new, headers=auth_headers(token))
    assert r.status_code == 200 and r.json()["source"] == "ai"

    bad = {**answer, "scores": {**answer["scores"], "data": 7}}
    monkeypatch.setattr(evaluation.httpx, "post", lambda *a, **k: FakeResponse(bad))
    assert client.post("/api/v1/evaluations", json=new, headers=auth_headers(token)).status_code == 502


def test_prompt_and_hint_come_from_backend(client, school, challenges):
    token = school["alumno_token"]
    r = client.post("/api/v1/evaluations/prompt", headers=auth_headers(token), json={
        "challenge_id": challenges["reading"], "proposal": {"understanding": "x"}, "question": "¿Voy bien?"})
    assert [s["title"] for s in r.json()] == [
        "Objetivo", "Contexto del reto", "Mi propuesta", "Mi pregunta", "Respuesta esperada"]
    assert "Había una vez" in r.json()[1]["text"]
    r = client.post("/api/v1/evaluations/hint", headers=auth_headers(token), json={"proposal": {"understanding": "x"}})
    assert r.json()["hint"] == CRITERIA[1]["hint"]
    assert client.post("/api/v1/evaluations/hint", json={"proposal": {}}).status_code == 401


def test_catalog_and_challenges_are_public(client, challenges):
    r = client.get("/api/v1/catalog")
    assert [c["key"] for c in r.json()["criteria"]] == ["understanding", "data", "strategy", "conclusion"]
    assert r.json()["max_score"] == 10
    r = client.get("/api/v1/challenges", params={"subject": "Lengua"})
    assert [x["slug"] for x in r.json()] == ["lectura"]
    assert client.get("/api/v1/challenges/agua").json()["examples"][0]["proposal"] == EXAMPLE
    assert client.get("/api/v1/challenges/nada").status_code == 404


def test_group_roster_and_class_info(client, school):
    group_id = school["grupo"]["id"]
    r = client.patch(f"/api/v1/grupos/{group_id}", headers=auth_headers(school["docente_token"]),
                     json={"subject": "Matemáticas", "schedule": "08:00–08:45"})
    assert r.status_code == 200 and r.json()["subject"] == "Matemáticas"
    assert r.json()["student_count"] == 1
    r = client.get(f"/api/v1/grupos/{group_id}/alumnos", headers=auth_headers(school["docente_token"]))
    assert [a["id"] for a in r.json()] == [school["alumno"]["id"]]
    for key in ("docente2_token", "alumno_token"):
        r = client.get(f"/api/v1/grupos/{group_id}/alumnos", headers=auth_headers(school[key]))
        assert r.status_code == 403


def test_me_includes_school_name(client, school):
    r = client.get("/api/v1/auth/me", headers=auth_headers(school["alumno_token"]))
    assert r.json()["school_name"] == "Escuela SOL001"


def test_student_cannot_read_others_or_post_scores(client, school):
    token = school["alumno_token"]
    other = school["alumno2"]["id"]
    assert client.get(f"/api/v1/analytics/students/{other}", headers=auth_headers(token)).status_code == 403
    assert _record(client, token, school).status_code == 403
    assert client.get("/api/v1/analytics/school", headers=auth_headers(token)).status_code == 403
    assert client.get("/api/v1/analytics/students/me").status_code == 401


def test_incomplete_rubric_is_rejected(client, school):
    token = school["docente_token"]
    assert _record(client, token, school, conclusion=None).status_code == 422
    assert _record(client, token, school, strategy=9).status_code == 422


def test_teacher_only_sees_own_groups(client, school):
    token = school["docente_token"]
    r = _record(client, token, school)
    assert r.status_code == 201 and r.json()["source"] == "teacher"

    group_id = school["grupo"]["id"]
    dashboard = client.get(f"/api/v1/analytics/groups/{group_id}", headers=auth_headers(token)).json()
    assert dashboard["students"] == 1 and dashboard["rows"][0]["student_id"] == school["alumno"]["id"]

    other_teacher = school["docente2_token"]
    assert client.get(f"/api/v1/analytics/groups/{group_id}", headers=auth_headers(other_teacher)).status_code == 403
    student = school["alumno"]["id"]
    assert client.get(f"/api/v1/analytics/students/{student}", headers=auth_headers(other_teacher)).status_code == 403
    assert _record(client, other_teacher, school).status_code == 403
    # alumno2 is in the plantel but not in the group
    assert _record(client, token, school, student_key="alumno2").status_code == 400

    r = client.get("/api/v1/analytics/teacher", headers=auth_headers(token))
    assert [g["name"] for g in r.json()["groups"]] == ["5° A"]


def test_director_sees_whole_school_but_not_other_tenants(client, school):
    _record(client, school["docente_token"], school, understanding=0, data=0, strategy=1, conclusion=0)
    r = client.get("/api/v1/analytics/school", headers=auth_headers(school["director_token"]))
    assert r.status_code == 200, r.text
    board = r.json()
    assert board["title"] == "Escuela SOL001"
    assert board["students"] == 1
    assert board["level_distribution"]["Bajo"] == 1
    assert board["priority"][0]["student_id"] == school["alumno"]["id"]
    assert board["strategy"]

    other = create_school(client, login(client, "admin", "admin123"), "LUNA01")
    student = school["alumno"]["id"]
    for path in (f"/api/v1/analytics/students/{student}", f"/api/v1/analytics/groups/{school['grupo']['id']}"):
        assert client.get(path, headers=auth_headers(other["director_token"])).status_code == 403
    r = client.get("/api/v1/analytics/school", params={"plantel_id": school["plantel"]["id"]},
                   headers=auth_headers(other["director_token"]))
    assert r.json()["title"] == "Escuela LUNA01"  # plantel_id from a non-admin is ignored
    r = client.get("/api/v1/results", params={"student_id": student}, headers=auth_headers(other["docente_token"]))
    assert r.status_code == 403


def test_admin_needs_plantel_for_school_dashboard(client, school):
    admin = login(client, "admin", "admin123")
    assert client.get("/api/v1/analytics/school", headers=auth_headers(admin)).status_code == 404
    r = client.get("/api/v1/analytics/school", params={"plantel_id": school["plantel"]["id"]},
                   headers=auth_headers(admin))
    assert r.status_code == 200


def test_independent_accounts_get_empty_analytics_not_403(client, challenges):
    tokens = {}
    for role in ("alumno", "docente"):
        r = client.post("/api/v1/auth/register-independent",
                        json={"email": f"{role}@example.com", "password": "ClaveSegura1", "role": role})
        assert r.status_code == 201, r.text
        tokens[role] = r.json()["access_token"]
    student = auth_headers(tokens["alumno"])

    r = client.post("/api/v1/evaluations", headers=student, json={"challenge_id": challenges["water"], "proposal": EXAMPLE})
    assert r.status_code == 200 and r.json()["result_id"] is None  # no group: nothing stored
    profile = client.get("/api/v1/analytics/students/me", headers=student).json()
    assert profile["level"] == "Sin datos" and profile["group"] is None
    assert client.get("/api/v1/analytics/students/me/ranking", headers=student).json() == []
    board = client.get("/api/v1/analytics/teacher", headers=auth_headers(tokens["docente"])).json()
    assert board["students"] == 0 and board["groups"] == []

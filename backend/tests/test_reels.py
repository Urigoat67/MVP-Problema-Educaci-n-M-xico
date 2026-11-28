import pytest

import app.routers.reels as reels_mod
from app.config import settings
from tests.utils import auth_headers, create_school, login


@pytest.fixture(autouse=True)
def no_render(monkeypatch):
    monkeypatch.setattr(reels_mod, "generar_reel", lambda reel_id: None)


@pytest.fixture
def schools(client):
    admin = login(client, "admin", "admin123")
    return create_school(client, admin, "REA001"), create_school(client, admin, "REB001")


def test_crear_y_listar_reel(client, schools):
    school, _ = schools
    headers = auth_headers(school["alumno_token"])

    r = client.post(
        "/api/v1/reels",
        json={"tema": "¿Por qué flotan los barcos?", "nivel": "primaria"},
        headers=headers,
    )
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending"
    assert body["tema"] == "¿Por qué flotan los barcos?"

    r2 = client.get("/api/v1/reels", headers=headers)
    assert r2.status_code == 200
    assert any(x["id"] == body["id"] for x in r2.json())


def test_video_no_disponible(client, schools):
    headers = auth_headers(schools[0]["docente_token"])
    r = client.post(
        "/api/v1/reels", json={"tema": "La fotosíntesis", "nivel": "secundaria"}, headers=headers
    )
    reel_id = r.json()["id"]

    r2 = client.get(f"/api/v1/reels/{reel_id}/video", headers=headers)
    assert r2.status_code == 409


def test_reels_sin_token(client):
    assert client.post("/api/v1/reels", json={"tema": "Sismos"}).status_code == 401
    assert client.get("/api/v1/reels").status_code == 401
    assert client.get("/api/v1/reels/1").status_code == 401
    assert client.get("/api/v1/reels/1/video").status_code == 401


def test_reels_aislados_por_plantel(client, schools):
    school_a, school_b = schools
    r = client.post(
        "/api/v1/reels", json={"tema": "Volcanes"}, headers=auth_headers(school_a["docente_token"])
    )
    reel_id = r.json()["id"]

    # Same plantel (another role) sees it.
    r = client.get(f"/api/v1/reels/{reel_id}", headers=auth_headers(school_a["alumno_token"]))
    assert r.status_code == 200

    # Other plantel does not, by list nor by id (404: no existence leak).
    other = auth_headers(school_b["director_token"])
    assert client.get("/api/v1/reels", headers=other).json() == []
    assert client.get(f"/api/v1/reels/{reel_id}", headers=other).status_code == 404
    assert client.get(f"/api/v1/reels/{reel_id}/video", headers=other).status_code == 404

    # Admin sees everything.
    admin = auth_headers(login(client, "admin", "admin123"))
    assert any(x["id"] == reel_id for x in client.get("/api/v1/reels", headers=admin).json())


def test_modo_publico_configurable(client, schools, monkeypatch):
    monkeypatch.setattr(settings, "reels_require_auth", False)
    r = client.post("/api/v1/reels", json={"tema": "Las nubes"})
    assert r.status_code == 201
    anon_id = r.json()["id"]
    assert [x["id"] for x in client.get("/api/v1/reels").json()] == [anon_id]

    # Even in public mode, anonymous users can't read reels of a plantel.
    r = client.post(
        "/api/v1/reels", json={"tema": "Imanes"}, headers=auth_headers(schools[0]["alumno_token"])
    )
    assert client.get(f"/api/v1/reels/{r.json()['id']}").status_code == 404

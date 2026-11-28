"""RBAC + multi-tenant attack matrix (privilege escalation and IDOR)."""

import pytest

from tests.utils import PASSWORD, auth_headers, create_school, login

API = "/api/v1"


@pytest.fixture
def admin(client):
    return login(client, "admin", "admin123")


@pytest.fixture
def schools(client, admin):
    return create_school(client, admin, "PMA001"), create_school(client, admin, "PMB001")


def _h(school, role):
    return auth_headers(school[f"{role}_token"])


# Alumno ---------------------------------------------------------------------
def test_alumno_alcance_personal(client, schools):
    a, b = schools
    h = _h(a, "alumno")
    grupo_id = a["grupo"]["id"]
    forbidden = [
        ("get", f"{API}/users"),
        ("get", f"{API}/users/{a['alumno2']['id']}"),
        ("get", f"{API}/users/{a['alumno']['id']}"),  # even himself: use /auth/me
        ("post", f"{API}/users"),
        ("patch", f"{API}/users/{a['alumno']['id']}"),
        ("delete", f"{API}/users/{a['alumno2']['id']}"),
        ("get", f"{API}/planteles"),
        ("get", f"{API}/planteles/{a['plantel']['id']}"),
        ("post", f"{API}/grupos"),
        ("patch", f"{API}/grupos/{grupo_id}"),
        ("post", f"{API}/grupos/{grupo_id}/alumnos/{a['alumno2']['id']}"),
        ("delete", f"{API}/grupos/{grupo_id}/alumnos/{a['alumno']['id']}"),
        ("get", f"{API}/users/excel-template"),
        ("get", f"{API}/users/export-excel"),
        ("post", f"{API}/users/reset-passwords-excel"),
        ("post", f"{API}/users/import-excel"),
    ]
    for method, url in forbidden:
        kwargs = {"json": {}} if method in ("post", "patch") else {}
        r = getattr(client, method)(url, headers=h, **kwargs)
        assert r.status_code == 403, (method, url, r.status_code)

    assert client.get(f"{API}/auth/me", headers=h).json()["id"] == a["alumno"]["id"]
    # Own groups, read only.
    assert [g["id"] for g in client.get(f"{API}/grupos", headers=h).json()] == [grupo_id]
    assert client.get(f"{API}/grupos/{grupo_id}", headers=h).status_code == 200
    # Not enrolled / other plantel.
    assert client.get(f"{API}/grupos", headers=_h(a, "alumno2")).json() == []
    assert client.get(f"{API}/grupos/{grupo_id}", headers=_h(a, "alumno2")).status_code == 403
    assert client.get(f"{API}/grupos/{b['grupo']['id']}", headers=h).status_code == 403


# Docente --------------------------------------------------------------------
def test_docente_solo_ve_sus_grupos_y_alumnos(client, schools):
    a, b = schools
    h = _h(a, "docente")
    assert [g["id"] for g in client.get(f"{API}/grupos", headers=h).json()] == [a["grupo"]["id"]]
    assert client.get(f"{API}/grupos", headers=_h(a, "docente2")).json() == []
    assert (
        client.get(f"{API}/grupos/{a['grupo']['id']}", headers=_h(a, "docente2")).status_code == 403
    )
    assert client.get(f"{API}/grupos/{b['grupo']['id']}", headers=h).status_code == 403

    users = client.get(f"{API}/users", headers=h).json()
    assert {u["username"] for u in users} == {"pma001.docente", "pma001.alumno"}
    for target in ("director", "docente2", "alumno2"):
        r = client.get(f"{API}/users/{a[target]['id']}", headers=h)
        assert r.status_code == 403, target
    assert client.get(f"{API}/users/{b['alumno']['id']}", headers=h).status_code == 403
    assert client.get(f"{API}/users/{a['alumno']['id']}", headers=h).status_code == 200
    assert client.get(f"{API}/users/{a['docente']['id']}", headers=h).status_code == 200
    assert client.get(f"{API}/planteles", headers=h).status_code == 403


def test_docente_no_modifica_grupos_ajenos(client, schools):
    a, b = schools
    h2 = _h(a, "docente2")
    grupo_id = a["grupo"]["id"]
    assert (
        client.patch(f"{API}/grupos/{grupo_id}", json={"nombre": "Mío"}, headers=h2).status_code
        == 403
    )
    r = client.post(f"{API}/grupos/{grupo_id}/alumnos/{a['alumno2']['id']}", headers=h2)
    assert r.status_code == 403
    r = client.delete(f"{API}/grupos/{grupo_id}/alumnos/{a['alumno']['id']}", headers=h2)
    assert r.status_code == 403

    # Titular can rename, but never reassign nor deactivate.
    h = _h(a, "docente")
    assert (
        client.patch(f"{API}/grupos/{grupo_id}", json={"nombre": "5° A+"}, headers=h).status_code
        == 200
    )
    r = client.patch(
        f"{API}/grupos/{grupo_id}", json={"docente_id": a["docente2"]["id"]}, headers=h
    )
    assert r.status_code == 403
    assert (
        client.patch(f"{API}/grupos/{grupo_id}", json={"activo": False}, headers=h).status_code
        == 403
    )

    # Creates groups only for himself, in his plantel.
    r = client.post(
        f"{API}/grupos",
        json={
            "nombre": "Club",
            "plantel_id": b["plantel"]["id"],
            "docente_id": a["docente2"]["id"],
        },
        headers=h,
    )
    assert r.status_code == 403
    r = client.post(
        f"{API}/grupos", json={"nombre": "Club", "plantel_id": b["plantel"]["id"]}, headers=h
    )
    assert r.status_code == 201
    assert r.json()["docente_id"] == a["docente"]["id"]
    assert r.json()["plantel_id"] == a["plantel"]["id"]


def test_docente_no_inscribe_alumno_de_otro_plantel(client, schools):
    a, b = schools
    h = _h(a, "docente")
    url = f"{API}/grupos/{a['grupo']['id']}/alumnos"
    assert client.post(f"{url}/{b['alumno']['id']}", headers=h).status_code == 400
    assert client.post(f"{url}/{a['docente2']['id']}", headers=h).status_code == 400  # not alumno
    assert client.post(f"{url}/99999", headers=h).status_code == 400
    assert client.post(f"{url}/{a['alumno2']['id']}", headers=h).status_code == 201
    assert client.post(f"{url}/{a['alumno2']['id']}", headers=h).status_code == 409
    # Now the docente can see alumno2.
    assert client.get(f"{API}/users/{a['alumno2']['id']}", headers=h).status_code == 200


# Director -------------------------------------------------------------------
def test_director_no_escala_privilegios(client, admin, schools):
    a, b = schools
    h = _h(a, "director")
    for rol in ("director", "admin"):
        r = client.post(
            f"{API}/users",
            json={
                "nombre_completo": "X",
                "username": f"nuevo.{rol}",
                "password": PASSWORD,
                "rol": rol,
            },
            headers=h,
        )
        assert r.status_code == 403, rol

    # Can't touch admin or directors (incl. himself) nor promote anyone.
    admin_id = 1
    other_director = b["director"]["id"]
    for target in (admin_id, a["director"]["id"], other_director):
        assert (
            client.patch(
                f"{API}/users/{target}", json={"password": "hackeado123"}, headers=h
            ).status_code
            == 403
        )
        assert client.delete(f"{API}/users/{target}", headers=h).status_code == 403
    r = client.patch(f"{API}/users/{a['docente']['id']}", json={"rol": "director"}, headers=h)
    assert r.status_code == 403
    assert login(client, "admin", "admin123")

    # Same director, another school's docente: out of tenant.
    r = client.patch(f"{API}/users/{b['docente']['id']}", json={"activo": False}, headers=h)
    assert r.status_code == 403

    # Allowed: manage docente/alumno of his own plantel.
    r = client.patch(
        f"{API}/users/{a['alumno']['id']}", json={"password": "temporal123"}, headers=h
    )
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True
    r = client.post(
        f"{API}/users",
        json={
            "nombre_completo": "Nueva Profe",
            "username": "nueva.profe",
            "password": PASSWORD,
            "rol": "docente",
            "plantel_id": b["plantel"]["id"],
        },
        headers=h,
    )
    assert r.status_code == 201
    assert r.json()["plantel_id"] == a["plantel"]["id"]


def test_director_no_lee_otra_escuela(client, schools):
    a, b = schools
    h = _h(a, "director")
    users = client.get(f"{API}/users", params={"plantel_id": b["plantel"]["id"]}, headers=h).json()
    assert {u["plantel_id"] for u in users} == {a["plantel"]["id"]}
    for key in ("director", "docente", "alumno"):
        assert client.get(f"{API}/users/{b[key]['id']}", headers=h).status_code == 403
    assert client.get(f"{API}/users/1", headers=h).status_code == 403  # admin
    assert client.get(f"{API}/planteles/{b['plantel']['id']}", headers=h).status_code == 403
    assert [p["id"] for p in client.get(f"{API}/planteles", headers=h).json()] == [
        a["plantel"]["id"]
    ]
    assert (
        client.patch(
            f"{API}/planteles/{b['plantel']['id']}", json={"nombre": "X"}, headers=h
        ).status_code
        == 403
    )
    gids = {g["id"] for g in client.get(f"{API}/grupos", headers=h).json()}
    assert gids == {a["grupo"]["id"]}
    assert client.get(f"{API}/grupos/{b['grupo']['id']}", headers=h).status_code == 403
    assert (
        client.patch(
            f"{API}/grupos/{b['grupo']['id']}", json={"nombre": "X"}, headers=h
        ).status_code
        == 403
    )


def test_director_vinculaciones_cross_tenant(client, schools):
    a, b = schools
    h = _h(a, "director")
    grupo_id = a["grupo"]["id"]
    # S3: create with a docente of another plantel.
    r = client.post(
        f"{API}/grupos",
        json={"nombre": "X", "plantel_id": 0, "docente_id": b["docente"]["id"]},
        headers=h,
    )
    assert r.status_code == 400
    # S2: PATCH docente_id to foreign docente, to an alumno, or to a missing id.
    for bad in (b["docente"]["id"], a["alumno"]["id"], 99999):
        r = client.patch(f"{API}/grupos/{grupo_id}", json={"docente_id": bad}, headers=h)
        assert r.status_code == 400, bad
    # S4: enroll a foreign alumno.
    assert (
        client.post(f"{API}/grupos/{grupo_id}/alumnos/{b['alumno']['id']}", headers=h).status_code
        == 400
    )
    # Valid reassignment inside the plantel.
    r = client.patch(
        f"{API}/grupos/{grupo_id}", json={"docente_id": a["docente2"]["id"]}, headers=h
    )
    assert r.status_code == 200
    assert r.json()["docente_id"] == a["docente2"]["id"]


def test_director_edita_su_plantel(client, schools):
    a, b = schools
    h = _h(a, "director")
    pid = a["plantel"]["id"]
    r = client.patch(f"{API}/planteles/{pid}", json={"nombre": "Nuevo nombre"}, headers=h)
    assert r.status_code == 200
    assert (
        client.patch(f"{API}/planteles/{pid}", json={"activo": False}, headers=h).status_code == 403
    )
    r = client.patch(f"{API}/planteles/{pid}", json={"clave": "PMB001"}, headers=h)
    assert r.status_code == 409
    assert (
        client.post(f"{API}/planteles", json={"nombre": "X", "clave": "X1"}, headers=h).status_code
        == 403
    )


# Admin / data integrity -----------------------------------------------------
def test_admin_validaciones_de_alta(client, admin, schools):
    a, _ = schools
    h = auth_headers(admin)
    base = {"nombre_completo": "Sin Plantel", "password": PASSWORD, "rol": "docente"}
    r = client.post(f"{API}/users", json={**base, "username": "sin.plantel"}, headers=h)
    assert r.status_code == 422
    r = client.post(
        f"{API}/users", json={**base, "username": "x.y", "plantel_id": 99999}, headers=h
    )
    assert r.status_code == 404
    r = client.post(
        f"{API}/users",
        json={**base, "username": "x.z", "plantel_id": a["plantel"]["id"], "email": "a@b.mx"},
        headers=h,
    )
    assert r.status_code == 201
    r = client.post(
        f"{API}/users",
        json={**base, "username": "x.w", "plantel_id": a["plantel"]["id"], "email": "A@B.mx"},
        headers=h,
    )
    assert r.status_code == 409
    # Nobody deactivates or demotes himself.
    assert client.delete(f"{API}/users/1", headers=h).status_code == 403
    assert client.patch(f"{API}/users/1", json={"rol": "docente"}, headers=h).status_code == 403


def test_usuario_desactivado_pierde_acceso(client, schools):
    a, _ = schools
    assert (
        client.delete(f"{API}/users/{a['alumno']['id']}", headers=_h(a, "director")).status_code
        == 204
    )
    assert client.get(f"{API}/auth/me", headers=_h(a, "alumno")).status_code == 403
    r = client.post(f"{API}/auth/login", data={"username": "pma001.alumno", "password": PASSWORD})
    assert r.status_code == 403
    # Deactivated alumno can't be enrolled anywhere.
    r = client.post(
        f"{API}/grupos/{a['grupo']['id']}/alumnos/{a['alumno']['id']}", headers=_h(a, "director")
    )
    assert r.status_code in (400, 409)


def test_sin_token(client):
    for url in ("/users", "/grupos", "/planteles", "/users/export-excel", "/auth/me"):
        assert client.get(f"{API}{url}").status_code == 401, url

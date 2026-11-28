from tests.utils import PASSWORD, auth_headers, login

SCHOOL = {
    "school_name": "Primaria Benito Juárez",
    "school_code": "15epr0001x",
    "full_name": "María Pérez",
    "username": "Maria.Perez",
    "email": "Maria@Escuela.MX",
    "password": PASSWORD,
}


def _register_school(client, **overrides):
    return client.post("/api/v1/auth/register-school", json={**SCHOOL, **overrides})


def _register(client, **fields):
    data = {
        "full_name": "Ana Torres",
        "username": "ana.torres",
        "password": PASSWORD,
        "role": "alumno",
        "school_code": "15EPR0001X",
        **fields,
    }
    return client.post("/api/v1/auth/register", json=data)


def _admin_planteles(client):
    token = login(client, "admin", "admin123")
    return client.get("/api/v1/planteles", headers=auth_headers(token)).json()


def test_registro_escuela_atomico(client):
    r = _register_school(client)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["plantel"]["clave"] == "15EPR0001X"
    assert body["plantel"]["join_code"].startswith("ESC-")
    assert body["plantel"]["allow_self_registration"] is True
    assert body["user"]["rol"] == "director"
    assert body["user"]["username"] == "maria.perez"
    assert body["user"]["email"] == "maria@escuela.mx"
    assert body["user"]["plantel_id"] == body["plantel"]["id"]
    assert "password_hash" not in body["user"]

    # The returned token works straight away on its own plantel.
    headers = auth_headers(body["access_token"])
    assert client.get("/api/v1/auth/me", headers=headers).json()["rol"] == "director"
    r = client.get(f"/api/v1/planteles/{body['plantel']['id']}", headers=headers)
    assert r.status_code == 200


def test_registro_escuela_clave_duplicada(client):
    assert _register_school(client).status_code == 201
    r = _register_school(client, username="otro.director", email="otro@escuela.mx")
    assert r.status_code == 409
    assert "clave" in r.json()["detail"]
    assert len(_admin_planteles(client)) == 1


def test_registro_escuela_sin_efectos_si_usuario_duplicado(client):
    r = _register_school(client, school_code="NUEVA01", username="admin")
    assert r.status_code == 409
    assert _admin_planteles(client) == []


def test_registro_escuela_no_colisiona_con_join_code(client):
    join_code = _register_school(client).json()["plantel"]["join_code"]
    r = _register_school(client, school_code=join_code, username="otro.dir", email="o@escuela.mx")
    assert r.status_code == 409


def test_registro_docente_y_alumno_con_codigo(client):
    school = _register_school(client).json()
    director = auth_headers(school["access_token"])
    r = client.post("/api/v1/grupos", json={"nombre": "3° B", "plantel_id": 999}, headers=director)
    assert r.status_code == 201
    grupo = r.json()
    assert grupo["plantel_id"] == school["plantel"]["id"]  # plantel_id forced to own

    # Docente by join_code (lower-case accepted).
    r = _register(
        client,
        username="profe.luis",
        role="docente",
        email="luis@escuela.mx",
        school_code=school["plantel"]["join_code"].lower(),
    )
    assert r.status_code == 201, r.text
    assert r.json()["user"]["rol"] == "docente"
    assert r.json()["user"]["plantel_id"] == school["plantel"]["id"]

    # Alumno by clave + group name -> enrolled.
    r = _register(client, group_name="3° b")
    assert r.status_code == 201, r.text
    alumno = r.json()
    assert (
        client.get("/api/v1/auth/me", headers=auth_headers(alumno["access_token"])).status_code
        == 200
    )
    r = client.get("/api/v1/grupos", headers=auth_headers(alumno["access_token"]))
    assert [g["id"] for g in r.json()] == [grupo["id"]]


def test_registro_rechaza_roles_privilegiados(client):
    _register_school(client)
    for role in ("admin", "director"):
        r = _register(client, role=role, username=f"hacker.{role}")
        assert r.status_code == 403, role
    assert _register(client, role="superuser").status_code == 422


def test_registro_validaciones(client):
    school = _register_school(client).json()
    assert _register(client, school_code="NOEXISTE").status_code == 404
    assert _register(client, role="docente", username="profe.x").status_code == 422  # no email
    r = _register(client, role="docente", email="p@e.mx", username="profe.y", group_id=1)
    assert r.status_code == 403
    assert _register(client, group_name="No existe").status_code == 404
    assert _register(client, username="maria.perez").status_code == 409
    assert _register(client, email="MARIA@escuela.mx").status_code == 409

    # Director turns off open registration.
    r = client.patch(
        f"/api/v1/planteles/{school['plantel']['id']}",
        json={"allow_self_registration": False},
        headers=auth_headers(school["access_token"]),
    )
    assert r.status_code == 200
    assert _register(client).status_code == 403


def test_registro_plantel_inactivo(client):
    school = _register_school(client).json()
    pid = school["plantel"]["id"]
    # A director cannot (de)activate his plantel; admin can.
    r = client.patch(
        f"/api/v1/planteles/{pid}",
        json={"activo": False},
        headers=auth_headers(school["access_token"]),
    )
    assert r.status_code == 403
    admin = auth_headers(login(client, "admin", "admin123"))
    r = client.patch(f"/api/v1/planteles/{pid}", json={"activo": False}, headers=admin)
    assert r.status_code == 200
    assert _register(client).status_code == 403


def test_login_con_username_o_email(client):
    _register_school(client)
    assert login(client, "maria.perez", PASSWORD)
    assert login(client, "  MARIA.PEREZ ", PASSWORD)
    assert login(client, "maria@escuela.mx", PASSWORD)
    assert login(client, "Maria@Escuela.MX", PASSWORD)
    r = client.post(
        "/api/v1/auth/login", data={"username": "maria@escuela.mx", "password": "mala1234"}
    )
    assert r.status_code == 401


def test_cambio_de_password(client):
    token = _register_school(client).json()["access_token"]
    headers = auth_headers(token)
    url = "/api/v1/auth/change-password"

    assert (
        client.post(url, json={"current_password": "x", "new_password": "nuevaClave9"}).status_code
        == 401
    )
    r = client.post(
        url, json={"current_password": "incorrecta", "new_password": "nuevaClave9"}, headers=headers
    )
    assert r.status_code == 400
    r = client.post(
        url, json={"current_password": PASSWORD, "new_password": "corta"}, headers=headers
    )
    assert r.status_code == 422
    r = client.post(
        url, json={"current_password": PASSWORD, "new_password": "nuevaClave9"}, headers=headers
    )
    assert r.status_code == 200
    assert login(client, "maria.perez", "nuevaClave9")
    r = client.post("/api/v1/auth/login", data={"username": "maria.perez", "password": PASSWORD})
    assert r.status_code == 401

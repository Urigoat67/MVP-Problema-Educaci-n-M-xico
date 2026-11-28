from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.services.excel_users import XLSX_MEDIA_TYPE
from tests.utils import (
    PASSWORD,
    auth_headers,
    create_school,
    login,
    make_xlsx,
    read_sheet,
)

IMPORT_URL = "/api/v1/users/import-excel"


@pytest.fixture
def admin(client):
    return login(client, "admin", "admin123")


@pytest.fixture
def schools(client, admin):
    return create_school(client, admin, "XLA001"), create_school(client, admin, "XLB001")


def _upload(client, token, content, filename="usuarios.xlsx", **params):
    return client.post(
        IMPORT_URL,
        params=params,
        files={"file": (filename, content, XLSX_MEDIA_TYPE)},
        headers=auth_headers(token),
    )


def test_plantilla(client, schools):
    school, _ = schools
    url = "/api/v1/users/excel-template"
    assert client.get(url).status_code == 401
    for role in ("alumno", "docente"):
        assert client.get(url, headers=auth_headers(school[f"{role}_token"])).status_code == 403

    r = client.get(url, headers=auth_headers(school["director_token"]))
    assert r.status_code == 200
    assert r.headers["content-type"] == XLSX_MEDIA_TYPE
    assert "plantilla_usuarios_aula.xlsx" in r.headers["content-disposition"]
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Usuarios", "Instrucciones"]
    header = [c.value for c in wb["Usuarios"][1]]
    assert header == ["nombre_completo", "rol", "grupo", "grado", "email"]
    assert wb["Usuarios"]["A1"].font.bold
    assert {row[1] for row in wb["Usuarios"].iter_rows(min_row=2, values_only=True)} == {
        "docente",
        "alumno",
    }


def test_importacion_masiva_crea_usuarios_grupos_y_credenciales(client, schools):
    school, _ = schools
    director = auth_headers(school["director_token"])
    content = make_xlsx(
        [
            ["Laura Gómez Ruiz", "Docente", "6° B", 6, "Laura.Gomez@Escuela.mx"],
            ["Sofía Méndez López", "alumno", "6° b", 6, None],
            ["Sofía Méndez Ortiz", "alumno", "6° B", None, ""],
            [None, None, None, None, None],  # empty row: ignored
            ["Pedro Infante", "docente", "5° A", None, None],  # group already has a titular
            ["Intruso", "admin", None, None, None],
            ["Otro Intruso", "director", None, None, None],
            ["", "alumno", "6° B", None, None],
            ["Duplicado Email", "alumno", None, None, "laura.gomez@escuela.mx"],
            ["Email Malo", "alumno", None, None, "no-es-email"],
            ["+SUMA(1;1)", "alumno", None, None, None],
        ]
    )
    r = _upload(client, school["director_token"], content)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == XLSX_MEDIA_TYPE
    assert "credenciales_generadas_XLA001.xlsx" in r.headers["content-disposition"]
    assert r.headers["x-import-created"] == "5"
    assert r.headers["x-import-errors"] == "5"

    rows = read_sheet(r.content, "Credenciales")
    assert len(rows) == 10
    by_name = {row["nombre_completo"]: row for row in rows}
    assert by_name["Sofía Méndez López"]["username"] == "sofia.mendez"
    assert by_name["Sofía Méndez Ortiz"]["username"] == "sofia.mendez.2"
    assert by_name["Laura Gómez Ruiz"]["email"] == "laura.gomez@escuela.mx"
    assert "titular" in by_name["Laura Gómez Ruiz"]["detalle"]
    assert "ya tiene titular" in by_name["Pedro Infante"]["detalle"]
    for bad in ("Intruso", "Otro Intruso", "Duplicado Email", "Email Malo"):
        assert by_name[bad]["estado"] == "ERROR"
        assert by_name[bad]["password_temporal"] in (None, "")
    assert "Rol no permitido" in by_name["Intruso"]["detalle"]
    assert any(r_["estado"] == "ERROR" and "obligatorio" in r_["detalle"] for r_ in rows)
    # Formula injection is neutralized into plain text.
    assert "'+SUMA(1;1)" in by_name

    summary = {k: v for k, v in load_workbook(BytesIO(r.content))["Resumen"].values}
    assert summary["Total procesados"] == 10
    assert summary["Errores"] == 5
    assert summary["Clave del plantel"] == "XLA001"
    assert "solo se muestran en esta descarga" in summary["ADVERTENCIA DE SEGURIDAD"]

    created = [row for row in rows if row["estado"] == "CREADO"]
    for row in created:
        password = row["password_temporal"]
        assert len(password.replace("-", "")) >= 10
        assert not set(password) & set("0O1lI")
        token = login(client, row["username"], password)
        me = client.get("/api/v1/auth/me", headers=auth_headers(token)).json()
        assert me["must_change_password"] is True
        assert me["plantel_id"] == school["plantel"]["id"]

    # Group created once (case-insensitive), docente titular, alumnos enrolled.
    grupos = client.get("/api/v1/grupos", headers=director).json()
    nuevo = [g for g in grupos if g["nombre"].lower() == "6° b"]
    assert len(nuevo) == 1
    assert nuevo[0]["grado"] == "6"
    laura = login(client, "laura.gomez", by_name["Laura Gómez Ruiz"]["password_temporal"])
    me = client.get("/api/v1/auth/me", headers=auth_headers(laura)).json()
    assert nuevo[0]["docente_id"] == me["id"]
    alumnos = client.get("/api/v1/users", headers=auth_headers(laura)).json()
    assert {u["username"] for u in alumnos} == {"laura.gomez", "sofia.mendez", "sofia.mendez.2"}

    # Original titular of 5° A was kept.
    grupo_5a = client.get(f"/api/v1/grupos/{school['grupo']['id']}", headers=director).json()
    assert grupo_5a["docente_id"] == school["docente"]["id"]

    # Imported user changes the temporary password.
    sofia = by_name["Sofía Méndez López"]
    token = login(client, "sofia.mendez", sofia["password_temporal"])
    r = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": sofia["password_temporal"], "new_password": "MiClave2026"},
        headers=auth_headers(token),
    )
    assert r.status_code == 200
    me = client.get("/api/v1/auth/me", headers=auth_headers(token)).json()
    assert me["must_change_password"] is False


def test_director_no_puede_importar_en_otro_plantel(client, admin, schools):
    school_a, school_b = schools
    content = make_xlsx([["Colado Ajeno", "alumno", None, None, None]])
    r = _upload(client, school_a["director_token"], content, plantel_id=school_b["plantel"]["id"])
    assert r.status_code == 200
    row = read_sheet(r.content, "Credenciales")[0]
    token = login(client, row["username"], row["password_temporal"])
    me = client.get("/api/v1/auth/me", headers=auth_headers(token)).json()
    assert me["plantel_id"] == school_a["plantel"]["id"]

    # Admin chooses the plantel explicitly (required).
    assert _upload(client, admin, content).status_code == 400
    r = _upload(client, admin, content, plantel_id=school_b["plantel"]["id"])
    assert r.status_code == 200
    assert "XLB001" in r.headers["content-disposition"]


def test_importacion_rechaza_archivos_invalidos(client, schools):
    school, _ = schools
    token = school["director_token"]
    for role in ("alumno", "docente"):
        content = make_xlsx([["X", "alumno", None, None, None]])
        assert _upload(client, school[f"{role}_token"], content).status_code == 403
    assert _upload(client, token, b"a,b", filename="usuarios.csv").status_code == 400
    assert _upload(client, token, b"no soy un zip").status_code == 400
    r = _upload(client, token, make_xlsx([["X"]], headers=["nombre"]))
    assert r.status_code == 400
    assert "Faltan columnas" in r.json()["detail"]
    big = b"0" * (5 * 1024 * 1024 + 1)
    assert _upload(client, token, big).status_code == 413


def test_exportar_padron(client, admin, schools):
    school_a, school_b = schools
    url = "/api/v1/users/export-excel"
    assert client.get(url, headers=auth_headers(school_a["docente_token"])).status_code == 403

    r = client.get(
        url,
        params={"plantel_id": school_b["plantel"]["id"]},
        headers=auth_headers(school_a["director_token"]),
    )
    assert r.status_code == 200
    assert "padron_usuarios_XLA001.xlsx" in r.headers["content-disposition"]
    rows = read_sheet(r.content, "Padrón")
    assert set(rows[0]) == {
        "nombre_completo",
        "username",
        "email",
        "rol",
        "grupos",
        "activo",
        "must_change_password",
    }
    usernames = {row["username"] for row in rows}
    assert usernames == {
        f"xla001.{k}" for k in ("director", "docente", "docente2", "alumno", "alumno2")
    }
    by_user = {row["username"]: row for row in rows}
    assert by_user["xla001.alumno"]["grupos"] == "5° A"
    assert by_user["xla001.docente"]["grupos"] == "5° A"
    flat = str([list(row.values()) for row in rows])
    assert "$2b$" not in flat and PASSWORD not in flat

    r = client.get(url, headers=auth_headers(admin))
    assert len(read_sheet(r.content, "Padrón")) == 11  # 2 schools x 5 + admin


def test_reset_masivo_de_passwords(client, admin, schools):
    school_a, school_b = schools
    url = "/api/v1/users/reset-passwords-excel"
    director = auth_headers(school_a["director_token"])

    r = client.post(
        url,
        json={"user_ids": [school_a["alumno2"]["id"]], "grupo_id": school_a["grupo"]["id"]},
        headers=director,
    )
    assert r.status_code == 200, r.text
    assert "credenciales_restablecidas_XLA001.xlsx" in r.headers["content-disposition"]
    rows = read_sheet(r.content, "Credenciales")
    assert {row["username"] for row in rows} == {"xla001.alumno", "xla001.alumno2"}
    for row in rows:
        assert row["estado"] == "RESTABLECIDO"
        token = login(client, row["username"], row["password_temporal"])
        me = client.get("/api/v1/auth/me", headers=auth_headers(token)).json()
        assert me["must_change_password"] is True
        old = client.post(
            "/api/v1/auth/login", data={"username": row["username"], "password": PASSWORD}
        )
        assert old.status_code == 401

    def attempt(user_ids=(), grupo_id=None, headers=director):
        return client.post(
            url, json={"user_ids": list(user_ids), "grupo_id": grupo_id}, headers=headers
        )

    # Director: never admin, directors or other planteles (all-or-nothing).
    assert attempt([1]).status_code == 403  # admin
    assert attempt([school_a["director"]["id"]]).status_code == 403
    assert attempt([school_a["docente"]["id"], school_b["alumno"]["id"]]).status_code == 403
    assert attempt(grupo_id=school_b["grupo"]["id"]).status_code == 403
    assert attempt([99999]).status_code == 404
    assert attempt().status_code == 422
    # Nothing changed for the rejected docente.
    assert login(client, "xla001.docente", PASSWORD)
    # Docente / alumno can't use it.
    docente = auth_headers(school_a["docente_token"])
    assert attempt([school_a["alumno"]["id"]], headers=docente).status_code == 403

    # Admin may reset across planteles.
    r = attempt(
        [school_a["director"]["id"], school_b["director"]["id"]], headers=auth_headers(admin)
    )
    assert r.status_code == 200
    assert "credenciales_restablecidas_global.xlsx" in r.headers["content-disposition"]


def test_plantillas_y_carga_por_rol(client, schools):
    school, _ = schools
    director = auth_headers(school["director_token"])
    for rol, filename in (("alumno", "plantilla_alumnos.xlsx"), ("docente", "plantilla_profesores.xlsx")):
        r = client.get(f"/api/v1/users/excel-template?rol={rol}", headers=director)
        assert r.status_code == 200 and filename in r.headers["content-disposition"]
        header = list(read_sheet(r.content, "Usuarios")[0])
        assert header == ["nombre_completo", "grupo", "grado", "email"]
    assert client.get("/api/v1/users/excel-template?rol=director", headers=director).status_code == 422

    headers = ["nombre_completo", "grupo", "grado", "email"]
    alumnos = make_xlsx([["Ana Ruiz Paz", "3° B", "3°", ""], ["Luis Soto Gil", "3° B", "3°", ""]], headers)
    r = _upload(client, school["director_token"], alumnos, rol="alumno")
    assert r.status_code == 200, r.text
    assert r.headers["x-import-created"] == "2" and r.headers["x-import-errors"] == "0"
    profes = make_xlsx([["Marta Lara Vega", "3° B", "", "marta.lara@escuela.mx"]], headers)
    r = _upload(client, school["director_token"], profes, rol="docente")
    assert r.headers["x-import-created"] == "1"

    grupos = client.get("/api/v1/grupos", headers=director).json()
    grupo = next(g for g in grupos if g["nombre"] == "3° B")
    assert grupo["student_count"] == 2
    docentes = client.get("/api/v1/users?rol=docente", headers=director).json()
    marta = next(d for d in docentes if d["nombre_completo"] == "Marta Lara Vega")
    assert grupo["docente_id"] == marta["id"]
    # without ?rol the generic template still requires the rol column
    assert _upload(client, school["director_token"], alumnos).status_code == 400

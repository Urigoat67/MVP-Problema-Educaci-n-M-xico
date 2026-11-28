from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

PASSWORD = "claveSegura1"


def login(client: TestClient, username: str, password: str) -> str:
    r = client.post(
        "/api/v1/auth/login",
        data={"username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def create_plantel(client: TestClient, admin_token: str, clave: str) -> dict:
    r = client.post(
        "/api/v1/planteles",
        json={"nombre": f"Escuela {clave}", "clave": clave},
        headers=auth_headers(admin_token),
    )
    assert r.status_code == 201, r.text
    return r.json()


def create_user(
    client: TestClient,
    token: str,
    username: str,
    rol: str,
    plantel_id: int | None = None,
    email: str | None = None,
) -> dict:
    r = client.post(
        "/api/v1/users",
        json={
            "nombre_completo": username.replace(".", " ").title(),
            "username": username,
            "password": PASSWORD,
            "rol": rol,
            "plantel_id": plantel_id,
            "email": email,
        },
        headers=auth_headers(token),
    )
    assert r.status_code == 201, r.text
    return r.json()


def create_school(client: TestClient, admin_token: str, clave: str) -> dict:
    """Plantel + director + 2 docentes + 2 alumnos; group of docente1 with alumno1."""
    plantel = create_plantel(client, admin_token, clave)
    pid = plantel["id"]
    prefix = clave.lower()
    school = {"plantel": plantel}
    for key, rol in [
        ("director", "director"),
        ("docente", "docente"),
        ("docente2", "docente"),
        ("alumno", "alumno"),
        ("alumno2", "alumno"),
    ]:
        user = create_user(client, admin_token, f"{prefix}.{key}", rol, pid)
        school[key] = user
        school[f"{key}_token"] = login(client, user["username"], PASSWORD)

    r = client.post(
        "/api/v1/grupos",
        json={"nombre": "5° A", "plantel_id": pid, "docente_id": school["docente"]["id"]},
        headers=auth_headers(admin_token),
    )
    assert r.status_code == 201, r.text
    school["grupo"] = r.json()
    r = client.post(
        f"/api/v1/grupos/{school['grupo']['id']}/alumnos/{school['alumno']['id']}",
        headers=auth_headers(admin_token),
    )
    assert r.status_code == 201, r.text
    return school


def make_xlsx(rows: list[list], headers: list[str] | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Usuarios"
    ws.append(headers or ["nombre_completo", "rol", "grupo", "grado", "email"])
    for row in rows:
        ws.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def read_sheet(content: bytes, sheet: str) -> list[dict]:
    """Rows of ``sheet`` as dicts keyed by the header row."""
    ws = load_workbook(BytesIO(content))[sheet]
    rows = list(ws.iter_rows(values_only=True))
    header = rows[0]
    return [dict(zip(header, row)) for row in rows[1:]]

"""Bulk user import/export with Excel (openpyxl only, everything in memory).

Temporary passwords exist only in RAM while the response workbook is built;
the database stores bcrypt hashes.
"""

from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass, fields
from io import BytesIO
from typing import Any

from email_validator import EmailNotValidError, validate_email
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AlumnoGrupo, Grupo, Plantel, Rol, Usuario
from app.permissions import MANAGED_ROLES
from app.services.credentials import (
    email_taken,
    generate_temp_password,
    hash_many,
    unique_username,
)

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_ROWS = 1000

IMPORT_HEADERS = ("nombre_completo", "rol", "grupo", "grado", "email")
REQUIRED_HEADERS = ("nombre_completo", "rol")
ROSTER_HEADERS = (
    "nombre_completo",
    "username",
    "email",
    "rol",
    "grupos",
    "activo",
    "must_change_password",
)

STATUS_CREATED = "CREADO"
STATUS_RESET = "RESTABLECIDO"
STATUS_ERROR = "ERROR"

SECURITY_WARNING = (
    "Las contraseñas temporales solo se muestran en esta descarga: no se guardan en "
    "texto plano y no se pueden recuperar. Entrégalas de forma privada; cada usuario "
    "deberá cambiarla en su primer inicio de sesión."
)

_HEADER_FONT = Font(bold=True)
_HEADER_FILL = PatternFill("solid", start_color="DCE6F1")


class ExcelImportError(ValueError):
    """The uploaded file can't be processed at all (not a per-row error)."""


@dataclass
class CredentialRow:
    nombre_completo: str = ""
    rol: str = ""
    grupo: str = ""
    grado: str = ""
    email: str = ""
    username: str = ""
    password_temporal: str = ""
    estado: str = STATUS_CREATED
    detalle: str = ""


CREDENTIAL_HEADERS = tuple(f.name for f in fields(CredentialRow))


# Workbook helpers ----------------------------------------------------------
def _safe(value: Any) -> Any:
    """Neutralize formula injection: openpyxl stores "=..." strings as formulas."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def _write_table(ws: Worksheet, headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    ws.append(list(headers))
    for cell in ws[1]:
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
    for row in rows:
        ws.append([_safe(value) for value in row])
    for column in ws.columns:
        width = max(len(str(cell.value or "")) for cell in column)
        ws.column_dimensions[column[0].column_letter].width = min(max(width + 2, 12), 60)
    ws.freeze_panes = "A2"


def _write_key_values(ws: Worksheet, items: Iterable[tuple[str, Any]]) -> None:
    for key, value in items:
        ws.append([key, value])
        ws.cell(row=ws.max_row, column=1).font = _HEADER_FONT
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 90
    for row in ws.iter_rows():
        row[1].alignment = Alignment(wrap_text=True, vertical="top")


def _to_bytes(wb: Workbook) -> bytes:
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


# Template ------------------------------------------------------------------
ROLE_HEADERS = tuple(h for h in IMPORT_HEADERS if h != "rol")
_ROLE_EXAMPLES = {
    "docente": [("Laura Gómez Ruiz", "5° A", "5°", "laura.gomez@escuela.mx")],
    "alumno": [("Sofía Méndez López", "5° A", "5°", ""), ("Diego Ramírez Soto", "5° A", "5°", "")],
}


def build_template(role: str | None = None) -> bytes:
    """Generic template, or a single-role one (no ``rol`` column) for ``role``."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Usuarios"
    if role:
        _write_table(ws, ROLE_HEADERS, _ROLE_EXAMPLES[role])
    else:
        _write_table(
            ws,
            IMPORT_HEADERS,
            [
                ("Laura Gómez Ruiz", "docente", "5° A", "5°", "laura.gomez@escuela.mx"),
                ("Sofía Méndez López", "alumno", "5° A", "5°", ""),
            ],
        )
    _write_key_values(
        wb.create_sheet("Instrucciones"),
        [
            (
                "Cómo usarla",
                "Llena una fila por persona en la hoja 'Usuarios' y borra las "
                "filas de ejemplo antes de subir el archivo. Máximo 1000 filas, 5 MB.",
            ),
            (
                "nombre_completo",
                "Obligatorio. Nombre y apellidos. Con él se genera el usuario (ej. sofia.mendez).",
            ),
            (
                "rol",
                "Obligatorio. Solo 'docente' o 'alumno'. Cualquier otro valor se "
                "rechaza en esa fila.",
            ),
            (
                "grupo",
                "Opcional. Si no existe en el plantel se crea automáticamente. Un "
                "'alumno' queda inscrito en el grupo; un 'docente' queda como titular si el "
                "grupo aún no tiene titular.",
            ),
            ("grado", "Opcional. Se usa solo al crear un grupo nuevo (ej. 5°)."),
            ("email", "Opcional. Debe ser único; si ya está registrado la fila se rechaza."),
            (
                "Resultado",
                "Descargarás un Excel con usuario y contraseña temporal por fila. "
                "Las filas con error se marcan como ERROR con el motivo; las demás sí se crean.",
            ),
        ],
    )
    return _to_bytes(wb)


# Import --------------------------------------------------------------------
def read_import_rows(
    content: bytes, default_role: str | None = None
) -> list[tuple[int, dict[str, str]]]:
    """Return ``(excel_row_number, values)`` for every non-empty data row.

    With ``default_role`` the ``rol`` column is optional and every row gets that role.
    """
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many types for corrupt files
        raise ExcelImportError("El archivo no es un Excel (.xlsx) válido.") from exc
    try:
        ws = wb["Usuarios"] if "Usuarios" in wb.sheetnames else wb.active
        rows = ws.iter_rows(values_only=True)
        header = [_cell_text(v).lower() for v in next(rows, ())]
        required = ("nombre_completo",) if default_role else REQUIRED_HEADERS
        missing = [h for h in required if h not in header]
        if missing:
            raise ExcelImportError(f"Faltan columnas obligatorias: {', '.join(missing)}.")
        positions = {name: header.index(name) for name in IMPORT_HEADERS if name in header}

        parsed: list[tuple[int, dict[str, str]]] = []
        for number, values in enumerate(rows, start=2):
            row = {
                name: _cell_text(values[pos]) if pos < len(values) else ""
                for name, pos in positions.items()
            }
            if not any(row.values()):
                continue
            if len(parsed) >= MAX_ROWS:
                raise ExcelImportError(f"El archivo supera el máximo de {MAX_ROWS} filas.")
            if default_role:
                row["rol"] = default_role
            parsed.append((number, row))
        return parsed
    finally:
        wb.close()


def _validate_row(db: Session, row: CredentialRow, batch_emails: set[str]) -> str | None:
    if not row.nombre_completo:
        return "nombre_completo es obligatorio."
    if len(row.nombre_completo) > 200:
        return "nombre_completo excede 200 caracteres."
    if row.rol not in MANAGED_ROLES:
        return f"Rol no permitido '{row.rol}': solo 'docente' o 'alumno'."
    if len(row.grupo) > 100 or len(row.grado) > 20:
        return "grupo (máx. 100) o grado (máx. 20) demasiado largos."
    if row.email:
        try:
            row.email = validate_email(row.email, check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            return f"Email inválido '{row.email}'."
        if row.email in batch_emails or email_taken(db, row.email):
            return f"El email '{row.email}' ya está registrado."
        batch_emails.add(row.email)
    return None


def _get_or_create_group(
    db: Session, plantel: Plantel, row: CredentialRow, cache: dict[str, Grupo]
) -> tuple[Grupo, bool]:
    key = row.grupo.lower()
    if key in cache:
        return cache[key], False
    grupo = db.scalars(
        select(Grupo).where(Grupo.plantel_id == plantel.id, func.lower(Grupo.nombre) == key)
    ).first()
    created = grupo is None
    if created:
        grupo = Grupo(plantel_id=plantel.id, nombre=row.grupo, grado=row.grado or None)
        db.add(grupo)
        db.flush()
    cache[key] = grupo
    return grupo, created


def import_users(
    db: Session, plantel: Plantel, rows: list[tuple[int, dict[str, str]]]
) -> list[CredentialRow]:
    """Create users row by row; invalid rows are reported, never abort the batch.

    The caller owns the transaction (commit after building the response file).
    """
    results: list[CredentialRow] = []
    valid: list[CredentialRow] = []
    batch_emails: set[str] = set()
    reserved_usernames: set[str] = set()

    for number, values in rows:
        row = CredentialRow(**values)
        row.rol = row.rol.lower()
        results.append(row)
        error = _validate_row(db, row, batch_emails)
        if error:
            row.estado, row.detalle = STATUS_ERROR, f"Fila {number}: {error}"
            continue
        row.username = unique_username(db, row.nombre_completo, reserved_usernames)
        row.password_temporal = generate_temp_password()
        valid.append(row)

    hashes = hash_many(row.password_temporal for row in valid)
    groups: dict[str, Grupo] = {}
    for row, password_hash in zip(valid, hashes):
        user = Usuario(
            plantel_id=plantel.id,
            nombre_completo=row.nombre_completo,
            username=row.username,
            email=row.email or None,
            password_hash=password_hash,
            rol=row.rol,
            must_change_password=True,
        )
        db.add(user)
        db.flush()
        if row.grupo:
            row.detalle = _link_to_group(db, plantel, row, user, groups)
    return results


def _link_to_group(
    db: Session, plantel: Plantel, row: CredentialRow, user: Usuario, cache: dict[str, Grupo]
) -> str:
    grupo, created = _get_or_create_group(db, plantel, row, cache)
    notes = ["Grupo creado."] if created else []
    if row.rol == Rol.ALUMNO.value:
        db.add(AlumnoGrupo(alumno_id=user.id, grupo_id=grupo.id))
        notes.append("Inscrito en el grupo.")
    elif grupo.docente_id is None:
        grupo.docente_id = user.id
        notes.append("Asignado como titular del grupo.")
    else:
        notes.append("El grupo ya tiene titular; no se reasignó.")
    return " ".join(notes)


def reset_passwords(users: Sequence[Usuario]) -> list[CredentialRow]:
    """Assign fresh temporary passwords (caller commits)."""
    passwords = [generate_temp_password() for _ in users]
    for user, password_hash in zip(users, hash_many(passwords)):
        user.password_hash = password_hash
        user.must_change_password = True
    return [
        CredentialRow(
            nombre_completo=user.nombre_completo,
            rol=user.rol,
            grupo=", ".join(g.nombre for g in _user_groups(user)),
            email=user.email or "",
            username=user.username,
            password_temporal=password,
            estado=STATUS_RESET,
        )
        for user, password in zip(users, passwords)
    ]


# Output workbooks ----------------------------------------------------------
def build_credentials_workbook(rows: Sequence[CredentialRow], plantel: Plantel | None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Credenciales"
    _write_table(ws, CREDENTIAL_HEADERS, (astuple(row) for row in rows))
    errors = sum(row.estado == STATUS_ERROR for row in rows)
    _write_key_values(
        wb.create_sheet("Resumen"),
        [
            ("Total procesados", len(rows)),
            ("Creados / restablecidos", len(rows) - errors),
            ("Errores", errors),
            ("Plantel", plantel.nombre if plantel else "Varios planteles"),
            ("Clave del plantel", plantel.clave if plantel else "-"),
            ("ADVERTENCIA DE SEGURIDAD", SECURITY_WARNING),
        ],
    )
    return _to_bytes(wb)


def _user_groups(user: Usuario) -> list[Grupo]:
    if user.rol == Rol.ALUMNO.value:
        return list(user.grupos_alumno)
    if user.rol == Rol.DOCENTE.value:
        return list(user.grupos_docente)
    return []


def build_roster(users: Sequence[Usuario]) -> bytes:
    """User roster without any password or hash."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Padrón"
    _write_table(
        ws,
        ROSTER_HEADERS,
        (
            (
                u.nombre_completo,
                u.username,
                u.email or "",
                u.rol,
                ", ".join(g.nombre for g in _user_groups(u)),
                "sí" if u.activo else "no",
                "sí" if u.must_change_password else "no",
            )
            for u in users
        ),
    )
    return _to_bytes(wb)

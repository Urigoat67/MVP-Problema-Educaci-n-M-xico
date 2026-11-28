"""Centralized authorization helpers: RBAC + multi-tenant isolation by ``plantel_id``.

Every router must go through these helpers instead of hand-rolling ``if`` checks.
Rules are documented in ``docs/PERMISSIONS.md``.
"""

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session

from app.models import AlumnoGrupo, Challenge, Grupo, MediaAsset, MediaCategory, Rol, Usuario

FORBIDDEN = "No tienes permisos para esta acción."
OUT_OF_TENANT = "Fuera de tu plantel."
ROLE_NOT_ALLOWED = "No puedes gestionar usuarios con ese rol."

# Roles a director may create/edit/deactivate and that may self-register.
MANAGED_ROLES = frozenset({Rol.DOCENTE.value, Rol.ALUMNO.value})


def forbidden(detail: str = FORBIDDEN) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def role_value(role: Rol | str) -> str:
    return role.value if isinstance(role, Rol) else role


def is_admin(user: Usuario) -> bool:
    return user.rol == Rol.ADMIN.value


def is_independent(user: Usuario) -> bool:
    """Docente/alumno registered without a school: only personal resources.

    Never true for director/admin, so a director without plantel stays locked (S7).
    """
    return user.plantel_id is None and user.rol in MANAGED_ROLES


def tenant_id(user: Usuario) -> int:
    """Plantel of a non-admin user. A non-admin without plantel passes nothing."""
    if user.plantel_id is None:
        raise forbidden(OUT_OF_TENANT)
    return user.plantel_id


def scope_plantel_id(current: Usuario, requested: int | None) -> int | None:
    """Admin may pick any plantel (``None`` = all); everyone else is forced to their own."""
    if is_admin(current):
        return requested
    return tenant_id(current)


def ensure_same_plantel(current: Usuario, plantel_id: int | None) -> None:
    if is_admin(current):
        return
    if plantel_id is None or tenant_id(current) != plantel_id:
        raise forbidden(OUT_OF_TENANT)


# Users ---------------------------------------------------------------------
def ensure_can_assign_role(current: Usuario, role: Rol | str) -> None:
    """Only admin grants admin/director; a director only grants docente/alumno."""
    if is_admin(current):
        return
    if current.rol == Rol.DIRECTOR.value and role_value(role) in MANAGED_ROLES:
        return
    raise forbidden(ROLE_NOT_ALLOWED)


def ensure_can_manage_user(current: Usuario, target: Usuario) -> None:
    """Edit / deactivate / reset password. Director: only docente/alumno of own plantel."""
    if is_admin(current):
        return
    ensure_same_plantel(current, target.plantel_id)
    if current.rol != Rol.DIRECTOR.value or target.rol not in MANAGED_ROLES:
        raise forbidden(ROLE_NOT_ALLOWED)


def _teacher_student_ids(teacher: Usuario):
    return (
        select(AlumnoGrupo.alumno_id)
        .join(Grupo, Grupo.id == AlumnoGrupo.grupo_id)
        .where(Grupo.docente_id == teacher.id, Grupo.plantel_id == teacher.plantel_id)
    )


def visible_users_filter(current: Usuario) -> ColumnElement[bool] | None:
    """WHERE clause limiting which users ``current`` can read (``None`` = no limit)."""
    if is_admin(current):
        return None
    plantel_id = tenant_id(current)
    same_plantel = Usuario.plantel_id == plantel_id
    if current.rol == Rol.DIRECTOR.value:
        return same_plantel
    if current.rol == Rol.DOCENTE.value:
        own_students = and_(
            Usuario.rol == Rol.ALUMNO.value,
            Usuario.id.in_(_teacher_student_ids(current)),
        )
        return and_(same_plantel, or_(Usuario.id == current.id, own_students))
    return Usuario.id == current.id


def ensure_can_view_user(db: Session, current: Usuario, target: Usuario) -> None:
    clause = visible_users_filter(current)
    if clause is None:
        return
    if db.scalar(select(Usuario.id).where(Usuario.id == target.id, clause)) is None:
        if target.plantel_id != current.plantel_id:
            raise forbidden(OUT_OF_TENANT)
        raise forbidden()


# Groups --------------------------------------------------------------------
def visible_groups_filter(current: Usuario) -> ColumnElement[bool] | None:
    if is_admin(current):
        return None
    same_plantel = Grupo.plantel_id == tenant_id(current)
    if current.rol == Rol.DIRECTOR.value:
        return same_plantel
    if current.rol == Rol.DOCENTE.value:
        return and_(same_plantel, Grupo.docente_id == current.id)
    enrolled = select(AlumnoGrupo.grupo_id).where(AlumnoGrupo.alumno_id == current.id)
    return and_(same_plantel, Grupo.id.in_(enrolled))


def ensure_can_view_group(db: Session, current: Usuario, grupo: Grupo) -> None:
    clause = visible_groups_filter(current)
    if clause is None:
        return
    if db.scalar(select(Grupo.id).where(Grupo.id == grupo.id, clause)) is None:
        if grupo.plantel_id != current.plantel_id:
            raise forbidden(OUT_OF_TENANT)
        raise forbidden()


def ensure_can_manage_group(current: Usuario, grupo: Grupo) -> None:
    """Admin: any. Director: own plantel. Docente: only groups where he is titular."""
    if is_admin(current):
        return
    ensure_same_plantel(current, grupo.plantel_id)
    if current.rol == Rol.DIRECTOR.value:
        return
    if current.rol == Rol.DOCENTE.value and grupo.docente_id == current.id:
        return
    raise forbidden()


def get_plantel_member(
    db: Session, user_id: int, plantel_id: int, role: Rol, detail: str
) -> Usuario:
    """Load an active user of ``role`` that belongs to ``plantel_id`` or fail with 400.

    Same message whether the user is missing or cross-tenant: no existence leak.
    """
    user = db.get(Usuario, user_id)
    if (
        user is None
        or user.rol != role.value
        or user.plantel_id != plantel_id
        or not user.activo
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
    return user


# Media ---------------------------------------------------------------------
SHARED_MEDIA = (MediaCategory.CONTENT_PHOTO.value, MediaCategory.REEL_VIDEO.value)
STUDENT_MEDIA = (
    MediaCategory.STUDENT_NOTE.value,
    MediaCategory.SUBMISSION_ATTACHMENT.value,
)
_UPLOAD_CATEGORIES = {
    Rol.ALUMNO.value: frozenset(STUDENT_MEDIA),
    Rol.DOCENTE.value: frozenset({MediaCategory.CONTENT_PHOTO.value, *STUDENT_MEDIA}),
    Rol.DIRECTOR.value: frozenset({MediaCategory.CONTENT_PHOTO.value, *STUDENT_MEDIA}),
}


def ensure_can_upload_media(current: Usuario, category: str, visibility: str) -> None:
    """Admin: any category. Alumno: own notes/attachments, never ``public``.

    Independent accounts pass without a plantel; the router forces ``private``.
    """
    if is_admin(current):
        return
    if not is_independent(current):
        tenant_id(current)
    if category not in _UPLOAD_CATEGORIES.get(current.rol, ()):
        raise forbidden()
    if current.rol == Rol.ALUMNO.value and visibility == "public":
        raise forbidden()


def visible_media_filter(current: Usuario) -> ColumnElement[bool] | None:
    """WHERE clause of the media ``current`` may read (``None`` = no limit).

    Director: whole plantel. Docente: own + non-private shared media of the plantel
    + notes/attachments of students in his groups. Alumno: own + non-private
    shared media of the plantel.
    """
    if is_admin(current):
        return None
    if is_independent(current):
        return MediaAsset.owner_id == current.id
    plantel_id = tenant_id(current)
    same_plantel = MediaAsset.plantel_id == plantel_id
    if current.rol == Rol.DIRECTOR.value:
        return same_plantel
    own = MediaAsset.owner_id == current.id
    shared = and_(
        MediaAsset.category.in_(SHARED_MEDIA), MediaAsset.visibility != "private"
    )
    if current.rol == Rol.DOCENTE.value:
        students_work = and_(
            MediaAsset.category.in_(STUDENT_MEDIA),
            MediaAsset.owner_id.in_(_teacher_student_ids(current)),
        )
        return and_(same_plantel, or_(own, shared, students_work))
    return or_(own, and_(same_plantel, shared))


def can_access_media(current: Usuario, asset: MediaAsset, db: Session) -> bool:
    clause = visible_media_filter(current)
    if clause is None:
        return True
    stmt = select(MediaAsset.id).where(MediaAsset.id == asset.id, clause)
    return db.scalar(stmt) is not None


def ensure_can_delete_media(current: Usuario, asset: MediaAsset) -> None:
    """Owner, director of the same plantel, or admin."""
    if is_admin(current) or asset.owner_id == current.id:
        return
    ensure_same_plantel(current, asset.plantel_id)
    if current.rol != Rol.DIRECTOR.value:
        raise forbidden()


# Challenges ------------------------------------------------------------------
def visible_challenges_filter(current: Usuario | None) -> ColumnElement[bool] | None:
    """Shared bank for everyone; a school's own challenges only for its members."""
    if current is not None and is_admin(current):
        return None
    shared = Challenge.plantel_id.is_(None)
    if current is None or current.plantel_id is None:
        return shared
    return or_(shared, Challenge.plantel_id == current.plantel_id)


def get_visible_challenge(db: Session, current: Usuario | None, challenge_id: int) -> Challenge:
    """Active challenge visible to ``current`` or 404 (no cross-school existence leak)."""
    stmt = select(Challenge).where(Challenge.id == challenge_id, Challenge.active)
    clause = visible_challenges_filter(current)
    if clause is not None:
        stmt = stmt.where(clause)
    challenge = db.scalar(stmt)
    if challenge is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reto no encontrado.")
    return challenge


def ensure_can_manage_challenge(current: Usuario, challenge: Challenge) -> None:
    """Shared bank: admin only. School challenge: its author or the school's director."""
    if is_admin(current):
        return
    if challenge.plantel_id is None:
        raise forbidden()
    ensure_same_plantel(current, challenge.plantel_id)
    if current.rol == Rol.DIRECTOR.value or challenge.created_by == current.id:
        return
    raise forbidden()

"""Generators for join codes, temporary passwords and usernames."""

import re
import secrets
import unicodedata
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Plantel, Usuario
from app.security import hash_password

# No 0/O, 1/I/L: codes are read aloud and typed by kids.
READABLE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
USERNAME_MAX_LENGTH = 50


def _random_chunk(length: int) -> str:
    return "".join(secrets.choice(READABLE_ALPHABET) for _ in range(length))


def generate_temp_password() -> str:
    """Return a 10-char random password grouped for readability, e.g. ``7K9M-2PQX-H4``."""
    return f"{_random_chunk(4)}-{_random_chunk(4)}-{_random_chunk(2)}"


def hash_many(passwords: Iterable[str]) -> list[str]:
    """Hash in parallel threads (bcrypt releases the GIL) to keep bulk imports fast."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(hash_password, passwords))


def school_code_taken(db: Session, code: str) -> bool:
    """A code may not collide with any plantel's ``clave`` or ``join_code``."""
    code = code.upper()
    stmt = select(Plantel.id).where(
        or_(func.upper(Plantel.clave) == code, Plantel.join_code == code)
    )
    return db.scalar(stmt.limit(1)) is not None


def unique_join_code(db: Session) -> str:
    while True:
        code = f"ESC-{_random_chunk(4)}"
        if not school_code_taken(db, code):
            return code


def find_plantel_by_code(db: Session, code: str) -> Plantel | None:
    code = code.strip().upper()
    stmt = select(Plantel).where(or_(func.upper(Plantel.clave) == code, Plantel.join_code == code))
    return db.scalars(stmt).first()


def username_taken(db: Session, username: str) -> bool:
    stmt = select(Usuario.id).where(func.lower(Usuario.username) == username.lower())
    return db.scalar(stmt.limit(1)) is not None


def email_taken(db: Session, email: str) -> bool:
    stmt = select(Usuario.id).where(func.lower(Usuario.email) == email.lower())
    return db.scalar(stmt.limit(1)) is not None


def slugify_name(full_name: str) -> str:
    """``"Sofía Méndez López"`` -> ``"sofia.mendez"`` (ASCII, no spaces)."""
    ascii_name = unicodedata.normalize("NFKD", full_name).encode("ascii", "ignore").decode("ascii")
    words = re.sub(r"[^a-z0-9 ]", " ", ascii_name.lower()).split()
    base = ".".join(words[:2]) or "usuario"
    if len(base) < 3:
        base = f"{base}.usr"
    return base[: USERNAME_MAX_LENGTH - 6]


def unique_username(db: Session, full_name: str, reserved: set[str]) -> str:
    """Globally unique username; ``reserved`` holds names already used in this batch."""
    base = slugify_name(full_name)
    candidate, suffix = base, 1
    while candidate in reserved or username_taken(db, candidate):
        suffix += 1
        candidate = f"{base}.{suffix}"
    reserved.add(candidate)
    return candidate

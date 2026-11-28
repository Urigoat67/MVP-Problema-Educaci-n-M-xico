from collections.abc import Generator, Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event, inspect, make_url, text
from sqlalchemy.schema import CreateColumn
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


def normalize_database_url(url: str) -> str:
    """Force the psycopg 3 driver for ``postgres://`` / ``postgresql://`` URLs.

    Managed providers usually hand out ``postgres://...``, which SQLAlchemy
    rejects, and bare ``postgresql://`` would try psycopg2 (not installed).
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def build_engine(url: str) -> Engine:
    url = normalize_database_url(url)
    if not url.startswith("sqlite"):
        # Moderate pool: free Postgres plans allow few connections.
        return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)

    sqlite_engine = create_engine(url, connect_args={"check_same_thread": False})
    is_file = make_url(url).database not in (None, "", ":memory:")

    @event.listens_for(sqlite_engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record) -> None:
        cursor = dbapi_conn.cursor()
        if is_file:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return sqlite_engine


engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


# Arbitrary constant shared by every replica of this app.
STARTUP_LOCK_KEY = 727_274_001


@contextmanager
def startup_lock() -> Iterator[None]:
    """Serialize schema creation + seed across replicas booting at the same time.

    Postgres: session-level advisory lock (released on unlock or disconnect).
    SQLite: single process, nothing to lock.
    """
    if engine.dialect.name != "postgresql":
        yield
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:key)"), {"key": STARTUP_LOCK_KEY})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": STARTUP_LOCK_KEY})


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401  (registra los modelos en Base.metadata)

    Base.metadata.create_all(bind=engine)
    add_missing_columns(engine)


def add_missing_columns(bind: Engine) -> None:
    """Additive-only schema sync for tables that already exist.

    ``create_all`` never alters existing tables, so new nullable/defaulted
    columns (and their indexes) are added here. Not a migration tool: it never
    drops, renames or retypes anything. Switch to Alembic once prod has real data.
    """
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())
    with bind.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            current = {col["name"] for col in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in current:
                    continue
                ddl = CreateColumn(column).compile(dialect=bind.dialect)
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {ddl}"))
            for index in table.indexes:
                index.create(conn, checkfirst=True)

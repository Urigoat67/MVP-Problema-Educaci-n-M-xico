from sqlalchemy.exc import IntegrityError

import app.main as main_mod
import app.seed as seed_mod
from app.db import normalize_database_url, startup_lock


def test_bootstrap_retries_once_after_seed_race(monkeypatch):
    calls = {"init": 0, "seed": 0}

    def fake_init():
        calls["init"] += 1

    def flaky_seed():
        calls["seed"] += 1
        if calls["seed"] == 1:
            raise IntegrityError("INSERT planteles", {}, Exception("duplicate key DEMO001"))

    monkeypatch.setattr(main_mod, "init_db", fake_init)
    monkeypatch.setattr(seed_mod, "seed", flaky_seed)
    monkeypatch.setattr(main_mod, "release_interrupted_reels", lambda: 0)
    main_mod.bootstrap()
    assert calls == {"init": 2, "seed": 2}


def test_startup_lock_is_noop_on_sqlite():
    with startup_lock():
        pass


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@h/d").startswith("postgresql+psycopg://")
    assert normalize_database_url("sqlite:///./a.db") == "sqlite:///./a.db"


def test_interrupted_reels_are_released_on_startup(client, monkeypatch):
    from app.db import get_db
    from app.main import app
    from app.models import Reel

    gen = app.dependency_overrides[get_db]()
    db = next(gen)
    db.add_all([Reel(tema="a", status="processing"), Reel(tema="b", status="pending"), Reel(tema="c", status="ready")])
    db.commit()
    monkeypatch.setattr(main_mod, "SessionLocal", lambda: db)

    assert main_mod.release_interrupted_reels() == 2
    assert sorted(r.status for r in db.query(Reel)) == ["error", "error", "ready"]

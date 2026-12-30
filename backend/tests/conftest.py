"""Pytest fixtures providing isolated PostgreSQL database & per-test rollback.

Uses TEST_DATABASE_URL when set, otherwise derives `<dev_db>_test`
(defaulting to `csrsevikaas_test`) from DATABASE_URL so the local dev DB is
never polluted by automated tests.
"""

from __future__ import annotations

from collections.abc import Generator
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient
import psycopg
from psycopg import sql
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings


def _resolve_test_database_url() -> str:
    explicit = os.getenv("TEST_DATABASE_URL", "").strip()
    if explicit:
        return explicit
    base_url = make_url(get_settings().DATABASE_URL)
    return base_url.set(database="csrsevikaas_test").render_as_string(hide_password=False)


TEST_DATABASE_URL = _resolve_test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
get_settings.cache_clear()

from app.db.base import Base
import app.db.session as db_session_module
from app.db.session import get_db
from app.main import app
import seed as seed_module

# Rebind global module engine/SessionLocal to the dedicated test database so
# nothing in a test run can ever touch the dev database.
test_engine = create_engine(
    TEST_DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)
TestSessionMaker = sessionmaker(
    bind=test_engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)
db_session_module.engine = test_engine
db_session_module.SessionLocal = TestSessionMaker
seed_module.SessionLocal = TestSessionMaker


def _ensure_test_database_exists(test_url_str: str) -> None:
    url = make_url(test_url_str)
    db_name = url.database
    if not db_name:
        raise ValueError(f"TEST_DATABASE_URL must specify a database name: {test_url_str}")

    admin_url = url.set(database="postgres", drivername="postgresql").render_as_string(
        hide_password=False
    )
    try:
        with psycopg.connect(admin_url, autocommit=True, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
                if cur.fetchone() is None:
                    cur.execute(
                        sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name))
                    )
    except psycopg.Error as exc:
        raise RuntimeError(
            f"Could not ensure test database '{db_name}' exists ({exc}). "
            f"Create it manually with: CREATE DATABASE {db_name};"
        ) from exc


@pytest.fixture(scope="session", autouse=True)
def setup_test_database(tmp_path_factory: pytest.TempPathFactory) -> Generator[None, None, None]:
    """Create the test DB schema and seed baseline data once per pytest session."""
    _ensure_test_database_exists(TEST_DATABASE_URL)

    seed_uploads = tmp_path_factory.mktemp("seed_uploads")
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["STORAGE_LOCAL_DIR"] = str(seed_uploads)
    get_settings.cache_clear()

    Base.metadata.create_all(bind=test_engine)
    seed_module.seed_database()
    yield
    test_engine.dispose()


@pytest.fixture(autouse=True)
def db_isolation(monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    """Wrap each test in an outer transaction with SAVEPOINT rollback on teardown.

    Ensures zero rows created via API endpoints or direct SessionLocal() calls
    persist across tests or pytest runs.
    """
    connection = test_engine.connect()
    outer_tx = connection.begin()

    savepoint_session_factory = sessionmaker(
        bind=connection,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
        class_=Session,
    )

    # Patch SessionLocal everywhere a test module may have imported it directly.
    monkeypatch.setattr(db_session_module, "SessionLocal", savepoint_session_factory)
    monkeypatch.setattr(seed_module, "SessionLocal", savepoint_session_factory)
    for mod_name, mod in list(sys.modules.items()):
        if mod_name.startswith("tests.") or mod_name.startswith("test_"):
            if hasattr(mod, "SessionLocal"):
                monkeypatch.setattr(mod, "SessionLocal", savepoint_session_factory)

    def _override_get_db() -> Generator[Session, None, None]:
        db = savepoint_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db

    session = savepoint_session_factory()
    try:
        yield session
    finally:
        session.close()
        app.dependency_overrides.pop(get_db, None)
        outer_tx.rollback()
        connection.close()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)

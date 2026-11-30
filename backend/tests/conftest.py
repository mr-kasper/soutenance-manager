"""Shared pytest configuration for the Soutenance Manager backend (Member 3).

Guarantees:
* the environment is forced *before* any ``app`` import, so PostgreSQL is never
  touched (``DATABASE_URL=sqlite://``) and no real secret / API key is used;
* every API test gets a fresh in-memory SQLite database (StaticPool) with
  ``PRAGMA foreign_keys=ON`` and both ``get_db`` dependencies overridden
  (``app.dependencies.get_db`` *and* ``app.db.session.get_db``);
* bcrypt runs with 4 rounds;
* uploaded files go to a per-test ``tmp_path`` directory;
* tests marked ``postgres`` run against ``TEST_POSTGRES_URL`` (for the
  PostgreSQL-only ``to_char`` used by ``/stats/``) and are skipped otherwise.

FastAPI / SQLAlchemy are imported lazily inside fixtures, so pure unit tests
(``tests/unit/test_pdf_validation.py``) also run without the web stack.
"""

from __future__ import annotations

import os
import tempfile

import pytest

# ---------------------------------------------------------------------------
# 1. Hermetic environment (must run before anything imports ``app``)
# ---------------------------------------------------------------------------
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789abcdef"
os.environ["ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"
# Present-but-empty: python-dotenv never overrides an existing variable.
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["REPORTS_DIR"] = tempfile.mkdtemp(prefix="soutenance-reports-")

RUN_LIVE_AI = os.getenv("RUN_LIVE_AI") == "1"
if not RUN_LIVE_AI:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# Member 1 tests that need the real Hugging Face model (network download).
LIVE_AI_TESTS = {"test_local_embedding_similarity_distinguishes_topics"}


def pytest_collection_modifyitems(config, items):
    skip_live = pytest.mark.skip(reason="needs the live Hugging Face model; set RUN_LIVE_AI=1")
    for item in items:
        if item.name in LIVE_AI_TESTS or item.get_closest_marker("live_ai"):
            item.add_marker(pytest.mark.live_ai)
            if not RUN_LIVE_AI:
                item.add_marker(skip_live)


# ---------------------------------------------------------------------------
# 2. Per-test file storage
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def reports_dir(tmp_path, monkeypatch):
    directory = tmp_path / "reports"
    directory.mkdir()
    monkeypatch.setenv("REPORTS_DIR", str(directory))
    return directory


# ---------------------------------------------------------------------------
# 3. Application, database and client
# ---------------------------------------------------------------------------
def _sql_concat(*parts):
    """SQLite < 3.44 has no CONCAT(); professor endpoints use func.concat."""
    return "".join("" if part is None else str(part) for part in parts)


@pytest.fixture(scope="session")
def app_module():
    from app.core import security

    security.pwd_context.update(bcrypt__rounds=4)
    from app import main

    return main


@pytest.fixture
def engine(request, app_module):
    from sqlalchemy import create_engine, event
    from sqlalchemy.pool import StaticPool

    from app.db.session import Base

    if request.node.get_closest_marker("postgres"):
        url = os.getenv("TEST_POSTGRES_URL")
        if not url:
            pytest.skip("PostgreSQL-only test: set TEST_POSTGRES_URL")
        eng = create_engine(url)
        Base.metadata.drop_all(eng)
    else:
        eng = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(eng, "connect")
        def _on_connect(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
            dbapi_connection.create_function("concat", -1, _sql_concat)

    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def db(engine):
    """Session used by tests/factories (separate from the request sessions)."""
    from sqlalchemy.orm import Session

    session = Session(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(app_module, engine):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app import dependencies
    from app.db import session as db_session

    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app = app_module.app
    app.dependency_overrides[dependencies.get_db] = override_get_db
    app.dependency_overrides[db_session.get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 4. Deterministic AI: stub only the network/model entry points so that the
#    real fallback logic (extractive summary, claimed-domain classification,
#    Jaccard similarity, keyword jury matching) is what runs.
# ---------------------------------------------------------------------------
@pytest.fixture
def stub_ai(monkeypatch):
    from app.services import ai, jury_ai

    calls = []

    def fake_openrouter_request(model, payload):
        calls.append(model)
        return None

    monkeypatch.setattr(ai, "_openrouter_request", fake_openrouter_request)
    # jury_ai did ``from .ai import _openrouter_request``: patch its own reference too.
    monkeypatch.setattr(jury_ai, "_openrouter_request", fake_openrouter_request)
    monkeypatch.setattr(ai, "_get_embedding_model", lambda: None)
    return calls


# ---------------------------------------------------------------------------
# 5. Convenience fixtures built on the factories
# ---------------------------------------------------------------------------
@pytest.fixture
def student(db):
    from factories import create_user

    return create_user(db, "student")


@pytest.fixture
def other_student(db):
    from factories import create_user

    return create_user(db, "student")


@pytest.fixture
def professor(db):
    from factories import create_user

    return create_user(db, "professor", specialty="Artificial Intelligence")


@pytest.fixture
def other_professor(db):
    from factories import create_user

    return create_user(db, "professor", specialty="Web Development")


@pytest.fixture
def manager(db):
    from factories import create_user

    return create_user(db, "manager")

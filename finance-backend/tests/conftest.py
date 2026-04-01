"""
conftest.py — shared fixtures and helpers used across all test modules.

Every test gets its own fresh in-memory SQLite database so tests are fully
isolated from each other and from the development finance.db file.

Fixtures
--------
db_session  — a SQLAlchemy Session backed by an isolated in-memory SQLite DB.
              Tables are created before the test and dropped after.
client      — a FastAPI TestClient wired to the in-memory DB via dependency
              override. Use this for all HTTP calls in tests.

Helper functions (imported by test modules)
-------------------------------------------
register(client, email, password, full_name) -> dict
    POST /users and assert 201. Returns the created user dict.

login(client, email, password) -> str
    POST /auth/login and assert 200. Returns the raw JWT string.

auth(token) -> dict
    Returns {"Authorization": "Bearer <token>"} for use as request headers.

make_admin(db_session, user_id)
    Directly promotes a user to the 'admin' role in the DB.
    Used to set up privileged users without going through the API.

make_analyst(db_session, user_id)
    Directly promotes a user to the 'analyst' role in the DB.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base
from dependencies import get_db
from main import app

# StaticPool forces every SQLAlchemy operation to reuse the same underlying
# connection. This is required for SQLite :memory: because each new connection
# would otherwise get a fresh, empty database — making tables created by
# create_all invisible to the session used by route handlers.
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture()
def db_session():
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    """TestClient wired to the isolated in-memory DB."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()


# ── Helpers ───────────────────────────────────────────────────────────────────

def register(client, email, password, full_name):
    r = client.post("/users", json={"email": email, "password": password, "full_name": full_name})
    assert r.status_code == 201, r.text
    return r.json()


def login(client, email, password):
    r = client.post("/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_admin(db_session, user_id):
    """Directly promote a user to admin in the DB."""
    from models import Role, User
    user = db_session.get(User, user_id)
    user.role = Role.admin
    db_session.commit()


def make_analyst(db_session, user_id):
    """Directly promote a user to analyst in the DB."""
    from models import Role, User
    user = db_session.get(User, user_id)
    user.role = Role.analyst
    db_session.commit()

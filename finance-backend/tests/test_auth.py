"""
test_auth.py — tests for POST /auth/login and token validation.

What is covered
---------------
- A registered user can log in with the correct password and receives a JWT.
- Login fails with a wrong password (401).
- Login fails for an unknown email (401).
- Login is rejected for a deactivated account (403).
- Accessing a protected endpoint without a token returns 401.
- A malformed or tampered token is rejected (401).

Manual equivalent
-----------------
  # Good login
  curl -X POST http://localhost:8000/auth/login \
    -d "username=admin@example.com&password=changeme123"

  # Wrong password
  curl -X POST http://localhost:8000/auth/login \
    -d "username=admin@example.com&password=wrong"

Note: /auth/login uses OAuth2 form encoding, so the field is 'username'
(not 'email'), which is what Swagger's Authorize dialog also sends.
"""

from tests.conftest import login, register


def test_login_success(client):
    """Valid credentials return a non-empty JWT string."""
    register(client, "u@test.com", "password123", "User")
    token = login(client, "u@test.com", "password123")
    assert isinstance(token, str) and len(token) > 10


def test_login_wrong_password(client):
    """Wrong password returns 401."""
    register(client, "u@test.com", "password123", "User")
    r = client.post("/auth/login", data={"username": "u@test.com", "password": "wrongpass"})
    assert r.status_code == 401


def test_login_unknown_email(client):
    """Unregistered email returns 401."""
    r = client.post("/auth/login", data={"username": "nobody@test.com", "password": "password123"})
    assert r.status_code == 401


def test_login_inactive_user(client, db_session):
    """Deactivated accounts cannot log in (403)."""
    from models import User
    register(client, "u@test.com", "password123", "User")
    user = db_session.query(User).filter(User.email == "u@test.com").first()
    user.is_active = False
    db_session.commit()

    r = client.post("/auth/login", data={"username": "u@test.com", "password": "password123"})
    assert r.status_code == 403


def test_protected_route_requires_token(client):
    """Calling a protected endpoint with no token returns 401."""
    r = client.get("/users/me")
    assert r.status_code == 401


def test_expired_or_invalid_token(client):
    """A garbage token string is rejected with 401."""
    r = client.get("/users/me", headers={"Authorization": "Bearer not.a.real.token"})
    assert r.status_code == 401

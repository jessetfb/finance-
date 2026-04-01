"""
test_users.py — tests for user registration and admin user management.

Endpoints covered
-----------------
POST   /users               — open registration
GET    /users/me            — current user profile (any authenticated user)
GET    /users               — list all users (admin only)
GET    /users/{id}          — get user by ID (admin only)
PATCH  /users/{id}/role     — change a user's role (admin only)
PATCH  /users/{id}/status   — activate or deactivate a user (admin only)

What is covered
---------------
- New users always receive the 'viewer' role.
- Duplicate email registration is rejected with 409.
- Password shorter than 8 characters is rejected with 422.
- GET /users/me returns the authenticated user's own profile.
- Non-admins cannot list users or view arbitrary user profiles (403).
- Admins can list all users.
- Admins can promote a user's role.
- Non-admins cannot change roles (403).
- Admins can deactivate a user account.
- Requesting a non-existent user ID returns 404.

Manual equivalent
-----------------
  # Register
  curl -X POST http://localhost:8000/users \
    -H "Content-Type: application/json" \
    -d '{"email":"alice@example.com","password":"secret123","full_name":"Alice"}'

  # Get own profile
  curl http://localhost:8000/users/me \
    -H "Authorization: Bearer $TOKEN"

  # Admin: list all users
  curl http://localhost:8000/users \
    -H "Authorization: Bearer $ADMIN_TOKEN"

  # Admin: promote user 2 to analyst
  curl -X PATCH http://localhost:8000/users/2/role \
    -H "Authorization: Bearer $ADMIN_TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"role":"analyst"}'

  # Admin: deactivate user 2
  curl -X PATCH http://localhost:8000/users/2/status \
    -H "Authorization: Bearer $ADMIN_TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"is_active":false}'
"""

from tests.conftest import auth, login, make_admin, register


def test_register_creates_viewer(client):
    """New registrations default to the 'viewer' role and are active."""
    user = register(client, "u@test.com", "password123", "Alice")
    assert user["role"] == "viewer"
    assert user["is_active"] is True


def test_register_duplicate_email(client):
    """Registering the same email twice returns 409."""
    register(client, "u@test.com", "password123", "Alice")
    r = client.post("/users", json={"email": "u@test.com", "password": "password123", "full_name": "Bob"})
    assert r.status_code == 409


def test_register_short_password(client):
    """Password under 8 characters is rejected with 422."""
    r = client.post("/users", json={"email": "u@test.com", "password": "short", "full_name": "Alice"})
    assert r.status_code == 422


def test_get_me(client):
    """Authenticated user can retrieve their own profile."""
    register(client, "u@test.com", "password123", "Alice")
    token = login(client, "u@test.com", "password123")
    r = client.get("/users/me", headers=auth(token))
    assert r.status_code == 200
    assert r.json()["email"] == "u@test.com"


def test_list_users_requires_admin(client):
    """A viewer cannot list all users (403)."""
    register(client, "u@test.com", "password123", "Alice")
    token = login(client, "u@test.com", "password123")
    r = client.get("/users", headers=auth(token))
    assert r.status_code == 403


def test_list_users_as_admin(client, db_session):
    """Admin can list all registered users."""
    user = register(client, "u@test.com", "password123", "Alice")
    make_admin(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    r = client.get("/users", headers=auth(token))
    assert r.status_code == 200
    assert len(r.json()) >= 1


def test_update_role_as_admin(client, db_session):
    """Admin can promote a viewer to analyst."""
    admin = register(client, "admin@test.com", "password123", "Admin")
    make_admin(db_session, admin["id"])
    admin_token = login(client, "admin@test.com", "password123")

    target = register(client, "viewer@test.com", "password123", "Viewer")
    assert target["role"] == "viewer"

    r = client.patch(f"/users/{target['id']}/role", json={"role": "analyst"}, headers=auth(admin_token))
    assert r.status_code == 200
    assert r.json()["role"] == "analyst"


def test_update_role_requires_admin(client):
    """A viewer attempting to change a role receives 403."""
    register(client, "u@test.com", "password123", "Alice")
    token = login(client, "u@test.com", "password123")
    r = client.patch("/users/1/role", json={"role": "admin"}, headers=auth(token))
    assert r.status_code == 403


def test_deactivate_user(client, db_session):
    """Admin can deactivate a user account."""
    admin = register(client, "admin@test.com", "password123", "Admin")
    make_admin(db_session, admin["id"])
    admin_token = login(client, "admin@test.com", "password123")

    target = register(client, "u@test.com", "password123", "User")
    r = client.patch(f"/users/{target['id']}/status", json={"is_active": False}, headers=auth(admin_token))
    assert r.status_code == 200
    assert r.json()["is_active"] is False


def test_get_nonexistent_user(client, db_session):
    """Requesting a user ID that doesn't exist returns 404."""
    admin = register(client, "admin@test.com", "password123", "Admin")
    make_admin(db_session, admin["id"])
    token = login(client, "admin@test.com", "password123")
    r = client.get("/users/9999", headers=auth(token))
    assert r.status_code == 404

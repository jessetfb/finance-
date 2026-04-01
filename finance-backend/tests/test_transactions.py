"""
test_transactions.py — tests for financial record CRUD and filtering.

Endpoints covered
-----------------
POST   /transactions            — create a transaction (analyst+)
GET    /transactions            — list transactions, with optional filters
GET    /transactions/{id}       — get a single transaction
PUT    /transactions/{id}       — update a transaction (analyst+)
DELETE /transactions/{id}       — delete a transaction (analyst+)

What is covered
---------------
Create
  - An analyst can create a transaction.
  - A viewer cannot create a transaction (403).
  - A negative amount is rejected with 422.
  - An invalid type value (not income/expense) is rejected with 422.

Read
  - A viewer can list transactions but only sees their own (which is zero
    if they haven't created any).
  - An analyst only sees their own transactions, not other analysts'.
  - An admin sees all transactions from all users.
  - Requesting a non-existent transaction ID returns 404.
  - Requesting a transaction that belongs to another user returns 403.

Filter
  - Results can be filtered by type (income / expense).
  - Results can be filtered by category (partial, case-insensitive match).
  - Results can be filtered by date range (date_from / date_to).
  - Pagination works correctly (skip / limit).

Update
  - An analyst can update fields on their own transaction.
  - A viewer cannot update any transaction (403).
  - An analyst cannot update another analyst's transaction (403).

Delete
  - An analyst can delete their own transaction; it is then gone (404).
  - A viewer cannot delete any transaction (403).
  - An admin can delete any user's transaction.

Manual equivalent
-----------------
  # Create
  curl -X POST http://localhost:8000/transactions \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"amount":1500,"type":"income","category":"Salary","transaction_date":"2026-03-01"}'

  # List with filters
  curl "http://localhost:8000/transactions?type=income&category=sal&date_from=2026-01-01&skip=0&limit=20" \
    -H "Authorization: Bearer $TOKEN"

  # Get one
  curl http://localhost:8000/transactions/1 \
    -H "Authorization: Bearer $TOKEN"

  # Update
  curl -X PUT http://localhost:8000/transactions/1 \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"amount":2000,"notes":"Updated amount"}'

  # Delete
  curl -X DELETE http://localhost:8000/transactions/1 \
    -H "Authorization: Bearer $TOKEN"
"""

from tests.conftest import auth, login, make_admin, make_analyst, register

TRANSACTION = {
    "amount": 1500.0,
    "type": "income",
    "category": "Salary",
    "transaction_date": "2026-03-01",
    "notes": "March pay",
}


def _create_tx(client, token, overrides=None):
    payload = {**TRANSACTION, **(overrides or {})}
    r = client.post("/transactions", json=payload, headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()


# ── Create ────────────────────────────────────────────────────────────────────

def test_analyst_can_create(client, db_session):
    """An analyst successfully creates a transaction and gets it back in the response."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    tx = _create_tx(client, token)
    assert tx["amount"] == 1500.0
    assert tx["category"] == "Salary"


def test_viewer_cannot_create(client):
    """A viewer (default role) gets 403 when trying to create a transaction."""
    register(client, "u@test.com", "password123", "User")
    token = login(client, "u@test.com", "password123")
    r = client.post("/transactions", json=TRANSACTION, headers=auth(token))
    assert r.status_code == 403


def test_create_negative_amount_rejected(client, db_session):
    """Amount must be positive; a negative value returns 422."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    r = client.post("/transactions", json={**TRANSACTION, "amount": -100}, headers=auth(token))
    assert r.status_code == 422


def test_create_invalid_type_rejected(client, db_session):
    """Type must be 'income' or 'expense'; anything else returns 422."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    r = client.post("/transactions", json={**TRANSACTION, "type": "gift"}, headers=auth(token))
    assert r.status_code == 422


# ── Read ──────────────────────────────────────────────────────────────────────

def test_viewer_can_list_own_transactions(client, db_session):
    """A viewer can call GET /transactions but only sees their own records (none here)."""
    analyst = register(client, "a@test.com", "password123", "Analyst")
    make_analyst(db_session, analyst["id"])
    _create_tx(client, login(client, "a@test.com", "password123"))

    viewer = register(client, "v@test.com", "password123", "Viewer")
    v_token = login(client, "v@test.com", "password123")

    r = client.get("/transactions", headers=auth(v_token))
    assert r.status_code == 200
    assert r.json()["total"] == 0  # viewer created nothing


def test_analyst_sees_only_own_transactions(client, db_session):
    """Two analysts each see only their own transaction, not each other's."""
    a1 = register(client, "a1@test.com", "password123", "A1")
    make_analyst(db_session, a1["id"])
    a1_token = login(client, "a1@test.com", "password123")
    _create_tx(client, a1_token)

    a2 = register(client, "a2@test.com", "password123", "A2")
    make_analyst(db_session, a2["id"])
    a2_token = login(client, "a2@test.com", "password123")
    _create_tx(client, a2_token, {"category": "Freelance"})

    r = client.get("/transactions", headers=auth(a1_token))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["category"] == "Salary"


def test_admin_sees_all_transactions(client, db_session):
    """An admin receives all transactions regardless of who created them."""
    a1 = register(client, "a1@test.com", "password123", "A1")
    make_analyst(db_session, a1["id"])
    _create_tx(client, login(client, "a1@test.com", "password123"))

    a2 = register(client, "a2@test.com", "password123", "A2")
    make_analyst(db_session, a2["id"])
    _create_tx(client, login(client, "a2@test.com", "password123"))

    admin = register(client, "admin@test.com", "password123", "Admin")
    make_admin(db_session, admin["id"])
    admin_token = login(client, "admin@test.com", "password123")

    r = client.get("/transactions", headers=auth(admin_token))
    assert r.json()["total"] == 2


def test_get_transaction_not_found(client, db_session):
    """Requesting a non-existent transaction ID returns 404."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    r = client.get("/transactions/9999", headers=auth(token))
    assert r.status_code == 404


def test_cannot_access_other_users_transaction(client, db_session):
    """An analyst cannot read a transaction created by a different user (403)."""
    a1 = register(client, "a1@test.com", "password123", "A1")
    make_analyst(db_session, a1["id"])
    tx = _create_tx(client, login(client, "a1@test.com", "password123"))

    a2 = register(client, "a2@test.com", "password123", "A2")
    make_analyst(db_session, a2["id"])
    a2_token = login(client, "a2@test.com", "password123")

    r = client.get(f"/transactions/{tx['id']}", headers=auth(a2_token))
    assert r.status_code == 403


# ── Filter ────────────────────────────────────────────────────────────────────

def test_filter_by_type(client, db_session):
    """?type=income returns only income records."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    _create_tx(client, token, {"type": "income"})
    _create_tx(client, token, {"type": "expense", "category": "Rent"})

    r = client.get("/transactions?type=income", headers=auth(token))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["type"] == "income"


def test_filter_by_category(client, db_session):
    """?category=free performs a case-insensitive partial match."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    _create_tx(client, token, {"category": "Salary"})
    _create_tx(client, token, {"category": "Freelance"})

    r = client.get("/transactions?category=free", headers=auth(token))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["category"] == "Freelance"


def test_filter_by_date_range(client, db_session):
    """?date_from=2026-03-01 excludes transactions before that date."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    _create_tx(client, token, {"transaction_date": "2026-01-15"})
    _create_tx(client, token, {"transaction_date": "2026-03-20"})

    r = client.get("/transactions?date_from=2026-03-01", headers=auth(token))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["transaction_date"] == "2026-03-20"


def test_pagination(client, db_session):
    """skip and limit correctly page through results while total reflects the full count."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    for i in range(5):
        _create_tx(client, token, {"amount": float(i + 1) * 100})

    r = client.get("/transactions?skip=2&limit=2", headers=auth(token))
    assert len(r.json()["items"]) == 2
    assert r.json()["total"] == 5  # total is the full count, not the page size


# ── Update ────────────────────────────────────────────────────────────────────

def test_update_transaction(client, db_session):
    """An analyst can partially update their own transaction."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    tx = _create_tx(client, token)

    r = client.put(f"/transactions/{tx['id']}", json={"amount": 2000.0, "notes": "Updated"}, headers=auth(token))
    assert r.status_code == 200
    assert r.json()["amount"] == 2000.0
    assert r.json()["notes"] == "Updated"


def test_viewer_cannot_update(client, db_session):
    """A viewer gets 403 when trying to update any transaction."""
    analyst = register(client, "a@test.com", "password123", "Analyst")
    make_analyst(db_session, analyst["id"])
    tx = _create_tx(client, login(client, "a@test.com", "password123"))

    viewer = register(client, "v@test.com", "password123", "Viewer")
    v_token = login(client, "v@test.com", "password123")
    r = client.put(f"/transactions/{tx['id']}", json={"amount": 99.0}, headers=auth(v_token))
    assert r.status_code == 403


def test_analyst_cannot_update_others_transaction(client, db_session):
    """An analyst cannot update a transaction they don't own (403)."""
    a1 = register(client, "a1@test.com", "password123", "A1")
    make_analyst(db_session, a1["id"])
    tx = _create_tx(client, login(client, "a1@test.com", "password123"))

    a2 = register(client, "a2@test.com", "password123", "A2")
    make_analyst(db_session, a2["id"])
    a2_token = login(client, "a2@test.com", "password123")
    r = client.put(f"/transactions/{tx['id']}", json={"amount": 1.0}, headers=auth(a2_token))
    assert r.status_code == 403


# ── Delete ────────────────────────────────────────────────────────────────────

def test_delete_transaction(client, db_session):
    """Deleting a transaction returns 204 and the record is subsequently gone (404)."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")
    tx = _create_tx(client, token)

    r = client.delete(f"/transactions/{tx['id']}", headers=auth(token))
    assert r.status_code == 204

    r = client.get(f"/transactions/{tx['id']}", headers=auth(token))
    assert r.status_code == 404


def test_viewer_cannot_delete(client, db_session):
    """A viewer gets 403 when trying to delete any transaction."""
    analyst = register(client, "a@test.com", "password123", "Analyst")
    make_analyst(db_session, analyst["id"])
    tx = _create_tx(client, login(client, "a@test.com", "password123"))

    viewer = register(client, "v@test.com", "password123", "Viewer")
    v_token = login(client, "v@test.com", "password123")
    r = client.delete(f"/transactions/{tx['id']}", headers=auth(v_token))
    assert r.status_code == 403


def test_admin_can_delete_any_transaction(client, db_session):
    """An admin can delete transactions created by any user."""
    analyst = register(client, "a@test.com", "password123", "Analyst")
    make_analyst(db_session, analyst["id"])
    tx = _create_tx(client, login(client, "a@test.com", "password123"))

    admin = register(client, "admin@test.com", "password123", "Admin")
    make_admin(db_session, admin["id"])
    admin_token = login(client, "admin@test.com", "password123")

    r = client.delete(f"/transactions/{tx['id']}", headers=auth(admin_token))
    assert r.status_code == 204

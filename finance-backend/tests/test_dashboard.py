"""
test_dashboard.py — tests for GET /dashboard/summary.

Endpoint covered
----------------
GET /dashboard/summary        — aggregated financial summary (analyst+)

Optional query params: date_from, date_to (YYYY-MM-DD)

What is covered
---------------
- A viewer cannot access the dashboard (403).
- Total income, total expense, and net balance are calculated correctly.
- Category breakdown groups amounts and counts per category.
- Monthly trends group income and expense per calendar month.
- date_from / date_to filters restrict which transactions are included.
- An analyst only sees their own data in the dashboard.
- An admin sees aggregated data across all users.
- An empty dataset returns zero totals and empty lists (no errors).

Manual equivalent
-----------------
  # Full summary
  curl http://localhost:8000/dashboard/summary \
    -H "Authorization: Bearer $TOKEN"

  # Filtered by date range
  curl "http://localhost:8000/dashboard/summary?date_from=2026-03-01&date_to=2026-03-31" \
    -H "Authorization: Bearer $TOKEN"

Example response shape:
  {
    "total_income": 3000.0,
    "total_expense": 700.0,
    "net": 2300.0,
    "transaction_count": 3,
    "date_from": null,
    "date_to": null,
    "category_breakdown": [
      {"category": "Salary",    "total": 3000.0, "count": 1},
      {"category": "Groceries", "total":  500.0, "count": 1},
      {"category": "Transport", "total":  200.0, "count": 1}
    ],
    "monthly_trends": [
      {"year": 2026, "month": 3, "income": 3000.0, "expense": 700.0, "net": 2300.0}
    ]
  }
"""

from tests.conftest import auth, login, make_admin, make_analyst, register


def _create_tx(client, token, overrides=None):
    payload = {
        "amount": 1000.0,
        "type": "income",
        "category": "Salary",
        "transaction_date": "2026-03-01",
        **(overrides or {}),
    }
    r = client.post("/transactions", json=payload, headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()


def test_viewer_cannot_access_dashboard(client):
    """Viewers do not have dashboard access (403)."""
    register(client, "v@test.com", "password123", "Viewer")
    token = login(client, "v@test.com", "password123")
    r = client.get("/dashboard/summary", headers=auth(token))
    assert r.status_code == 403


def test_dashboard_totals(client, db_session):
    """total_income, total_expense, and net are summed correctly."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")

    _create_tx(client, token, {"amount": 3000.0, "type": "income",  "category": "Salary"})
    _create_tx(client, token, {"amount":  500.0, "type": "expense", "category": "Groceries"})
    _create_tx(client, token, {"amount":  200.0, "type": "expense", "category": "Transport"})

    r = client.get("/dashboard/summary", headers=auth(token))
    assert r.status_code == 200
    data = r.json()

    assert data["total_income"] == 3000.0
    assert data["total_expense"] == 700.0
    assert data["net"] == 2300.0
    assert data["transaction_count"] == 3


def test_dashboard_category_breakdown(client, db_session):
    """category_breakdown groups and sums amounts per category."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")

    _create_tx(client, token, {"amount": 1000.0, "category": "Salary"})
    _create_tx(client, token, {"amount":  500.0, "category": "Salary"})
    _create_tx(client, token, {"amount":  200.0, "category": "Freelance"})

    r = client.get("/dashboard/summary", headers=auth(token))
    breakdown = {item["category"]: item for item in r.json()["category_breakdown"]}

    assert breakdown["Salary"]["total"] == 1500.0
    assert breakdown["Salary"]["count"] == 2
    assert breakdown["Freelance"]["total"] == 200.0


def test_dashboard_monthly_trends(client, db_session):
    """monthly_trends buckets income and expense by year+month."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")

    _create_tx(client, token, {"amount": 2000.0, "type": "income",  "transaction_date": "2026-02-10"})
    _create_tx(client, token, {"amount":  400.0, "type": "expense", "transaction_date": "2026-02-20"})
    _create_tx(client, token, {"amount": 3000.0, "type": "income",  "transaction_date": "2026-03-05"})

    r = client.get("/dashboard/summary", headers=auth(token))
    trends = {(t["year"], t["month"]): t for t in r.json()["monthly_trends"]}

    assert trends[(2026, 2)]["income"]  == 2000.0
    assert trends[(2026, 2)]["expense"] ==  400.0
    assert trends[(2026, 2)]["net"]     == 1600.0
    assert trends[(2026, 3)]["income"]  == 3000.0


def test_dashboard_date_filter(client, db_session):
    """date_from restricts aggregation to transactions on or after that date."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")

    _create_tx(client, token, {"amount": 1000.0, "transaction_date": "2026-01-01"})
    _create_tx(client, token, {"amount": 2000.0, "transaction_date": "2026-03-15"})

    r = client.get("/dashboard/summary?date_from=2026-03-01", headers=auth(token))
    data = r.json()
    assert data["total_income"] == 2000.0
    assert data["transaction_count"] == 1


def test_analyst_only_sees_own_dashboard(client, db_session):
    """An analyst's dashboard only reflects their own transactions."""
    a1 = register(client, "a1@test.com", "password123", "A1")
    make_analyst(db_session, a1["id"])
    _create_tx(client, login(client, "a1@test.com", "password123"), {"amount": 5000.0})

    a2 = register(client, "a2@test.com", "password123", "A2")
    make_analyst(db_session, a2["id"])
    a2_token = login(client, "a2@test.com", "password123")
    _create_tx(client, a2_token, {"amount": 1000.0})

    r = client.get("/dashboard/summary", headers=auth(a2_token))
    assert r.json()["total_income"] == 1000.0


def test_admin_sees_all_in_dashboard(client, db_session):
    """An admin's dashboard aggregates across all users."""
    a1 = register(client, "a1@test.com", "password123", "A1")
    make_analyst(db_session, a1["id"])
    _create_tx(client, login(client, "a1@test.com", "password123"), {"amount": 5000.0})

    a2 = register(client, "a2@test.com", "password123", "A2")
    make_analyst(db_session, a2["id"])
    _create_tx(client, login(client, "a2@test.com", "password123"), {"amount": 1000.0})

    admin = register(client, "admin@test.com", "password123", "Admin")
    make_admin(db_session, admin["id"])
    admin_token = login(client, "admin@test.com", "password123")

    r = client.get("/dashboard/summary", headers=auth(admin_token))
    assert r.json()["total_income"] == 6000.0
    assert r.json()["transaction_count"] == 2


def test_empty_dashboard(client, db_session):
    """A user with no transactions gets zero totals and empty lists, not an error."""
    user = register(client, "u@test.com", "password123", "User")
    make_analyst(db_session, user["id"])
    token = login(client, "u@test.com", "password123")

    r = client.get("/dashboard/summary", headers=auth(token))
    assert r.status_code == 200
    data = r.json()
    assert data["total_income"] == 0.0
    assert data["total_expense"] == 0.0
    assert data["net"] == 0.0
    assert data["transaction_count"] == 0
    assert data["category_breakdown"] == []
    assert data["monthly_trends"] == []

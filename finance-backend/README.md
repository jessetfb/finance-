# Finance Backend API

A role-based financial records management backend built with FastAPI and SQLite.

## Stack

- **FastAPI** — web framework with automatic OpenAPI docs
- **SQLAlchemy 2.0** — ORM with type-annotated models
- **SQLite** — zero-config persistence (swappable via `DATABASE_URL`)
- **python-jose** — JWT authentication
- **bcrypt** — password hashing
- **Pydantic v2** — request/response validation

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # edit SECRET_KEY before deploying
uvicorn main:app --reload
```

API docs available at **http://localhost:8000/docs** (Swagger UI).

On first startup, a default admin account is created using `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` from `.env`.

## Project Structure

```
finance-backend/
├── main.py            # App factory, startup seeding, router registration
├── config.py          # Settings loaded from .env
├── database.py        # SQLAlchemy engine and session factory
├── models.py          # ORM models: User, Transaction (+ Role/TransactionType enums)
├── schemas.py         # Pydantic request/response contracts
├── auth.py            # Password hashing and JWT creation/verification
├── dependencies.py    # Reusable Depends: DB session, current user, role guards
└── routers/
    ├── auth.py        # POST /auth/login
    ├── users.py       # User registration and admin management
    ├── transactions.py  # Financial records CRUD with filtering
    └── dashboard.py   # Aggregated summary and trends
```

## Roles

| Role | Description |
|---|---|
| `viewer` | Read-only access to their own transactions |
| `analyst` | Create/update/delete their own transactions + dashboard access |
| `admin` | Full access to all records and user management |

New registrations default to `viewer`. Admins can promote users via `PATCH /users/{id}/role`.

## Access Control Matrix

| Endpoint | viewer | analyst | admin |
|---|---|---|---|
| `POST /auth/login` | open | open | open |
| `POST /users` (register) | open | open | open |
| `GET /users/me` | yes | yes | yes |
| `GET /users`, `GET /users/{id}` | — | — | yes |
| `PATCH /users/{id}/role` | — | — | yes |
| `PATCH /users/{id}/status` | — | — | yes |
| `POST /transactions` | — | yes | yes |
| `GET /transactions` | own only | own only | all |
| `GET /transactions/{id}` | own only | own only | all |
| `PUT /transactions/{id}` | — | own only | all |
| `DELETE /transactions/{id}` | — | own only | all |
| `GET /dashboard/summary` | — | own only | all |

## API Reference

### Auth

| Method | Path | Description |
|---|---|---|
| `POST` | `/auth/login` | Returns a JWT bearer token |

**Login request:**
```json
{ "email": "admin@example.com", "password": "changeme123" }
```

### Users

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/users` | none | Register new user (gets viewer role) |
| `GET` | `/users/me` | any | Current user profile |
| `GET` | `/users` | admin | List all users |
| `GET` | `/users/{id}` | admin | Get user by ID |
| `PATCH` | `/users/{id}/role` | admin | Update role |
| `PATCH` | `/users/{id}/status` | admin | Activate / deactivate |

### Transactions

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/transactions` | analyst+ | Create transaction |
| `GET` | `/transactions` | any | List with optional filters |
| `GET` | `/transactions/{id}` | any | Get single transaction |
| `PUT` | `/transactions/{id}` | analyst+ | Full update |
| `DELETE` | `/transactions/{id}` | analyst+ | Delete |

**Query filters for `GET /transactions`:**
- `type` — `income` or `expense`
- `category` — partial match
- `date_from` / `date_to` — `YYYY-MM-DD`
- `skip` / `limit` — pagination (default: 0 / 50, max limit: 500)

**Create transaction body:**
```json
{
  "amount": 1500.00,
  "type": "income",
  "category": "Salary",
  "transaction_date": "2026-03-31",
  "notes": "March paycheck"
}
```

### Dashboard

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/dashboard/summary` | analyst+ | Aggregated summary |

**Optional query params:** `date_from`, `date_to`

**Response:**
```json
{
  "total_income": 5000.00,
  "total_expense": 1800.00,
  "net": 3200.00,
  "transaction_count": 12,
  "date_from": null,
  "date_to": null,
  "category_breakdown": [
    { "category": "Salary", "total": 5000.00, "count": 2 }
  ],
  "monthly_trends": [
    { "year": 2026, "month": 3, "income": 2500.00, "expense": 900.00, "net": 1600.00 }
  ]
}
```

## Testing

### Run the automated test suite

```bash
source .venv/bin/activate
pytest tests/ -v
```

All 43 tests should pass. Each test gets a fresh in-memory SQLite database so
they are fully isolated from each other and from your local `finance.db` file.

```
tests/
├── conftest.py          — fixtures and shared helpers (register, login, make_admin…)
├── test_auth.py         — 6 tests  — login, wrong password, inactive user, bad token
├── test_users.py        — 10 tests — registration, role promotion, admin-only access
├── test_transactions.py — 18 tests — CRUD, filters, pagination, ownership isolation
└── test_dashboard.py    — 9 tests  — totals, breakdown, trends, date filter, scoping
```

### What each test file covers

#### `test_auth.py`
| Test | What it checks |
|---|---|
| `test_login_success` | Valid credentials return a JWT string |
| `test_login_wrong_password` | Wrong password → 401 |
| `test_login_unknown_email` | Unknown email → 401 |
| `test_login_inactive_user` | Deactivated account → 403 |
| `test_protected_route_requires_token` | No token → 401 |
| `test_expired_or_invalid_token` | Garbage token → 401 |

#### `test_users.py`
| Test | What it checks |
|---|---|
| `test_register_creates_viewer` | New users get `viewer` role, `is_active=true` |
| `test_register_duplicate_email` | Same email twice → 409 |
| `test_register_short_password` | Password under 8 chars → 422 |
| `test_get_me` | Authenticated user retrieves their own profile |
| `test_list_users_requires_admin` | Viewer cannot list users → 403 |
| `test_list_users_as_admin` | Admin can list all users |
| `test_update_role_as_admin` | Admin promotes viewer → analyst |
| `test_update_role_requires_admin` | Non-admin role change → 403 |
| `test_deactivate_user` | Admin sets `is_active=false` |
| `test_get_nonexistent_user` | Unknown ID → 404 |

#### `test_transactions.py`
| Test | What it checks |
|---|---|
| `test_analyst_can_create` | Analyst creates a transaction successfully |
| `test_viewer_cannot_create` | Viewer create attempt → 403 |
| `test_create_negative_amount_rejected` | Negative amount → 422 |
| `test_create_invalid_type_rejected` | Type other than income/expense → 422 |
| `test_viewer_can_list_own_transactions` | Viewer list returns only their own (zero here) |
| `test_analyst_sees_only_own_transactions` | Two analysts cannot see each other's records |
| `test_admin_sees_all_transactions` | Admin list returns records from all users |
| `test_get_transaction_not_found` | Unknown ID → 404 |
| `test_cannot_access_other_users_transaction` | Accessing another user's record → 403 |
| `test_filter_by_type` | `?type=income` returns only income records |
| `test_filter_by_category` | `?category=free` does case-insensitive partial match |
| `test_filter_by_date_range` | `?date_from=` excludes earlier transactions |
| `test_pagination` | `skip` and `limit` page results; `total` reflects full count |
| `test_update_transaction` | Analyst updates their own transaction's fields |
| `test_viewer_cannot_update` | Viewer update attempt → 403 |
| `test_analyst_cannot_update_others_transaction` | Cross-user update → 403 |
| `test_delete_transaction` | Delete returns 204; subsequent GET returns 404 |
| `test_viewer_cannot_delete` | Viewer delete attempt → 403 |
| `test_admin_can_delete_any_transaction` | Admin deletes another user's transaction |

#### `test_dashboard.py`
| Test | What it checks |
|---|---|
| `test_viewer_cannot_access_dashboard` | Viewer → 403 |
| `test_dashboard_totals` | income, expense, net, and count are correct |
| `test_dashboard_category_breakdown` | Amounts and counts grouped per category |
| `test_dashboard_monthly_trends` | Income/expense bucketed by year+month |
| `test_dashboard_date_filter` | `?date_from=` restricts which records are aggregated |
| `test_analyst_only_sees_own_dashboard` | Analyst dashboard scoped to their own data |
| `test_admin_sees_all_in_dashboard` | Admin dashboard aggregates all users |
| `test_empty_dashboard` | No transactions → zeros and empty lists, no errors |

### Manual testing via Swagger UI

1. Start the server: `uvicorn main:app --reload`
2. Open **http://localhost:8000/docs**
3. Click **Authorize** (top right), enter `admin@example.com` / `changeme123`, click Authorize
4. All endpoints are now unlocked — expand any route and click **Try it out**

### Manual testing via curl

```bash
# Start server in one terminal
uvicorn main:app --reload

# In another terminal — get a token
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -d "username=admin@example.com&password=changeme123" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Register a new user
curl -X POST http://localhost:8000/users \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","password":"password123","full_name":"Alice"}'

# Promote alice to analyst (get her ID from the register response)
curl -X PATCH http://localhost:8000/users/2/role \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"role":"analyst"}'

# Create a transaction
curl -X POST http://localhost:8000/transactions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"amount":2500,"type":"income","category":"Salary","transaction_date":"2026-03-01"}'

# List with filters
curl "http://localhost:8000/transactions?type=income&date_from=2026-01-01" \
  -H "Authorization: Bearer $TOKEN"

# Dashboard summary
curl http://localhost:8000/dashboard/summary \
  -H "Authorization: Bearer $TOKEN"

# Dashboard filtered by month
curl "http://localhost:8000/dashboard/summary?date_from=2026-03-01&date_to=2026-03-31" \
  -H "Authorization: Bearer $TOKEN"
```

## Assumptions and Tradeoffs

1. **Open registration** — Any user can self-register with `POST /users`. They receive the `viewer` role and must be promoted by an admin. In a real product this might be invite-only.

2. **Transaction ownership** — Only the creating user (or an admin) can see or modify a transaction. Ownership check happens inside the query (not in application code after fetch) to prevent IDOR.

3. **JWT carries `role` but role is re-fetched** — The DB user is loaded on every authenticated request so deactivating an account takes effect immediately without waiting for token expiry.

4. **SQLite** — Fine for local development and evaluation. Switch to PostgreSQL by changing `DATABASE_URL`; no other code changes needed.

5. **No soft delete** — Transactions are hard-deleted. Adding a `deleted_at` column and filtering it out everywhere would be a straightforward extension.

6. **Dashboard scoping** — Analysts see only their own data; admins see everything. This is enforced at the query level, same as transactions.

## Quick Test Flow

```bash
# 1. Start server
uvicorn main:app --reload

# 2. Login as admin
curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"changeme123"}' | jq .

# 3. Use the returned token in subsequent requests
TOKEN="<paste token here>"

# 4. Create a transaction (as admin, who also has analyst privileges)
curl -s -X POST http://localhost:8000/transactions \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"amount":2500,"type":"income","category":"Salary","transaction_date":"2026-03-01"}' | jq .

# 5. View dashboard summary
curl -s http://localhost:8000/dashboard/summary \
  -H "Authorization: Bearer $TOKEN" | jq .
```

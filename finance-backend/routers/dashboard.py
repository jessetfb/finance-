from datetime import date
from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import case, extract, func

from dependencies import CurrentUser, DBSession, RequireAnalystOrAbove
from models import Role, Transaction, TransactionType
from schemas import CategoryBreakdown, DashboardSummary, MonthlyTrend

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary, dependencies=[RequireAnalystOrAbove])
def get_summary(
    db: DBSession,
    current_user: CurrentUser,
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
):
    query = db.query(Transaction)

    if current_user.role != Role.admin:
        query = query.filter(Transaction.owner_id == current_user.id)
    if date_from:
        query = query.filter(Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(Transaction.transaction_date <= date_to)

    # ── Overall totals ────────────────────────────────────────────────────────
    totals = query.with_entities(
        func.sum(
            case((Transaction.type == TransactionType.income, Transaction.amount), else_=0)
        ).label("total_income"),
        func.sum(
            case((Transaction.type == TransactionType.expense, Transaction.amount), else_=0)
        ).label("total_expense"),
        func.count(Transaction.id).label("count"),
    ).one()

    total_income = float(totals.total_income or 0)
    total_expense = float(totals.total_expense or 0)

    # ── Per-category breakdown ─────────────────────────────────────────────────
    cat_rows = (
        query.with_entities(
            Transaction.category,
            func.sum(Transaction.amount).label("total"),
            func.count(Transaction.id).label("count"),
        )
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
        .all()
    )
    category_breakdown = [
        CategoryBreakdown(category=r.category, total=float(r.total), count=r.count)
        for r in cat_rows
    ]

    # ── Monthly income vs expense trends ──────────────────────────────────────
    trend_rows = (
        query.with_entities(
            extract("year", Transaction.transaction_date).label("year"),
            extract("month", Transaction.transaction_date).label("month"),
            func.sum(
                case((Transaction.type == TransactionType.income, Transaction.amount), else_=0)
            ).label("income"),
            func.sum(
                case((Transaction.type == TransactionType.expense, Transaction.amount), else_=0)
            ).label("expense"),
        )
        .group_by("year", "month")
        .order_by("year", "month")
        .all()
    )
    monthly_trends = [
        MonthlyTrend(
            year=int(r.year),
            month=int(r.month),
            income=float(r.income or 0),
            expense=float(r.expense or 0),
            net=float((r.income or 0) - (r.expense or 0)),
        )
        for r in trend_rows
    ]

    return DashboardSummary(
        total_income=total_income,
        total_expense=total_expense,
        net=total_income - total_expense,
        transaction_count=int(totals.count),
        date_from=date_from,
        date_to=date_to,
        category_breakdown=category_breakdown,
        monthly_trends=monthly_trends,
    )

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from dependencies import CurrentUser, DBSession, RequireAnalystOrAbove, RequireAnyRole
from models import Role, Transaction, TransactionType
from schemas import (
    TransactionCreate,
    TransactionListResponse,
    TransactionResponse,
    TransactionUpdate,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _get_or_404(db: DBSession, tx_id: int, current_user: CurrentUser) -> Transaction:
    tx = db.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    # Admins see all; others only see their own
    if current_user.role != Role.admin and tx.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return tx


@router.post(
    "",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[RequireAnalystOrAbove],
)
def create_transaction(payload: TransactionCreate, db: DBSession, current_user: CurrentUser):
    tx = Transaction(**payload.model_dump(), owner_id=current_user.id)
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


@router.get("", response_model=TransactionListResponse, dependencies=[RequireAnyRole])
def list_transactions(
    db: DBSession,
    current_user: CurrentUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    type: Optional[TransactionType] = Query(default=None),
    category: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None, description="YYYY-MM-DD"),
    date_to: Optional[str] = Query(default=None, description="YYYY-MM-DD"),
):
    query = db.query(Transaction)

    if current_user.role != Role.admin:
        query = query.filter(Transaction.owner_id == current_user.id)

    if type:
        query = query.filter(Transaction.type == type)
    if category:
        query = query.filter(Transaction.category.ilike(f"%{category}%"))
    if date_from:
        query = query.filter(Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(Transaction.transaction_date <= date_to)

    total = query.count()
    items = query.order_by(Transaction.transaction_date.desc()).offset(skip).limit(limit).all()
    return TransactionListResponse(total=total, items=items)


@router.get("/{tx_id}", response_model=TransactionResponse, dependencies=[RequireAnyRole])
def get_transaction(tx_id: int, db: DBSession, current_user: CurrentUser):
    return _get_or_404(db, tx_id, current_user)


@router.put(
    "/{tx_id}",
    response_model=TransactionResponse,
    dependencies=[RequireAnalystOrAbove],
)
def update_transaction(
    tx_id: int,
    payload: TransactionUpdate,
    db: DBSession,
    current_user: CurrentUser,
):
    tx = _get_or_404(db, tx_id, current_user)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tx, field, value)
    db.commit()
    db.refresh(tx)
    return tx


@router.delete(
    "/{tx_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireAnalystOrAbove],
)
def delete_transaction(tx_id: int, db: DBSession, current_user: CurrentUser):
    tx = _get_or_404(db, tx_id, current_user)
    db.delete(tx)
    db.commit()

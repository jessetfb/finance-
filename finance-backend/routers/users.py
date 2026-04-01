from fastapi import APIRouter, HTTPException, status

from auth import hash_password
from dependencies import CurrentUser, DBSession, RequireAdmin
from models import User
from schemas import UserCreate, UserResponse, UserRoleUpdate, UserStatusUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserCreate, db: DBSession):
    """Open registration — new users always start with the 'viewer' role."""
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/me", response_model=UserResponse)
def get_me(current_user: CurrentUser):
    return current_user


@router.get("", response_model=list[UserResponse], dependencies=[RequireAdmin])
def list_users(db: DBSession, skip: int = 0, limit: int = 100):
    return db.query(User).offset(skip).limit(limit).all()


@router.get("/{user_id}", response_model=UserResponse, dependencies=[RequireAdmin])
def get_user(user_id: int, db: DBSession):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.patch("/{user_id}/role", response_model=UserResponse, dependencies=[RequireAdmin])
def update_user_role(user_id: int, payload: UserRoleUpdate, db: DBSession):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.role = payload.role
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}/status", response_model=UserResponse, dependencies=[RequireAdmin])
def update_user_status(user_id: int, payload: UserStatusUpdate, db: DBSession):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return user

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from auth import hash_password
from config import settings
from database import Base, SessionLocal, engine
from models import Role, User
from routers import auth as auth_router
from routers import dashboard, transactions, users


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create all tables
    Base.metadata.create_all(bind=engine)

    # Seed default admin account if none exists
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.role == Role.admin).first():
            db.add(User(
                email=settings.FIRST_ADMIN_EMAIL,
                hashed_password=hash_password(settings.FIRST_ADMIN_PASSWORD),
                full_name="System Admin",
                role=Role.admin,
            ))
            db.commit()
    finally:
        db.close()

    yield


app = FastAPI(
    title="Finance Backend API",
    description="Financial records management with role-based access control.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(users.router)
app.include_router(transactions.router)
app.include_router(dashboard.router)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}

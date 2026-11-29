from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas import AuthOut, UserCreate, LoginRequest
from app.services.auth import register_user, login_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthOut, status_code=201)
def register(data: UserCreate, db: Session = Depends(get_db)):
    return register_user(db, data)


@router.post("/login", response_model=AuthOut)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    return login_user(db, data)

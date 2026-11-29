from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from app.models import User
from app.schemas import AuthOut
from app.core.security import create_access_token, hash_password, verify_password
from app.repositories.users import find_by_email
from app.services.users import user_out


SDU_EMAIL_DOMAIN = "sdu.edu.kz"


def register_user(db, data):
    email = str(data.email).strip().lower()
    if email.rsplit("@", 1)[-1] != SDU_EMAIL_DOMAIN:
        raise HTTPException(422, f"Use an @{SDU_EMAIL_DOMAIN} email address to register")
    if find_by_email(db, email):
        raise HTTPException(409, "Email is already registered")
    user = User(
        full_name=data.full_name,
        email=email,
        password_hash=hash_password(data.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Email is already registered") from exc
    db.refresh(user)
    return AuthOut(access_token=create_access_token(user.id), user=user_out(user))


def login_user(db, data):
    user = find_by_email(db, str(data.email))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return AuthOut(access_token=create_access_token(user.id), user=user_out(user))


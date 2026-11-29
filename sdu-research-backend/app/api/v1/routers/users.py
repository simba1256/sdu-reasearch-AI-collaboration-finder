from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models import User
from app.schemas import UserOut, InterestsIn
from app.api.dependencies import get_current_user
from app.services.users import user_out, save_interests

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.put("/me/interests", response_model=UserOut)
def interests(
    data: InterestsIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return save_interests(db, user, data.interests)

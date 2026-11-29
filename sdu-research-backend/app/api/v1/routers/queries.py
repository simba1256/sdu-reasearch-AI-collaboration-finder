from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models import User
from app.schemas import QueryIn, QueryOut
from app.api.dependencies import get_current_user
from app.repositories.users import recent_queries
from app.services.queries import save_query

router = APIRouter(prefix="/research-queries", tags=["research queries"])


@router.post("", response_model=QueryOut, status_code=201)
def create_query(
    data: QueryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return save_query(db, user.id, data.text)


@router.get("", response_model=list[QueryOut])
def list_queries(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return recent_queries(db, user.id)

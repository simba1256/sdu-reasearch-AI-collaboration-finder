from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models import CollaborationRequest, MatchReview, Researcher, User

router = APIRouter(tags=["collaboration"])


class RequestIn(BaseModel):
    researcher_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=1000)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a message")
        return value.strip()


class ResponseIn(BaseModel):
    status: Literal["accepted", "declined"]


@router.get("/recommendation-history")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db),
            offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    rows = db.execute(select(MatchReview, Researcher).join(Researcher, Researcher.id == MatchReview.researcher_id)
        .where(MatchReview.user_id == user.id, Researcher.is_demo.is_(False))
        .order_by(MatchReview.reviewed_at.desc().nulls_last(), MatchReview.id.desc()).offset(offset).limit(limit + 1)).all()
    return {
        "items": [{"id": review.id, "researcherId": researcher.id, "name": researcher.name,
                   "decision": review.decision, "researchIdea": review.research_idea,
                   "reviewedAt": review.reviewed_at} for review, researcher in rows[:limit]],
        "hasMore": len(rows) > limit,
    }


@router.get("/collaboration-requests")
def requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    requests = db.scalars(select(CollaborationRequest).where(or_(
        CollaborationRequest.sender_id == user.id, CollaborationRequest.recipient_id == user.id,
    )).order_by(CollaborationRequest.created_at.desc(), CollaborationRequest.id.desc())).all()
    people = {item.recipient_id if item.sender_id == user.id else item.sender_id for item in requests}
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(people))).all()) if people else {}
    return [{
        "id": item.id, "status": item.status, "message": item.message, "createdAt": item.created_at,
        "direction": "sent" if item.sender_id == user.id else "received",
        "name": names.get(item.recipient_id if item.sender_id == user.id else item.sender_id, "Researcher"),
    } for item in requests]


@router.post("/collaboration-requests", status_code=201)
def send(data: RequestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = db.get(Researcher, data.researcher_id)
    if target is None or target.is_demo:
        raise HTTPException(404, "Researcher not found")
    if target.user_id is None or target.user_id == user.id:
        raise HTTPException(422, "This researcher can’t receive a collaboration request")
    item = CollaborationRequest(sender_id=user.id, recipient_id=target.user_id, message=data.message)
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "You already sent a request to this researcher.") from exc
    return {"id": item.id, "status": item.status}


@router.put("/collaboration-requests/{request_id}")
def respond(request_id: int, data: ResponseIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    changed = db.execute(update(CollaborationRequest).where(
        CollaborationRequest.id == request_id, CollaborationRequest.recipient_id == user.id,
        CollaborationRequest.status == "pending",
    ).values(status=data.status).returning(CollaborationRequest.id)).scalar_one_or_none()
    if changed is None:
        item = db.get(CollaborationRequest, request_id)
        if item is None or item.recipient_id != user.id:
            raise HTTPException(404, "Request not found")
        if item.status != data.status:
            raise HTTPException(409, "This request has already been answered.")
    db.commit()
    return {"status": data.status}

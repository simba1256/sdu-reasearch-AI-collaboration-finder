from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MatchReview, Researcher, Selection
from app.models.entities import utc_now


def list_researchers(db: Session):
    return list(db.scalars(select(Researcher).where(Researcher.is_demo.is_(False)).order_by(Researcher.id)))


def upsert(db, model, values, key):
    if db.bind.dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    statement = insert(model).values(**values)
    db.execute(statement.on_conflict_do_update(
        index_elements=key,
        set_={column: statement.excluded[column] for column in values if column not in key},
    ))


def save_decision(db, user_id, researcher_id, decision, session_id=None, research_idea=None):
    candidate = {"user_id": user_id, "researcher_id": researcher_id}
    if decision == "connect":
        upsert(db, Selection, {**candidate, "decision": decision}, ["user_id", "researcher_id"])
    if session_id is not None:
        upsert(db, MatchReview, {
            **candidate, "session_id": session_id, "decision": decision,
            "research_idea": research_idea, "reviewed_at": utc_now(),
        }, ["user_id", "session_id", "researcher_id"])
    db.commit()

from sqlalchemy import select
from app.models import User, ResearchQuery


def find_by_email(db, email):
    return db.scalar(select(User).where(User.email == email.strip().lower()))


def recent_queries(db, user_id):
    return list(
        db.scalars(
            select(ResearchQuery)
            .where(ResearchQuery.user_id == user_id)
            .order_by(ResearchQuery.created_at.desc(), ResearchQuery.id.desc())
            .limit(50)
        )
    )

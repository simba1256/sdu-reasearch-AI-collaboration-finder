from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.entities import utc_now


class MatchReview(Base):
    __tablename__ = "match_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "session_id", "researcher_id", name="uq_match_review"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    researcher_id: Mapped[int] = mapped_column(ForeignKey("researchers.id", ondelete="CASCADE"))
    session_id: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(10))
    research_idea: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utc_now)


class CollaborationRequest(Base):
    __tablename__ = "collaboration_requests"
    __table_args__ = (
        UniqueConstraint("sender_id", "recipient_id", name="uq_collaboration_pair"),
        CheckConstraint("sender_id <> recipient_id", name="ck_collaboration_distinct_users"),
        CheckConstraint("status IN ('pending', 'accepted', 'declined')", name="ck_collaboration_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

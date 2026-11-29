from datetime import datetime
from sqlalchemy import ForeignKey, String, JSON, UniqueConstraint, DateTime, Text
from app.models.entities import utc_now
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class Researcher(Base):
    __tablename__ = "researchers"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), unique=True)
    demo_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    share_contact_email: Mapped[bool] = mapped_column(default=False)
    is_demo: Mapped[bool] = mapped_column(default=False)
    source_identifiers: Mapped[list] = mapped_column(JSON, default=list)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    expertise_tags: Mapped[list] = mapped_column(JSON, default=list)
    name: Mapped[str] = mapped_column(String(120))
    institution: Mapped[str] = mapped_column(String(200), default="SDU University")
    department: Mapped[str] = mapped_column(String(200))
    areas: Mapped[list] = mapped_column(JSON)
    publications: Mapped[list] = mapped_column(JSON)
    expertise: Mapped[str] = mapped_column(String(500))
    bio: Mapped[str] = mapped_column(String(2000))


class Selection(Base):
    __tablename__ = "selections"
    __table_args__ = (
        UniqueConstraint("user_id", "researcher_id", name="uq_selection"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    researcher_id: Mapped[int] = mapped_column(
        ForeignKey("researchers.id", ondelete="CASCADE")
    )
    decision: Mapped[str] = mapped_column(String(10))
    session_id: Mapped[str | None] = mapped_column(String(64), index=True)


class AcademicIdentity(Base):
    __tablename__ = "academic_identities"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_identity_user_provider"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(40))
    verified_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    ownership_verified: Mapped[bool] = mapped_column(default=False)
    record_found: Mapped[bool] = mapped_column(default=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_import_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthState(Base):
    __tablename__ = "oauth_states"
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ImportRun(Base):
    __tablename__ = "import_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    imported_count: Mapped[int] = mapped_column(default=0)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

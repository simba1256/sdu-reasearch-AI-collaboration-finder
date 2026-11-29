"""Collaboration requests, recommendation history and profile contact preferences."""

from alembic import op
import sqlalchemy as sa

revision = "0005_collaboration"
down_revision = "0004_sprint5"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_admin", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("researchers", sa.Column("share_contact_email", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table("match_reviews",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("researcher_id", sa.Integer, sa.ForeignKey("researchers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("decision", sa.String(10), nullable=False),
        sa.Column("research_idea", sa.Text),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "session_id", "researcher_id", name="uq_match_review"),
    )
    op.create_index("ix_match_reviews_user_id", "match_reviews", ["user_id"])
    op.create_table("collaboration_requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("sender_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("sender_id", "recipient_id", name="uq_collaboration_pair"),
        sa.CheckConstraint("sender_id <> recipient_id", name="ck_collaboration_distinct_users"),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'declined')", name="ck_collaboration_status"),
    )
    op.create_index("ix_collaboration_requests_sender_id", "collaboration_requests", ["sender_id"])
    op.create_index("ix_collaboration_requests_recipient_id", "collaboration_requests", ["recipient_id"])

    # Remove seeded rows and their dependent saves even on SQLite deployments without FK enforcement.
    demos = "SELECT id FROM researchers WHERE user_id IS NULL AND is_demo = true"
    op.execute(f"DELETE FROM selections WHERE researcher_id IN ({demos})")
    op.execute(f"DELETE FROM researchers WHERE id IN ({demos})")
    op.execute("""
        INSERT INTO match_reviews (user_id, researcher_id, session_id, decision)
        SELECT user_id, researcher_id, session_id, decision
        FROM selections WHERE session_id IS NOT NULL AND decision IN ('connect', 'pass')
    """)


def downgrade():
    op.drop_table("collaboration_requests")
    op.drop_table("match_reviews")
    op.drop_column("researchers", "share_contact_email")
    op.drop_column("users", "is_admin")

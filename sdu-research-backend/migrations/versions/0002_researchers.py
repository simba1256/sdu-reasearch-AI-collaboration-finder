"""Researcher directory and saved decisions."""

from alembic import op
import sqlalchemy as sa

revision = "0002_researchers"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "researchers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("department", sa.String(200), nullable=False),
        sa.Column("areas", sa.JSON(), nullable=False),
        sa.Column("publications", sa.JSON(), nullable=False),
        sa.Column("expertise", sa.String(500), nullable=False),
        sa.Column("bio", sa.String(2000), nullable=False),
    )
    op.create_table(
        "selections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "researcher_id",
            sa.Integer(),
            sa.ForeignKey("researchers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(10), nullable=False),
        sa.UniqueConstraint("user_id", "researcher_id", name="uq_selection"),
    )
    op.create_index("ix_selections_user_id", "selections", ["user_id"])


def downgrade():
    op.drop_table("selections")
    op.drop_table("researchers")

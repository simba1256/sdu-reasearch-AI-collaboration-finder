"""Sprint 5: institution and session feedback."""
from alembic import op
import sqlalchemy as sa
revision = '0004_sprint5'
down_revision = '0003_academic'
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table('researchers') as batch:
        batch.add_column(sa.Column('institution', sa.String(200), nullable=False, server_default='SDU University'))
    # Legacy external imports did not collect affiliation. Do not label them as SDU.
    op.execute("UPDATE researchers SET institution = '' WHERE user_id IS NULL AND is_demo = false")
    with op.batch_alter_table('selections') as batch:
        batch.add_column(sa.Column('session_id', sa.String(64), nullable=True))
        batch.create_index('ix_selections_session_id', ['session_id'])

def downgrade():
    with op.batch_alter_table('selections') as batch:
        batch.drop_index('ix_selections_session_id')
        batch.drop_column('session_id')
    with op.batch_alter_table('researchers') as batch:
        batch.drop_column('institution')

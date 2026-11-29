"""Academic identifiers, NLP metadata, OAuth state and import audit."""
from alembic import op
import sqlalchemy as sa
revision = '0003_academic'
down_revision = '0002_researchers'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('researchers') as batch:
        batch.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_researcher_user', 'users', ['user_id'], ['id'], ondelete='SET NULL')
        batch.create_unique_constraint('uq_researcher_user', ['user_id'])
        batch.add_column(sa.Column('demo_key', sa.String(80), nullable=True))
        batch.create_unique_constraint('uq_researcher_demo_key', ['demo_key'])
        # All legacy profiles came from the original six-row demo seed.
        batch.add_column(sa.Column('is_demo', sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column('source_identifiers', sa.JSON(), nullable=False, server_default='[]'))
        batch.add_column(sa.Column('keywords', sa.JSON(), nullable=False, server_default='[]'))
        batch.add_column(sa.Column('expertise_tags', sa.JSON(), nullable=False, server_default='[]'))
    with op.batch_alter_table('researchers') as batch:
        batch.alter_column('is_demo', server_default=sa.false())
    op.create_table('academic_identities',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(20), nullable=False), sa.Column('external_id', sa.String(40), nullable=False),
        sa.Column('verified_key', sa.String(80), unique=True),
        sa.Column('ownership_verified', sa.Boolean(), nullable=False), sa.Column('record_found', sa.Boolean(), nullable=False),
        sa.Column('linked_at', sa.DateTime(timezone=True), nullable=False), sa.Column('last_import_at', sa.DateTime(timezone=True)),
        sa.UniqueConstraint('user_id', 'provider', name='uq_identity_user_provider'))
    op.create_index('ix_academic_identities_user_id', 'academic_identities', ['user_id'])
    op.create_table('oauth_states', sa.Column('state_hash', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('import_runs', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(20), nullable=False), sa.Column('status', sa.String(20), nullable=False),
        sa.Column('imported_count', sa.Integer(), nullable=False), sa.Column('warnings', sa.JSON(), nullable=False),
        sa.Column('error', sa.Text()), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_import_runs_user_id', 'import_runs', ['user_id'])


def downgrade():
    for table in ['import_runs', 'oauth_states', 'academic_identities']:
        op.drop_table(table)
    with op.batch_alter_table('researchers') as batch:
        batch.drop_constraint('fk_researcher_user', type_='foreignkey')
        batch.drop_constraint('uq_researcher_user', type_='unique')
        batch.drop_constraint('uq_researcher_demo_key', type_='unique')
        for col in ['user_id', 'demo_key', 'is_demo', 'source_identifiers', 'keywords', 'expertise_tags']:
            batch.drop_column(col)

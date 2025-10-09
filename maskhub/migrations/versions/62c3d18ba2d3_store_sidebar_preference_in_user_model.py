"""Store sidebar preference in user model

Revision ID: 62c3d18ba2d3
Revises: 20b3d8e7ce71
Create Date: 2024-03-13 18:59:26.232559

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '62c3d18ba2d3'
down_revision = '20b3d8e7ce71'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('maskhub_user', schema=None) as batch_op:
        batch_op.add_column(sa.Column('sidebar_preference', sa.String(), nullable=False, server_default="auto"))


def downgrade():
    with op.batch_alter_table('maskhub_user', schema=None) as batch_op:
        batch_op.drop_column('sidebar_preference')

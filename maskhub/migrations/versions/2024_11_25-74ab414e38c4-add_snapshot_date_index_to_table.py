"""add_snapshot_date_index_to_table

Revision ID: 74ab414e38c4
Revises: ee5a6bac3a8c
Create Date: 2024-11-25 00:41:06.282306

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import (
    text,
    Column,
    DateTime,
    Float, Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    INTEGER,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
)


# revision identifiers, used by Alembic.
revision = '74ab414e38c4'
down_revision = 'ee5a6bac3a8c'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('test_request_dispatcher_view_snapshot', schema=None) as batch_op:
        batch_op.create_index(op.f("ix_snapshot_date"),['snapshot_date'], unique=False)


def downgrade():
    with op.batch_alter_table('test_request_dispatcher_view_snapshot', schema=None) as batch_op:
        batch_op.drop_index('ix_snapshot_date')

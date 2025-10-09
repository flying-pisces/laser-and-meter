"""remove_check_constraint_from_measurement

Revision ID: 7932d3fe4034
Revises: 83a95a7fe9de
Create Date: 2024-09-03 10:34:40.337242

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
revision = '7932d3fe4034'
down_revision = '83a95a7fe9de'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("measurement", schema=None) as batch_op:
        batch_op.drop_constraint("is_bad_is_por_one_flag_check", type_="check")


def downgrade():
    with op.batch_alter_table("measurement", schema=None) as batch_op:
        batch_op.create_check_constraint(
            "is_bad_is_por_one_flag_check",
            "(is_bad = False AND is_por = False) OR (is_bad = True AND is_por = False) OR (is_bad = False AND is_por = True)",
        )

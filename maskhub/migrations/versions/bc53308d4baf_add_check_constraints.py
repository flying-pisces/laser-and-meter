"""add_check_constraints

Revision ID: bc53308d4baf
Revises: 6d4d02c64810
Create Date: 2024-08-15 20:09:28.351219

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import (
    text,
    Column,
    DateTime,
    Float,
    Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    INTEGER,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
)


# revision identifiers, used by Alembic.
revision = "bc53308d4baf"
down_revision = "6d4d02c64810"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("measurement", schema=None) as batch_op:
        batch_op.create_check_constraint(
            "is_bad_is_por_one_flag_check",
            "(is_bad = False AND is_por = False) OR (is_bad = True AND is_por = False) OR (is_bad = False AND is_por = True)",
        )

    with op.batch_alter_table("coord_radius_map", schema=None) as batch_op:
        batch_op.create_check_constraint("num_indices", "num_indices IN (1, 2)")


def downgrade():
    with op.batch_alter_table("measurement", schema=None) as batch_op:
        batch_op.drop_constraint("is_bad_is_por_one_flag_check", type_="check")

    with op.batch_alter_table("coord_radius_map", schema=None) as batch_op:
        batch_op.drop_constraint("num_indices", type_="check")

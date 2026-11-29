"""instrument cap_class (Large / Mid / Small)

Revision ID: 0013
Revises: 0012
"""
import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("instruments", sa.Column("cap_class", sa.String(8)))
    op.create_check_constraint(
        "ck_instruments_cap_class", "instruments",
        "cap_class IS NULL OR cap_class IN ('Large', 'Mid', 'Small')")


def downgrade():
    op.drop_constraint("ck_instruments_cap_class", "instruments", type_="check")
    op.drop_column("instruments", "cap_class")

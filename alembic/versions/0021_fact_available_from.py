"""facts.available_from: the date the figure became public (filing date), when the source states it.

Revision ID: 0021
Revises: 0020
"""
import sqlalchemy as sa
from alembic import op

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("facts", sa.Column("available_from", sa.Date()))


def downgrade():
    op.drop_column("facts", "available_from")

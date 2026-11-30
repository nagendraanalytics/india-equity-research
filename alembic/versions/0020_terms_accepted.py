"""users.terms_accepted_at: when the person ticked the consent box at sign-up (null for older accounts).

Revision ID: 0020
Revises: 0019
"""
import sqlalchemy as sa
from alembic import op

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("users", "terms_accepted_at")

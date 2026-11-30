"""users.role: 'customer' (default) or 'admin'. Admins are set by hand, never by sign-up.

Revision ID: 0019
Revises: 0018
"""
import sqlalchemy as sa
from alembic import op

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("role", sa.String(12), nullable=False, server_default="customer"))


def downgrade():
    op.drop_column("users", "role")

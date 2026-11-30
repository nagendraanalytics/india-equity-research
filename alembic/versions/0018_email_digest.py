"""users.email_digest_opt_in and email_sent_slot: morning/evening email summaries

Revision ID: 0018
Revises: 0017
"""
import sqlalchemy as sa
from alembic import op

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email_digest_opt_in", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("email_sent_slot", sa.String(24)))


def downgrade():
    op.drop_column("users", "email_sent_slot")
    op.drop_column("users", "email_digest_opt_in")

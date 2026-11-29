"""users.digest_sent_on: last day a WhatsApp digest was sent (one per day)

Revision ID: 0017
Revises: 0016
"""
import sqlalchemy as sa
from alembic import op

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("digest_sent_on", sa.Date))


def downgrade():
    op.drop_column("users", "digest_sent_on")

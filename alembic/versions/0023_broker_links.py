"""broker_links: each person's own read-only Zerodha link (secrets stored encrypted).

Revision ID: 0023
Revises: 0022
"""
import sqlalchemy as sa
from alembic import op

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "broker_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("broker", sa.String(16), nullable=False, server_default="zerodha"),
        sa.Column("api_key_sealed", sa.Text(), nullable=False),
        sa.Column("api_secret_sealed", sa.Text(), nullable=False),
        sa.Column("access_token_sealed", sa.Text()),
        sa.Column("token_expires_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table("broker_links")

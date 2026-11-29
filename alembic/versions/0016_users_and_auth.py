"""users, login sessions, per-user watchlist

Revision ID: 0016
Revises: 0015
"""
import sqlalchemy as sa
from alembic import op

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("whatsapp_number", sa.String(20)),
        sa.Column("digest_opt_in", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    # The single shared list from 0015 has no owner; it is dropped rather than guessed at.
    op.execute("DELETE FROM watchlist")
    op.drop_constraint("watchlist_instrument_id_key", "watchlist", type_="unique")
    op.add_column("watchlist", sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False))
    op.create_unique_constraint("watchlist_user_id_instrument_id_key", "watchlist", ["user_id", "instrument_id"])


def downgrade():
    op.drop_constraint("watchlist_user_id_instrument_id_key", "watchlist", type_="unique")
    op.drop_column("watchlist", "user_id")
    op.create_unique_constraint("watchlist_instrument_id_key", "watchlist", ["instrument_id"])
    op.drop_table("auth_tokens")
    op.drop_table("users")

"""corporate_links (parent/subsidiary ties) and corporate_events (mergers, offers, delistings).

Revision ID: 0022
Revises: 0021
"""
import sqlalchemy as sa
from alembic import op

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "corporate_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("instrument_id", sa.Integer(), sa.ForeignKey("instruments.id"), nullable=False),
        sa.Column("relation", sa.String(32), nullable=False),
        sa.Column("related_name", sa.String(255), nullable=False),
        sa.Column("related_isin", sa.String(12)),
        sa.Column("ownership_pct", sa.Float()),
        sa.Column("note", sa.Text()),
        sa.Column("source_url", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("instrument_id", "relation", "related_name", name="uq_corporate_links"),
    )
    op.create_table(
        "corporate_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("instrument_id", sa.Integer(), sa.ForeignKey("instruments.id"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("event_date", sa.Date()),
        sa.Column("source_url", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("instrument_id", "kind", "title", "event_date", name="uq_corporate_events"),
    )
    op.create_index("ix_corporate_events_instrument", "corporate_events", ["instrument_id"])


def downgrade():
    op.drop_index("ix_corporate_events_instrument", table_name="corporate_events")
    op.drop_table("corporate_events")
    op.drop_table("corporate_links")

"""instrument price snapshot: last close, as-of date, 1-day and 1-month change

Revision ID: 0014
Revises: 0013
"""
import sqlalchemy as sa
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("instruments", sa.Column("last_close", sa.Float))
    op.add_column("instruments", sa.Column("price_asof", sa.Date))
    op.add_column("instruments", sa.Column("chg_1d_pct", sa.Float))
    op.add_column("instruments", sa.Column("chg_1m_pct", sa.Float))


def downgrade():
    for c in ("chg_1m_pct", "chg_1d_pct", "price_asof", "last_close"):
        op.drop_column("instruments", c)

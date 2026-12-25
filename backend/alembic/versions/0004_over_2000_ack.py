"""Add over_2000_acknowledged_at to order_confirmations.

Revision ID: 0004_over_2000_ack
Revises: 0003_ordering_mode
Create Date: 2026-12-25
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0004_over_2000_ack"
down_revision: Union[str, None] = "0003_ordering_mode"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "order_confirmations" in insp.get_table_names():
        cols = {col["name"] for col in insp.get_columns("order_confirmations")}
        if "over_2000_acknowledged_at" not in cols:
            op.add_column(
                "order_confirmations",
                sa.Column("over_2000_acknowledged_at", sa.String(length=64), nullable=True),
            )


def downgrade() -> None:
    op.drop_column("order_confirmations", "over_2000_acknowledged_at")

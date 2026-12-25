"""Add ordering_mode to user_profiles, member_label to cart_items, and veg_type/member_label to order_items.

Revision ID: 0003_ordering_mode_and_member_label
Revises: 0002_password_reset_tokens
Create Date: 2026-12-25
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_ordering_mode"
down_revision: Union[str, None] = "0002_password_reset_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if "user_profiles" in insp.get_table_names():
        cols = {col["name"] for col in insp.get_columns("user_profiles")}
        if "ordering_mode" not in cols:
            op.add_column(
                "user_profiles",
                sa.Column("ordering_mode", sa.String(length=20), nullable=False, server_default="individual"),
            )

    if "cart_items" in insp.get_table_names():
        cols = {col["name"] for col in insp.get_columns("cart_items")}
        if "member_label" not in cols:
            op.add_column(
                "cart_items",
                sa.Column("member_label", sa.String(length=80), nullable=True),
            )

    if "order_items" in insp.get_table_names():
        cols = {col["name"] for col in insp.get_columns("order_items")}
        if "veg_type" not in cols:
            op.add_column(
                "order_items",
                sa.Column("veg_type", sa.String(length=20), nullable=True),
            )
        if "member_label" not in cols:
            op.add_column(
                "order_items",
                sa.Column("member_label", sa.String(length=80), nullable=True),
            )


def downgrade() -> None:
    op.drop_column("order_items", "member_label")
    op.drop_column("order_items", "veg_type")
    op.drop_column("cart_items", "member_label")
    op.drop_column("user_profiles", "ordering_mode")

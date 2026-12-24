"""Add password_reset_tokens table and users.token_version column.

Revision ID: 0002_password_reset_tokens
Revises: 0001_initial_schema
Create Date: 2026-12-24
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_password_reset_tokens"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    user_cols = {col["name"] for col in insp.get_columns("users")}
    if "token_version" not in user_cols:
        op.add_column(
            "users",
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
        )
    if "password_reset_tokens" not in insp.get_table_names():
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column(
                "user_id",
                sa.String(length=64),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("expires_at", sa.String(length=64), nullable=False),
            sa.Column("used_at", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.String(length=64), nullable=False),
        )
        op.create_index("idx_pw_reset_user", "password_reset_tokens", ["user_id"])
        op.create_index("idx_pw_reset_hash", "password_reset_tokens", ["token_hash"])


def downgrade() -> None:
    op.drop_index("idx_pw_reset_hash", table_name="password_reset_tokens")
    op.drop_index("idx_pw_reset_user", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
    op.drop_column("users", "token_version")

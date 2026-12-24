"""Initial schema for Twiggy Genie (PostgreSQL & SQLite compatible).

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-24
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_eval", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.String(length=64), nullable=False),
    )

    op.create_table(
        "user_profiles",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("diet", sa.String(length=32), nullable=False, server_default="veg"),
        sa.Column("allergens", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("city", sa.String(length=80), nullable=False, server_default="Bengaluru"),
        sa.Column("delivery_address", sa.String(length=300), nullable=False, server_default="MG Road, Bengaluru"),
        sa.Column("lat", sa.Float(), nullable=False, server_default="12.9716"),
        sa.Column("lng", sa.Float(), nullable=False, server_default="77.5946"),
        sa.Column("default_budget", sa.Float(), nullable=True),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("max_spice_level", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("preferred_cuisines", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )

    op.create_table(
        "restaurants",
        sa.Column("id", sa.String(length=16), primary_key=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("cuisine", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lng", sa.Float(), nullable=False),
        sa.Column("rating", sa.Float(), nullable=False),
        sa.Column("open_hours", sa.String(length=40), nullable=False),
        sa.Column("is_open", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("price_band", sa.Integer(), nullable=False),
    )
    op.create_index("idx_restaurants_city", "restaurants", ["city"])
    op.create_index("idx_restaurants_cuisine", "restaurants", ["cuisine"])
    op.create_index("idx_restaurants_is_open", "restaurants", ["is_open"])

    op.create_table(
        "dishes",
        sa.Column("id", sa.String(length=16), primary_key=True),
        sa.Column("restaurant_id", sa.String(length=16), sa.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("veg_type", sa.String(length=20), nullable=False),
        sa.Column("jain_friendly", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("spice_level", sa.Integer(), nullable=False),
        sa.Column("allergens", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("price", sa.Float(), nullable=False),
        sa.Column("prep_minutes", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Float(), nullable=False),
    )
    op.create_index("idx_dishes_restaurant", "dishes", ["restaurant_id"])
    op.create_index("idx_dishes_veg_type", "dishes", ["veg_type"])
    op.create_index("idx_dishes_price", "dishes", ["price"])

    op.create_table(
        "carts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )

    op.create_table(
        "cart_items",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("cart_id", sa.String(length=64), sa.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dish_id", sa.String(length=16), sa.ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("cart_id", "dish_id", name="uq_cart_items_cart_dish"),
    )

    op.create_table(
        "order_confirmations",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cart_id", sa.String(length=64), sa.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cart_hash", sa.String(length=64), nullable=False),
        sa.Column("subtotal", sa.Float(), nullable=False),
        sa.Column("delivery_fee", sa.Float(), nullable=False),
        sa.Column("tax", sa.Float(), nullable=False),
        sa.Column("total", sa.Float(), nullable=False),
        sa.Column("eta_minutes", sa.Integer(), nullable=False),
        sa.Column("requires_over_2000_ack", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.String(length=64), nullable=False),
        sa.Column("consumed_at", sa.String(length=64), nullable=True),
        sa.Column("invalidated_at", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.String(length=64), nullable=False),
    )
    op.create_index("idx_confirmations_user", "order_confirmations", ["user_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), sa.ForeignKey("restaurants.id"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PLACED"),
        sa.Column("subtotal", sa.Float(), nullable=False),
        sa.Column("delivery_fee", sa.Float(), nullable=False),
        sa.Column("tax", sa.Float(), nullable=False),
        sa.Column("total", sa.Float(), nullable=False),
        sa.Column("eta_minutes", sa.Integer(), nullable=False),
        sa.Column("delivery_address", sa.String(length=300), nullable=False),
        sa.Column("delivery_lat", sa.Float(), nullable=False),
        sa.Column("delivery_lng", sa.Float(), nullable=False),
        sa.Column("confirmation_id", sa.String(length=128), nullable=False, unique=True),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("idx_orders_user", "orders", ["user_id"])
    op.create_index("idx_orders_status", "orders", ["status"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("order_id", sa.String(length=64), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dish_id", sa.String(length=16), sa.ForeignKey("dishes.id"), nullable=False),
        sa.Column("dish_name", sa.String(length=180), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.Column("line_total", sa.Float(), nullable=False),
    )

    op.create_table(
        "order_status_history",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("order_id", sa.String(length=64), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.String(length=64), nullable=False),
    )
    op.create_index("idx_order_history_order", "order_status_history", ["order_id"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False, server_default="New Genie Chat"),
        sa.Column("created_at", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.String(length=64), nullable=False),
    )
    op.create_index("idx_conversations_user", "conversations", ["user_id"])

    op.create_table(
        "messages",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("conversation_id", sa.String(length=64), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tool_calls", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.String(length=64), nullable=False),
    )
    op.create_index("idx_messages_conv", "messages", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("idx_messages_conv", table_name="messages")
    op.drop_table("messages")
    op.drop_index("idx_conversations_user", table_name="conversations")
    op.drop_table("conversations")
    op.drop_index("idx_order_history_order", table_name="order_status_history")
    op.drop_table("order_status_history")
    op.drop_table("order_items")
    op.drop_index("idx_orders_status", table_name="orders")
    op.drop_index("idx_orders_user", table_name="orders")
    op.drop_table("orders")
    op.drop_index("idx_confirmations_user", table_name="order_confirmations")
    op.drop_table("order_confirmations")
    op.drop_table("cart_items")
    op.drop_table("carts")
    op.drop_index("idx_dishes_price", table_name="dishes")
    op.drop_index("idx_dishes_veg_type", table_name="dishes")
    op.drop_index("idx_dishes_restaurant", table_name="dishes")
    op.drop_table("dishes")
    op.drop_index("idx_restaurants_is_open", table_name="restaurants")
    op.drop_index("idx_restaurants_cuisine", table_name="restaurants")
    op.drop_index("idx_restaurants_city", table_name="restaurants")
    op.drop_table("restaurants")
    op.drop_table("user_preferences")
    op.drop_table("user_profiles")
    op.drop_table("users")

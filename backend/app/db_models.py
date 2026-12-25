from sqlalchemy import (
    Boolean,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 Declarative Base shared by PostgreSQL and SQLite."""
    pass


class UserTable(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True)
    email = Column(String(255), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_eval = Column(Integer, nullable=False, default=0, server_default="0")
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(String(64), nullable=False)


class UserProfileTable(Base):
    __tablename__ = "user_profiles"

    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    diet = Column(String(32), nullable=False, default="veg")
    ordering_mode = Column(String(20), nullable=False, default="individual", server_default="individual")
    allergens = Column(Text, nullable=False, default="[]")
    city = Column(String(80), nullable=False, default="Bengaluru")
    delivery_address = Column(String(300), nullable=False, default="MG Road, Bengaluru")
    lat = Column(Float, nullable=False, default=12.9716)
    lng = Column(Float, nullable=False, default=77.5946)
    default_budget = Column(Float, nullable=True)
    updated_at = Column(String(64), nullable=False)


class UserPreferenceTable(Base):
    __tablename__ = "user_preferences"

    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    max_spice_level = Column(Integer, nullable=False, default=5)
    preferred_cuisines = Column(Text, nullable=False, default="[]")
    notes = Column(Text, nullable=False, default="")
    updated_at = Column(String(64), nullable=False)


class RestaurantTable(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        Index("idx_restaurants_city", "city"),
        Index("idx_restaurants_cuisine", "cuisine"),
        Index("idx_restaurants_is_open", "is_open"),
    )

    id = Column(String(16), primary_key=True)
    name = Column(String(150), nullable=False)
    city = Column(String(80), nullable=False)
    cuisine = Column(String(80), nullable=False)
    description = Column(Text, nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    rating = Column(Float, nullable=False)
    open_hours = Column(String(40), nullable=False)
    is_open = Column(Integer, nullable=False, default=1)
    price_band = Column(Integer, nullable=False)


class DishTable(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        Index("idx_dishes_restaurant", "restaurant_id"),
        Index("idx_dishes_veg_type", "veg_type"),
        Index("idx_dishes_price", "price"),
    )

    id = Column(String(16), primary_key=True)
    restaurant_id = Column(String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(180), nullable=False)
    veg_type = Column(String(20), nullable=False)
    jain_friendly = Column(Integer, nullable=False, default=0)
    spice_level = Column(Integer, nullable=False)
    allergens = Column(Text, nullable=False, default="[]")
    price = Column(Float, nullable=False)
    prep_minutes = Column(Integer, nullable=False)
    rating = Column(Float, nullable=False)


class CartTable(Base):
    __tablename__ = "carts"

    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    created_at = Column(String(64), nullable=False)
    updated_at = Column(String(64), nullable=False)


class CartItemTable(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id", name="uq_cart_items_cart_dish"),
    )

    id = Column(String(64), primary_key=True)
    cart_id = Column(String(64), ForeignKey("carts.id", ondelete="CASCADE"), nullable=False)
    dish_id = Column(String(16), ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Float, nullable=False)
    member_label = Column(String(80), nullable=True)
    created_at = Column(String(64), nullable=False)


class OrderConfirmationTable(Base):
    __tablename__ = "order_confirmations"
    __table_args__ = (
        Index("idx_confirmations_user", "user_id"),
    )

    id = Column(String(128), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    cart_id = Column(String(64), ForeignKey("carts.id", ondelete="CASCADE"), nullable=False)
    cart_hash = Column(String(64), nullable=False)
    subtotal = Column(Float, nullable=False)
    delivery_fee = Column(Float, nullable=False)
    tax = Column(Float, nullable=False)
    total = Column(Float, nullable=False)
    eta_minutes = Column(Integer, nullable=False)
    requires_over_2000_ack = Column(Integer, nullable=False, default=0)
    over_2000_acknowledged_at = Column(String(64), nullable=True)
    expires_at = Column(String(64), nullable=False)
    consumed_at = Column(String(64), nullable=True)
    invalidated_at = Column(String(64), nullable=True)
    created_at = Column(String(64), nullable=False)


class OrderTable(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_orders_user", "user_id"),
        Index("idx_orders_status", "status"),
    )

    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    restaurant_id = Column(String(16), ForeignKey("restaurants.id"), nullable=False)
    status = Column(String(32), nullable=False, default="PLACED")
    subtotal = Column(Float, nullable=False)
    delivery_fee = Column(Float, nullable=False)
    tax = Column(Float, nullable=False)
    total = Column(Float, nullable=False)
    eta_minutes = Column(Integer, nullable=False)
    delivery_address = Column(String(300), nullable=False)
    delivery_lat = Column(Float, nullable=False)
    delivery_lng = Column(Float, nullable=False)
    confirmation_id = Column(String(128), unique=True, nullable=False)
    created_at = Column(String(64), nullable=False)
    updated_at = Column(String(64), nullable=False)


class OrderItemTable(Base):
    __tablename__ = "order_items"

    id = Column(String(64), primary_key=True)
    order_id = Column(String(64), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    dish_id = Column(String(16), ForeignKey("dishes.id"), nullable=False)
    dish_name = Column(String(180), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    line_total = Column(Float, nullable=False)
    veg_type = Column(String(20), nullable=True)
    member_label = Column(String(80), nullable=True)


class OrderStatusHistoryTable(Base):
    __tablename__ = "order_status_history"
    __table_args__ = (
        Index("idx_order_history_order", "order_id"),
    )

    id = Column(String(64), primary_key=True)
    order_id = Column(String(64), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(32), nullable=False)
    note = Column(String(255), nullable=False, default="")
    created_at = Column(String(64), nullable=False)


class ConversationTable(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("idx_conversations_user", "user_id"),
    )

    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False, default="New Genie Chat")
    created_at = Column(String(64), nullable=False)
    updated_at = Column(String(64), nullable=False)


class MessageTable(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("idx_messages_conv", "conversation_id"),
    )

    id = Column(String(64), primary_key=True)
    conversation_id = Column(String(64), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    tool_calls = Column(Text, nullable=False, default="[]")
    created_at = Column(String(64), nullable=False)


class PasswordResetTokenTable(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        Index("idx_pw_reset_user", "user_id"),
        Index("idx_pw_reset_hash", "token_hash"),
    )

    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(String(64), nullable=False)
    used_at = Column(String(64), nullable=True)
    created_at = Column(String(64), nullable=False)

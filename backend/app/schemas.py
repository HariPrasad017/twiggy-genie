from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


DietType = Literal["veg", "nonveg", "jain", "eggetarian"]
OrderingModeType = Literal["individual", "mixed"]
OrderStatusType = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


# --- Auth & Profile ---

class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    diet: DietType = "veg"
    ordering_mode: OrderingModeType = "individual"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    delivery_address: Optional[str] = None
    default_budget: Optional[float] = Field(default=None, gt=0)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    name: str


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    ordering_mode: OrderingModeType = "individual"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: Optional[float] = Field(default=None, gt=0)
    delivery_address: Optional[str] = None


class EvalTokenResponse(BaseModel):
    token: str


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ValidateResetTokenRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=6, max_length=128)
    confirm_password: str = Field(min_length=6, max_length=128)


class MessageResponse(BaseModel):
    message: str


class ValidateResetTokenResponse(BaseModel):
    valid: bool
    message: str


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    diet: Optional[DietType] = None
    ordering_mode: Optional[OrderingModeType] = None
    allergens: Optional[list[str]] = None
    city: Optional[str] = None
    delivery_address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    default_budget: Optional[float] = Field(default=None, ge=0)
    max_spice_level: Optional[int] = Field(default=None, ge=1, le=5)
    preferred_cuisines: Optional[list[str]] = None


class ProfileResponse(BaseModel):
    user_id: str
    email: str
    name: str
    diet: DietType
    ordering_mode: OrderingModeType = "individual"
    allergens: list[str]
    city: str
    delivery_address: str
    lat: float
    lng: float
    default_budget: Optional[float]
    max_spice_level: int = 5
    preferred_cuisines: list[str] = Field(default_factory=list)


# --- Restaurants & Dishes ---

class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    allergen_info_complete: bool = True
    price: float
    prep_minutes: int
    rating: float
    safety_ok: bool = True
    safety_reason: Optional[str] = None


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: Optional[float] = None
    estimated_eta_minutes: Optional[int] = None


class RestaurantMenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


# --- Cart & Orders ---

class CartItemInput(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    member_label: Optional[str] = Field(default=None, max_length=80)


class CartUpdateInput(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartItemOut(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    quantity: int
    unit_price: float
    line_total: float
    member_label: Optional[str] = None


class CartOut(BaseModel):
    cart_id: str
    user_id: str
    items: list[CartItemOut]
    item_count: int
    subtotal: float
    delivery_fee: float
    tax: float
    total: float
    estimated_eta_minutes: Optional[int] = None


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    user_id: str
    items: list[CartItemOut]
    subtotal: float
    delivery_fee: float
    tax: float
    total: float
    eta_minutes: int
    delivery_address: str
    requires_over_2000_ack: bool
    budget_limit: Optional[float] = None
    within_budget: bool = True
    warnings: list[str] = Field(default_factory=list)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=8)
    acknowledge_over_2000: bool = False


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: float
    line_total: float
    veg_type: Optional[str] = None
    member_label: Optional[str] = None


class OrderStatusEventOut(BaseModel):
    status: str
    note: str
    created_at: datetime


class OrderOut(BaseModel):
    order_id: str
    user_id: str
    restaurant_id: str
    restaurant_name: Optional[str] = None
    status: str
    subtotal: float
    delivery_fee: float
    tax: float
    total: float
    eta_minutes: int
    delivery_address: str
    items: list[OrderItemOut]
    status_history: list[OrderStatusEventOut]
    created_at: datetime
    updated_at: datetime


class CancelOrderRequest(BaseModel):
    reason: Optional[str] = None


# --- Chat ---

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
    acknowledge_over_2000: bool = False


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime

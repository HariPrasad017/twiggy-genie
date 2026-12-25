from typing import Optional
from fastapi import APIRouter, Depends, Query
from app.database import DBConnection, get_db
from app.models import User
from app.schemas import (
    CancelOrderRequest,
    CartItemInput,
    CartOut,
    CartUpdateInput,
    OrderOut,
    OrderPreviewOut,
    PlaceOrderRequest,
    RestaurantMenuOut,
    RestaurantOut,
)
from app.services import commerce_service
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api", tags=["Commerce"])


@router.get("/restaurants", response_model=list[RestaurantOut])
def search_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    veg_type: Optional[str] = None,
    jain_friendly: Optional[bool] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    spice_level: Optional[int] = Query(default=None, ge=1, le=5),
    exclude_allergens: Optional[str] = None,
    only_open: bool = True,
    limit: int = Query(default=30, ge=1, le=120),
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    allergens_list = (
        [a.strip() for a in exclude_allergens.split(",") if a.strip()]
        if exclude_allergens
        else None
    )
    return commerce_service.search_restaurants(
        conn,
        user,
        city=city,
        cuisine=cuisine,
        query=query,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        max_spice_level=spice_level,
        exclude_allergens=allergens_list,
        only_open=only_open,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.get_restaurant_detail(conn, user, restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu", response_model=RestaurantMenuOut)
def get_restaurant_menu(
    restaurant_id: str,
    only_safe: bool = False,
    max_price: Optional[float] = None,
    spice_level: Optional[int] = Query(default=None, ge=1, le=5),
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.get_menu(
        conn,
        user,
        restaurant_id,
        only_safe=only_safe,
        max_price=max_price,
        max_spice_level=spice_level,
    )


@router.get("/cart", response_model=CartOut)
def get_cart(user: User = Depends(get_current_user), conn: DBConnection = Depends(get_db)):
    return commerce_service.view_cart(conn, user)


@router.post("/cart/items", response_model=CartOut)
def add_cart_item(
    req: CartItemInput,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.add_to_cart(
        conn, user, req.dish_id, req.quantity, member_label=req.member_label
    )


@router.put("/cart/items/{dish_id}", response_model=CartOut)
def update_cart_item(
    dish_id: str,
    req: CartUpdateInput,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.update_cart_item(conn, user, dish_id, req.quantity)


@router.delete("/cart/items/{dish_id}", response_model=CartOut)
def delete_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.remove_from_cart(conn, user, dish_id)


@router.post("/orders/preview", response_model=OrderPreviewOut)
def preview_order_endpoint(
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.preview_order(conn, user)


@router.post("/orders/place", response_model=OrderOut)
def place_order_endpoint(
    req: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.place_order(
        conn,
        user,
        confirmation_id=req.confirmation_id,
        acknowledge_over_2000=req.acknowledge_over_2000,
    )


@router.get("/orders", response_model=list[OrderOut])
def list_orders_endpoint(
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.list_orders(conn, user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track_order_endpoint(
    order_id: str,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.track_order(conn, user, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order_endpoint(
    order_id: str,
    req: CancelOrderRequest | None = None,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return commerce_service.cancel_order(
        conn,
        user,
        order_id,
        reason=req.reason if req else None,
    )

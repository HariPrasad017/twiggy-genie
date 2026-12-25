import hashlib
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from app.database import DBConnection
from typing import Optional
from fastapi import HTTPException, status
from app.config import get_settings
from app.models import Dish, Restaurant, User, new_uuid, utcnow_iso
from app.schemas import (
    CartItemOut,
    CartOut,
    DishOut,
    OrderItemOut,
    OrderOut,
    OrderPreviewOut,
    OrderStatusEventOut,
    RestaurantMenuOut,
    RestaurantOut,
)
from app.services.eta import calculate_delivery_eta
from app.services.guardrails import (
    check_allergen_safety,
    check_diet_compatibility,
    normalize_allergen_list,
    validate_dish_for_user,
)


CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}
logger = logging.getLogger("twiggy_genie.commerce_audit")


def _compute_charges(subtotal: float) -> tuple[float, float, float]:
    settings = get_settings()
    if subtotal <= 0:
        return 0.0, 0.0, 0.0
    delivery_fee = 0.0 if subtotal >= settings.FREE_DELIVERY_THRESHOLD else float(settings.DELIVERY_FEE_RUPEES)
    tax = round(subtotal * settings.TAX_RATE, 2)
    total = round(subtotal + delivery_fee + tax, 2)
    return round(delivery_fee, 2), tax, total


def _cart_hash(items: list[tuple[str, int, float]]) -> str:
    canonical = sorted((dish_id, int(qty), round(float(price), 2)) for dish_id, qty, price in items)
    raw = json.dumps(canonical, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _invalidate_cart_confirmations(conn: DBConnection, cart_id: str) -> None:
    now = utcnow_iso()
    conn.execute(
        """
        UPDATE order_confirmations
        SET invalidated_at = ?
        WHERE cart_id = ? AND consumed_at IS NULL AND invalidated_at IS NULL
        """,
        (now, cart_id),
    )


def get_or_create_cart_id(conn: DBConnection, user_id: str) -> str:
    row = conn.execute("SELECT id FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    if row:
        return row["id"]
    cart_id = new_uuid()
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO carts (id, user_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (cart_id, user_id, now, now),
    )
    conn.commit()
    return cart_id


def search_restaurants(
    conn: DBConnection,
    user: User,
    *,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    veg_type: Optional[str] = None,
    jain_friendly: Optional[bool] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    max_spice_level: Optional[int] = None,
    exclude_allergens: Optional[list[str]] = None,
    only_open: bool = True,
    limit: int = 20,
) -> list[RestaurantOut]:
    target_city = city.strip() if city and city.strip() else user.profile.city
    sql = "SELECT * FROM restaurants WHERE 1=1"
    params: list = []

    if target_city:
        sql += " AND LOWER(city) = LOWER(?)"
        params.append(target_city)
    if cuisine and cuisine.strip():
        sql += " AND LOWER(cuisine) LIKE LOWER(?)"
        params.append(f"%{cuisine.strip()}%")
    if query and query.strip():
        sql += " AND (LOWER(name) LIKE LOWER(?) OR LOWER(cuisine) LIKE LOWER(?))"
        q = f"%{query.strip()}%"
        params.extend([q, q])
    if min_rating is not None:
        sql += " AND rating >= ?"
        params.append(float(min_rating))
    if only_open:
        sql += " AND is_open = 1"

    sql += " ORDER BY rating DESC, id ASC"
    rows = conn.execute(sql, params).fetchall()

    extra_allergens = normalize_allergen_list(exclude_allergens)
    combined_allergens = set(user.profile.allergens).union(extra_allergens)

    results: list[RestaurantOut] = []
    for r_row in rows:
        rest = Restaurant.from_row(r_row)
        dist_km, base_eta = calculate_delivery_eta(
            15, rest.lat, rest.lng, user.profile.lat, user.profile.lng
        )

        # Check if restaurant has at least one dish matching user safety & filters
        dish_rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ?", (rest.id,)).fetchall()
        has_matching_dish = False
        best_eta = None
        for d_row in dish_rows:
            dish = Dish.from_row(d_row)
            diet_ok, _ = check_diet_compatibility(
                dish,
                user.profile.diet,
                ordering_mode=getattr(user.profile, "ordering_mode", "individual"),
            )
            if not diet_ok:
                continue
            allergen_ok, _ = check_allergen_safety(dish, combined_allergens)
            if not allergen_ok:
                continue
            if veg_type and dish.veg_type.lower() != veg_type.lower():
                continue
            if jain_friendly is True and not dish.jain_friendly:
                continue
            if max_price is not None and dish.price > max_price:
                continue
            if max_spice_level is not None and dish.spice_level > max_spice_level:
                continue
            _, dish_eta = calculate_delivery_eta(
                dish.prep_minutes, rest.lat, rest.lng, user.profile.lat, user.profile.lng
            )
            if max_eta is not None and dish_eta > max_eta:
                continue
            has_matching_dish = True
            if best_eta is None or dish_eta < best_eta:
                best_eta = dish_eta

        if not has_matching_dish:
            continue

        results.append(
            RestaurantOut(
                id=rest.id,
                name=rest.name,
                city=rest.city,
                cuisine=rest.cuisine,
                description=rest.description,
                lat=rest.lat,
                lng=rest.lng,
                rating=rest.rating,
                open_hours=rest.open_hours,
                is_open=rest.is_open,
                price_band=rest.price_band,
                distance_km=dist_km,
                estimated_eta_minutes=best_eta if best_eta is not None else base_eta,
            )
        )
        if len(results) >= limit:
            break

    return results


def get_restaurant_detail(conn: DBConnection, user: User, restaurant_id: str) -> RestaurantOut:
    row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Restaurant '{restaurant_id}' not found.")
    rest = Restaurant.from_row(row)
    dist_km, eta = calculate_delivery_eta(15, rest.lat, rest.lng, user.profile.lat, user.profile.lng)
    return RestaurantOut(
        id=rest.id,
        name=rest.name,
        city=rest.city,
        cuisine=rest.cuisine,
        description=rest.description,
        lat=rest.lat,
        lng=rest.lng,
        rating=rest.rating,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        price_band=rest.price_band,
        distance_km=dist_km,
        estimated_eta_minutes=eta,
    )


def get_menu(
    conn: DBConnection,
    user: User,
    restaurant_id: str,
    *,
    only_safe: bool = False,
    max_price: Optional[float] = None,
    max_spice_level: Optional[int] = None,
) -> RestaurantMenuOut:
    restaurant = get_restaurant_detail(conn, user, restaurant_id)
    dish_rows = conn.execute(
        "SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC, price ASC",
        (restaurant_id,),
    ).fetchall()

    rest_row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id,)).fetchone()
    rest_obj = Restaurant.from_row(rest_row)

    dishes_out: list[DishOut] = []
    for d_row in dish_rows:
        dish = Dish.from_row(d_row)
        if max_price is not None and dish.price > max_price:
            continue
        if max_spice_level is not None and dish.spice_level > max_spice_level:
            continue

        safety_ok, reason = validate_dish_for_user(dish, rest_obj, user.profile)
        if only_safe and not safety_ok:
            continue
        dishes_out.append(
            DishOut(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=dish.allergens if dish.allergens is not None else [],
                allergen_info_complete=dish.allergens is not None,
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                safety_ok=safety_ok,
                safety_reason=reason,
            )
        )
    return RestaurantMenuOut(restaurant=restaurant, dishes=dishes_out)


def view_cart(conn: DBConnection, user: User) -> CartOut:
    cart_id = get_or_create_cart_id(conn, user.id)
    rows = conn.execute(
        """
        SELECT ci.dish_id, ci.quantity, ci.unit_price, ci.member_label,
               d.name AS dish_name, d.restaurant_id, d.veg_type, d.jain_friendly,
               d.spice_level, d.allergens, d.prep_minutes,
               r.name AS restaurant_name, r.lat AS rest_lat, r.lng AS rest_lng
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE ci.cart_id = ?
        ORDER BY ci.created_at ASC, ci.id ASC
        """,
        (cart_id,),
    ).fetchall()

    items: list[CartItemOut] = []
    subtotal = 0.0
    max_eta: int | None = None
    item_count = 0

    for row in rows:
        qty = int(row["quantity"])
        unit_price = float(row["unit_price"])
        line_total = round(unit_price * qty, 2)
        subtotal += line_total
        item_count += qty
        _, eta = calculate_delivery_eta(
            int(row["prep_minutes"]),
            float(row["rest_lat"]),
            float(row["rest_lng"]),
            user.profile.lat,
            user.profile.lng,
        )
        if max_eta is None or eta > max_eta:
            max_eta = eta

        items.append(
            CartItemOut(
                dish_id=row["dish_id"],
                dish_name=row["dish_name"],
                restaurant_id=row["restaurant_id"],
                restaurant_name=row["restaurant_name"],
                veg_type=row["veg_type"],
                jain_friendly=bool(row["jain_friendly"]),
                spice_level=int(row["spice_level"]),
                allergens=json.loads(row["allergens"] or "[]"),
                quantity=qty,
                unit_price=unit_price,
                line_total=line_total,
                member_label=row["member_label"] if "member_label" in row.keys() else None,
            )
        )

    subtotal = round(subtotal, 2)
    delivery_fee, tax, total = _compute_charges(subtotal)
    return CartOut(
        cart_id=cart_id,
        user_id=user.id,
        items=items,
        item_count=item_count,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        tax=tax,
        total=total,
        estimated_eta_minutes=max_eta,
    )


def add_to_cart(
    conn: DBConnection,
    user: User,
    dish_id: str,
    quantity: int = 1,
    allow_egg_for_nonveg: bool = False,
    member_label: str | None = None,
) -> CartOut:
    if quantity <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quantity must be >= 1.")

    d_row = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)).fetchone()
    if not d_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Dish '{dish_id}' not found.")
    dish = Dish.from_row(d_row)

    r_row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (dish.restaurant_id,)).fetchone()
    if not r_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found.")
    rest = Restaurant.from_row(r_row)

    ok, err = validate_dish_for_user(dish, rest, user.profile, allow_egg_for_nonveg=allow_egg_for_nonveg)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    cart_id = get_or_create_cart_id(conn, user.id)
    # Single-restaurant order semantics: reject mixing items from different restaurants.
    other_rest_row = conn.execute(
        """
        SELECT DISTINCT d.restaurant_id, r.name AS restaurant_name
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE ci.cart_id = ? AND d.restaurant_id != ?
        LIMIT 1
        """,
        (cart_id, dish.restaurant_id),
    ).fetchone()
    if other_rest_row:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Your cart currently contains items from {other_rest_row['restaurant_name']} "
                f"({other_rest_row['restaurant_id']}). Twiggy Genie supports one restaurant per order. "
                f"Please clear your cart or place that order before adding items from "
                f"{rest.name} ({rest.id})."
            ),
        )

    existing = conn.execute(
        "SELECT id, quantity FROM cart_items WHERE cart_id = ? AND dish_id = ?",
        (cart_id, dish_id),
    ).fetchone()
    now = utcnow_iso()
    clean_member = member_label.strip()[:80] if member_label and member_label.strip() else None
    if existing:
        new_qty = int(existing["quantity"]) + int(quantity)
        if clean_member is not None:
            conn.execute(
                "UPDATE cart_items SET quantity = ?, unit_price = ?, member_label = ? WHERE id = ?",
                (new_qty, dish.price, clean_member, existing["id"]),
            )
        else:
            conn.execute(
                "UPDATE cart_items SET quantity = ?, unit_price = ? WHERE id = ?",
                (new_qty, dish.price, existing["id"]),
            )
    else:
        conn.execute(
            """
            INSERT INTO cart_items (id, cart_id, dish_id, quantity, unit_price, member_label, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (new_uuid(), cart_id, dish_id, int(quantity), dish.price, clean_member, now),
        )

    conn.execute("UPDATE carts SET updated_at = ? WHERE id = ?", (now, cart_id))
    _invalidate_cart_confirmations(conn, cart_id)
    conn.commit()
    logger.info(
        "cart_audit action=add user_id=%s cart_id=%s dish_id=%s qty_added=%s member=%s",
        user.id, cart_id, dish_id, quantity, clean_member,
    )
    return view_cart(conn, user)


def update_cart_item(conn: DBConnection, user: User, dish_id: str, quantity: int) -> CartOut:
    cart_id = get_or_create_cart_id(conn, user.id)
    existing = conn.execute(
        "SELECT id FROM cart_items WHERE cart_id = ? AND dish_id = ?",
        (cart_id, dish_id),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Dish '{dish_id}' is not in your cart.")

    now = utcnow_iso()
    if quantity <= 0:
        conn.execute("DELETE FROM cart_items WHERE id = ?", (existing["id"],))
    else:
        conn.execute("UPDATE cart_items SET quantity = ? WHERE id = ?", (int(quantity), existing["id"]))

    conn.execute("UPDATE carts SET updated_at = ? WHERE id = ?", (now, cart_id))
    _invalidate_cart_confirmations(conn, cart_id)
    conn.commit()
    logger.info(
        "cart_audit action=update user_id=%s cart_id=%s dish_id=%s new_qty=%s",
        user.id, cart_id, dish_id, quantity,
    )
    return view_cart(conn, user)


def remove_from_cart(conn: DBConnection, user: User, dish_id: str) -> CartOut:
    return update_cart_item(conn, user, dish_id, 0)


def clear_cart(conn: DBConnection, user: User) -> tuple[CartOut, int]:
    """Atomically remove all items from the authenticated user's cart."""
    cart_id = get_or_create_cart_id(conn, user.id)
    now = utcnow_iso()
    cursor = conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
    removed_count = int(cursor.rowcount or 0)
    conn.execute("UPDATE carts SET updated_at = ? WHERE id = ?", (now, cart_id))
    _invalidate_cart_confirmations(conn, cart_id)
    conn.commit()
    logger.info(
        "cart_audit action=clear user_id=%s cart_id=%s removed_rows=%s",
        user.id, cart_id, removed_count,
    )
    return view_cart(conn, user), removed_count


def remove_cart_items_bulk(conn: DBConnection, user: User, dish_ids: list[str]) -> tuple[CartOut, int]:
    """Atomically remove a specific list of dish_ids from the authenticated user's cart."""
    if not dish_ids:
        return view_cart(conn, user), 0
    cart_id = get_or_create_cart_id(conn, user.id)
    now = utcnow_iso()
    placeholders = ", ".join(["?"] * len(dish_ids))
    cursor = conn.execute(
        f"DELETE FROM cart_items WHERE cart_id = ? AND dish_id IN ({placeholders})",
        (cart_id, *dish_ids),
    )
    removed_count = int(cursor.rowcount or 0)
    conn.execute("UPDATE carts SET updated_at = ? WHERE id = ?", (now, cart_id))
    _invalidate_cart_confirmations(conn, cart_id)
    conn.commit()
    logger.info(
        "cart_audit action=bulk_remove user_id=%s cart_id=%s dish_ids=%s removed_rows=%s",
        user.id, cart_id, ",".join(dish_ids), removed_count,
    )
    return view_cart(conn, user), removed_count


def preview_order(conn: DBConnection, user: User) -> OrderPreviewOut:
    settings = get_settings()
    cart_id = get_or_create_cart_id(conn, user.id)
    cart_out = view_cart(conn, user)
    if not cart_out.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your cart is empty.")

    # Enforce single-restaurant cart invariant before creating a confirmation preview.
    distinct_rests = {i.restaurant_id for i in cart_out.items}
    if len(distinct_rests) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your cart contains items from multiple restaurants. Please clear your cart so all items come from one restaurant.",
        )

    # Revalidate every item against current DB state, restaurant availability, diet, and allergens
    hash_inputs: list[tuple[str, int, float]] = []
    for item in cart_out.items:
        d_row = conn.execute("SELECT * FROM dishes WHERE id = ?", (item.dish_id,)).fetchone()
        if not d_row:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Dish '{item.dish_id}' no longer exists.")
        dish = Dish.from_row(d_row)
        r_row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (dish.restaurant_id,)).fetchone()
        rest = Restaurant.from_row(r_row)
        ok, err = validate_dish_for_user(dish, rest, user.profile)
        if not ok:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
        hash_inputs.append((item.dish_id, item.quantity, item.unit_price))

    requires_over_2000 = cart_out.total > settings.OVER_2000_THRESHOLD
    budget_limit = user.profile.default_budget
    within_budget = True if budget_limit is None else (cart_out.total <= budget_limit)

    warnings: list[str] = []
    if not within_budget and budget_limit is not None:
        warnings.append(
            f"Order total ₹{cart_out.total:.2f} exceeds your saved budget of ₹{budget_limit:.2f}."
        )
    if requires_over_2000:
        warnings.append(
            f"Order total ₹{cart_out.total:.2f} exceeds ₹{settings.OVER_2000_THRESHOLD:.0f} and requires explicit additional user acknowledgement."
        )

    now_dt = datetime.now(timezone.utc)
    c_hash = _cart_hash(hash_inputs)
    eta = cart_out.estimated_eta_minutes or 25

    # Reuse an active, unexpired confirmation for the exact same cart snapshot
    existing_conf = conn.execute(
        """
        SELECT * FROM order_confirmations
        WHERE user_id = ? AND cart_id = ? AND cart_hash = ?
          AND consumed_at IS NULL AND invalidated_at IS NULL
        ORDER BY created_at DESC LIMIT 1
        """,
        (user.id, cart_id, c_hash),
    ).fetchone()
    if existing_conf:
        existing_exp = datetime.fromisoformat(existing_conf["expires_at"])
        if now_dt < existing_exp:
            return OrderPreviewOut(
                confirmation_id=existing_conf["id"],
                expires_at=existing_exp,
                user_id=user.id,
                items=cart_out.items,
                subtotal=cart_out.subtotal,
                delivery_fee=cart_out.delivery_fee,
                tax=cart_out.tax,
                total=cart_out.total,
                eta_minutes=int(existing_conf["eta_minutes"]),
                delivery_address=user.profile.delivery_address,
                requires_over_2000_ack=bool(existing_conf["requires_over_2000_ack"]),
                budget_limit=budget_limit,
                within_budget=within_budget,
                warnings=warnings,
            )

    expires_dt = now_dt + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
    confirmation_id = secrets.token_urlsafe(32)

    _invalidate_cart_confirmations(conn, cart_id)
    conn.execute(
        """
        INSERT INTO order_confirmations
        (id, user_id, cart_id, cart_hash, subtotal, delivery_fee, tax, total, eta_minutes, requires_over_2000_ack, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            confirmation_id,
            user.id,
            cart_id,
            c_hash,
            cart_out.subtotal,
            cart_out.delivery_fee,
            cart_out.tax,
            cart_out.total,
            eta,
            1 if requires_over_2000 else 0,
            expires_dt.isoformat(),
            now_dt.isoformat(),
        ),
    )
    conn.commit()

    return OrderPreviewOut(
        confirmation_id=confirmation_id,
        expires_at=expires_dt,
        user_id=user.id,
        items=cart_out.items,
        subtotal=cart_out.subtotal,
        delivery_fee=cart_out.delivery_fee,
        tax=cart_out.tax,
        total=cart_out.total,
        eta_minutes=eta,
        delivery_address=user.profile.delivery_address,
        requires_over_2000_ack=requires_over_2000,
        budget_limit=budget_limit,
        within_budget=within_budget,
        warnings=warnings,
    )


def acknowledge_over_2000_preview(
    conn: DBConnection,
    user: User,
    confirmation_id: str,
) -> dict[str, Any]:
    """Explicitly record Stage-2 >₹2,000 acknowledgement against an existing unexpired preview."""
    conf = conn.execute(
        "SELECT * FROM order_confirmations WHERE id = ?",
        (confirmation_id.strip(),),
    ).fetchone()
    if not conf or conf["user_id"] != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active order preview not found.")
    if conf["consumed_at"] is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Confirmation ID has already been used.")
    if conf["invalidated_at"] is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your cart changed after preview. Please preview your order again.")
    expires_at = datetime.fromisoformat(conf["expires_at"])
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your order preview expired. Please preview your order again.")
    cart_out = view_cart(conn, user)
    current_hash = _cart_hash([(i.dish_id, i.quantity, i.unit_price) for i in cart_out.items])
    if current_hash != conf["cart_hash"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart contents changed after preview. Please run preview_order again.",
        )
    ack_at = utcnow_iso()
    conn.execute(
        "UPDATE order_confirmations SET over_2000_acknowledged_at = ? WHERE id = ? AND user_id = ?",
        (ack_at, conf["id"], user.id),
    )
    conn.commit()
    logger.info(
        "cart_audit action=ack_over_2000 user_id=%s confirmation_id=%s total=%.2f",
        user.id, conf["id"], float(conf["total"]),
    )
    return {"confirmation_id": conf["id"], "total": float(conf["total"]), "over_2000_acknowledged_at": ack_at}


def place_order(
    conn: DBConnection,
    user: User,
    confirmation_id: str,
    acknowledge_over_2000: bool = False,
) -> OrderOut:
    if not confirmation_id or not confirmation_id.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="confirmation_id is required.")

    conf = conn.execute(
        "SELECT * FROM order_confirmations WHERE id = ?",
        (confirmation_id.strip(),),
    ).fetchone()
    if not conf:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid confirmation_id. Please run preview_order first.",
        )
    if conf["user_id"] != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Confirmation ID does not belong to the authenticated user.",
        )
    if conf["consumed_at"] is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation ID has already been used.",
        )
    if conf["invalidated_at"] is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation ID was invalidated because your cart changed. Please preview_order again.",
        )

    expires_at = datetime.fromisoformat(conf["expires_at"])
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation ID has expired. Please run preview_order again.",
        )

    cart_out = view_cart(conn, user)
    if not cart_out.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your cart is empty.")

    current_hash = _cart_hash([(i.dish_id, i.quantity, i.unit_price) for i in cart_out.items])
    if current_hash != conf["cart_hash"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart contents changed after preview. Please run preview_order again.",
        )

    if bool(conf["requires_over_2000_ack"]) and not acknowledge_over_2000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order total exceeds ₹2,000 and requires explicit user acknowledgement (acknowledge_over_2000=true).",
        )

    distinct_rests = {i.restaurant_id for i in cart_out.items}
    if len(distinct_rests) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your cart contains items from multiple restaurants. Only single-restaurant orders are supported.",
        )

    # Revalidate every item's safety & restaurant availability before placing
    for item in cart_out.items:
        d_row = conn.execute("SELECT * FROM dishes WHERE id = ?", (item.dish_id,)).fetchone()
        dish = Dish.from_row(d_row)
        r_row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (dish.restaurant_id,)).fetchone()
        rest = Restaurant.from_row(r_row)
        ok, err = validate_dish_for_user(dish, rest, user.profile)
        if not ok:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    now = utcnow_iso()
    order_id = new_uuid()
    primary_restaurant_id = cart_out.items[0].restaurant_id
    eta = int(conf["eta_minutes"])

    # Atomic consumption + order creation
    cursor = conn.execute(
        """
        UPDATE order_confirmations
        SET consumed_at = ?
        WHERE id = ? AND user_id = ? AND consumed_at IS NULL AND invalidated_at IS NULL
        """,
        (now, conf["id"], user.id),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirmation ID could not be consumed atomically.",
        )

    conn.execute(
        """
        INSERT INTO orders
        (id, user_id, restaurant_id, status, subtotal, delivery_fee, tax, total, eta_minutes,
         delivery_address, delivery_lat, delivery_lng, confirmation_id, created_at, updated_at)
        VALUES (?, ?, ?, 'PLACED', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            order_id,
            user.id,
            primary_restaurant_id,
            float(conf["subtotal"]),
            float(conf["delivery_fee"]),
            float(conf["tax"]),
            float(conf["total"]),
            eta,
            user.profile.delivery_address,
            user.profile.lat,
            user.profile.lng,
            conf["id"],
            now,
            now,
        ),
    )

    for item in cart_out.items:
        conn.execute(
            """
            INSERT INTO order_items (id, order_id, dish_id, dish_name, quantity, unit_price, line_total, veg_type, member_label)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_uuid(),
                order_id,
                item.dish_id,
                item.dish_name,
                item.quantity,
                item.unit_price,
                item.line_total,
                item.veg_type,
                item.member_label,
            ),
        )

    conn.execute(
        """
        INSERT INTO order_status_history (id, order_id, status, note, created_at)
        VALUES (?, ?, 'PLACED', 'Order placed and confirmed by user.', ?)
        """,
        (new_uuid(), order_id, now),
    )

    conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_out.cart_id,))
    conn.execute("UPDATE carts SET updated_at = ? WHERE id = ?", (now, cart_out.cart_id))
    conn.commit()

    return track_order(conn, user, order_id)


def _row_to_order_out(conn: DBConnection, order_row: Any) -> OrderOut:
    rest_row = conn.execute("SELECT name FROM restaurants WHERE id = ?", (order_row["restaurant_id"],)).fetchone()
    item_rows = conn.execute(
        """
        SELECT oi.*, d.veg_type AS dish_veg_type
        FROM order_items oi
        LEFT JOIN dishes d ON d.id = oi.dish_id
        WHERE oi.order_id = ?
        """,
        (order_row["id"],),
    ).fetchall()
    hist_rows = conn.execute(
        "SELECT * FROM order_status_history WHERE order_id = ? ORDER BY created_at ASC",
        (order_row["id"],),
    ).fetchall()

    return OrderOut(
        order_id=order_row["id"],
        user_id=order_row["user_id"],
        restaurant_id=order_row["restaurant_id"],
        restaurant_name=rest_row["name"] if rest_row else None,
        status=order_row["status"],
        subtotal=float(order_row["subtotal"]),
        delivery_fee=float(order_row["delivery_fee"]),
        tax=float(order_row["tax"]),
        total=float(order_row["total"]),
        eta_minutes=int(order_row["eta_minutes"]),
        delivery_address=order_row["delivery_address"],
        items=[
            OrderItemOut(
                dish_id=r["dish_id"],
                dish_name=r["dish_name"],
                quantity=int(r["quantity"]),
                unit_price=float(r["unit_price"]),
                line_total=float(r["line_total"]),
                veg_type=(r["veg_type"] if "veg_type" in r.keys() and r["veg_type"] else r["dish_veg_type"]),
                member_label=(r["member_label"] if "member_label" in r.keys() else None),
            )
            for r in item_rows
        ],
        status_history=[
            OrderStatusEventOut(
                status=h["status"],
                note=h["note"],
                created_at=datetime.fromisoformat(h["created_at"]),
            )
            for h in hist_rows
        ],
        created_at=datetime.fromisoformat(order_row["created_at"]),
        updated_at=datetime.fromisoformat(order_row["updated_at"]),
    )


def track_order(conn: DBConnection, user: User, order_id: str) -> OrderOut:
    row = conn.execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id, user.id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Order '{order_id}' not found.")
    return _row_to_order_out(conn, row)


def list_orders(conn: DBConnection, user: User) -> list[OrderOut]:
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
        (user.id,),
    ).fetchall()
    return [_row_to_order_out(conn, r) for r in rows]


def cancel_order(conn: DBConnection, user: User, order_id: str, reason: str | None = None) -> OrderOut:
    row = conn.execute(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id, user.id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Order '{order_id}' not found.")

    current_status = row["status"]
    if current_status == "CANCELLED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order is already cancelled.")
    if current_status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Order in status '{current_status}' cannot be cancelled. Only PLACED or ACCEPTED orders can be cancelled.",
        )

    now = utcnow_iso()
    note = reason.strip() if reason and reason.strip() else "Cancelled by user."
    conn.execute(
        "UPDATE orders SET status = 'CANCELLED', updated_at = ? WHERE id = ? AND user_id = ?",
        (now, order_id, user.id),
    )
    conn.execute(
        "INSERT INTO order_status_history (id, order_id, status, note, created_at) VALUES (?, ?, 'CANCELLED', ?, ?)",
        (new_uuid(), order_id, note, now),
    )
    conn.commit()
    return track_order(conn, user, order_id)

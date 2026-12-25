from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any

from app.database import DBConnection
from app.services.guardrails import normalize_allergen_list


@dataclass
class ConversationContext:
    user_id: str
    conversation_id: str
    # Search context
    last_search_intent: str | None = None
    last_search_city: str | None = None
    last_search_cuisine: str | None = None
    last_search_dish_name: str | None = None
    last_search_dish_keywords: list[str] = field(default_factory=list)
    last_search_food_category: str | None = None
    last_search_diet: str | None = None
    last_search_max_price: float | None = None
    last_search_spice: str | None = None
    last_search_min_spice: int | None = None
    last_search_max_spice: int | None = None
    last_search_excluded_allergens: set[str] = field(default_factory=set)
    excluded_dishes: set[str] = field(default_factory=set)
    excluded_cuisines: set[str] = field(default_factory=set)
    # Entity context (distinct immutable snapshots)
    displayed_dishes: list[dict[str, Any]] = field(default_factory=list)
    displayed_menu_dishes: list[dict[str, Any]] = field(default_factory=list)
    active_selection_snapshot: list[dict[str, Any]] = field(default_factory=list)
    active_snapshot_type: str | None = None  # "menu" | "dishes" | None
    active_snapshot_id: str | None = None
    active_snapshot_restaurant_id: str | None = None
    active_snapshot_restaurant_name: str | None = None
    displayed_restaurants: list[dict[str, Any]] = field(default_factory=list)
    previously_displayed_dish_ids: set[str] = field(default_factory=set)
    previously_displayed_restaurant_ids: set[str] = field(default_factory=set)
    last_referenced_dish: dict[str, Any] | None = None
    last_restaurant_id: str | None = None
    last_restaurant_name: str | None = None
    # Commerce context
    last_order_id: str | None = None

    def to_memory_dict(self) -> dict[str, Any]:
        return {
            "displayed_dishes": self.displayed_dishes,
            "displayed_menu_dishes": self.displayed_menu_dishes,
            "active_selection_snapshot": self.active_selection_snapshot,
            "active_snapshot_type": self.active_snapshot_type,
            "active_snapshot_id": self.active_snapshot_id,
            "active_snapshot_restaurant_id": self.active_snapshot_restaurant_id,
            "active_snapshot_restaurant_name": self.active_snapshot_restaurant_name,
            "displayed_restaurants": self.displayed_restaurants,
            "previously_displayed_dish_ids": sorted(self.previously_displayed_dish_ids),
            "previously_displayed_restaurant_ids": sorted(self.previously_displayed_restaurant_ids),
            "last_referenced_dish": self.last_referenced_dish,
            "last_search_intent": self.last_search_intent,
            "last_search_city": self.last_search_city,
            "last_search_cuisine": self.last_search_cuisine,
            "last_search_dish_name": self.last_search_dish_name,
            "last_search_dish_keywords": list(self.last_search_dish_keywords),
            "last_search_food_category": self.last_search_food_category,
            "last_search_diet": self.last_search_diet,
            "last_search_max_price": self.last_search_max_price,
            "last_search_spice": self.last_search_spice,
            "last_search_min_spice": self.last_search_min_spice,
            "last_search_max_spice": self.last_search_max_spice,
            "last_search_excluded_allergens": sorted(self.last_search_excluded_allergens),
            "excluded_dishes": sorted(self.excluded_dishes),
            "excluded_cuisines": sorted(self.excluded_cuisines),
            "last_restaurant_id": self.last_restaurant_id,
            "last_restaurant_name": self.last_restaurant_name,
            "last_order_id": self.last_order_id,
        }


class ConversationContextManager:
    """
    Durable, DB-backed conversation context manager scoped strictly to (user_id, conversation_id).
    Reconstructs structured search, entity, and commerce context directly from persisted
    `conversations` and `messages` rows so continuity survives server restarts without adding
    breaking schema changes.
    """

    def load(self, conn: DBConnection, user_id: str, conversation_id: str) -> ConversationContext:
        ctx = ConversationContext(user_id=user_id, conversation_id=conversation_id)
        # Verify conversation ownership strictly
        owned = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not owned:
            return ctx

        rows = conn.execute(
            "SELECT id, role, content, tool_calls FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT 16",
            (conversation_id,),
        ).fetchall()

        from app.agent.nlu_parser import parse_user_query

        pending_ordinal_ref: int | None = None
        locked_search_scope = False
        for row in rows:
            role = row["role"]
            content = row["content"] or ""
            if role == "user":
                prev_parsed = parse_user_query(content, has_prior_search=True)
                if pending_ordinal_ref is None and not ctx.displayed_dishes and prev_parsed.referenced_ordinal is not None:
                    pending_ordinal_ref = prev_parsed.referenced_ordinal
                if prev_parsed.excluded_dishes:
                    ctx.excluded_dishes.update(prev_parsed.excluded_dishes)
                if prev_parsed.excluded_cuisines:
                    ctx.excluded_cuisines.update(prev_parsed.excluded_cuisines)
                if prev_parsed.excluded_allergens:
                    ctx.last_search_excluded_allergens.update(prev_parsed.excluded_allergens)
                # Lock the most recent substantive search's positive scope so an older dish
                # never leaks into a newer cuisine search (e.g. "dosa" -> "show South Indian dishes" -> "give me the dishes")
                if not locked_search_scope and (
                    prev_parsed.dish_keywords
                    or (prev_parsed.cuisine and prev_parsed.cuisine not in ctx.excluded_cuisines)
                    or prev_parsed.food_category
                ):
                    locked_search_scope = True
                    ctx.last_search_intent = prev_parsed.intent.value
                    if prev_parsed.dish_keywords:
                        ctx.last_search_dish_keywords = list(prev_parsed.dish_keywords)
                        ctx.last_search_dish_name = prev_parsed.dish_name
                    if prev_parsed.cuisine and prev_parsed.cuisine not in ctx.excluded_cuisines:
                        ctx.last_search_cuisine = prev_parsed.cuisine
                    if prev_parsed.food_category:
                        ctx.last_search_food_category = prev_parsed.food_category
                if not ctx.last_search_city and prev_parsed.city:
                    ctx.last_search_city = prev_parsed.city
                if not ctx.last_search_diet and prev_parsed.diet:
                    ctx.last_search_diet = prev_parsed.diet
                if ctx.last_search_max_price is None and prev_parsed.max_price is not None:
                    ctx.last_search_max_price = prev_parsed.max_price
                if not ctx.last_search_spice and prev_parsed.spice_preference:
                    ctx.last_search_spice = prev_parsed.spice_preference
                if ctx.last_search_min_spice is None and prev_parsed.min_spice is not None:
                    ctx.last_search_min_spice = prev_parsed.min_spice
                if ctx.last_search_max_spice is None and prev_parsed.max_spice is not None:
                    ctx.last_search_max_spice = prev_parsed.max_spice
                continue

            tcs = json.loads(row["tool_calls"] or "[]")
            msg_id = str(row["id"]) if "id" in row.keys() else ""
            has_search = any(tc.get("tool") == "search_restaurants" for tc in tcs)
            has_cart_mut = any(tc.get("tool") == "add_to_cart" for tc in tcs)
            menu_calls = [tc for tc in tcs if tc.get("tool") == "get_menu" and not tc.get("is_error")]
            is_single_menu_msg = not has_search and not has_cart_mut and len(menu_calls) == 1
            if not ctx.last_restaurant_id and not ctx.displayed_restaurants and is_single_menu_msg:
                rest_obj = (menu_calls[0].get("result") or {}).get("restaurant") or {}
                if rest_obj.get("id"):
                    ctx.last_restaurant_id = rest_obj["id"]
                    ctx.last_restaurant_name = rest_obj.get("name")

            # Track all displayed restaurant & dish IDs for diversity / "more recommendations"
            for tc in tcs:
                if tc.get("tool") == "search_restaurants" and not tc.get("is_error"):
                    rests = (tc.get("result") or {}).get("restaurants") or []
                    for r in rests[:6]:
                        if r.get("id"):
                            ctx.previously_displayed_restaurant_ids.add(r["id"])
                    if rests and not ctx.displayed_restaurants:
                        ctx.displayed_restaurants = rests[:6]
                    args = tc.get("arguments") or {}
                    if args.get("cuisine") and not ctx.last_search_cuisine:
                        ctx.last_search_cuisine = args["cuisine"]
                    if args.get("veg_type") and not ctx.last_search_diet:
                        ctx.last_search_diet = args["veg_type"]
                    if args.get("jain_friendly") and not ctx.last_search_diet:
                        ctx.last_search_diet = "jain"
                    if args.get("max_price") is not None and ctx.last_search_max_price is None:
                        ctx.last_search_max_price = float(args["max_price"])
                    if args.get("exclude_allergens"):
                        ctx.last_search_excluded_allergens.update(
                            normalize_allergen_list(args["exclude_allergens"])
                        )
                elif tc.get("tool") in ("place_order", "track_order") and not tc.get("is_error"):
                    oid = (tc.get("result") or {}).get("order_id")
                    if oid and not ctx.last_order_id:
                        ctx.last_order_id = oid

            dishes_found: list[dict[str, Any]] = []
            for tc in tcs:
                if tc.get("tool") == "get_menu" and not tc.get("is_error"):
                    res = tc.get("result") or {}
                    rest = res.get("restaurant") or {}
                    for d in res.get("dishes") or []:
                        if d.get("safety_ok", True):
                            d_copy = dict(d)
                            d_copy["_restaurant_name"] = rest.get("name", d.get("restaurant_id"))
                            d_copy["_cuisine"] = rest.get("cuisine", "")
                            d_copy["_eta"] = rest.get("estimated_eta_minutes")
                            d_copy["_rest_rating"] = rest.get("rating", 0.0)
                            dishes_found.append(d_copy)

            if dishes_found:
                import re as _re
                reply_lower = content.lower()
                # Primary (exact): extract immutable dish IDs (`DXXXX`) from the assistant reply in display order.
                # Prevents duplicate-name/duplicate-price rows (e.g., D2710 vs D2716 at R109) from swapping identity.
                dishes_by_id = {d["id"]: d for d in dishes_found if d.get("id")}
                explicit_ids = _re.findall(r"`(D\d{4})`", content or "")
                ordered: list[dict[str, Any]] = []
                if explicit_ids:
                    seen_ids: set[str] = set()
                    for did in explicit_ids:
                        if did in dishes_by_id and did not in seen_ids:
                            seen_ids.add(did)
                            ordered.append(dishes_by_id[did])
                if not ordered:
                    mentioned = []
                    for d in dishes_found:
                        rname = (d.get("_restaurant_name") or d["restaurant_id"]).lower()
                        needle = f"**{d['name'].lower()}** ({rname}"
                        price_tag = f"**₹{d['price']:.0f}**"
                        pos = reply_lower.find(needle)
                        if pos != -1 and price_tag in reply_lower[pos : pos + 160]:
                            mentioned.append((pos, d))
                        elif pos == -1:
                            pos2 = reply_lower.find(f"**{d['name'].lower()}**")
                            if pos2 != -1 and price_tag in reply_lower[pos2 : pos2 + 160]:
                                mentioned.append((pos2, d))
                    mentioned.sort(key=lambda pair: pair[0])
                    if mentioned:
                        seen: set[str] = set()
                        for _, d in mentioned:
                            dedup_key = (
                                f"{d.get('id') or d['restaurant_id']}:{d['name'].lower()}"
                                if is_single_menu_msg
                                else f"{d['restaurant_id']}:{d['name'].lower()}"
                            )
                            if dedup_key not in seen:
                                seen.add(dedup_key)
                                ordered.append(d)
                if ordered:
                    snapshot_limit = 25 if is_single_menu_msg else 12
                    snap_type = "menu" if is_single_menu_msg else "dishes"
                    stamped = []
                    for pos, d in enumerate(ordered[:snapshot_limit], start=1):
                        d_s = dict(d)
                        d_s["_position"] = pos
                        d_s["_snapshot_type"] = snap_type
                        d_s["_snapshot_id"] = msg_id
                        stamped.append(d_s)
                    for d in stamped:
                        if d.get("id"):
                            ctx.previously_displayed_dish_ids.add(d["id"])
                    if is_single_menu_msg and not ctx.displayed_menu_dishes:
                        ctx.displayed_menu_dishes = stamped
                    if not ctx.displayed_dishes:
                        ctx.displayed_dishes = stamped
                    if not ctx.active_selection_snapshot:
                        ctx.active_selection_snapshot = stamped
                        ctx.active_snapshot_type = snap_type
                        ctx.active_snapshot_id = msg_id
                        if is_single_menu_msg:
                            ctx.active_snapshot_restaurant_id = stamped[0].get("restaurant_id")
                            ctx.active_snapshot_restaurant_name = stamped[0].get("_restaurant_name")
                elif not ctx.displayed_dishes:
                    snap_type = "menu" if is_single_menu_msg else "dishes"
                    snapshot_limit = 25 if is_single_menu_msg else 12
                    stamped = []
                    for pos, d in enumerate(dishes_found[:snapshot_limit], start=1):
                        d_s = dict(d)
                        d_s["_position"] = pos
                        d_s["_snapshot_type"] = snap_type
                        d_s["_snapshot_id"] = msg_id
                        stamped.append(d_s)
                    if is_single_menu_msg and not ctx.displayed_menu_dishes:
                        ctx.displayed_menu_dishes = stamped
                    ctx.displayed_dishes = stamped
                    if not ctx.active_selection_snapshot:
                        ctx.active_selection_snapshot = stamped
                        ctx.active_snapshot_type = snap_type
                        ctx.active_snapshot_id = msg_id
                        if is_single_menu_msg and stamped:
                            ctx.active_snapshot_restaurant_id = stamped[0].get("restaurant_id")
                            ctx.active_snapshot_restaurant_name = stamped[0].get("_restaurant_name")
                    for d in stamped:
                        if d.get("id"):
                            ctx.previously_displayed_dish_ids.add(d["id"])

            if ctx.active_selection_snapshot and not ctx.last_referenced_dish:
                if pending_ordinal_ref is not None:
                    if pending_ordinal_ref == -1:
                        ctx.last_referenced_dish = ctx.active_selection_snapshot[-1]
                    elif 0 <= pending_ordinal_ref < len(ctx.active_selection_snapshot):
                        ctx.last_referenced_dish = ctx.active_selection_snapshot[pending_ordinal_ref]
                    else:
                        ctx.last_referenced_dish = ctx.active_selection_snapshot[0]
                else:
                    ctx.last_referenced_dish = ctx.active_selection_snapshot[0]

        return ctx


def reconstruct_message_presentation(
    content: str,
    tool_calls: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reconstruct structured dish/restaurant cards and presentation from persisted message content + tool_calls."""
    has_search = any(tc.get("tool") == "search_restaurants" and not tc.get("is_error") for tc in tool_calls)
    menu_calls = [tc for tc in tool_calls if tc.get("tool") == "get_menu" and not tc.get("is_error")]
    is_single_menu_msg = not has_search and len(menu_calls) == 1

    restaurants: list[dict[str, Any]] = []
    dishes_found: list[dict[str, Any]] = []
    seen_r: set[str] = set()
    for tc in tool_calls:
        if tc.get("is_error"):
            continue
        res = tc.get("result") or {}
        if tc.get("tool") == "search_restaurants":
            for r in res.get("restaurants") or []:
                rid = r.get("id")
                if rid and rid not in seen_r:
                    seen_r.add(rid)
                    restaurants.append(r)
        elif tc.get("tool") == "get_menu":
            rest = res.get("restaurant") or {}
            for d in res.get("dishes") or []:
                if d.get("safety_ok", True):
                    d_copy = dict(d)
                    d_copy["_restaurant_name"] = rest.get("name", d.get("restaurant_id"))
                    d_copy["_eta"] = rest.get("estimated_eta_minutes")
                    dishes_found.append(d_copy)

    recommended_dishes: list[dict[str, Any]] = []
    if dishes_found:
        dishes_by_id = {d["id"]: d for d in dishes_found if d.get("id")}
        explicit_ids = re.findall(r"`(D\d{4})`", content or "")
        ordered: list[dict[str, Any]] = []
        if explicit_ids:
            seen_ids: set[str] = set()
            for did in explicit_ids:
                if did in dishes_by_id and did not in seen_ids:
                    seen_ids.add(did)
                    ordered.append(dishes_by_id[did])
        limit = 25 if is_single_menu_msg else 12
        for d in ordered[:limit]:
            recommended_dishes.append(
                {
                    "id": d["id"],
                    "restaurant_id": d["restaurant_id"],
                    "restaurant_name": d.get("_restaurant_name") or d.get("restaurant_name") or d["restaurant_id"],
                    "name": d["name"],
                    "veg_type": d["veg_type"],
                    "jain_friendly": bool(d.get("jain_friendly")),
                    "spice_level": int(d.get("spice_level", 1)),
                    "allergens": d.get("allergens") or [],
                    "allergen_info_complete": bool(d.get("allergen_info_complete", True)),
                    "price": float(d["price"]),
                    "prep_minutes": int(d.get("prep_minutes", 15)),
                    "rating": float(d.get("rating", 0.0)),
                    "estimated_eta_minutes": d.get("_eta") or d.get("estimated_eta_minutes"),
                }
            )

    presentation = "general"
    if any(tc.get("tool") == "preview_order" and not tc.get("is_error") for tc in tool_calls):
        presentation = "order_preview"
    elif any(tc.get("tool") in ("place_order", "track_order", "cancel_order") and not tc.get("is_error") for tc in tool_calls):
        presentation = "order_tracking"
    elif any(tc.get("tool") in ("view_cart", "add_to_cart") and not tc.get("is_error") for tc in tool_calls):
        presentation = "cart_summary"
    elif is_single_menu_msg and recommended_dishes:
        presentation = "restaurant_menu"
    elif recommended_dishes:
        presentation = "dish_recommendations"
    elif restaurants and not dishes_found:
        presentation = "restaurant_recommendations"

    return {
        "presentation": presentation,
        "recommended_dishes": recommended_dishes,
        "recommended_restaurants": restaurants[:6] if presentation == "restaurant_recommendations" else [],
    }


CONTEXT_MANAGER = ConversationContextManager()

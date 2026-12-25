from enum import Enum


class AgentIntent(str, Enum):
    RESTAURANT_DISCOVERY = "RESTAURANT_DISCOVERY"
    CUISINE_DISCOVERY = "CUISINE_DISCOVERY"
    DISH_SEARCH = "DISH_SEARCH"
    MENU_DISCOVERY = "MENU_DISCOVERY"
    DISH_RECOMMENDATION = "DISH_RECOMMENDATION"
    FOOD_CATEGORY_DISCOVERY = "FOOD_CATEGORY_DISCOVERY"
    DIETARY_FILTER_SEARCH = "DIETARY_FILTER_SEARCH"
    ALLERGEN_FILTER_SEARCH = "ALLERGEN_FILTER_SEARCH"
    PRICE_FILTER_SEARCH = "PRICE_FILTER_SEARCH"
    SPICE_FILTER_SEARCH = "SPICE_FILTER_SEARCH"
    ETA_FILTER_SEARCH = "ETA_FILTER_SEARCH"
    ADD_TO_CART = "ADD_TO_CART"
    VIEW_CART = "VIEW_CART"
    MODIFY_CART = "MODIFY_CART"
    REMOVE_FROM_CART = "REMOVE_FROM_CART"
    ORDER_PREVIEW = "ORDER_PREVIEW"
    ORDER_CONFIRMATION = "ORDER_CONFIRMATION"
    ORDER_TRACKING = "ORDER_TRACKING"
    ORDER_CANCELLATION = "ORDER_CANCELLATION"
    BUDGET_UPDATE = "BUDGET_UPDATE"
    CLARIFICATION = "CLARIFICATION"
    GENERAL_CONVERSATION = "GENERAL_CONVERSATION"


DISCOVERY_AND_RECOMMENDATION_INTENTS = {
    AgentIntent.RESTAURANT_DISCOVERY,
    AgentIntent.CUISINE_DISCOVERY,
    AgentIntent.DISH_SEARCH,
    AgentIntent.MENU_DISCOVERY,
    AgentIntent.DISH_RECOMMENDATION,
    AgentIntent.FOOD_CATEGORY_DISCOVERY,
    AgentIntent.ALLERGEN_FILTER_SEARCH,
    AgentIntent.DIETARY_FILTER_SEARCH,
    AgentIntent.PRICE_FILTER_SEARCH,
    AgentIntent.SPICE_FILTER_SEARCH,
    AgentIntent.ETA_FILTER_SEARCH,
}

ALLOWED_TOOLS_BY_INTENT: dict[AgentIntent, set[str]] = {
    AgentIntent.RESTAURANT_DISCOVERY: {"search_restaurants", "get_menu"},
    AgentIntent.CUISINE_DISCOVERY: {"search_restaurants", "get_menu"},
    AgentIntent.DISH_SEARCH: {"search_restaurants", "get_menu"},
    AgentIntent.MENU_DISCOVERY: {"search_restaurants", "get_menu"},
    AgentIntent.DISH_RECOMMENDATION: {"search_restaurants", "get_menu"},
    AgentIntent.FOOD_CATEGORY_DISCOVERY: {"search_restaurants", "get_menu"},
    AgentIntent.ALLERGEN_FILTER_SEARCH: {"search_restaurants", "get_menu"},
    AgentIntent.DIETARY_FILTER_SEARCH: {"search_restaurants", "get_menu"},
    AgentIntent.PRICE_FILTER_SEARCH: {"search_restaurants", "get_menu"},
    AgentIntent.SPICE_FILTER_SEARCH: {"search_restaurants", "get_menu"},
    AgentIntent.ETA_FILTER_SEARCH: {"search_restaurants", "get_menu"},
    AgentIntent.ADD_TO_CART: {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order"},
    AgentIntent.VIEW_CART: {"view_cart"},
    AgentIntent.MODIFY_CART: {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order"},
    AgentIntent.REMOVE_FROM_CART: {"view_cart"},
    AgentIntent.ORDER_PREVIEW: {"view_cart", "preview_order"},
    AgentIntent.ORDER_CONFIRMATION: {"place_order", "view_cart"},
    AgentIntent.ORDER_TRACKING: {"track_order"},
    AgentIntent.ORDER_CANCELLATION: {"cancel_order"},
    AgentIntent.BUDGET_UPDATE: set(),
    AgentIntent.CLARIFICATION: set(),
    AgentIntent.GENERAL_CONVERSATION: set(),
}


def classify_intent(
    message: str,
    has_pending_confirmation: bool = False,
    has_prior_search: bool = False,
) -> AgentIntent:
    from app.agent.nlu_parser import parse_user_query

    return parse_user_query(
        message,
        has_pending_confirmation=has_pending_confirmation,
        has_prior_search=has_prior_search,
    ).intent
